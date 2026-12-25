"""Create a simulated survey for trying out the scripts.
/ スクリプトを試すための模擬アンケートデータを作成します。

The data is random and the relationships in it are made up. It is not a research result
and must not be reported as one.
/ データは乱数で作られ、変数間の関係も人為的に設定したものです。研究結果ではないため、
論文や報告書に使わないでください。

Usage / 使い方:
    python make_sample_data.py                          # data/sample_simulated_en.csv
    python make_sample_data.py --config config.ja.yaml  # data/sample_simulated_ja.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from clean_survey import load_config

# Example answers in each language, in the same order so both files hold the same data.
TEXT = {
    "en": {
        "nickname": "Nickname", "user": "Simulated user {}",
        "seconds": "{} sec", "hours": "{} hours", "yes": "Yes", "no": "No",
        "age": ["18-24", "25-30", "31-40", "41 or over"],
        "spend": ["None", "Under $15", "$15-$70", "Over $70"],
    },
    "ja": {
        "nickname": "ニックネーム", "user": "模擬ユーザー{}",
        "seconds": "{}秒", "hours": "{}時間", "yes": "はい", "no": "いいえ",
        "age": ["18～24歳", "25～30歳", "31～40歳", "41歳以上"],
        "spend": ["なし", "2,000円未満", "2,000～10,000円", "10,000円超"],
    },
}


def simulate(cfg: dict, n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    text = TEXT[cfg["language"]]
    likert = cfg["likert"]
    label = {score: name for name, score in likert["labels"].items()}

    exposure = rng.normal(size=n)
    quality = 0.2 * exposure + rng.normal(size=n)
    sincerity = 0.4 * quality + rng.normal(size=n)
    purchase = 0.4 * quality + 0.3 * sincerity + rng.normal(scale=0.8, size=n)
    latent = {
        "ai_exposure": exposure, "perceived_quality": quality,
        "perceived_sincerity": sincerity, "purchase_intent": purchase,
    }

    data: dict[str, object] = {
        cfg["respondent_id"]: [str(i) for i in range(1, n + 1)],
        cfg["duration"]: [text["seconds"].format(s) for s in rng.integers(90, 600, n)],
        # Not in the config file: shows that extra columns are left out of the cleaned data.
        text["nickname"]: [text["user"].format(i) for i in range(1, n + 1)],
    }
    for name, scale in cfg["scales"].items():
        for item, title in scale["items"].items():
            signal = -latent[name] if item in (scale.get("reverse") or []) else latent[name]
            score = np.rint(3 + 0.8 * signal + rng.normal(scale=0.6, size=n))
            score = np.clip(score, likert["min"], likert["max"]).astype(int)
            data[title] = [label[s] for s in score]
    data[cfg["attention_check"]["column"]] = cfg["attention_check"]["expected"]
    data[cfg["numeric"]["weekly_hours"]] = [text["hours"].format(h) for h in rng.integers(1, 40, n)]
    data[cfg["categorical"]["played_ai_game"]] = np.where(
        exposure + rng.normal(size=n) > 0, text["yes"], text["no"])
    data[cfg["categorical"]["age_group"]] = rng.choice(text["age"], n, p=[0.45, 0.3, 0.17, 0.08])
    data[cfg["categorical"]["monthly_spend"]] = rng.choice(text["spend"], n, p=[0.2, 0.4, 0.3, 0.1])
    df = pd.DataFrame(data)

    # Add common kinds of invalid responses on purpose.
    items = [title for scale in cfg["scales"].values() for title in scale["items"].values()]
    df.loc[0:9, cfg["duration"]] = text["seconds"].format(20)        # 10 too fast
    df.loc[10:17, cfg["attention_check"]["column"]] = label[2]       # 8 fail the attention check
    df.loc[18:22, items] = label[3]                                  # 5 give one answer throughout
    df.loc[23:26, items[:6]] = cfg["missing_values"][0]              # 4 skip too many items
    return pd.concat([df, df.iloc[30:36]], ignore_index=True)        # 6 duplicates


def main() -> None:
    parser = argparse.ArgumentParser(description="Create simulated data / 模擬データの作成")
    parser.add_argument("--config", default="config.yaml", help="config file / 設定ファイル")
    args = parser.parse_args()

    cfg = load_config(args.config)
    path = Path("data") / f"sample_simulated_{cfg['language']}.csv"
    path.parent.mkdir(exist_ok=True)
    simulate(cfg).to_csv(path, index=False, encoding="utf-8-sig")
    print(f"{path}: simulated data, not real research data / 模擬データ（実際の研究データではありません）")


if __name__ == "__main__":
    main()
