"""v0.10：按 R、F、M 得分组合三位文本编码，映射八类客户。

保留前导零，不将编码当作数值分数；不重新计算或调整评分阈值。
客户明细及实际人数仅保存本地，标签不代表已确认客户流失。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from rfm_config import CUSTOMER_COLUMN

# 步骤一：明确固定映射。编码顺序是 R、F、M，不是金额优先排序。
SEGMENT_MAP = {
    "111": "重要价值客户",
    "101": "重要发展客户",
    "011": "重要保持客户",
    "001": "重要挽留客户",
    "110": "一般价值客户",
    "100": "一般发展客户",
    "010": "一般保持客户",
    "000": "一般挽留客户",
}


def segment_customers(scored):
    # 步骤二：验证客户唯一性，以及三项得分只包含 0 或 1。
    score_columns = ["R得分", "F得分", "M得分"]
    required = {CUSTOMER_COLUMN, *score_columns}
    if not required.issubset(scored.columns):
        raise ValueError("输入缺少客户昵称或三项得分")
    if scored.empty or not scored[CUSTOMER_COLUMN].is_unique:
        raise ValueError("输入必须非空且每位客户一行")
    if (scored[CUSTOMER_COLUMN].isna()
            | scored[CUSTOMER_COLUMN].astype("string").str.strip().eq("")).any():
        raise ValueError("客户标识不能为空")
    if {"RFM编码", "客户分群"}.intersection(scored.columns):
        raise ValueError("输入已有分群字段，请使用第九步评分表")
    scores = scored[score_columns].apply(pd.to_numeric, errors="coerce")
    if not scores.isin([0, 1]).all().all():
        raise ValueError("三项得分必须完整且只包含 0 或 1")
    segmented = scored.copy()

    # 步骤三：先转为整数，再转为文本，避免出现 1.0 等字符。
    # agg("".join, axis=1) 逐行连接三个字符，得到 001 等三位编码。
    # 必须保留字符串类型，否则 001 会变成 1，丢失编码结构。
    segmented["RFM编码"] = (
        scores.astype(int)
        .astype(str)
        .agg("".join, axis=1)
        .astype("string")
    )

    # 步骤四：map() 按字典查找标签，每个编码对应一个客户群。
    segmented["客户分群"] = segmented["RFM编码"].map(SEGMENT_MAP)

    # 步骤五：验证无漏分、无重复，原有指标和评分保持不变。
    assert segmented["RFM编码"].str.fullmatch("[01]{3}").all()
    assert segmented["客户分群"].notna().all()
    assert len(segmented) == len(scored)
    pd.testing.assert_frame_equal(segmented[scored.columns], scored)
    # 计数用于本步骤完整性核对，空群也保留零，不额外计算金额贡献。
    counts = segmented["RFM编码"].value_counts().reindex(SEGMENT_MAP, fill_value=0)
    assert counts.sum() == len(scored)
    report = {
        "version": "v0.10", "customers": len(scored),
        "unmapped_customers": int(segmented["客户分群"].isna().sum()),
        "segments": [{"code": code, "label": label, "customers": int(counts[code])}
                     for code, label in SEGMENT_MAP.items()],
        "note": "标签是规则分群，较久未购买不等于已确认流失",
    }
    return segmented, report


def main():
    # 运行入口：读取第九步评分结果，不重新打分。
    parser = argparse.ArgumentParser(description="v0.10：组合 RFM 编码并映射八类客户")
    parser.add_argument("--input", type=Path, default=Path("local-results/step09_scored_rfm.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step10_segmented_customers.csv"
    report_path = args.output_dir / "step10_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖评分表")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    scored = pd.read_csv(args.input, dtype={CUSTOMER_COLUMN: "string"}, keep_default_na=False)
    segmented, report = segment_customers(scored)

    # 步骤六：本地保存并回读，显式指定编码为字符串以保留前导零。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    segmented.to_csv(output, index=False, encoding="utf-8-sig")
    saved = pd.read_csv(output, dtype={CUSTOMER_COLUMN: "string", "RFM编码": "string"},
                        keep_default_na=False)
    pd.testing.assert_frame_equal(saved, segmented, check_dtype=False)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    report["roundtrip_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
