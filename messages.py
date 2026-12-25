"""Text shown in reports and error messages, in English (en) and Japanese (ja).

The language is chosen by `language` in the config file.
Calculations always use the English column names; COLUMNS_JA is applied only on output.
"""
from __future__ import annotations

MESSAGES = {
    "en": {
        # errors
        "err_format": "Only .csv and .xlsx files are supported, got {got}.",
        "err_encoding": "Could not detect the encoding of {path}. Please save it as a UTF-8 CSV.",
        "err_duplicate_names": "The config file repeats these variable names: {values}",
        "err_duplicate_titles": "The config file repeats these column titles: {values}",
        "err_missing_columns": "These columns are missing from the data:\n  {absent}\n"
                               "The data contains:\n  {found}",
        # punctuation
        "quote": "“{}”",
        "comma": ", ",
        # cleaning report
        "clean_title": "Data cleaning log",
        "clean_summary": "{raw} responses collected, {valid} valid ({rate:.1%}).",
        "clean_order": "Rules run in order. Each response is counted only under the first rule it breaks.",
        "clean_header": "| Rule | Removed | Remaining |",
        "rule_duplicate": "Duplicate submission (first one kept)",
        "rule_duration": "Completed in under {limit} seconds",
        "rule_attention": "Attention check failed or left blank",
        "rule_missing": "More than {limit:.0%} of scale items missing",
        "rule_straight": "Same answer to every scale item",
        "unread_title": "Answers that could not be read (treated as missing)",
        "unread_line": "- {name}: {total} in total, e.g. {examples}",
        "dropped_title": "Columns left out",
        "none": "None",
        # analysis report
        "report_title": "Results",
        "report_n": "{n} valid responses.",
        "report_scales": "Scales:",
        "scale_line": "- {name}: {label}",
        "no_answer": "(No answer)",
        "sec_frequencies": "Sample profile",
        "sec_descriptives": "Descriptive statistics",
        "sec_reliability": "Reliability",
        "sec_correlations": "Correlations",
        "sec_groups": "Groups by {group}",
        "sec_regression": "Regression",
        "note_alpha": "An α of 0.7 or higher is usually considered acceptable.",
        "note_item_total": "If an item-total correlation is negative, check whether the item "
                           "should have been reverse-scored.",
        "note_group_small": "{group}: {value} has only {n} response(s) and was left out.",
        "note_group_few": "{group}: fewer than two usable groups, so no comparison was made.",
        "note_scale_small": "{scale}: too few valid responses in one of the groups, skipped.",
        "note_reference": "{name}: the reference group is {value}.",
        "note_rare": "{name}: {values} have too few responses for reliable coefficients. "
                     "Consider merging options.",
        "rare_item": "{value} (n={n})",
        "note_too_few": "Only {n} complete responses, not enough for a regression.",
        "note_collinear": "The predictors are perfectly collinear, or one of them does not vary, "
                          "so the regression could not be run.",
        "note_incomplete": "{n} response(s) were left out because a variable in the regression is missing.",
        "intercept": "(Intercept)",
        "fit": "Outcome {outcome}, N = {n}, R² = {r2:.3f}, adjusted R² = {adj:.3f}",
        "caution_title": "Reading these results",
        "caution_causal": "An ordinary survey shows association. On its own it cannot prove that "
                          "AI content causes a change in purchase intent.",
        "caution_effect": "Look at effect sizes (r, d, η², β) and confidence intervals, not only p values.",
    },
    "ja": {
        # errors
        "err_format": "対応しているのは .csv と .xlsx のみです（指定されたファイル：{got}）。",
        "err_encoding": "{path} の文字コードを判別できません。UTF-8 の CSV で保存し直してください。",
        "err_duplicate_names": "設定ファイルで変数名が重複しています：{values}",
        "err_duplicate_titles": "設定ファイルで列名が重複しています：{values}",
        "err_missing_columns": "次の列がデータに見つかりません：\n  {absent}\n"
                               "データに含まれる列：\n  {found}",
        # punctuation
        "quote": "「{}」",
        "comma": "、",
        # cleaning report
        "clean_title": "データクリーニングの記録",
        "clean_summary": "回収数 {raw} 件、有効回答 {valid} 件（有効回答率 {rate:.1%}）。",
        "clean_order": "ルールは上から順に適用します。各回答は、最初に該当したルールでのみ数えます。",
        "clean_header": "| ルール | 除外 | 残り |",
        "rule_duplicate": "重複回答（最初の1件を残す）",
        "rule_duration": "回答時間が {limit} 秒未満",
        "rule_attention": "注意確認項目が不正解または無回答",
        "rule_missing": "尺度項目の欠損が {limit:.0%} を超える",
        "rule_straight": "すべての尺度項目で同じ回答",
        "unread_title": "読み取れなかった回答（欠損として処理）",
        "unread_line": "- {name}：計 {total} 件、例 {examples}",
        "dropped_title": "出力に含めなかった列",
        "none": "なし",
        # analysis report
        "report_title": "分析結果",
        "report_n": "有効回答 {n} 件。",
        "report_scales": "尺度：",
        "scale_line": "- {name}：{label}",
        "no_answer": "（無回答）",
        "sec_frequencies": "回答者の構成",
        "sec_descriptives": "記述統計",
        "sec_reliability": "信頼性",
        "sec_correlations": "相関分析",
        "sec_groups": "群間比較 {group}",
        "sec_regression": "回帰分析",
        "note_alpha": "α は一般に 0.7 以上であれば許容範囲とされます。",
        "note_item_total": "I-T相関が負の場合は、逆転項目の設定漏れがないか確認してください。",
        "note_group_small": "{group}：{value} は {n} 件しかないため、比較から除きました。",
        "note_group_few": "{group}：比較できる群が2つ未満のため、群間比較を省略しました。",
        "note_scale_small": "{scale}：有効回答が足りない群があるため、省略しました。",
        "note_reference": "{name} の基準カテゴリーは {value} です。",
        "note_rare": "{name}：{values} は回答数が少なく、係数が不安定です。選択肢の統合を検討してください。",
        "rare_item": "{value}（{n}件）",
        "note_too_few": "欠損のない回答が {n} 件しかなく、回帰分析には足りません。",
        "note_collinear": "説明変数が完全に共線であるか、値が変化しない変数があるため、回帰分析を実行できません。",
        "note_incomplete": "回帰に使う変数に欠損があるため、{n} 件を除きました。",
        "intercept": "（切片）",
        "fit": "目的変数 {outcome}、N = {n}、R² = {r2:.3f}、調整済み R² = {adj:.3f}",
        "caution_title": "結果を読むときの注意",
        "caution_causal": "通常のアンケートで分かるのは関連です。AIコンテンツが購入意向の変化を"
                          "引き起こしたことは、それだけでは証明できません。",
        "caution_effect": "p 値だけでなく、効果量（r、d、η²、β）と信頼区間も確認してください。",
    },
}

COLUMNS_JA = {
    "Variable": "変数", "Option": "選択肢", "Count": "人数", "Share": "割合",
    "Mean": "平均", "SD": "標準偏差", "Median": "中央値", "Min": "最小値", "Max": "最大値",
    "Skewness": "歪度", "Kurtosis": "尖度",
    "Scale": "尺度", "Item": "項目", "Item-total r": "I-T相関",
    "α if item deleted": "項目削除時のα",
    "Variable 1": "変数1", "Variable 2": "変数2",
    "Test": "検定", "Statistic": "統計量",
    "Robust SE": "ロバスト標準誤差", "95% CI lower": "95%CI下限", "95% CI upper": "95%CI上限",
}


def column_name(name: str, language: str) -> str:
    return COLUMNS_JA.get(name, name) if language == "ja" else name
