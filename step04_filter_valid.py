"""v0.4.1：分步骤展示有效交易筛选，补充中文注释，保持筛选规则不变。

输入为第三步 CSV；本阶段不额外限定日期窗口，不计算 RFM。
排除原因计数可重叠，排除总数按条件的并集计算。
"""
import argparse
import hashlib
import json
from pathlib import Path
import pandas as pd


def filter_valid(df):
    # 步骤一：检查字段并创建副本，不修改传入的原始数据表。
    required = {"订单状态", "买家昵称", "付款日期", "实付金额"}
    if not required.issubset(df.columns):
        raise ValueError(f"缺少字段：{sorted(required - set(df.columns))}")
    prepared = df.copy()
    # 步骤二：明确字段类型。CSV 不保存 Python 数据类型，回读后需重新指定。
    # str.strip() 去除昵称首尾空格，不改变大小写或内部字符。
    prepared["买家昵称"] = (
        prepared["买家昵称"]
        .astype("string")
        .str.strip()
    )
    # errors="coerce" 将无法解析的日期变为 NaT，金额变为 NaN。
    # 后面的筛选会排除这些记录，并统计排除原因。
    prepared["付款日期"] = pd.to_datetime(
        prepared["付款日期"],
        errors="coerce",
    )
    prepared["实付金额"] = pd.to_numeric(
        prepared["实付金额"],
        errors="coerce",
    )

    # 步骤三：分别定义条件；每个条件是一列 True / False。
    # eq() 表示等于；fillna(False) 明确把未知条件视为不符合。
    condition_status = (
        prepared["订单状态"]
        .eq("交易成功")
        .fillna(False)
    )

    # notna() 排除缺失，ne("") 排除空字符串；& 表示同时满足。
    condition_customer = (
        prepared["买家昵称"].notna()
        & prepared["买家昵称"].ne("")
    ).fillna(False)

    # 无法解析的日期是 NaT，notna() 会返回 False。
    # 本阶段只检查日期可解析，不增加日期窗口限制。
    condition_date = prepared["付款日期"].notna()

    # gt(0) 表示大于零；还需排除无穷大，避免无效金额通过筛选。
    condition_amount = (
        prepared["实付金额"].gt(0)
        & prepared["实付金额"].abs().ne(float("inf"))
    ).fillna(False)

    # 步骤四：用 & 合并条件，只有四项都为 True 才保留。
    keep = (
        condition_status
        & condition_customer
        & condition_date
        & condition_amount
    )
    # loc[keep] 按条件选择行；copy() 生成独立的结果表。
    valid = prepared.loc[keep].copy()

    # 步骤五：统计筛选变化。~ 表示取反，统计不符合条件的记录。
    # 原因可以重叠，排除总数必须按 ~keep 统计，不能直接相加。
    conditions = {
        "non_success": condition_status,
        "invalid_customer": condition_customer,
        "invalid_date": condition_date,
        "invalid_amount": condition_amount,
    }
    report = {
        "version": "v0.4.1", "input_rows": len(df), "output_rows": len(valid),
        "excluded_rows": int((~keep).sum()),
        "exclusion_reasons_overlapping": {k: int((~v).sum()) for k, v in conditions.items()},
        "valid_customers": int(valid["买家昵称"].nunique()),
        "valid_amount_total": float(valid["实付金额"].sum()),
        "date_rule": "日期可解析；本阶段未限定观察窗口",
    }
    assert report["input_rows"] == report["output_rows"] + report["excluded_rows"]
    return valid, report


def main():
    # 运行入口：解析终端中的 --input 与 --output-dir 参数。
    # Python 先定义上面的函数，运行到文件底部 main() 时才开始读取文件。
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
    df = pd.read_csv(
        args.input,
        dtype={"买家昵称": "string"},
        keep_default_na=False,
    )
    # 执行上方步骤一至五，得到有效交易和统计摘要。
    valid, report = filter_valid(df)
    assert hashlib.sha256(args.input.read_bytes()).hexdigest() == before
    # 步骤六：创建输出目录并保存新的 CSV，不覆盖输入文件。
    args.output_dir.mkdir(parents=True, exist_ok=True)
    valid.to_csv(
        output,
        index=False,                       # 不额外保存行索引
        encoding="utf-8-sig",               # 方便 Excel 识别中文
        date_format="%Y-%m-%d %H:%M:%S.%f",  # 保留日期、时间和微秒
    )
    # 步骤七：回读输出，核对筛选条件、昵称、日期、记录数和金额合计。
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
    # 直接运行本文件时执行 main()；被其他脚本导入时不自动执行。
    main()
