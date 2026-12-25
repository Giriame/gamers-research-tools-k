我必须写点东西以便获得6个月的订阅



# 玩家研究工具：AI生成内容与消费意愿

研究主题：AI生成内容对玩家消费意愿的影响。

这个仓库提供问卷数据的清洗和统计工具，输入问卷平台导出的 `.csv` 或 `.xlsx`，输出清洗后的数据和统计报告。仓库里只有代码，不包含任何真实问卷数据。

## 快速开始

需要 Python 3.10 或更高版本。

```bash
pip install -r requirements.txt

python make_sample_data.py                      # 生成模拟数据
python clean_survey.py data/sample_simulated.csv
python analyze_survey.py
```

结果在 `outputs/` 文件夹：

| 文件 | 内容 |
|---|---|
| `cleaning_report.md` | 每一步剔除了多少份问卷，哪些答案没能识别 |
| `clean.csv` | 清洗后的数据 |
| `report.md` | 统计结果 |
| `results.xlsx` | 同样的统计表格，方便复制到论文 |

模拟数据是随机生成的，只用来试跑，不是研究结果。

## 换成自己的问卷

1. 把导出的数据放进 `data/`。
2. 打开 `config.yaml`，把示例题目换成你的列标题，必须和表格里完全一致。
3. 需要反向计分的题写进对应量表的 `reverse`。
4. 重新运行 `clean_survey.py` 和 `analyze_survey.py`。

`config.yaml` 里的题目是示例，没有经过信效度检验。正式发放前，请换成有文献来源的量表。

## 清洗规则

按顺序执行，阈值都可以在 `config.yaml` 里修改：

1. 重复提交，保留第一份
2. 答题时间过短（默认少于 60 秒）
3. 注意力检测题答错或未答
4. 量表题缺失过多（默认超过 20%）
5. 所有量表题选了同一个答案

## 统计内容

- 样本构成与描述统计
- 信度：Cronbach's α、题总相关
- 相关：Pearson 和 Spearman
- 组间比较：两组用 Welch t 检验，三组及以上用 Welch 方差分析，附效应量和 Holm 校正
- 回归：OLS，HC3 稳健标准误，附标准化系数和 VIF

## 关于“影响”

普通问卷只能说明变量之间相关，不能单独证明 AI 内容导致了消费意愿变化。如果要讨论因果，可以把受访者随机分成两组，给他们看同一份游戏内容，一组标注“AI生成”，另一组不标注，再把分组那一列填进 `config.yaml` 的 `group_by`。

## 隐私

- `data/`、`outputs/` 和所有表格文件都写进了 `.gitignore`，默认不会上传。
- 清洗时只保留 `config.yaml` 里写明的列，昵称、手机号、IP 等其他列会被丢弃。

## 运行测试

```bash
pytest
```
