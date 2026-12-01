"""v0.8：检查 RFM 分布并评估分层方法，不生成客户评分或标签。

统计结果仅保存到本地；相同取值不得通过排名强行拆成不同分数。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from rfm_config import CUSTOMER_COLUMN


def inspect_distribution(rfm):
    # 步骤一：确认每位客户一行，三个指标均为有限正数。
    required = {CUSTOMER_COLUMN, "R", "F", "M"}
    if not required.issubset(rfm.columns):
        raise ValueError("输入缺少客户标识或 R、F、M")
    if rfm.empty or not rfm[CUSTOMER_COLUMN].is_unique:
        raise ValueError("输入必须非空且每位客户一行")
    values = rfm[["R", "F", "M"]].apply(pd.to_numeric, errors="coerce")
    if not (values.notna() & values.gt(0) & values.abs().ne(float("inf"))).all().all():
        raise ValueError("R、F、M 必须为有限正数")
    if not values[["R", "F"]].mod(1).eq(0).all().all():
        raise ValueError("R 和 F 应为整数")

    # 步骤二：查看均值、中位数、分位数、最大值，判断偏态与取值集中情况。
    # 以客户为分母统计，不能使用交易级平均金额替代客户级 M 均值。
    description = values.describe(percentiles=[.2, .25, .4, .5, .6, .75, .8, .9, .95, .99])
    metrics = {}
    for metric in ["R", "F", "M"]:
        series = values[metric]
        modes = series.mode()
        q1, q3 = series.quantile([.25, .75])
        upper = q3 + 1.5 * (q3 - q1)

        # 步骤三：检查五分位边界；重复边界说明无法按默认规则切成五档。
        boundaries = series.quantile([0, .2, .4, .6, .8, 1])
        duplicate_edges = bool(boundaries.duplicated().any())
        # duplicates="drop" 仅用于诊断实际能形成几档，不把少于五档伪称五档。
        bins = pd.qcut(series, q=5, duplicates="drop")
        metrics[metric] = {
            "statistics": {str(k): float(v) for k, v in description[metric].items()},
            "unique_values": int(series.nunique()),
            "modes": [float(v) for v in modes],
            "largest_tie_share": float(series.value_counts().max() / len(series)),
            "quintile_edges": [float(v) for v in boundaries],
            "duplicate_quintile_edges": duplicate_edges,
            "qcut_nonempty_bins": int(bins.nunique()),
            "iqr_upper": float(upper),
            "above_iqr_count": int(series.gt(upper).sum()),
        }

    # 步骤四：检查 F 的购买次数分布，区分一次购买和重复购买。
    frequency = {str(k): int(v) for k, v in values["F"].value_counts().sort_index().items()}

    # 步骤五：比较均值二分的样本规模，不写入任何客户级评分。
    # R 越小越近期；F、M 越大越高。明确相等时归入有利一侧。
    means = values.mean()
    favorable = {
        "R": int(values["R"].le(means["R"]).sum()),
        "F": int(values["F"].ge(means["F"]).sum()),
        "M": int(values["M"].ge(means["M"]).sum()),
    }
    assert sum(frequency.values()) == len(values)
    return {
        "version": "v0.8", "customers": len(values), "metrics": metrics,
        "frequency_distribution": frequency,
        "single_purchase_customers": int(values["F"].eq(1).sum()),
        "single_purchase_share": float(values["F"].eq(1).mean()),
        "repeat_purchase_share": float(values["F"].ge(2).mean()),
        "mean_split": {k: {"threshold": float(means[k]), "favorable_count": favorable[k],
                            "other_count": len(values) - favorable[k]} for k in means.index},
        "selected_method": "均值二分，后续按 R/F/M 三个二元得分组合成八类",
        "selection_scope": "本项目探索性、可解释分层；非预测最优结论；新数据需重新评估",
        "outlier_policy": "仅标记分布特征，不删除极端值或重复取值",
    }


def main():
    # 运行入口：读取客户级表，不读取交易级表。
    parser = argparse.ArgumentParser(description="v0.8：检查指标分布并评估分层方法")
    parser.add_argument("--input", type=Path, default=Path("local-results/step07_customer_rfm.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    output = args.output_dir / "step08_distribution.json"
    if output.resolve() == args.input.resolve():
        parser.error("输出不能覆盖客户明细")
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    rfm = pd.read_csv(args.input, dtype={CUSTOMER_COLUMN: "string"}, keep_default_na=False)
    report = inspect_distribution(rfm)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    args.output_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    output.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
