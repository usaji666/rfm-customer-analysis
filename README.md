# 电商客户 RFM 分析

按步骤复现交易数据分析。当前版本：v0.1（准备环境、读取数据）。

## 本版本完成的工作

- 使用 pandas 和 openpyxl 读取 Excel 的 Sheet1。
- 输出运行环境、工作表列表、数据规模和字段类型。
- 检查 RFM 必需字段是否存在。
- 本地预览前五行的非身份字段；不修改原始附件。

数据清洗、RFM 计算和客户分群将在后续版本按用户指定步骤推进。

## 在自己的电脑上运行

推荐使用 Python 3.12。本次验证环境为 Python 3.12.14。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python step01_read_data.py --input "/你的路径/PYTHON-RFM.xlsx" --report reports/step01_schema.json
```

Windows 可使用 `.venv\Scripts\activate` 激活环境。

本次执行使用已有的托管 Python 环境，已确认依赖版本匹配；没有额外安装依赖或创建虚拟环境。

## 实际读取结果

- 工作表：Sheet1。
- 记录数：28,833（不含表头）。
- 字段数：9。
- RFM 必需字段齐全。
- 完整字段与类型见 `reports/step01_schema.json`。

## 数据与版本管理

原始 Excel 不放进仓库，通过 `--input` 指定本地路径。`.gitignore` 排除原始数据、CSV 明细和环境文件。

每一步更新代码注释与 CHANGELOG，并提交一次有意义的 Git 版本。

项目仓库：https://github.com/usaji666/rfm-customer-analysis
