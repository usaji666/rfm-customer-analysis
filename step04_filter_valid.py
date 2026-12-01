"""v0.4：筛选成功、客户有效、日期有效且金额为有限正数的交易。

输入为第三步 CSV；本阶段不额外限定日期窗口，不计算 RFM。
排除原因计数可重叠，排除总数按条件的并集计算。
"""
import argparse
import hashlib
import json
from pathlib import Path
import pandas as pd


def filter_valid(df):
    required = {"订单状态", "买家昵称", "付款日期", "实付金额"}
    if not required.issubset(df.columns):
        raise ValueError(f"缺少字段：{sorted(required - set(df.columns))}")
    prepared = df.copy()
    prepared["买家昵称"] = prepared["买家昵称"].astype("string").str.strip()
    prepared["付款日期"] = pd.to_datetime(prepared["付款日期"], errors="coerce")
    prepared["实付金额"] = pd.to_numeric(prepared["实付金额"], errors="coerce")
    # 以成功状态原文精确匹配；有效客户指非空昵称，有效日期指可解析的日期。
    conditions = {
        "non_success": prepared["订单状态"].eq("交易成功").fillna(False),
        "invalid_customer": (prepared["买家昵称"].notna()
                             & prepared["买家昵称"].ne("")).fillna(False),
        "invalid_date": prepared["付款日期"].notna(),
        "invalid_amount": (prepared["实付金额"].gt(0)
                           & prepared["实付金额"].abs().ne(float("inf"))).fillna(False),
    }
    keep = pd.DataFrame(conditions).all(axis=1)
    valid = prepared.loc[keep].copy()
    report = {
        "version": "v0.4", "input_rows": len(df), "output_rows": len(valid),
        "excluded_rows": int((~keep).sum()),
        "exclusion_reasons_overlapping": {k: int((~v).sum()) for k, v in conditions.items()},
        "valid_customers": int(valid["买家昵称"].nunique()),
        "valid_amount_total": float(valid["实付金额"].sum()),
        "date_rule": "日期可解析；本阶段未限定观察窗口",
    }
    assert report["input_rows"] == report["output_rows"] + report["excluded_rows"]
    return valid, report


def main():
    parser = argparse.ArgumentParser(description="v0.4：筛选有效成功交易")
    parser.add_argument("--input", type=Path, default=Path("local-results/step03_cleaned.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step04_valid.csv"
    report_path = args.output_dir / "step04_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖输入文件")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    # 保留文本昵称（包括前导零和 NA 等字面标识），由筛选逻辑识别空白。
    df = pd.read_csv(args.input, dtype={"买家昵称": "string"}, keep_default_na=False)
    valid, report = filter_valid(df)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    args.output_dir.mkdir(parents=True, exist_ok=True)
    valid.to_csv(output, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M:%S.%f")
    saved = pd.read_csv(output, dtype={"买家昵称": "string"}, keep_default_na=False)
    verified, _ = filter_valid(saved)
    assert len(verified) == len(saved) == len(valid)
    assert verified["买家昵称"].equals(valid["买家昵称"].reset_index(drop=True))
    assert verified["付款日期"].equals(valid["付款日期"].reset_index(drop=True))
    assert verified["实付金额"].sum() == valid["实付金额"].sum()
    report["input_unchanged_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
