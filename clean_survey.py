"""问卷数据清洗。

用法：
    python clean_survey.py data/你的数据.csv

输出：
    outputs/clean.csv            清洗后的数据
    outputs/cleaning_report.md   每一步剔除了多少份、哪些答案没能识别

输出里只保留 config.yaml 中写明的列。昵称、手机号、IP 等没有写进配置的列
会被丢弃，不会进入清洗后的数据。
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def load_config(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_table(path: str | Path) -> pd.DataFrame:
    """读取 csv 或 xlsx。csv 兼容 UTF-8 和 GBK 两种常见编码。"""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        df = pd.read_excel(path, dtype=str)
    elif path.suffix.lower() == ".csv":
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                df = pd.read_csv(path, dtype=str, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"无法识别 {path} 的编码，请另存为 UTF-8 格式的 csv")
    else:
        raise ValueError(f"只支持 .csv 和 .xlsx，收到的是 {path.suffix or path.name}")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def column_map(cfg: dict) -> dict[str, str]:
    """返回 {变量名: 原始列标题}。"""
    pairs: list[tuple[str, str]] = [("respondent_id", cfg["respondent_id"])]
    if cfg.get("duration"):
        pairs.append(("duration", cfg["duration"]))
    if cfg.get("attention_check"):
        pairs.append(("attention_check", cfg["attention_check"]["column"]))
    for scale in cfg["scales"].values():
        pairs.extend(scale["items"].items())
    pairs.extend((cfg.get("numeric") or {}).items())
    pairs.extend((cfg.get("categorical") or {}).items())

    for kind, values in (("变量名", [p[0] for p in pairs]), ("列标题", [p[1] for p in pairs])):
        repeated = [v for v, n in Counter(values).items() if n > 1]
        if repeated:
            raise ValueError(f"config.yaml 里有重复的{kind}：{repeated}")
    return dict(pairs)


def select_columns(raw: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """只取配置中写明的列，并改成英文变量名。"""
    mapping = column_map(cfg)
    absent = [title for title in mapping.values() if title not in raw.columns]
    if absent:
        raise ValueError(
            "数据里找不到这些列：\n  " + "\n  ".join(absent)
            + "\n数据里实际的列是：\n  " + "\n  ".join(raw.columns)
        )
    df = raw[list(mapping.values())].copy()
    df.columns = list(mapping)
    df = df.apply(lambda col: col.str.strip())
    markers = {str(v) for v in cfg.get("missing_values") or []} | {""}
    return df.mask(df.isin(markers))


def parse_duration(value) -> float:
    """把 "95"、"95秒"、"2分30秒"、"1小时2分" 换算成秒。"""
    if pd.isna(value):
        return float("nan")
    text = str(value).strip()
    if NUMBER.fullmatch(text):
        return float(text)
    match = re.fullmatch(
        r"(?:(\d+)\s*(?:小时|时))?\s*(?:(\d+)\s*(?:分钟|分))?\s*(?:(\d+(?:\.\d+)?)\s*秒)?", text
    )
    if not match or not any(match.groups()):
        return float("nan")
    hours, minutes, seconds = (float(g) if g else 0.0 for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def parse_number(value) -> float:
    """取出唯一的数字，如 "12小时" -> 12。"10-20" 这类区间不猜，返回缺失。"""
    if pd.isna(value):
        return float("nan")
    found = NUMBER.findall(str(value))
    return float(found[0]) if len(found) == 1 else float("nan")


def parse_likert(value, likert: dict) -> float:
    """把量表答案换成数字。识别不了或超出范围的返回缺失。"""
    if pd.isna(value):
        return float("nan")
    text = str(value).strip()
    if text in likert["labels"]:
        return float(likert["labels"][text])
    if NUMBER.fullmatch(text):
        number = float(text)
        if likert["min"] <= number <= likert["max"] and number.is_integer():
            return number
    return float("nan")


def convert(series: pd.Series, parser, problems: dict[str, Counter]) -> pd.Series:
    """逐个转换，并记下填了内容但没能识别的答案。"""
    result = series.map(parser).astype(float)
    failed = series[series.notna() & result.isna()]
    if len(failed):
        problems[str(series.name)] = Counter(failed)
    return result


def clean(raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    """返回 (清洗后的数据, 清洗记录)。"""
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

    def drop(reason: str, bad: pd.Series) -> None:
        nonlocal df
        df = df[~bad]
        log["steps"].append((reason, int(bad.sum()), len(df)))

    # 编号为空的记录无法判断是否重复，保留
    drop("重复提交（保留第一份）", df["respondent_id"].notna() & df["respondent_id"].duplicated())

    limit = rules.get("min_duration_seconds")
    if limit is not None and "duration" in df:
        drop(f"答题时间少于 {limit} 秒", df["duration"] < limit)

    if cfg.get("attention_check"):
        expected = str(cfg["attention_check"]["expected"])
        drop("注意力检测题答错或未答", df["attention_check"].ne(expected).fillna(True).astype(bool))

    limit = rules.get("max_missing_rate")
    if limit is not None:
        drop(f"量表题缺失超过 {limit:.0%}", df[items].isna().mean(axis=1) > limit)

    if rules.get("drop_straight_lining"):
        # 必须在反向计分之前判断
        drop("所有量表题答案相同", df[items].nunique(axis=1) == 1)

    df = df.drop(columns=["attention_check"], errors="ignore").copy()

    # 反向计分：1 变 5，2 变 4……
    for scale in cfg["scales"].values():
        for item in scale.get("reverse") or []:
            df[item] = likert["min"] + likert["max"] - df[item]

    for name, scale in cfg["scales"].items():
        columns = list(scale["items"])
        enough = df[columns].notna().mean(axis=1) >= rules["min_answered_ratio"]
        df[name] = df[columns].mean(axis=1).where(enough)

    log["n_clean"] = len(df)
    return df.reset_index(drop=True), log


def format_report(log: dict) -> str:
    kept = log["n_clean"] / log["n_raw"] if log["n_raw"] else 0
    lines = [
        "# 数据清洗记录",
        "",
        f"原始 {log['n_raw']} 份，有效 {log['n_clean']} 份，有效率 {kept:.1%}。",
        "",
        "各步骤依次执行，每份问卷只计入最先触发的那一条。",
        "",
        "| 步骤 | 剔除 | 剩余 |",
        "|---|---:|---:|",
    ]
    lines += [f"| {reason} | {removed} | {left} |" for reason, removed, left in log["steps"]]
    lines += ["", "## 没能识别的答案（已按缺失处理）", ""]
    if log["problems"]:
        for name, counter in log["problems"].items():
            shown = "、".join(f"“{value}”×{n}" for value, n in counter.most_common(5))
            lines.append(f"- {name}：共 {sum(counter.values())} 个，例如 {shown}")
    else:
        lines.append("无")
    lines += ["", "## 已丢弃的列", ""]
    lines.append("、".join(log["dropped_columns"]) or "无")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="问卷数据清洗")
    parser.add_argument("input", help="问卷平台导出的 .csv 或 .xlsx")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--out", default="outputs", help="输出文件夹")
    args = parser.parse_args()

    df, log = clean(read_table(args.input), load_config(args.config))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "clean.csv", index=False, encoding="utf-8-sig")
    report = format_report(log)
    (out / "cleaning_report.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
