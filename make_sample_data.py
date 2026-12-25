"""生成一份模拟问卷，用来试跑流程。

这些数据是随机生成的，变量之间的关系是人为设定的，不是研究结果，
不能写进论文或报告。

用法：
    python make_sample_data.py      # 生成 data/sample_simulated.csv
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from clean_survey import load_config


def simulate(cfg: dict, n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    likert = cfg["likert"]
    text = {score: label for label, score in likert["labels"].items()}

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
        cfg["duration"]: [f"{s}秒" for s in rng.integers(90, 600, n)],
        "微信昵称": [f"模拟用户{i}" for i in range(1, n + 1)],  # 用来演示未配置的列会被丢弃
    }
    for name, scale in cfg["scales"].items():
        for item, title in scale["items"].items():
            signal = -latent[name] if item in (scale.get("reverse") or []) else latent[name]
            score = np.rint(3 + 0.8 * signal + rng.normal(scale=0.6, size=n))
            score = np.clip(score, likert["min"], likert["max"]).astype(int)
            data[title] = [text[s] for s in score]
    data[cfg["attention_check"]["column"]] = cfg["attention_check"]["expected"]
    data[cfg["numeric"]["weekly_hours"]] = [f"{h}小时" for h in rng.integers(1, 40, n)]
    data[cfg["categorical"]["played_ai_game"]] = np.where(exposure + rng.normal(size=n) > 0, "是", "否")
    data[cfg["categorical"]["age_group"]] = rng.choice(
        ["18-24岁", "25-30岁", "31-40岁", "41岁及以上"], n, p=[0.45, 0.3, 0.17, 0.08])
    data[cfg["categorical"]["monthly_spend"]] = rng.choice(
        ["不消费", "1-100元", "101-500元", "500元以上"], n, p=[0.2, 0.4, 0.3, 0.1])
    df = pd.DataFrame(data)

    # 故意加入几类常见的无效问卷
    items = [title for scale in cfg["scales"].values() for title in scale["items"].values()]
    df.loc[0:9, cfg["duration"]] = "20秒"                          # 10 份答得太快
    df.loc[10:17, cfg["attention_check"]["column"]] = "不同意"      # 8 份没通过注意力检测
    df.loc[18:22, items] = "一般"                                   # 5 份全选同一个答案
    df.loc[23:26, items[:6]] = "(跳过)"                             # 4 份漏答过多
    return pd.concat([df, df.iloc[30:36]], ignore_index=True)       # 6 份重复提交


def main() -> None:
    path = Path("data/sample_simulated.csv")
    path.parent.mkdir(exist_ok=True)
    simulate(load_config("config.yaml")).to_csv(path, index=False, encoding="utf-8-sig")
    print(f"已生成 {path}（模拟数据，不是真实研究数据）")


if __name__ == "__main__":
    main()
