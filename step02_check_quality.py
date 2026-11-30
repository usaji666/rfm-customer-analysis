"""v0.2：检查缺失值、交易状态、完全重复记录、日期与金额异常。

进展：只诊断，不删除、不填补、不覆盖原始数据；报告仅含汇总信息。
金额的 IQR 离群点仅作为待核对线索，不直接判定为错误交易。
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def check_quality(df: pd.DataFrame) -> dict:
    required = {"买家昵称", "订单状态", "付款日期", "实付金额"}
    if not required.issubset(df.columns):
        raise ValueError(f"缺少必需字段：{sorted(required - set(df.columns))}")

    # 1. 同时识别真正的空值和只含空格的文本；不把合法的 0 当作缺失。
    missing = df.isna() | df.apply(
        lambda col: col.map(lambda value: isinstance(value, str) and not value.strip())
    )
    dates = pd.to_datetime(df["付款日期"].mask(missing["付款日期"]), errors="coerce")
    amounts = pd.to_numeric(df["实付金额"].mask(missing["实付金额"]), errors="coerce")
    finite = amounts.notna() & amounts.abs().ne(float("inf"))

    # 2. 按原始交易状态统计；缺失状态单独记录，不把它默认为交易成功。
    status_rows = []
    for status, group in df.groupby("订单状态", dropna=False):
        values = amounts.loc[group.index]
        usable = finite.loc[group.index]
        status_rows.append({
            "status": None if pd.isna(status) else str(status),
            "rows": len(group),
            "numeric_amount_sum": float(values[usable].sum()) if usable.any() else None,
            "unusable_amount_rows": int((~usable).sum()),
        })

    # 3. 全部字段一致才算完全重复；昵称重复并不代表交易重复。
    duplicate_excess = df.duplicated()
    duplicate_members = df.duplicated(keep=False)

    # 4. 日期检查区分缺失与解析失败；报告原始时间范围，不预先过滤窗口。
    date_min, date_max = dates.min(), dates.max()

    # 5. 金额检查区分缺失、非数值、无限值、零值、负值和统计离群点。
    # IQR 在全部原始记录的有限数值上计算，重复和退款记录尚未排除。
    values = amounts[finite]
    q1, q3 = values.quantile([0.25, 0.75])
    lower = q1 - 1.5 * (q3 - q1)
    upper = q3 + 1.5 * (q3 - q1)
    report = {
        "version": "v0.2",
        "scope": "全部原始记录；只检查，不清洗；金额单位沿用源表",
        "rows": len(df),
        "missing_by_column": {str(k): int(v) for k, v in missing.sum().items()},
        "statuses": status_rows,
        "duplicates": {
            "extra_rows": int(duplicate_excess.sum()),
            "all_involved_rows": int(duplicate_members.sum()),
            "extra_rows_numeric_amount_sum": float(amounts[duplicate_excess & finite].sum()),
            "note": "缺少订单编号，完全相同的记录是否误导出仍需核实",
        },
        "dates": {
            "missing": int(missing["付款日期"].sum()),
            "invalid_nonmissing": int((dates.isna() & ~missing["付款日期"]).sum()),
            "minimum": None if pd.isna(date_min) else date_min.isoformat(),
            "maximum": None if pd.isna(date_max) else date_max.isoformat(),
        },
        "amounts": {
            "missing": int(missing["实付金额"].sum()),
            "invalid_nonmissing": int((amounts.isna() & ~missing["实付金额"]).sum()),
            "infinite": int((amounts.notna() & ~finite).sum()),
            "zero": int((finite & amounts.eq(0)).sum()),
            "negative": int((finite & amounts.lt(0)).sum()),
            "minimum": float(values.min()) if len(values) else None,
            "maximum": float(values.max()) if len(values) else None,
            "total": float(values.sum()) if len(values) else None,
            "iqr_lower": float(lower) if len(values) else None,
            "iqr_upper": float(upper) if len(values) else None,
            "below_iqr": int((values < lower).sum()),
            "above_iqr": int((values > upper).sum()),
            "note": "IQR=Q3-Q1；超出[Q1-1.5*IQR,Q3+1.5*IQR]仅提示复核，不自动删除",
        },
    }
    assert sum(row["rows"] for row in status_rows) == len(df)
    assert duplicate_excess.sum() <= duplicate_members.sum()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="v0.2：交易数据质量检查")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sheet", default="Sheet1")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report and args.report.resolve() == args.input.resolve():
        parser.error("报告不能覆盖原始附件")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    df = pd.read_excel(args.input, sheet_name=args.sheet, engine="openpyxl")
    report = check_quality(df)
    # 读前、读后核对文件哈希，确认本步骤没有改变附件。
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["source_unchanged_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    print(payload)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
