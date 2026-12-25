"""Clean survey data. / アンケートデータのクリーニング。

Usage / 使い方:
    python clean_survey.py data/your_export.csv
    python clean_survey.py data/your_export.csv --config config.ja.yaml

Output / 出力:
    outputs/clean.csv
    outputs/cleaning_report.md

Only the columns named in the config file are kept. Anything else, such as nicknames,
phone numbers or IP addresses, never reaches the cleaned data.
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from messages import MESSAGES

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
# English and Japanese units. Chinese units are accepted too, as some platforms export them.
DURATION = re.compile(
    r"(?:(\d+)\s*(?:hours?|hrs?|h|時間|小时))?\s*"
    r"(?:(\d+)\s*(?:minutes?|mins?|m|分钟|分))?\s*"
    r"(?:(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s|秒))?",
    re.IGNORECASE,
)


def load_config(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if cfg.get("language") not in MESSAGES:
        raise ValueError(f"{path}: language must be one of {sorted(MESSAGES)}")
    return cfg


def column_map(cfg: dict) -> dict[str, str]:
    """Return {variable name: column title in the export}."""
    t = MESSAGES[cfg["language"]]
    pairs: list[tuple[str, str]] = [("respondent_id", cfg["respondent_id"])]
    if cfg.get("duration"):
        pairs.append(("duration", cfg["duration"]))
    if cfg.get("attention_check"):
        pairs.append(("attention_check", cfg["attention_check"]["column"]))
    for scale in cfg["scales"].values():
        pairs.extend(scale["items"].items())
    pairs.extend((cfg.get("numeric") or {}).items())
    pairs.extend((cfg.get("categorical") or {}).items())

    for message, position in (("err_duplicate_names", 0), ("err_duplicate_titles", 1)):
        repeated = [v for v, n in Counter(p[position] for p in pairs).items() if n > 1]
        if repeated:
            raise ValueError(t[message].format(values=repeated))
    return dict(pairs)


def read_table(path: str | Path, cfg: dict) -> pd.DataFrame:
    """Read a CSV or XLSX export as text.

    Shift-JIS and GBK files can often be decoded as each other without an error, so the
    encoding whose headers match the config file wins.
    """
    path = Path(path)
    t = MESSAGES[cfg["language"]]
    # Only empty cells are missing here. By default pandas would also drop a real answer "None".
    options = {"dtype": str, "keep_default_na": False, "na_values": [""]}

    def tidy(df: pd.DataFrame) -> pd.DataFrame:
        df.columns = [str(c).strip() for c in df.columns]
        return df

    if path.suffix.lower() == ".xlsx":
        return tidy(pd.read_excel(path, **options))
    if path.suffix.lower() != ".csv":
        raise ValueError(t["err_format"].format(got=path.suffix or path.name))

    wanted = set(column_map(cfg).values())
    fallback = None
    for encoding in ("utf-8-sig", "cp932", "gb18030"):
        try:
            df = tidy(pd.read_csv(path, encoding=encoding, **options))
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue
        if wanted <= set(df.columns):
            return df
        fallback = df if fallback is None else fallback
    if fallback is None:
        raise ValueError(t["err_encoding"].format(path=path))
    return fallback


def select_columns(raw: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Keep only the configured columns and give them their variable names."""
    mapping = column_map(cfg)
    absent = [title for title in mapping.values() if title not in raw.columns]
    if absent:
        raise ValueError(MESSAGES[cfg["language"]]["err_missing_columns"].format(
            absent="\n  ".join(absent), found="\n  ".join(raw.columns)))
    df = raw[list(mapping.values())].copy()
    df.columns = list(mapping)
    df = df.apply(lambda col: col.str.strip())
    markers = {str(v) for v in cfg.get("missing_values") or []} | {""}
    return df.mask(df.isin(markers))


def parse_duration(value) -> float:
    """Convert "95", "95 sec", "2m 30s", "2分30秒" or "1時間2分" to seconds."""
    if pd.isna(value):
        return float("nan")
    text = str(value).strip()
    if NUMBER.fullmatch(text):
        return float(text)
    match = DURATION.fullmatch(text)
    if not match or not any(match.groups()):
        return float("nan")
    hours, minutes, seconds = (float(g) if g else 0.0 for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def parse_number(value) -> float:
    """Read a single number, e.g. "12 hours" -> 12. Ranges like "10-20" are not guessed."""
    if pd.isna(value):
        return float("nan")
    found = NUMBER.findall(str(value))
    return float(found[0]) if len(found) == 1 else float("nan")


def parse_likert(value, likert: dict) -> float:
    """Convert a scale answer to a number. Unknown or out-of-range answers become missing."""
    if pd.isna(value):
        return float("nan")
    text = str(value).strip()
    labels = {str(label).casefold(): score for label, score in likert["labels"].items()}
    if text.casefold() in labels:
        return float(labels[text.casefold()])
    if NUMBER.fullmatch(text):
        number = float(text)
        if likert["min"] <= number <= likert["max"] and number.is_integer():
            return number
    return float("nan")


def convert(series: pd.Series, parser, problems: dict[str, Counter]) -> pd.Series:
    """Parse every value and record the answers that were filled in but could not be read."""
    result = series.map(parser).astype(float)
    failed = series[series.notna() & result.isna()]
    if len(failed):
        problems[str(series.name)] = Counter(failed)
    return result


def clean(raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    """Return (cleaned data, cleaning log)."""
    t = MESSAGES[cfg["language"]]
    rules = cfg["cleaning"]
    likert = cfg["likert"]
    df = select_columns(raw, cfg)
    log: dict = {
        "n_raw": len(df),
        "steps": [],
        "problems": {},
        "dropped_columns": [c for c in raw.columns if c not in column_map(cfg).values()],
    }

    items = [item for scale in cfg["scales"].values() for item in scale["items"]]
    for item in items:
        df[item] = convert(df[item], lambda v: parse_likert(v, likert), log["problems"])
    for name in cfg.get("numeric") or {}:
        df[name] = convert(df[name], parse_number, log["problems"])
    if "duration" in df:
        df["duration"] = convert(df["duration"], parse_duration, log["problems"])

    def drop(rule: str, bad: pd.Series) -> None:
        nonlocal df
        df = df[~bad]
        log["steps"].append((rule, int(bad.sum()), len(df)))

    # Rows without an ID cannot be checked for duplicates, so they are kept.
    drop(t["rule_duplicate"], df["respondent_id"].notna() & df["respondent_id"].duplicated())

    limit = rules.get("min_duration_seconds")
    if limit is not None and "duration" in df:
        drop(t["rule_duration"].format(limit=limit), df["duration"] < limit)

    if cfg.get("attention_check"):
        expected = str(cfg["attention_check"]["expected"]).casefold()
        answers = df["attention_check"].fillna("").astype(str).str.casefold()
        drop(t["rule_attention"], answers != expected)

    limit = rules.get("max_missing_rate")
    if limit is not None:
        drop(t["rule_missing"].format(limit=limit), df[items].isna().mean(axis=1) > limit)

    if rules.get("drop_straight_lining"):
        # Must run before reverse scoring.
        drop(t["rule_straight"], df[items].nunique(axis=1) == 1)

    df = df.drop(columns=["attention_check"], errors="ignore").copy()

    # Reverse scoring: 1 becomes 5, 2 becomes 4, and so on.
    for scale in cfg["scales"].values():
        for item in scale.get("reverse") or []:
            df[item] = likert["min"] + likert["max"] - df[item]

    for name, scale in cfg["scales"].items():
        columns = list(scale["items"])
        enough = df[columns].notna().mean(axis=1) >= rules["min_answered_ratio"]
        df[name] = df[columns].mean(axis=1).where(enough)

    log["n_clean"] = len(df)
    return df.reset_index(drop=True), log


def format_report(log: dict, language: str) -> str:
    t = MESSAGES[language]
    rate = log["n_clean"] / log["n_raw"] if log["n_raw"] else 0
    lines = [
        f"# {t['clean_title']}", "",
        t["clean_summary"].format(raw=log["n_raw"], valid=log["n_clean"], rate=rate), "",
        t["clean_order"], "",
        t["clean_header"], "|---|---:|---:|",
    ]
    lines += [f"| {rule} | {removed} | {left} |" for rule, removed, left in log["steps"]]
    lines += ["", f"## {t['unread_title']}", ""]
    for name, counter in log["problems"].items():
        examples = t["comma"].join(
            f"{t['quote'].format(value)}×{n}" for value, n in counter.most_common(5))
        lines.append(t["unread_line"].format(
            name=name, total=sum(counter.values()), examples=examples))
    if not log["problems"]:
        lines.append(t["none"])
    lines += ["", f"## {t['dropped_title']}", ""]
    lines.append(t["comma"].join(log["dropped_columns"]) or t["none"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean survey data / アンケートデータのクリーニング")
    parser.add_argument("input", help="survey export, .csv or .xlsx / アンケートの出力ファイル")
    parser.add_argument("--config", default="config.yaml", help="config file / 設定ファイル")
    parser.add_argument("--out", default="outputs", help="output folder / 出力フォルダ")
    args = parser.parse_args()

    cfg = load_config(args.config)
    df, log = clean(read_table(args.input, cfg), cfg)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "clean.csv", index=False, encoding="utf-8-sig")
    report = format_report(log, cfg["language"])
    (out / "cleaning_report.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
