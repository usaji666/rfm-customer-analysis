"""v0.9：以客户级均值为阈值计算 R、F、M 的二元得分。

计算使用完整精度；R 方向与 F、M 相反，相等时均归入 1 分。
本步骤保留原始指标，不组合编码，不生成客户分群。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from rfm_config import CUSTOMER_COLUMN


def score_rfm(rfm):
    # 步骤一：检查输入为客户级数据，且原始指标是有效正数。
    required = {CUSTOMER_COLUMN, "R", "F", "M"}
    if not required.issubset(rfm.columns):
        raise ValueError("缺少客户昵称或 R、F、M 指标")
    if rfm.empty or not rfm[CUSTOMER_COLUMN].is_unique:
        raise ValueError("输入必须非空，且每位客户只出现一次")
    if (rfm[CUSTOMER_COLUMN].isna()
            | rfm[CUSTOMER_COLUMN].astype("string").str.strip().eq("")).any():
        raise ValueError("客户标识不能为空")
    values = rfm[["R", "F", "M"]].apply(pd.to_numeric, errors="coerce")
    if not (values.notna() & values.gt(0) & values.abs().ne(float("inf"))).all().all():
        raise ValueError("R、F、M 必须为有限正数")
    if not values[["R", "F"]].mod(1).eq(0).all().all():
        raise ValueError("R 和 F 必须为整数")

    # 步骤二：在每位客户一行的数据上求均值，不能使用交易级金额均值。
    # 不执行 round()，避免四舍五入改变边界附近客户的得分。
    thresholds = values.mean()
    scored = rfm.copy()
    scored[["R", "F", "M"]] = values

    # 步骤三：R 越小越近期，因此小于等于均值记 1 分。
    # le() 表示小于等于；astype(int) 将 True/False 转成 1/0。
    scored["R得分"] = (
        scored["R"].le(thresholds["R"])
        .astype(int)
    )

    # 步骤四：F 越大表示购买记录越多，大于等于均值记 1 分。
    # ge() 表示大于等于，边界相等的客户也记 1 分。
    scored["F得分"] = (
        scored["F"].ge(thresholds["F"])
        .astype(int)
    )

    # 步骤五：M 越大表示累计实付金额越高，大于等于均值记 1 分。
    scored["M得分"] = (
        scored["M"].ge(thresholds["M"])
        .astype(int)
    )

    # 步骤六：核对得分只含 0/1、原始指标不变、相同值获得相同分数。
    assert len(scored) == len(rfm)
    pd.testing.assert_frame_equal(scored[["R", "F", "M"]], values)
    distributions = {}
    for metric in ["R", "F", "M"]:
        column = metric + "得分"
        assert scored[column].isin([0, 1]).all()
        assert scored.groupby(metric)[column].nunique().le(1).all()
        counts = scored[column].value_counts().reindex([0, 1], fill_value=0)
        assert counts.sum() == len(scored)
        distributions[metric] = {str(k): int(v) for k, v in counts.items()}

    report = {
        "version": "v0.9", "customers": len(scored),
        "thresholds": {k: float(v) for k, v in thresholds.items()},
        "rules": {"R": "R <= R均值时为1，否则为0",
                  "F": "F >= F均值时为1，否则为0",
                  "M": "M >= M均值时为1，否则为0"},
        "score_counts": distributions,
    }
    return scored, report


def main():
    # 输入仍为第七步原始客户表；第八步只诊断分布，没有改变客户数据。
    parser = argparse.ArgumentParser(description="v0.9：计算均值阈值与 RFM 得分")
    parser.add_argument("--input", type=Path, default=Path("local-results/step07_customer_rfm.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step09_scored_rfm.csv"
    report_path = args.output_dir / "step09_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖原始客户表")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    rfm = pd.read_csv(args.input, dtype={CUSTOMER_COLUMN: "string"}, keep_default_na=False)
    scored, report = score_rfm(rfm)

    # 步骤七：写入新的本地文件，回读逐行核对；原表保持不变。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    scored.to_csv(output, index=False, encoding="utf-8-sig")
    saved = pd.read_csv(output, dtype={CUSTOMER_COLUMN: "string"}, keep_default_na=False)
    pd.testing.assert_frame_equal(saved, scored, check_dtype=False)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    report["roundtrip_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
