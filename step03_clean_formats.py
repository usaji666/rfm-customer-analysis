"""v0.3：删除原始完全重复行，统一昵称、日期和金额格式。

保留交易状态，不过滤退款，不计算 RFM。昵称仅去首尾空格，保留大小写。
格式转换失败时停止导出，避免把原有有效内容静默转换成缺失值。
"""
import argparse
import hashlib
import json
from pathlib import Path
import pandas as pd


def clean_formats(df):
    required = {"买家昵称", "付款日期", "实付金额"}
    if not required.issubset(df.columns):
        raise ValueError(f"缺少字段：{sorted(required - set(df.columns))}")
    # 仅对原始全部字段一致的记录去重，保留第一条。
    clean = df.drop_duplicates(keep="first").copy()
    report = {"version": "v0.3", "input_rows": len(df),
              "removed_duplicates": len(df)-len(clean)}
    # StringDtype 保留缺失值；空白昵称统一为缺失，不把缺失转换成字符串 nan。
    clean["买家昵称"] = clean["买家昵称"].astype("string").str.strip().replace("", pd.NA)
    for column in ["付款日期", "实付金额"]:
        original = clean[column]
        blank = original.isna() | original.astype("string").str.strip().eq("").fillna(False)
        prepared = original.mask(blank)
        converted = (pd.to_datetime(prepared, errors="coerce") if column == "付款日期"
                     else pd.to_numeric(prepared, errors="coerce"))
        if (converted.isna() & ~blank).any():
            raise ValueError(f"{column}包含无法解析的非空值，停止导出，请先核对")
        clean[column] = converted
    if clean["实付金额"].abs().eq(float("inf")).any():
        raise ValueError("金额包含无限值，停止导出")
    # 不再次删除格式统一后才相同的记录：缺少订单号，无法确定是否独立交易。
    report.update(output_rows=len(clean),
                  duplicates_after_formatting=int(clean.duplicated().sum()),
                  dtypes={k: str(clean[k].dtype) for k in sorted(required)})
    return clean, report


def main():
    parser = argparse.ArgumentParser(description="v0.3：去重与格式统一")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sheet", default="Sheet1")
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step03_cleaned.csv"
    report_path = args.output_dir / "step03_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖原始附件")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    original = pd.read_excel(args.input, sheet_name=args.sheet, engine="openpyxl")
    clean, report = clean_formats(original)
    assert len(clean) == len(original) - original.duplicated().sum()
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # CSV 日期统一为 ISO 格式并保留微秒；下游读取时需显式解析日期和昵称类型。
    clean.to_csv(output, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M:%S.%f")
    reloaded = pd.read_csv(output, dtype={"买家昵称": "string"}, parse_dates=["付款日期"])
    assert len(reloaded) == len(clean)
    assert reloaded["付款日期"].equals(clean["付款日期"].reset_index(drop=True))
    assert reloaded["实付金额"].sum() == clean["实付金额"].sum()
    report["source_unchanged_verified"] = True
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
