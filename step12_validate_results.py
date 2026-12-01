"""v0.12：从原始 Excel 独立复算总量、抽样回查并检查重复处理敏感性。

不调用前面步骤的计算函数，降低共享同一错误逻辑导致核对失效的风险。
客户标识、抽样证据和业务结果仅写入本地报告。
"""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict

import pandas as pd
from openpyxl import load_workbook
from rfm_config import OBSERVATION_START, OBSERVATION_END_EXCLUSIVE, REFERENCE_DATE

# 独立列出约定标签，而非调用被验证的分群实现。
LABELS = {"111": "重要价值客户", "101": "重要发展客户", "011": "重要保持客户",
          "001": "重要挽留客户", "110": "一般价值客户", "100": "一般发展客户",
          "010": "一般保持客户", "000": "一般挽留客户"}


def recompute(raw, remove_duplicates):
    # 步骤一：从原始行复现样本规则。保留 Excel 行号供抽样追溯。
    source = raw.loc[~raw.duplicated()].copy() if remove_duplicates else raw.copy()
    groups = defaultdict(list)
    for idx, row in source.iterrows():
        name = row["买家昵称"]
        if pd.isna(name):
            continue
        name = str(name).strip()
        date = pd.to_datetime(row["付款日期"], errors="coerce")
        amount = pd.to_numeric(row["实付金额"], errors="coerce")
        if (not name or row["订单状态"] != "交易成功" or pd.isna(date)
                or pd.isna(amount) or not 0 < amount < float("inf")
                or not OBSERVATION_START <= date < OBSERVATION_END_EXCLUSIVE):
            continue
        groups[name].append({"excel_row": int(idx)+2, "date": date, "amount": float(amount)})

    # 步骤二：使用 Python 列表、max、len、sum 独立计算，不调用生产聚合脚本。
    rows = []
    for name, transactions in groups.items():
        latest = max(t["date"] for t in transactions)
        rows.append({"买家昵称": name, "最近购买时间": latest,
                     "R": (REFERENCE_DATE.date()-latest.date()).days,
                     "F": len(transactions), "M": sum(t["amount"] for t in transactions)})
    result = pd.DataFrame(rows).set_index("买家昵称").sort_index()
    thresholds = {c: sum(result[c].tolist())/len(result) for c in ["R", "F", "M"]}
    codes = []
    for _, row in result.iterrows():
        codes.append("".join([str(int(row.R <= thresholds["R"])),
                              str(int(row.F >= thresholds["F"])),
                              str(int(row.M >= thresholds["M"]))]))
    result["RFM编码"] = codes
    result["客户分群"] = [LABELS[c] for c in codes]
    return result, groups, thresholds


def validate(raw, actual, summary):
    # 步骤三：全量核对客户覆盖及指标，而不只检查最终总和。
    expected, groups, thresholds = recompute(raw, True)
    if not actual["买家昵称"].is_unique:
        raise AssertionError("客户明细存在重复客户")
    observed = actual.set_index("买家昵称").sort_index()
    assert set(observed.index) == set(expected.index), "客户覆盖不一致"
    observed = observed.loc[expected.index]
    observed["最近购买时间"] = pd.to_datetime(observed["最近购买时间"])
    for c in ["R", "F", "最近购买时间", "RFM编码", "客户分群"]:
        assert observed[c].eq(expected[c]).all(), f"客户级 {c} 不一致"
    assert (observed["M"]-expected["M"]).abs().lt(.01).all(), "客户级金额不一致"
    for i, c in enumerate(["R得分", "F得分", "M得分"]):
        assert observed[c].astype(str).eq(expected["RFM编码"].str[i]).all(), f"{c} 不一致"

    # 步骤四：逐群核对人数、金额、占比与人均金额，覆盖全部八类。
    assert summary["RFM编码"].is_unique and set(summary["RFM编码"]) == set(LABELS)
    total_amount = expected["M"].sum()
    for _, row in summary.iterrows():
        members = expected.loc[expected["RFM编码"].eq(row["RFM编码"])]
        count, amount = len(members), members["M"].sum()
        assert row["客户分群"] == LABELS[row["RFM编码"]]
        assert row["客户数"] == count
        assert abs(row["历史实付金额"]-amount) < .01
        assert abs(row["客户占比"]-count/len(expected)) < 1e-12
        assert abs(row["金额占比"]-amount/total_amount) < 1e-12
        assert (abs(row["人均实付金额"]-amount/count) < .01 if count else pd.isna(row["人均实付金额"]))
    assert summary["客户数"].sum() == len(expected)
    assert abs(summary["历史实付金额"].sum()-total_amount) < .01

    # 步骤五：按固定规则选择样本，记录原始 Excel 行号及每笔日期、金额。
    # 普通样本按昵称排序取首位，再选最高累计金额和最高频次；重合时合并。
    selected = defaultdict(list)
    selected[expected.index[0]].append("按昵称排序的首位客户")
    selected[expected["M"].idxmax()].append("累计金额最高")
    selected[expected["F"].idxmax()].append("交易频次最高")
    samples = []
    for name, selection_reasons in selected.items():
        samples.append({"customer": name, "selection_reasons": selection_reasons,
                        "source_transactions": groups[name],
                        "verified_rfm": expected.loc[name].to_dict()})

    # 步骤六：保留重复行重新计算指标、均值和标签，检查对整体分层的影响。
    alternative, _, alternative_thresholds = recompute(raw, False)
    assert set(alternative.index) == set(expected.index)
    alternative = alternative.loc[expected.index]
    changed_metrics = (alternative[["R", "F", "M"]] != expected[["R", "F", "M"]]).any(axis=1)
    changed_labels = alternative["客户分群"] != expected["客户分群"]
    duplicate_rows = raw.index[raw.duplicated()].tolist()
    assert observed["F"].sum() == expected["F"].sum(), "交易频次合计不一致"
    assert abs(observed["M"].sum() - total_amount) < .01, "客户金额合计不一致"
    return {
        "version": "v0.12", "all_checks_passed": True,
        "totals": {"raw_rows": len(raw), "valid_transactions": int(expected["F"].sum()),
                   "customers": len(expected), "amount": float(total_amount)},
        "coverage": "全量客户指标、得分、标签及八类汇总独立复算；原始交易抽样回查",
        "sample_count": len(samples), "samples": samples,
        "duplicate_sensitivity": {
            "duplicate_extra_rows": len(duplicate_rows),
            "extra_excel_rows": [int(i)+2 for i in duplicate_rows],
            "extra_valid_transactions": int(alternative["F"].sum()-expected["F"].sum()),
            "amount_difference": float(alternative["M"].sum()-total_amount),
            "changed_metric_customers": int(changed_metrics.sum()),
            "changed_segment_customers": int(changed_labels.sum()),
            "thresholds_deduplicated": thresholds,
            "thresholds_with_duplicates": alternative_thresholds,
            "changes": [{"customer": name, "deduplicated": expected.loc[name].to_dict(),
                         "with_duplicates": alternative.loc[name].to_dict()}
                        for name in expected.index[changed_metrics | changed_labels]],
            "note": "此项是处理规则敏感性分析，不证明重复行一定属于误导出",
        },
    }


def check_source_samples(path, samples):
    # 直接用 Excel 单元格回查样本，独立于用于全量复算的 pandas 数据表。
    # 逐条核对原始行号、昵称、状态、付款时间和金额，再手工逻辑重算 R/F/M。
    by_excel_row = {
        txn["excel_row"]: (sample["customer"], txn)
        for sample in samples for txn in sample["source_transactions"]
    }
    verified = defaultdict(list)
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        source_rows = workbook["Sheet1"].values
        columns = {name: idx for idx, name in enumerate(next(source_rows))}
        for row_number, cells in enumerate(source_rows, start=2):
            if row_number not in by_excel_row:
                continue
            nickname, txn = by_excel_row[row_number]
            date = pd.Timestamp(cells[columns["付款日期"]])
            amount = float(cells[columns["实付金额"]])
            assert str(cells[columns["买家昵称"]]).strip() == nickname
            assert cells[columns["订单状态"]] == "交易成功"
            assert date == txn["date"] and amount == txn["amount"]
            verified[nickname].append((date, amount))
    finally:
        workbook.close()

    for sample in samples:
        transactions = verified[sample["customer"]]
        expected = sample["verified_rfm"]
        assert len(transactions) == expected["F"]
        latest = max(date for date, _ in transactions)
        assert (REFERENCE_DATE.date() - latest.date()).days == expected["R"]
        assert abs(sum(amount for _, amount in transactions) - expected["M"]) < .01
    return sum(len(transactions) for transactions in verified.values())


def main():
    if not __debug__:
        raise RuntimeError("请直接使用 python 运行验证脚本，勿加 -O，避免跳过核对")
    parser = argparse.ArgumentParser(description="v0.12：独立验证 RFM 结果")
    parser.add_argument("--source", type=Path, default=Path("data/PYTHON-RFM.xlsx"))
    parser.add_argument("--results-dir", type=Path, default=Path("local-results"))
    args = parser.parse_args()
    paths = [args.source, args.results_dir/"step10_segmented_customers.csv",
             args.results_dir/"step11_segment_summary.csv"]
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    raw = pd.read_excel(paths[0], sheet_name="Sheet1", engine="openpyxl")
    actual = pd.read_csv(paths[1], dtype={"买家昵称": "string", "RFM编码": "string"}, keep_default_na=False)
    summary = pd.read_csv(paths[2], dtype={"RFM编码": "string"})
    report = validate(raw, actual, summary)
    report["sample_source_rows_verified"] = check_source_samples(paths[0], report["samples"])
    assert hashes == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    report["inputs_unchanged_verified"] = True
    output = args.results_dir/"step12_validation.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str)+"\n", encoding="utf-8")
    # 终端只展示汇总，含客户身份的抽样证据仅存本地报告。
    print(json.dumps({"passed": True, "totals": report["totals"], "samples": report["sample_count"],
                      "sample_source_rows_verified": report["sample_source_rows_verified"],
                      "duplicate_impact": {k: v for k, v in report["duplicate_sensitivity"].items()
                                           if k not in ["changes"]}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
