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

## 数据说明

原始 Excel 不放进仓库，通过 `--input` 指定本地路径。`.gitignore` 排除原始数据、CSV 明细和环境文件。

版本记录见 [CHANGELOG.md](CHANGELOG.md)。
