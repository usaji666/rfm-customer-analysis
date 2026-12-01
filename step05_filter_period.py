"""v0.5：限定分析期间，采用包含开始日、不包含结束日的时间窗口。

默认观察窗口为 2019-01-01 至 2019-07-01（不含），覆盖完整上半年。
输入为第四步有效交易；本阶段不计算 RFM。
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def filter_period(df, start_date, end_date):
    # 步骤一：验证窗口。开始日必须早于结束日，避免产生错误的空结果。
    start_date = pd.Timestamp(start_date)
    end_date = pd.Timestamp(end_date)
    if pd.isna(start_date) or pd.isna(end_date) or start_date >= end_date:
        raise ValueError("开始日期必须有效且早于结束日期")

    # 步骤二：使用副本处理，保留上一阶段的数据。
    prepared = df.copy()
    prepared["付款日期"] = pd.to_datetime(
        prepared["付款日期"],
        errors="coerce",
    )
    # 第四步已要求日期有效；此处再次检查，避免异常日期悄悄被排除。
    if prepared["付款日期"].isna().any():
        raise ValueError("输入包含无效日期，请先完成第四步有效交易筛选")

    # 步骤三：分别定义上下界条件。
    # ge() 表示大于等于，包含开始日期当天 00:00:00 及之后的交易。
    condition_start = prepared["付款日期"].ge(start_date)

    # lt() 表示严格小于，不包含结束日期当天。
    # 用下一天或下一期的起点作上界，避免漏掉最后一天的时分秒与微秒。
    condition_end = prepared["付款日期"].lt(end_date)

    # 步骤四：& 表示两个条件同时满足；保留窗口内交易。
    keep = condition_start & condition_end
    period = prepared.loc[keep].copy()

    # 步骤五：统计窗口前、窗口内、窗口后记录，三者应覆盖全部输入。
    report = {
        "version": "v0.5",
        "start_inclusive": start_date.isoformat(),
        "end_exclusive": end_date.isoformat(),
        "input_rows": len(prepared),
        "before_start_rows": int((~condition_start).sum()),
        "at_or_after_end_rows": int((~condition_end).sum()),
        "output_rows": len(period),
        "customers": int(period["买家昵称"].nunique()),
        "amount_total": float(period["实付金额"].sum()),
    }
    assert (report["before_start_rows"] + report["output_rows"]
            + report["at_or_after_end_rows"]) == report["input_rows"]
    return period, report


def main():
    # 运行入口：解析输入、输出和日期窗口参数，支持复用其他观察期间。
    parser = argparse.ArgumentParser(description="v0.5：限定交易分析期间")
    parser.add_argument("--input", type=Path, default=Path("local-results/step04_valid.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("local-results"))
    parser.add_argument("--start", default="2019-01-01", help="包含的开始日期")
    parser.add_argument("--end", default="2019-07-01", help="不包含的结束日期")
    args = parser.parse_args()

    output = args.output_dir / "step05_period.csv"
    report_path = args.output_dir / "step05_summary.json"
    if args.input.resolve() in [output.resolve(), report_path.resolve()]:
        parser.error("输出不能覆盖输入文件")

    # 读取第四步结果，昵称作为字符串读取，保留前导零等标识。
    before = hashlib.sha256(args.input.read_bytes()).hexdigest()
    df = pd.read_csv(
        args.input,
        dtype={"买家昵称": "string"},
        keep_default_na=False,
    )
    period, report = filter_period(df, args.start, args.end)

    # 步骤六：保存为新文件，保留日期微秒精度，不覆盖上一阶段结果。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    period.to_csv(
        output,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d %H:%M:%S.%f",
    )

    # 步骤七：回读输出，核对记录数、日期、昵称和金额；确认输入文件未变。
    saved = pd.read_csv(output, dtype={"买家昵称": "string"}, keep_default_na=False)
    verified, _ = filter_period(saved, args.start, args.end)
    assert len(saved) == len(verified) == len(period)
    assert verified["付款日期"].equals(period["付款日期"].reset_index(drop=True))
    assert verified["买家昵称"].equals(period["买家昵称"].reset_index(drop=True))
    assert verified["实付金额"].sum() == period["实付金额"].sum()
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    report["input_unchanged_verified"] = True
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
