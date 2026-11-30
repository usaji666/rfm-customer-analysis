"""v0.1：准备环境、读取 Excel、检查数据规模和字段类型。

进展：本版本仅读取原始数据，不清洗、不计算 RFM、不修改附件。
隐私：预览只展示前五行中的非身份字段，不输出买家昵称和地址。
用法：python step01_read_data.py --input /path/to/PYTHON-RFM.xlsx
"""

import argparse
import json
import platform
from pathlib import Path

import openpyxl
import pandas as pd


def inspect_source(input_path: Path, sheet_name: str) -> dict:
    # 第一步：检查文件路径；附件路径由参数传入，不把个人路径写入仓库。
    if not input_path.is_file():
        raise FileNotFoundError(f"找不到输入文件：{input_path}")

    # 第二步：列出工作表，明确实际读取哪张表。
    with pd.ExcelFile(input_path, engine="openpyxl") as workbook:
        sheet_names = workbook.sheet_names
        if sheet_name not in sheet_names:
            raise ValueError(f"工作表不存在：{sheet_name}；可选：{sheet_names}")
        df = pd.read_excel(workbook, sheet_name=sheet_name)

    # 第三步：确认下一阶段需要的字段存在；此处不做缺失或异常值清洗。
    required_columns = ["买家昵称", "付款日期", "订单状态", "实付金额"]
    missing_columns = [name for name in required_columns if name not in df.columns]
    if missing_columns:
        raise ValueError(f"缺少 RFM 必需字段：{missing_columns}")

    # 第四步：记录环境和表结构，帮助复现，不包含个人路径和客户身份。
    report = {
        "version": "v0.1",
        "stage": "准备环境与读取数据",
        "environment": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "openpyxl": openpyxl.__version__,
        },
        "source_file": input_path.name,
        "sheet_names": sheet_names,
        "selected_sheet": sheet_name,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": [{"name": str(name), "dtype": str(dtype)}
                    for name, dtype in df.dtypes.items()],
        "required_columns_present": True,
        "source_modified": False,
    }

    print(json.dumps(report, ensure_ascii=False, indent=2))

    # 第五步：仅在本地终端预览不含身份信息的字段，确认读取效果。
    preview_columns = ["订单状态", "实付金额", "邮费", "购买数量"]
    preview_columns = [name for name in preview_columns if name in df.columns]
    print("\n前五行预览（不含昵称、付款时间和地址）：")
    print(df[preview_columns].head(5).to_string(index=False))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="RFM v0.1：读取交易附件")
    parser.add_argument("--input", type=Path, required=True, help="Excel 文件路径")
    parser.add_argument("--sheet", default="Sheet1", help="工作表名称")
    parser.add_argument("--report", type=Path, help="可选：保存不含客户身份的结构摘要")
    args = parser.parse_args()
    report = inspect_source(args.input, args.sheet)
    if args.report:
        # 只写入结构摘要，不导出原始明细；禁止覆盖附件。
        if args.report.resolve() == args.input.resolve():
            parser.error("摘要输出路径不能与输入文件相同")
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
