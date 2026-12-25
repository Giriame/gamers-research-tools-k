**English** | [日本語](README.ja.md)

# Gamer research tools: AI-generated content and willingness to spend

Research topic: how AI-generated content affects players' willingness to spend.

This repository contains tools for cleaning and analyzing survey data. Give them a `.csv` or `.xlsx` export from your survey platform, and they produce cleaned data and a statistical report in English or Japanese. The repository holds code only, with no real survey data.

## Quick start

Requires Python 3.10 or later.

```bash
pip install -r requirements.txt

python make_sample_data.py                      # create simulated data
python clean_survey.py data/sample_simulated_en.csv
python analyze_survey.py
```

Results are saved in `outputs/`:

| File | Contents |
|---|---|
| `cleaning_report.md` | How many responses each rule removed, and which answers could not be read |
| `clean.csv` | Cleaned data |
| `report.md` | Statistical results |
| `results.xlsx` | The same tables, easy to copy into a paper |

The simulated data is random and only for trying out the scripts. It is not a research result.

## Use your own survey

1. Put your export in `data/`.
2. Open `config.yaml` and replace the example questions with your own column titles. They must match exactly.
3. List reverse-scored items under `reverse` for their scale.
4. Run `clean_survey.py` and `analyze_survey.py` again.

For Japanese questionnaires and reports, use `config.ja.yaml` by adding `--config config.ja.yaml` to each command.

The questions in the config files are examples and have not been validated. Replace them with published scales before you collect data.

## Cleaning rules

Applied in this order. The thresholds can be changed in the config file.

1. Duplicate submissions (the first one is kept)
2. Completed too quickly (under 60 seconds by default)
3. Attention check failed or left blank
4. Too many scale items missing (over 20% by default)
5. Same answer to every scale item

## Statistics

- Sample profile and descriptive statistics
- Reliability: Cronbach's α and item-total correlations
- Correlations: Pearson and Spearman
- Group comparison: Welch's t-test for two groups, Welch's ANOVA for three or more, with effect sizes and Holm correction
- Regression: OLS with HC3 robust standard errors, standardized coefficients and VIF

## Can this show an effect?

An ordinary survey shows only that variables are associated. It cannot prove on its own that AI content changes willingness to spend. To study cause and effect, randomly assign respondents to two groups and show both the same game content, labeled "AI-generated" for one group and unlabeled for the other. Then add the group column to `categorical` and `group_by` in the config file.

## Privacy

- `data/`, `outputs/` and all spreadsheet files are listed in `.gitignore`, so they are not uploaded by default.
- Cleaning keeps only the columns named in the config file. Others, such as nicknames, phone numbers and IP addresses, are left out.

## Tests

```bash
pytest
```
