"""v0.7：将观察期内有效成功交易聚合为每位客户一行的 RFM 表。

引用统一配置；本步骤只计算原始指标，不打分或分群。
客户明细与验证摘要仅保存在本地。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from rfm_config import (
    CUSTOMER_COLUMN, DATE_COLUMN, AMOUNT_COLUMN, SUCCESS_STATUS,
    OBSERVATION_START, OBSERVATION_END_EXCLUSIVE, REFERENCE_DATE,
)


def build_rfm(df):
    # 步骤一：核对所需字段，避免在不完整的输入上计算。
    required = {CUSTOMER_COLUMN, DATE_COLUMN, AMOUNT_COLUMN, "订单状态"}
    if not required.issubset(df.columns):
        raise ValueError(f"缺少字段：{sorted(required - set(df.columns))}")
    if df.empty:
        raise ValueError("观察期内没有交易，无法生成客户级 RFM 表")

    # 步骤二：明确输入类型并验证上一阶段的筛选规则。
    # 本步骤发现无效记录时停止，而不是再次静默删除。
    data = df.copy()
    data[CUSTOMER_COLUMN] = data[CUSTOMER_COLUMN].astype("string")
    data[DATE_COLUMN] = pd.to_datetime(data[DATE_COLUMN], errors="coerce")
    data[AMOUNT_COLUMN] = pd.to_numeric(data[AMOUNT_COLUMN], errors="coerce")
    customer = data[CUSTOMER_COLUMN]
    dates = data[DATE_COLUMN]
    amounts = data[AMOUNT_COLUMN]
    eligible = (
        customer.notna()
        & customer.str.strip().ne("")
        & customer.eq(customer.str.strip())
        & dates.ge(OBSERVATION_START)
        & dates.lt(OBSERVATION_END_EXCLUSIVE)
        & amounts.gt(0)
        & amounts.abs().ne(float("inf"))
        & data["订单状态"].eq(SUCCESS_STATUS)
    ).fillna(False)
    if not eligible.all():
        raise ValueError("输入不符合有效交易或观察窗口口径，请重新执行前置清洗筛选")

    # 步骤三：按客户分组，分别聚合最近购买时间、频次与金额。
    # max：取最近付款时间；size：统计交易行数；sum：累计实付金额。
    # F 是成功交易记录数，不是购买商品数量，也不是去重后的购买天数。
    rfm = data.groupby(CUSTOMER_COLUMN, sort=True).agg(
        最近购买时间=(DATE_COLUMN, "max"),
        F=(DATE_COLUMN, "size"),
        M=(AMOUNT_COLUMN, "sum"),
    )

    # 步骤四：按日历日期计算 R。normalize() 去掉时分秒，避免不足24小时的偏差。
    # 最近购买时间列仍保留完整时间，只有日期差计算使用归一化后的日期。
    rfm["R"] = (
        REFERENCE_DATE.normalize()
        - rfm["最近购买时间"].dt.normalize()
    ).dt.days

    # 步骤五：整理列顺序，并将客户昵称从索引恢复成普通列。
    rfm = rfm[["最近购买时间", "R", "F", "M"]].reset_index()

    # 步骤六：对账。每位客户仅出现一次；频次、金额应与输入交易一致。
    assert rfm[CUSTOMER_COLUMN].is_unique
    assert len(rfm) == data[CUSTOMER_COLUMN].nunique()
    assert rfm["F"].sum() == len(data)
    assert abs(rfm["M"].sum() - amounts.sum()) < 0.01
    max_r = (REFERENCE_DATE.normalize() - OBSERVATION_START.normalize()).days
    assert rfm["R"].between(1, max_r).all()
    assert rfm["F"].ge(1).all() and rfm["M"].gt(0).all()

    report = {
        "version": "v0.7",
        "input_transactions": len(data),
        "customers": len(rfm),
        "frequency_total": int(rfm["F"].sum()),
        "amount_total": float(rfm["M"].sum()),
        "reference_date": str(REFERENCE_DATE.date()),
        "ranges": {c: {"min": float(rfm[c].min()), "max": float(rfm[c].max())}
                   for c in ["R", "F", "M"]},
    }
    return rfm, report


def main():
    # 运行入口：读取第五步期间文件，日期窗口统一引用 rfm_config.py。
    parser = argparse.ArgumentParser(description="v0.7：计算客户级 RFM 指标")
    parser.add_argument("--input", type=Path, default=Path("local-results/step05_period.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step07_customer_rfm.csv"
    report_path = args.output_dir / "step07_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖输入文件")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    data = pd.read_csv(args.input, dtype={CUSTOMER_COLUMN: "string"}, keep_default_na=False)
    rfm, report = build_rfm(data)

    # 步骤七：保存客户级结果，然后回读核对每一行，而不仅核对总数。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rfm.to_csv(output, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M:%S.%f")
    saved = pd.read_csv(output, dtype={CUSTOMER_COLUMN: "string"},
                        keep_default_na=False, parse_dates=["最近购买时间"])
    pd.testing.assert_frame_equal(saved, rfm, check_dtype=False)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    report["roundtrip_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
