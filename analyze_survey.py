"""问卷统计分析。先运行 clean_survey.py，再运行这个脚本。

用法：
    python analyze_survey.py

输出：
    outputs/report.md      可以直接阅读的结果
    outputs/results.xlsx   同样的表格，每张表一个工作表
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


def cronbach_alpha(items: pd.DataFrame) -> float:
    """Cronbach's α，只用全部作答的样本。"""
    items = items.dropna()
    k = items.shape[1]
    total_variance = items.sum(axis=1).var(ddof=1)
    if k < 2 or len(items) < 2 or total_variance == 0:
        return float("nan")
    return k / (k - 1) * (1 - items.var(ddof=1).sum() / total_variance)


def cohens_d(a: pd.Series, b: pd.Series) -> float:
    """Cohen's d，使用合并标准差。"""
    pooled = ((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2)
    return (a.mean() - b.mean()) / np.sqrt(pooled) if pooled > 0 else float("nan")


def frequencies(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for name in cfg.get("categorical") or {}:
        for value, n in df[name].fillna("（未作答）").value_counts().items():
            rows.append({"变量": name, "选项": value, "人数": n, "占比": n / len(df)})
    return pd.DataFrame(rows, columns=["变量", "选项", "人数", "占比"])


def descriptives(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for name in [*cfg["scales"], *(cfg.get("numeric") or {})]:
        x = df[name].dropna()
        rows.append({
            "变量": name, "N": len(x), "均值": x.mean(), "标准差": x.std(ddof=1),
            "中位数": x.median(), "最小值": x.min(), "最大值": x.max(),
            "偏度": x.skew(), "峰度": x.kurt(),
        })
    return pd.DataFrame(rows)


def reliability(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """信度。题总相关为负，通常说明这道题漏写了反向计分。"""
    rows = []
    for name, scale in cfg["scales"].items():
        items = df[list(scale["items"])].dropna()
        alpha = cronbach_alpha(items)
        for item in items:
            rest = items.drop(columns=item)
            rows.append({
                "量表": name, "α": alpha, "题目": item, "N": len(items),
                "题总相关": items[item].corr(rest.sum(axis=1)),
                "删除该题后的α": cronbach_alpha(rest),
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
                "变量1": first, "变量2": second, "N": len(pair),
                "Pearson r": pearson.statistic, "p": pearson.pvalue,
                "Spearman ρ": spearman.statistic, "p (Spearman)": spearman.pvalue,
            })
    return pd.DataFrame(rows)


def compare_groups(df: pd.DataFrame, cfg: dict, group: str) -> tuple[pd.DataFrame, list[str]]:
    """两组用 Welch t 检验，三组及以上用 Welch 方差分析，并附非参数检验。"""
    sizes = df[group].value_counts()
    names = [g for g, n in sizes.items() if n >= 2]
    notes = [f"{group} 中“{g}”只有 {n} 人，没有参与比较。" for g, n in sizes.items() if n < 2]
    if len(names) < 2:
        return pd.DataFrame(), notes + [f"{group} 有效组别不足两组，跳过组间比较。"]

    rows = []
    for scale in cfg["scales"]:
        samples = [df.loc[df[group] == g, scale].dropna() for g in names]
        if min(len(s) for s in samples) < 2:
            notes.append(f"{scale} 在某个组里有效样本不足，跳过。")
            continue
        row = {"量表": scale}
        for g, s in zip(names, samples):
            row[f"{g} (n={sizes[g]}) 均值"] = s.mean()
            row[f"{g} 标准差"] = s.std(ddof=1)
        if len(names) == 2:
            test = stats.ttest_ind(*samples, equal_var=False)
            row |= {"检验": "Welch t", "统计量": test.statistic, "p": test.pvalue,
                    "Cohen's d": cohens_d(*samples),
                    "p (Mann-Whitney)": stats.mannwhitneyu(*samples).pvalue}
        else:
            test = anova_oneway(samples, use_var="unequal")
            values = np.concatenate(samples)
            between = sum(len(s) * (s.mean() - values.mean()) ** 2 for s in samples)
            row |= {"检验": "Welch F", "统计量": test.statistic, "p": test.pvalue,
                    "η²": between / ((values - values.mean()) ** 2).sum(),
                    "p (Kruskal-Wallis)": stats.kruskal(*samples).pvalue}
        rows.append(row)
    table = pd.DataFrame(rows)
    if len(table):
        # 同时比较多个量表，用 Holm 方法校正
        table["p (Holm校正)"] = multipletests(table["p"], method="holm")[1]
    return table, notes


def regression(df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, str, list[str]]:
    """OLS 回归，HC3 稳健标准误。单选题转成虚拟变量，以人数最多的选项为参照。"""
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
        reference = counts.index[0]
        notes.append(f"{name} 的参照组是“{reference}”。")
        small = [f"“{g}”({n}人)" for g, n in counts.items() if n < 5]
        if small:
            notes.append(f"{name} 中 {'、'.join(small)} 人数过少，系数不可靠，建议合并选项。")
        parts.append(pd.DataFrame({
            f"{name}={g}": (data[name] == g).astype(float) for g in counts.index[1:]
        }, index=data.index))
    x = sm.add_constant(pd.concat(parts, axis=1), has_constant="add")
    y = data[outcome].astype(float)

    if len(data) <= x.shape[1] + 1:
        return pd.DataFrame(), "", notes + [f"有效样本只有 {len(data)} 份，不足以做回归。"]
    if np.linalg.matrix_rank(x.to_numpy()) < x.shape[1]:
        return pd.DataFrame(), "", notes + ["自变量之间完全共线（或有变量没有变化），无法做回归。"]

    fit = sm.OLS(y, x).fit(cov_type="HC3", use_t=True)
    interval = fit.conf_int()
    rows = []
    for i, name in enumerate(x.columns):
        constant = name == "const"
        dummy = "=" in name
        rows.append({
            "变量": "（常数项）" if constant else name,
            "B": fit.params[name], "稳健标准误": fit.bse[name],
            "95%CI下限": interval.loc[name, 0], "95%CI上限": interval.loc[name, 1],
            "β": np.nan if constant or dummy else fit.params[name] * x[name].std() / y.std(),
            "t": fit.tvalues[name], "p": fit.pvalues[name],
            "VIF": np.nan if constant else variance_inflation_factor(x.to_numpy(), i),
        })
    summary = (f"因变量 {outcome}，N = {int(fit.nobs)}，R² = {fit.rsquared:.3f}，"
               f"调整后 R² = {fit.rsquared_adj:.3f}")
    dropped = len(df) - len(data)
    if dropped:
        notes.append(f"有 {dropped} 份问卷因为回归用到的变量有缺失，没有进入回归。")
    return pd.DataFrame(rows), summary, notes


def to_markdown(table: pd.DataFrame) -> str:
    def cell(column: str, value) -> str:
        if isinstance(value, str):
            return value.replace("|", "\\|")
        if pd.isna(value):
            return "—"
        if column == "占比":
            return f"{value:.1%}"
        if column == "p" or column.startswith("p ("):
            return "<.001" if value < 0.001 else f"{value:.3f}"
        if isinstance(value, (int, np.integer)):
            return str(value)
        return f"{value:.2f}"

    lines = ["| " + " | ".join(table.columns) + " |", "|" + "---|" * len(table.columns)]
    for record in table.to_dict("records"):
        lines.append("| " + " | ".join(cell(c, v) for c, v in record.items()) + " |")
    return "\n".join(lines)


def analyze(df: pd.DataFrame, cfg: dict) -> tuple[str, dict[str, pd.DataFrame]]:
    tables: dict[str, pd.DataFrame] = {}
    lines = ["# 统计结果", "", f"有效样本 {len(df)} 份。", "", "量表对照：", ""]
    lines += [f"- {name}：{scale['label']}" for name, scale in cfg["scales"].items()]

    def section(title: str, table: pd.DataFrame, notes: list[str] | None = None) -> None:
        lines.extend(["", f"## {title}", ""])
        if len(table):
            tables[title] = table
            lines.append(to_markdown(table))
        if notes:
            lines.extend(["", *[f"- {note}" for note in notes]])

    section("样本构成", frequencies(df, cfg))
    section("描述统计", descriptives(df, cfg))
    section("信度", reliability(df, cfg), [
        "α 在 0.7 以上一般认为可以接受。",
        "题总相关为负时，先检查这道题是否漏写了反向计分。",
    ])
    section("相关分析", correlations(df, cfg))
    for group in cfg["analysis"].get("group_by") or []:
        section(f"组间比较 {group}", *compare_groups(df, cfg, group))
    table, summary, notes = regression(df, cfg)
    section("回归分析", table, [summary, *notes] if summary else notes)

    lines += ["", "## 解读提醒", "",
              "- 普通问卷得到的是相关关系，不能单独证明 AI 内容“导致”了消费意愿变化。",
              "- 同时看效应量（r、d、η²、β）和置信区间，不要只看 p 值。"]
    return "\n".join(lines) + "\n", tables


def main() -> None:
    parser = argparse.ArgumentParser(description="问卷统计分析")
    parser.add_argument("--input", default="outputs/clean.csv", help="clean_survey.py 的输出")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--out", default="outputs", help="输出文件夹")
    args = parser.parse_args()

    df = pd.read_csv(args.input, encoding="utf-8-sig")
    report, tables = analyze(df, load_config(args.config))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(report, encoding="utf-8")
    with pd.ExcelWriter(out / "results.xlsx") as writer:
        for title, table in tables.items():
            table.to_excel(writer, sheet_name=title[:31], index=False)
    print(report)


if __name__ == "__main__":
    main()
