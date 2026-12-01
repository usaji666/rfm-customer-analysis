"""v0.11：汇总八类客户的规模和历史金额贡献。

人数占比以全部客户为分母，金额占比以全部客户累计实付金额为分母。
金额指观察期内历史实付金额，不代表利润、未来收入或可追回金额。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from rfm_config import CUSTOMER_COLUMN
from step10_segment_customers import SEGMENT_MAP


def summarize_segments(customers):
    # 步骤一：验证每位客户只有一行，编码与标签严格对应。
    required = {CUSTOMER_COLUMN, "RFM编码", "客户分群", "M"}
    if not required.issubset(customers.columns):
        raise ValueError("缺少客户标识、编码、标签或金额")
    if customers.empty or not customers[CUSTOMER_COLUMN].is_unique:
        raise ValueError("输入必须非空且每位客户一行")
    if (customers[CUSTOMER_COLUMN].isna()
            | customers[CUSTOMER_COLUMN].astype("string").str.strip().eq("")).any():
        raise ValueError("客户标识不能为空")
    data = customers.copy()
    codes = data["RFM编码"].astype("string")
    expected = codes.map(SEGMENT_MAP)
    if expected.isna().any() or not expected.eq(data["客户分群"]).fillna(False).all():
        raise ValueError("编码无效或与客户分群不一致")
    data["RFM编码"] = codes
    data["M"] = pd.to_numeric(data["M"], errors="coerce")
    if not (data["M"].notna() & data["M"].gt(0)
            & data["M"].abs().ne(float("inf"))).all():
        raise ValueError("客户累计实付金额必须为有限正数")

    # 步骤二：确定两个分母，不能把人数占比与金额占比混用。
    total_customers = len(data)
    total_amount = data["M"].sum()

    # 步骤三：按客户编码统计人数和金额。
    # size() 统计客户表行数；sum() 累加客户 M，不重复读取交易流水叠加。
    summary = data.groupby("RFM编码").agg(
        客户数=(CUSTOMER_COLUMN, "size"),
        历史实付金额=("M", "sum"),
    )

    # 步骤四：补齐八类；没有客户的群体以零显示，不省略或捏造客户。
    summary = summary.reindex(list(SEGMENT_MAP), fill_value=0)
    summary.index.name = "RFM编码"
    summary = summary.reset_index()
    summary["客户分群"] = summary["RFM编码"].map(SEGMENT_MAP)

    # 步骤五：使用各自分母计算比例，保存完整小数而不是带 % 的文本。
    summary["客户占比"] = summary["客户数"] / total_customers
    summary["金额占比"] = summary["历史实付金额"] / total_amount
    # 人均金额用于区分群体规模和单客消费；空群的均值未定义，保持缺失。
    summary["人均实付金额"] = (
        summary["历史实付金额"]
        / summary["客户数"].replace(0, float("nan"))
    )
    summary = summary[["RFM编码", "客户分群", "客户数", "客户占比",
                       "历史实付金额", "金额占比", "人均实付金额"]]
    summary = summary.sort_values("历史实付金额", ascending=False, kind="stable").reset_index(drop=True)

    # 步骤六：验证人数、金额和比例守恒；每个客户只属于一个群体。
    assert summary["客户数"].sum() == total_customers
    assert abs(summary["历史实付金额"].sum() - total_amount) < 0.01
    assert abs(summary["客户占比"].sum() - 1) < 1e-12
    assert abs(summary["金额占比"].sum() - 1) < 1e-12
    assert summary["RFM编码"].is_unique and len(summary) == 8
    report = {
        "version": "v0.11", "customers": total_customers,
        "historical_amount_total": float(total_amount),
        "segments": len(summary), "reconciliation_passed": True,
        "scope": "既定观察期内有效成功交易；金额单位沿用源表",
    }
    return summary, report


def main():
    # 运行入口：编码以文本读取，保留 001、000 等前导零。
    parser = argparse.ArgumentParser(description="v0.11：汇总客户规模与历史金额贡献")
    parser.add_argument("--input", type=Path, default=Path("local-results/step10_segmented_customers.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step11_segment_summary.csv"
    report_path = args.output_dir / "step11_checks.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖客户明细")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    customers = pd.read_csv(args.input, dtype={CUSTOMER_COLUMN: "string", "RFM编码": "string"},
                            keep_default_na=False)
    summary, report = summarize_segments(customers)

    # 步骤七：保存本地汇总，回读核对，原始客户表保持不变。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(output, index=False, encoding="utf-8-sig")
    saved = pd.read_csv(output, dtype={"RFM编码": "string"})
    pd.testing.assert_frame_equal(saved, summary, check_dtype=False, rtol=1e-12, atol=1e-12)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    report["roundtrip_verified"] = True
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    # 终端展示时才格式化百分比，不更改文件中的原始计算精度。
    print(summary.to_string(index=False, formatters={
        "客户占比": "{:.2%}".format, "金额占比": "{:.2%}".format,
        "人均实付金额": "{:.2f}".format,
    }))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
