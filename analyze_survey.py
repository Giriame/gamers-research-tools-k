"""Analyze cleaned survey data. Run clean_survey.py first.
/ クリーニング済みデータの統計分析。先に clean_survey.py を実行してください。

Usage / 使い方:
    python analyze_survey.py
    python analyze_survey.py --config config.ja.yaml

Output / 出力:
    outputs/report.md      readable report / 読みやすいレポート
    outputs/results.xlsx   the same tables, one per sheet / 同じ表（1シートに1表）
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.oneway import anova_oneway
from statsmodels.stats.outliers_influence import variance_inflation_factor

from clean_survey import load_config
from messages import MESSAGES, column_name


def cronbach_alpha(items: pd.DataFrame) -> float:
    """Cronbach's α, using complete responses only."""
    items = items.dropna()
    k = items.shape[1]
    total_variance = items.sum(axis=1).var(ddof=1)
    if k < 2 or len(items) < 2 or total_variance == 0:
        return float("nan")
    return k / (k - 1) * (1 - items.var(ddof=1).sum() / total_variance)


def cohens_d(a: pd.Series, b: pd.Series) -> float:
    """Cohen's d with the pooled standard deviation."""
    pooled = ((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2)
    return (a.mean() - b.mean()) / np.sqrt(pooled) if pooled > 0 else float("nan")


def frequencies(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    no_answer = MESSAGES[cfg["language"]]["no_answer"]
    rows = []
    for name in cfg.get("categorical") or {}:
        for value, n in df[name].fillna(no_answer).value_counts().items():
            rows.append({"Variable": name, "Option": value, "Count": n, "Share": n / len(df)})
    return pd.DataFrame(rows, columns=["Variable", "Option", "Count", "Share"])


def descriptives(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for name in [*cfg["scales"], *(cfg.get("numeric") or {})]:
        x = df[name].dropna()
        rows.append({
            "Variable": name, "N": len(x), "Mean": x.mean(), "SD": x.std(ddof=1),
            "Median": x.median(), "Min": x.min(), "Max": x.max(),
            "Skewness": x.skew(), "Kurtosis": x.kurt(),
        })
    return pd.DataFrame(rows)


def reliability(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """A negative item-total correlation usually means a reverse-scored item was missed."""
    rows = []
    for name, scale in cfg["scales"].items():
        items = df[list(scale["items"])].dropna()
        alpha = cronbach_alpha(items)
        for item in items:
            rest = items.drop(columns=item)
            rows.append({
                "Scale": name, "α": alpha, "Item": item, "N": len(items),
                "Item-total r": items[item].corr(rest.sum(axis=1)),
                "α if item deleted": cronbach_alpha(rest),
            })
    return pd.DataFrame(rows)


def correlations(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    names = [*cfg["scales"], *(cfg.get("numeric") or {})]
    rows = []
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            pair = df[[first, second]].dropna()
            if len(pair) < 3:
                continue
            pearson = stats.pearsonr(pair[first], pair[second])
            spearman = stats.spearmanr(pair[first], pair[second])
            rows.append({
                "Variable 1": first, "Variable 2": second, "N": len(pair),
                "Pearson r": pearson.statistic, "p": pearson.pvalue,
                "Spearman ρ": spearman.statistic, "p (Spearman)": spearman.pvalue,
            })
    return pd.DataFrame(rows)


def compare_groups(df: pd.DataFrame, cfg: dict, group: str) -> tuple[pd.DataFrame, list[str]]:
    """Welch's t-test for two groups, Welch's ANOVA for three or more, plus a rank test."""
    t = MESSAGES[cfg["language"]]
    sizes = df[group].value_counts()
    names = [g for g, n in sizes.items() if n >= 2]
    notes = [t["note_group_small"].format(group=group, value=t["quote"].format(g), n=n)
             for g, n in sizes.items() if n < 2]
    if len(names) < 2:
        return pd.DataFrame(), notes + [t["note_group_few"].format(group=group)]

    rows = []
    for scale in cfg["scales"]:
        samples = [df.loc[df[group] == g, scale].dropna() for g in names]
        if min(len(s) for s in samples) < 2:
            notes.append(t["note_scale_small"].format(scale=scale))
            continue
        row = {"Scale": scale}
        for g, s in zip(names, samples):
            row[f"M: {g} (n={sizes[g]})"] = s.mean()
            row[f"SD: {g}"] = s.std(ddof=1)
        if len(names) == 2:
            test = stats.ttest_ind(*samples, equal_var=False)
            row |= {"Test": "Welch t", "Statistic": test.statistic, "p": test.pvalue,
                    "Cohen's d": cohens_d(*samples),
                    "p (Mann-Whitney)": stats.mannwhitneyu(*samples).pvalue}
        else:
            test = anova_oneway(samples, use_var="unequal")
            values = np.concatenate(samples)
            between = sum(len(s) * (s.mean() - values.mean()) ** 2 for s in samples)
            row |= {"Test": "Welch F", "Statistic": test.statistic, "p": test.pvalue,
                    "η²": between / ((values - values.mean()) ** 2).sum(),
                    "p (Kruskal-Wallis)": stats.kruskal(*samples).pvalue}
        rows.append(row)
    table = pd.DataFrame(rows)
    if len(table):
        # Several scales are tested at once, so adjust with Holm's method.
        table["p (Holm)"] = multipletests(table["p"], method="holm")[1]
    return table, notes


def regression(df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, str, list[str]]:
    """OLS with HC3 robust standard errors. The most common option is the reference group."""
    t = MESSAGES[cfg["language"]]
    spec = cfg["analysis"]
    outcome = spec["outcome"]
    names = [*spec["predictors"], *(spec.get("controls") or [])]
    categorical = set(cfg.get("categorical") or {})
    data = df[[outcome, *names]].dropna()

    notes, parts = [], []
    for name in names:
        if name not in categorical:
            parts.append(data[[name]].astype(float))
            continue
        counts = data[name].value_counts()
        if counts.empty:
            continue
        notes.append(t["note_reference"].format(name=name, value=t["quote"].format(counts.index[0])))
        rare = [t["rare_item"].format(value=t["quote"].format(g), n=n)
                for g, n in counts.items() if n < 5]
        if rare:
            notes.append(t["note_rare"].format(name=name, values=t["comma"].join(rare)))
        parts.append(pd.DataFrame({
            f"{name}={g}": (data[name] == g).astype(float) for g in counts.index[1:]
        }, index=data.index))
    x = sm.add_constant(pd.concat(parts, axis=1), has_constant="add")
    y = data[outcome].astype(float)

    if len(data) <= x.shape[1] + 1:
        return pd.DataFrame(), "", notes + [t["note_too_few"].format(n=len(data))]
    if np.linalg.matrix_rank(x.to_numpy()) < x.shape[1]:
        return pd.DataFrame(), "", notes + [t["note_collinear"]]

    fit = sm.OLS(y, x).fit(cov_type="HC3", use_t=True)
    interval = fit.conf_int()
    rows = []
    for i, name in enumerate(x.columns):
        constant = name == "const"
        dummy = "=" in name
        rows.append({
            "Variable": t["intercept"] if constant else name,
            "B": fit.params[name], "Robust SE": fit.bse[name],
            "95% CI lower": interval.loc[name, 0], "95% CI upper": interval.loc[name, 1],
            "β": np.nan if constant or dummy else fit.params[name] * x[name].std() / y.std(),
            "t": fit.tvalues[name], "p": fit.pvalues[name],
            "VIF": np.nan if constant else variance_inflation_factor(x.to_numpy(), i),
        })
    summary = t["fit"].format(outcome=outcome, n=int(fit.nobs), r2=fit.rsquared, adj=fit.rsquared_adj)
    if len(df) > len(data):
        notes.append(t["note_incomplete"].format(n=len(df) - len(data)))
    return pd.DataFrame(rows), summary, notes


def to_markdown(table: pd.DataFrame, language: str) -> str:
    def cell(column: str, value) -> str:
        if isinstance(value, str):
            return value.replace("|", "\\|")
        if pd.isna(value):
            return "—"
        if column == "Share":
            return f"{value:.1%}"
        if column == "p" or column.startswith("p ("):
            return "<.001" if value < 0.001 else f"{value:.3f}"
        if isinstance(value, (int, np.integer)):
            return str(value)
        return f"{value:.2f}"

    header = [column_name(c, language).replace("|", "\\|") for c in table.columns]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for record in table.to_dict("records"):
        lines.append("| " + " | ".join(cell(c, v) for c, v in record.items()) + " |")
    return "\n".join(lines)


def analyze(df: pd.DataFrame, cfg: dict) -> tuple[str, dict[str, pd.DataFrame]]:
    """Return (markdown report, {section title: table with English column names})."""
    language = cfg["language"]
    t = MESSAGES[language]
    tables: dict[str, pd.DataFrame] = {}
    lines = [f"# {t['report_title']}", "", t["report_n"].format(n=len(df)), "",
             t["report_scales"], ""]
    lines += [t["scale_line"].format(name=name, label=scale["label"])
              for name, scale in cfg["scales"].items()]

    def section(title: str, table: pd.DataFrame, notes: list[str] | None = None) -> None:
        lines.extend(["", f"## {title}", ""])
        if len(table):
            tables[title] = table
            lines.append(to_markdown(table, language))
        if notes:
            lines.extend(["", *[f"- {note}" for note in notes]])

    section(t["sec_frequencies"], frequencies(df, cfg))
    section(t["sec_descriptives"], descriptives(df, cfg))
    section(t["sec_reliability"], reliability(df, cfg), [t["note_alpha"], t["note_item_total"]])
    section(t["sec_correlations"], correlations(df, cfg))
    for group in cfg["analysis"].get("group_by") or []:
        section(t["sec_groups"].format(group=group), *compare_groups(df, cfg, group))
    table, summary, notes = regression(df, cfg)
    section(t["sec_regression"], table, [summary, *notes] if summary else notes)

    lines += ["", f"## {t['caution_title']}", "",
              f"- {t['caution_causal']}", f"- {t['caution_effect']}"]
    return "\n".join(lines) + "\n", tables


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze survey data / アンケートデータの統計分析")
    parser.add_argument("--input", default="outputs/clean.csv",
                        help="output of clean_survey.py / clean_survey.py の出力")
    parser.add_argument("--config", default="config.yaml", help="config file / 設定ファイル")
    parser.add_argument("--out", default="outputs", help="output folder / 出力フォルダ")
    args = parser.parse_args()

    cfg = load_config(args.config)
    # Only empty cells are missing, so that an answer such as "None" is kept.
    df = pd.read_csv(args.input, encoding="utf-8-sig", keep_default_na=False, na_values=[""])
    report, tables = analyze(df, cfg)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(report, encoding="utf-8")
    with pd.ExcelWriter(out / "results.xlsx") as writer:
        for title, table in tables.items():
            table.rename(columns=lambda c: column_name(c, cfg["language"])).to_excel(
                writer, sheet_name=title[:31], index=False)
    print(report)


if __name__ == "__main__":
    main()
