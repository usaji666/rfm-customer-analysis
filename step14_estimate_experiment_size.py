"""v0.14：估算两组等比例分配时，比较购买率所需的样本量。"""

import argparse
from math import ceil, sqrt
from statistics import NormalDist


def estimate_per_group(baseline, uplift, alpha=0.05, power=0.80):
    # 步骤一：检查输入。基线和最小提升都用小数表示，0.03 表示 3 个百分点。
    treatment_rate = baseline + uplift
    if not (0 < baseline < treatment_rate < 1 and 0 < alpha < 1 and 0.5 < power < 1):
        raise ValueError("请提供有效基线、正向最小提升、显著性水平和统计功效")

    # 步骤二：为双侧检验计算标准正态分位点，分别对应显著性水平和统计功效。
    normal = NormalDist()
    significance_z = normal.inv_cdf(1 - alpha / 2)
    power_z = normal.inv_cdf(power)

    # 步骤三：计算两组比例差的样本量近似值，向上取整得到每组人数。
    # 前一项使用合并比例，后一项使用两组各自的比例方差。
    pooled = (baseline + treatment_rate) / 2
    pooled_sd = sqrt(2 * pooled * (1 - pooled))
    separate_sd = sqrt(baseline * (1 - baseline) + treatment_rate * (1 - treatment_rate))
    return ceil(((significance_z * pooled_sd + power_z * separate_sd) / uplift) ** 2)


def main():
    parser = argparse.ArgumentParser(description="估算双侧购买率对照实验的每组样本量")
    parser.add_argument("--baseline", type=float, required=True, help="对照组购买率，小数")
    parser.add_argument("--uplift", type=float, required=True, help="最小有意义的绝对提升，小数")
    parser.add_argument("--alpha", type=float, default=0.05, help="双侧显著性水平")
    parser.add_argument("--power", type=float, default=0.80, help="统计功效")
    args = parser.parse_args()
    try:
        per_group = estimate_per_group(args.baseline, args.uplift, args.alpha, args.power)
    except ValueError as exc:
        parser.error(str(exc))

    # 步骤四：给出两组等比分配所需的样本数，供招募和排期使用。
    print(f"对照组基线 {args.baseline:.2%}，最小提升 {args.uplift * 100:.2f} 个百分点")
    print(f"每组至少 {per_group:,} 人，两组合计 {2 * per_group:,} 人（正态近似）")


if __name__ == "__main__":
    main()
