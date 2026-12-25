import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import analyze_survey as an  # noqa: E402
import clean_survey as cs  # noqa: E402
from make_sample_data import simulate  # noqa: E402


@pytest.fixture
def cfg():
    return cs.load_config(ROOT / "config.yaml")


@pytest.mark.parametrize("text, seconds", [
    ("95", 95), ("95秒", 95), ("2分30秒", 150), ("1小时2分", 3720), ("3分钟", 180),
])
def test_duration(text, seconds):
    assert cs.parse_duration(text) == seconds


@pytest.mark.parametrize("text", ["很久", None, ""])
def test_duration_unreadable(text):
    assert np.isnan(cs.parse_duration(text))


def test_number_does_not_guess_ranges():
    assert cs.parse_number("12小时") == 12
    assert np.isnan(cs.parse_number("10-20小时"))


def test_likert(cfg):
    likert = cfg["likert"]
    assert cs.parse_likert("非常同意", likert) == 5
    assert cs.parse_likert("2", likert) == 2
    for bad in ("6", "0", "2.5", "随便"):
        assert np.isnan(cs.parse_likert(bad, likert))


def test_each_exclusion_rule(cfg):
    df, log = cs.clean(simulate(cfg), cfg)
    assert log["n_raw"] == 306
    # 重复、过快、注意力检测、缺失过多；全选同一答案的 5 份是人为加入的
    assert [removed for _, removed, _ in log["steps"]][:4] == [6, 10, 8, 4]
    assert log["steps"][4][1] >= 5
    assert log["n_clean"] == len(df) == log["steps"][-1][2]


def test_undeclared_columns_never_reach_output(cfg):
    df, log = cs.clean(simulate(cfg), cfg)
    assert log["dropped_columns"] == ["微信昵称"]
    assert not df.astype(str).apply(lambda c: c.str.contains("模拟用户")).any().any()


def test_reverse_scoring_and_scale_mean(cfg):
    raw = simulate(cfg).iloc[[50]].copy()
    titles = cfg["scales"]["perceived_quality"]["items"]
    raw[titles["qua1"]], raw[titles["qua2"]], raw[titles["qua3"]] = "同意", "非常同意", "不同意"
    df, _ = cs.clean(raw, cfg)
    assert df.loc[0, "qua3"] == 4
    assert df.loc[0, "perceived_quality"] == pytest.approx((4 + 5 + 4) / 3)


def test_unreadable_answers_are_reported(cfg):
    raw = simulate(cfg)
    title = cfg["scales"]["ai_exposure"]["items"]["exp1"]
    raw.loc[100, title] = "看情况"
    _, log = cs.clean(raw, cfg)
    assert log["problems"]["exp1"] == {"看情况": 1}


def test_missing_column_gives_clear_error(cfg):
    with pytest.raises(ValueError, match="所用时间"):
        cs.clean(simulate(cfg).drop(columns="所用时间"), cfg)


def test_gbk_and_xlsx_files(cfg, tmp_path):
    raw = simulate(cfg)
    raw.to_csv(tmp_path / "a.csv", index=False, encoding="gb18030")
    raw.to_excel(tmp_path / "a.xlsx", index=False)
    first, _ = cs.clean(cs.read_table(tmp_path / "a.csv"), cfg)
    second, _ = cs.clean(cs.read_table(tmp_path / "a.xlsx"), cfg)
    pd.testing.assert_frame_equal(first, second)


def test_cronbach_alpha_by_hand():
    # 两题方差都是 1，总分 3、3、6 的方差是 3：α = 2 × (1 - 2/3)
    items = pd.DataFrame({"a": [1, 2, 3], "b": [2, 1, 3]})
    assert an.cronbach_alpha(items) == pytest.approx(2 / 3)


def test_cohens_d_by_hand():
    assert an.cohens_d(pd.Series([3, 4, 5]), pd.Series([1, 2, 3])) == pytest.approx(2)


def test_regression_recovers_known_coefficients(cfg):
    rng = np.random.default_rng(0)
    n = 4000
    df = pd.DataFrame({name: rng.normal(size=n) for name in
                       ["ai_exposure", "perceived_quality", "perceived_sincerity", "weekly_hours"]})
    df["age_group"] = rng.choice(["甲", "乙"], n, p=[0.7, 0.3])
    df["purchase_intent"] = (1 + 0.5 * df["perceived_quality"] - 0.3 * df["perceived_sincerity"]
                             + 0.8 * (df["age_group"] == "乙") + rng.normal(scale=0.5, size=n))
    table, _, _ = an.regression(df, cfg)
    b = table.set_index("变量")["B"]
    assert b["perceived_quality"] == pytest.approx(0.5, abs=0.05)
    assert b["perceived_sincerity"] == pytest.approx(-0.3, abs=0.05)
    assert b["ai_exposure"] == pytest.approx(0, abs=0.05)
    assert b["age_group=乙"] == pytest.approx(0.8, abs=0.05)


def test_three_or_more_groups(cfg):
    df, _ = cs.clean(simulate(cfg), cfg)
    table, _ = an.compare_groups(df, cfg, "age_group")
    assert set(table["检验"]) == {"Welch F"}
    assert table["η²"].between(0, 1).all()
    assert (table["p (Holm校正)"] >= table["p"]).all()


def test_full_report(cfg):
    df, _ = cs.clean(simulate(cfg), cfg)
    report, tables = an.analyze(df, cfg)
    assert list(tables) == ["样本构成", "描述统计", "信度", "相关分析", "组间比较 played_ai_game", "回归分析"]
    assert "nan" not in report
