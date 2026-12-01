"""v0.13：用已核对的分群结果生成业务发现，本地保存实际数据。"""

import argparse
from pathlib import Path

import pandas as pd

from rfm_config import OBSERVATION_END_EXCLUSIVE, OBSERVATION_START


def build_findings(customers, segments):
    # 步骤一：确认客户分群表和汇总表一致，使用同一批客户作为分母。
    groups = segments.set_index("RFM编码", verify_integrity=True)
    counts = customers["RFM编码"].value_counts().reindex(groups.index, fill_value=0)
    amounts = customers.groupby("RFM编码")["M"].sum().reindex(groups.index, fill_value=0)
    total_customers = len(customers)
    total_amount = customers["M"].sum()
    if (not total_customers or total_amount <= 0
            or not customers["买家昵称"].is_unique
            or counts.sum() != total_customers
            or not counts.eq(groups["客户数"]).all()
            or not (amounts - groups["历史实付金额"]).abs().lt(0.01).all()):
        raise ValueError("客户明细与分群汇总不一致，请重新运行第十一、十二步")

    # 步骤二：按 F 原值判断单次、重复购买。低 F 得分在其他数据中未必等于单次购买。
    single = customers["F"].eq(1)
    repeat = customers["F"].ge(2)
    if not ((single | repeat).all() and customers["F"].mod(1).eq(0).all()):
        raise ValueError("有效交易频次必须为正整数")
    single_count = int(single.sum())
    repeat_count = int(repeat.sum())
    development = customers.loc[customers["RFM编码"].eq("101") & single]
    development_count = len(development)
    development_share = development["M"].sum() / total_amount

    # 步骤三：合并互斥群体 011 和 001，衡量历史高消费且较久未购买的规模。
    dormant = groups.loc[["011", "001"], ["客户数", "历史实付金额"]].sum()
    dormant_count = int(dormant["客户数"])
    dormant_customer_share = dormant_count / total_customers
    dormant_amount_share = dormant["历史实付金额"] / total_amount

    # 步骤四：对比 111 群和总体，使用历史人均实付金额衡量单客消费差异。
    core = groups.loc["111"]
    core_count = int(core["客户数"])
    core_amount_share = core["历史实付金额"] / total_amount
    overall_average = total_amount / total_customers
    core_average = f"{core['历史实付金额'] / core_count:,.2f}" if core_count else "未定义（空群）"

    # 步骤五：分别写出观察结果与业务含义。分群标签只描述观察期内的行为。
    end_date = (OBSERVATION_END_EXCLUSIVE - pd.Timedelta(days=1)).date()
    return f"""# RFM 业务发现

分析范围为 {OBSERVATION_START.date()} 至 {end_date} 的有效成功交易。金额单位沿用源表。

| 业务发现 | 观察期证据 | 业务含义 |
|---|---|---|
| 单次购买占多数 | 单次购买 {single_count:,} 人（{single_count / total_customers:.2%}），至少两次购买 {repeat_count:,} 人（{repeat_count / total_customers:.2%}） | 二购是值得单独跟踪的环节 |
| 近期高消费的单次购买客群值得关注 | 重要发展群中单次购买者 {development_count:,} 人，占客户 {development_count / total_customers:.2%}、占历史金额 {development_share:.2%} | 可作为评估二购机会时的重点客群 |
| 较久未购买的高消费客户有较高历史金额贡献 | 重要保持和重要挽留群合计 {dormant_count:,} 人，占客户 {dormant_customer_share:.2%}、占历史金额 {dormant_amount_share:.2%} | 可作为评估召回机会的候选客群 |
| 重要价值客户规模小、单客历史消费较高 | 重要价值客户 {core_count:,} 人，占客户 {core_count / total_customers:.2%}、占历史金额 {core_amount_share:.2%}；人均 {core_average}，全体人均 {overall_average:,.2f} | 可作为衡量核心客户维护优先级的依据 |

不同客户在窗口内拥有的复购观察时长不同。频次使用成功交易记录数作为代理。分群中的“较久未购买”依据相对阈值划分，判断流失还需要复购周期或窗口后的交易数据。金额占比衡量历史贡献，运营效果需要后续验证。
"""


def main():
    parser = argparse.ArgumentParser(description="v0.13：生成 RFM 业务发现")
    parser.add_argument("--results-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    customers = pd.read_csv(
        args.results_dir / "step10_segmented_customers.csv",
        dtype={"买家昵称": "string", "RFM编码": "string"},
        keep_default_na=False,
    )
    segments = pd.read_csv(
        args.results_dir / "step11_segment_summary.csv",
        dtype={"RFM编码": "string"},
    )
    findings = build_findings(customers, segments)
    output = args.results_dir / "step13_business_findings.md"
    output.write_text(findings, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
