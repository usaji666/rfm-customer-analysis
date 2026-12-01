# 电商客户 RFM 分析

使用 Python 和 Pandas 分步骤完成电商交易数据处理与客户 RFM 分析。

## 第一步：准备环境与读取数据（已完成）

### 1. 确认运行环境

验证环境：Python 3.12.14、pandas 2.2.3、openpyxl 3.1.5。依赖版本记录在 `requirements.txt`。

### 2. 读取交易数据

- 使用 pandas 和 openpyxl 读取 Excel 的 Sheet1。
- 输出运行环境、工作表列表、数据规模和字段类型。
- 检查 RFM 必需字段是否存在。
- 本地预览前五行的非身份字段；不修改原始附件。

### 3. 运行代码

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python step01_read_data.py --input "data/PYTHON-RFM.xlsx" --report reports/step01_schema.json
```

Windows 可使用 `.venv\Scripts\activate` 激活环境。

## 第二步：数据质量检查

1. 检查各字段的空值及空白字符串。
2. 按交易状态统计记录数与可解析的实付金额。
3. 检查全部字段完全一致的重复记录，区分涉及行数与多余行数。
4. 检查付款日期缺失、解析失败及日期范围。
5. 检查金额缺失、非数值、无限值、零值、负值及 IQR 离群点。
6. 核对原始附件未被修改，保存不含客户身份的汇总报告。

```bash
python step02_check_quality.py --input "data/PYTHON-RFM.xlsx" --report local-results/step02_quality.json
```

此步骤仅检查，不删除或填补记录。统计离群点需进一步核实，不能直接认定为错误。

## 第三步：删除重复记录与统一格式

1. 按全部原始字段删除完全重复行，保留第一条。
2. 将昵称转为字符串类型，去除首尾空格，保留大小写和原有标识。
3. 将付款日期转为日期时间类型，将实付金额转为数值类型。
4. 遇到无法解析的非空日期或金额时停止导出，避免静默丢失信息。
5. 本地保存清洗后的 CSV 与摘要，回读核对日期精度、记录数和金额合计。

```bash
python step03_clean_formats.py --input "data/PYTHON-RFM.xlsx" --output-dir local-results
```

此步骤保留全部交易状态；CSV 回读时需指定昵称为字符串并解析付款日期。

## 第四步：筛选有效成功交易

分步骤代码与中文注释见 [step04_filter_valid.py](step04_filter_valid.py)，可按编号阅读各段处理逻辑。

1. 读取第三步清洗后的 CSV，并将客户昵称保留为字符串。
2. 同时满足交易状态为“交易成功”、昵称非空、日期可解析、金额为有限正数的记录才保留。
3. 统计排除原因与去重后的排除总数，保存本地有效交易明细及摘要。
4. 回读验证筛选条件、客户昵称、日期和金额合计，并确认输入文件未改变。

```bash
python step04_filter_valid.py --input local-results/step03_cleaned.csv --output-dir local-results
```

此步骤不额外限定日期窗口。排除原因可能重叠，不能直接相加当作排除总数。

## 第五步：限定分析期间

分步骤代码与中文注释见 [step05_filter_period.py](step05_filter_period.py)。

1. 读取第四步有效交易，解析付款日期并确认日期有效。
2. 设置分析开始日与不包含的结束日，验证开始日早于结束日。
3. 使用 `ge(start_date)` 与 `lt(end_date)` 同时筛选，完整覆盖结束日前一天。
4. 保存期间内交易，回读核对日期、昵称、记录数与金额合计。

```bash
python step05_filter_period.py --input local-results/step04_valid.csv --start 2019-01-01 --end 2019-07-01 --output-dir local-results
```

窗口包含开始日，不包含结束日；日期参数可按分析任务调整。

## 第六步：确定 RFM 指标定义

1. 明确观察窗口和分析基准日。
2. 以客户为聚合粒度，定义最近购买间隔、成功交易记录数和累计实付金额。
3. 记录客户标识、订单粒度、金额单位及时间口径限制。
4. 将参数集中保存到 [rfm_config.py](rfm_config.py)，定义见 [RFM_DEFINITIONS.md](RFM_DEFINITIONS.md)。

```bash
python rfm_config.py
```

## 第七步：聚合客户级 RFM 表

分步骤代码与中文注释见 [step07_build_rfm.py](step07_build_rfm.py)。

1. 读取第五步期间数据，引用统一配置核对字段、有效交易条件和观察窗口。
2. 按客户昵称分组，取最近付款时间、统计交易记录数并累计实付金额。
3. 使用基准日减去最近购买的日历日期，得到 R。
4. 整理为客户昵称、最近购买时间、R、F、M，每位客户一行。
5. 核对客户唯一性、频次总和、金额合计及指标范围，保存并回读验证本地结果。

```bash
python step07_build_rfm.py --input local-results/step05_period.csv --output-dir local-results
```

## 第八步：检查指标分布与选择分层方法

1. 读取客户级 RFM 表，检查指标有效性和客户唯一性。
2. 查看均值、中位数、分位数、极值、频次分布及并列值。
3. 检查五分位边界是否重复，比较均值二分的区分度。
4. 记录方法选择依据，统计结果仅保存到本地。

分步骤代码见 [step08_inspect_distribution.py](step08_inspect_distribution.py)，方法说明见 [SEGMENTATION_METHOD.md](SEGMENTATION_METHOD.md)。

```bash
python step08_inspect_distribution.py --input local-results/step07_customer_rfm.csv --output-dir local-results
```

## 第九步：计算阈值与 RFM 得分

分步骤代码与中文注释见 [step09_score_rfm.py](step09_score_rfm.py)。

1. 读取客户级 RFM 原始表，验证客户唯一性和指标有效性。
2. 按客户计算 R、F、M 均值，使用完整精度作为阈值。
3. R 小于等于均值记 1 分，F、M 大于等于各自均值记 1 分，其余记 0 分。
4. 保留原始指标，新增三列得分，核对同值同分与各维度人数。
5. 本地保存并回读评分表，确认输入未被修改。

```bash
python step09_score_rfm.py --input local-results/step07_customer_rfm.csv --output-dir local-results
```

## 第十步：组合编码与映射八类客户

分步骤代码与中文注释见 [step10_segment_customers.py](step10_segment_customers.py)。

1. 读取第九步评分表，检查客户唯一性和三项得分的有效性。
2. 按 R、F、M 顺序拼接三位文本编码，保留前导零。
3. 使用固定映射生成八类客户标签，保留原始指标和得分。
4. 检查标签无缺失、人数无遗漏，保存并回读核对本地结果。

```bash
python step10_segment_customers.py --input local-results/step09_scored_rfm.csv --output-dir local-results
```

CSV 导入 Excel 时需将“RFM编码”指定为文本，避免前导零丢失。

## 第十一步：汇总群体规模与历史金额贡献

分步骤代码与中文注释见 [step11_summarize_segments.py](step11_summarize_segments.py)。

1. 读取客户分群表，验证客户唯一性及编码与标签的一致性。
2. 按群体统计客户数和历史实付金额，补齐没有客户的群体。
3. 分别以客户总数和金额总和为分母计算占比，并计算群体人均金额。
4. 核对人数、金额及占比合计，保存并回读验证本地汇总。

```bash
python step11_summarize_segments.py --input local-results/step10_segmented_customers.csv --output-dir local-results
```

## 第十二步：验证 RFM 结果

分步骤代码与中文注释见 [step12_validate_results.py](step12_validate_results.py)。

1. 从原始 Excel 按既定口径独立复算有效交易、客户级指标、得分及标签。
2. 核对交易数、客户数、金额合计，以及各群人数、金额与占比。
3. 选择普通样本、累计金额最高及交易频次最高的客户，按原始 Excel 行号回查交易。
4. 分别保留与删除完全重复行，重算阈值与分群，比较处理差异。
5. 保存本地核对报告，记录抽样依据和原始行号。

```bash
python step12_validate_results.py --source data/PYTHON-RFM.xlsx --results-dir local-results
```

## 第十三步：将分群统计转化为业务发现

1. 读取客户分群和汇总表，核对人数与金额。
2. 对比单次与重复购买规模，识别近期高消费的单次购买客户。
3. 汇总较久未购买的高消费人群，对比核心客群与全体客户的消费贡献。
4. 记录数据观察、业务含义和适用边界，并在本地生成业务发现。

分步骤代码与中文注释见 [step13_business_findings.py](step13_business_findings.py)。

```bash
python step13_business_findings.py --results-dir local-results
```

## 第十四步：制定可验证的运营建议

1. 为二购、召回与核心客户维护分别定义客群和实验动作。
2. 设定客户随机分组、对照策略、统一观察期和有效订单口径。
3. 明确购买率、人均贡献和触达护栏，设定实验前的扩量标准。
4. 根据对照组基线与最小有意义提升估算样本量。

详见 [运营实验方案](OPERATING_EXPERIMENTS.md)与[样本量估算脚本](step14_estimate_experiment_size.py)。

```bash
python step14_estimate_experiment_size.py --baseline 0.10 --uplift 0.03
```

## 数据说明

原始 Excel 不放进仓库，通过 `--input` 指定本地路径。`.gitignore` 排除原始数据、CSV 明细和环境文件。

版本记录见 [CHANGELOG.md](CHANGELOG.md)。
