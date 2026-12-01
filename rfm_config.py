"""v0.6：统一 RFM 定义与分析参数；本模块不计算客户指标。

后续聚合脚本应引用这些参数，避免观察窗口和基准日在不同脚本中不一致。
"""
import pandas as pd

# 步骤一：确定观察窗口，包含开始日、不包含结束日。
# 这一窗口包含 2019 年上半年的完整交易时间。
OBSERVATION_START = pd.Timestamp("2019-01-01")
OBSERVATION_END_EXCLUSIVE = pd.Timestamp("2019-07-01")

# 步骤二：以观察窗口结束边界作为基准日，不使用运行当天的日期。
REFERENCE_DATE = OBSERVATION_END_EXCLUSIVE

# 步骤三：指定客户、日期和金额字段；昵称仅作为缺少客户 ID 时的代理标识。
CUSTOMER_COLUMN = "买家昵称"
DATE_COLUMN = "付款日期"
AMOUNT_COLUMN = "实付金额"
SUCCESS_STATUS = "交易成功"

# 步骤四：定义指标。R 按日历日期计算，先去除最近付款时间的时分秒。
# F 统计成功交易记录数，不是商品数量；没有订单号，不能声称是准确订单数。
# M 累加实付金额，不乘购买数量，不再加邮费，币种沿用源表而不作推定。
RFM_DEFINITIONS = {
    "R": "基准日减去客户最近成功付款的日历日期，单位为天，越小越近期",
    "F": "观察窗口内客户有效成功交易记录数，单位为次，作为购买频次代理",
    "M": "观察窗口内客户有效成功交易的实付金额之和，单位沿用源表",
}

# 步骤五：校验参数之间的关系；导入时发现错误立即停止。
if not OBSERVATION_START < OBSERVATION_END_EXCLUSIVE:
    raise ValueError("观察窗口开始日必须早于结束边界")
if REFERENCE_DATE != OBSERVATION_END_EXCLUSIVE:
    raise ValueError("本项目的基准日应与观察窗口结束边界一致")

if __name__ == "__main__":
    # 只展示定义，未读取交易或计算 RFM。
    print("观察窗口：", OBSERVATION_START.date(), "至", OBSERVATION_END_EXCLUSIVE.date(), "（不含结束日）")
    print("分析基准日：", REFERENCE_DATE.date())
    for metric, definition in RFM_DEFINITIONS.items():
        print(f"{metric}：{definition}")
