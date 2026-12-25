import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import analyze_survey as an  # noqa: E402
import clean_survey as cs  # noqa: E402
from make_sample_data import TEXT, simulate  # noqa: E402
from messages import MESSAGES  # noqa: E402

CONFIGS = {"en": ROOT / "config.yaml", "ja": ROOT / "config.ja.yaml"}


@pytest.fixture(params=["en", "ja"])
def cfg(request):
    return cs.load_config(CONFIGS[request.param])


@pytest.mark.parametrize("text, seconds", [
    ("95", 95), ("95 sec", 95), ("2m 30s", 150), ("2 min 30 sec", 150), ("1 hour 2 minutes", 3720),
    ("95秒", 95), ("2分30秒", 150), ("1時間2分", 3720), ("3分钟", 180),
])
def test_duration(text, seconds):
    assert cs.parse_duration(text) == seconds


@pytest.mark.parametrize("text", ["a while", "長い", None, ""])
def test_duration_unreadable(text):
    assert np.isnan(cs.parse_duration(text))


def test_number_does_not_guess_ranges():
    assert cs.parse_number("12 hours") == 12
    assert cs.parse_number("12時間") == 12
    assert np.isnan(cs.parse_number("10-20 hours"))


def test_likert(cfg):
    likert = cfg["likert"]
    for label, score in likert["labels"].items():
        assert cs.parse_likert(label, likert) == score
        assert cs.parse_likert(label.upper(), likert) == score
    assert cs.parse_likert("2", likert) == 2
    for bad in ("6", "0", "2.5", "?"):
        assert np.isnan(cs.parse_likert(bad, likert))


def test_both_languages_have_the_same_messages_and_settings():
    assert MESSAGES["en"].keys() == MESSAGES["ja"].keys()
    en, ja = (cs.load_config(CONFIGS[k]) for k in ("en", "ja"))
    assert cs.column_map(en).keys() == cs.column_map(ja).keys()
    for key in ("cleaning", "analysis"):
        assert en[key] == ja[key]
    for name in en["scales"]:
        assert en["scales"][name]["reverse"] == ja["scales"][name]["reverse"]


def test_both_languages_give_the_same_numbers():
    results = {}
    for language, path in CONFIGS.items():
        config = cs.load_config(path)
        df, log = cs.clean(simulate(config), config)
        _, tables = an.analyze(df, config)
        results[language] = [log["n_clean"], *[
            t.select_dtypes("number").to_numpy() for t in tables.values()]]
    assert results["en"][0] == results["ja"][0]
    assert len(results["en"]) == len(results["ja"]) == 7
    for a, b in zip(results["en"][1:], results["ja"][1:]):
        np.testing.assert_allclose(a, b)


def test_each_exclusion_rule(cfg):
    df, log = cs.clean(simulate(cfg), cfg)
    assert log["n_raw"] == 306
    # duplicates, too fast, attention check, missing; 5 straight-liners were added on purpose
    assert [removed for _, removed, _ in log["steps"]][:4] == [6, 10, 8, 4]
    assert log["steps"][4][1] >= 5
    assert log["n_clean"] == len(df) == log["steps"][-1][2]


def test_undeclared_columns_never_reach_output(cfg):
    text = TEXT[cfg["language"]]
    df, log = cs.clean(simulate(cfg), cfg)
    assert log["dropped_columns"] == [text["nickname"]]
    marker = text["user"].format("")
    assert not df.astype(str).apply(lambda c: c.str.contains(marker)).any().any()


def test_reverse_scoring_and_scale_mean(cfg):
    label = {score: name for name, score in cfg["likert"]["labels"].items()}
    raw = simulate(cfg).iloc[[50]].copy()
    titles = cfg["scales"]["perceived_quality"]["items"]
    raw[titles["qua1"]], raw[titles["qua2"]], raw[titles["qua3"]] = label[4], label[5], label[2]
    df, _ = cs.clean(raw, cfg)
    assert df.loc[0, "qua3"] == 4
    assert df.loc[0, "perceived_quality"] == pytest.approx((4 + 5 + 4) / 3)


def test_unreadable_answers_are_reported(cfg):
    raw = simulate(cfg)
    raw.loc[100, cfg["scales"]["ai_exposure"]["items"]["exp1"]] = "???"
    _, log = cs.clean(raw, cfg)
    assert log["problems"]["exp1"] == {"???": 1}
    assert "???" in cs.format_report(log, cfg["language"])


def test_missing_column_gives_clear_error(cfg):
    with pytest.raises(ValueError, match=cfg["duration"]):
        cs.clean(simulate(cfg).drop(columns=cfg["duration"]), cfg)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp932", "gb18030"])
def test_file_encodings(cfg, tmp_path, encoding):
    raw = simulate(cfg)
    raw.to_csv(tmp_path / "a.csv", index=False, encoding=encoding)
    pd.testing.assert_frame_equal(
        cs.clean(cs.read_table(tmp_path / "a.csv", cfg), cfg)[0], cs.clean(raw, cfg)[0])


def test_xlsx(cfg, tmp_path):
    raw = simulate(cfg)
    raw.to_excel(tmp_path / "a.xlsx", index=False)
    pd.testing.assert_frame_equal(
        cs.clean(cs.read_table(tmp_path / "a.xlsx", cfg), cfg)[0], cs.clean(raw, cfg)[0])


def test_answer_none_is_not_treated_as_missing(tmp_path):
    cfg = cs.load_config(CONFIGS["en"])
    simulate(cfg).to_csv(tmp_path / "a.csv", index=False)
    df, _ = cs.clean(cs.read_table(tmp_path / "a.csv", cfg), cfg)
    assert (df["monthly_spend"] == "None").sum() > 0
    assert df["monthly_spend"].notna().all()


def test_cronbach_alpha_by_hand():
    # Both item variances are 1; the totals 3, 3, 6 have variance 3: α = 2 × (1 - 2/3)
    items = pd.DataFrame({"a": [1, 2, 3], "b": [2, 1, 3]})
    assert an.cronbach_alpha(items) == pytest.approx(2 / 3)


def test_cohens_d_by_hand():
    assert an.cohens_d(pd.Series([3, 4, 5]), pd.Series([1, 2, 3])) == pytest.approx(2)


def test_regression_recovers_known_coefficients(cfg):
    rng = np.random.default_rng(0)
    n = 4000
    df = pd.DataFrame({name: rng.normal(size=n) for name in
                       ["ai_exposure", "perceived_quality", "perceived_sincerity", "weekly_hours"]})
    df["age_group"] = rng.choice(["A", "B"], n, p=[0.7, 0.3])
    df["purchase_intent"] = (1 + 0.5 * df["perceived_quality"] - 0.3 * df["perceived_sincerity"]
                             + 0.8 * (df["age_group"] == "B") + rng.normal(scale=0.5, size=n))
    table, _, _ = an.regression(df, cfg)
    b = table.set_index("Variable")["B"]
    assert b["perceived_quality"] == pytest.approx(0.5, abs=0.05)
    assert b["perceived_sincerity"] == pytest.approx(-0.3, abs=0.05)
    assert b["ai_exposure"] == pytest.approx(0, abs=0.05)
    assert b["age_group=B"] == pytest.approx(0.8, abs=0.05)


def test_three_or_more_groups(cfg):
    df, _ = cs.clean(simulate(cfg), cfg)
    table, _ = an.compare_groups(df, cfg, "age_group")
    assert set(table["Test"]) == {"Welch F"}
    assert table["η²"].between(0, 1).all()
    assert (table["p (Holm)"] >= table["p"]).all()


def test_full_report(cfg):
    df, _ = cs.clean(simulate(cfg), cfg)
    report, tables = an.analyze(df, cfg)
    assert len(tables) == 6
    assert "nan" not in report
