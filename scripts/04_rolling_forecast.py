# -*- coding: utf-8 -*-
"""
04_rolling_forecast.py
滚动预测：使用 6 个月样本中最近 3 个月（2026-09 ~ 2026-11）的损益结果，预测未来 3 个月（2026-12 ~ 2027-02）
各 SKU 的净销量、净销售收入与边际利润，输出「基准 / 乐观 / 悲观」三种情景。
方法定位：近三个月加权平均与固定情景参数。三个预测月共用同一组历史数据。
运行前请先运行 03_run_sql.py 生成 sku_monthly_pnl.csv。
"""
import os
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "data", "output")
SRC_PATH = os.path.join(OUT_DIR, "sku_monthly_pnl.csv")

df = pd.read_csv(SRC_PATH)
recent3 = df[df["month"] >= "2026-09"].copy()

# 近 3 个月移动加权（9月权重0.2、10月0.3、11月0.5，近期权重更高；可自行调整）
weights = {"2026-09": 0.2, "2026-10": 0.3, "2026-11": 0.5}
recent3["w"] = recent3["month"].map(weights)
recent3["w_gross_qty"] = recent3["gross_qty"] * recent3["w"]
recent3["w_unit_price"] = (recent3["net_rev_rmb"] / recent3["net_qty"]) * recent3["w"]
recent3["w_unit_cogs_hl"] = ((recent3["cogs_rmb"] + recent3["headhaul_rmb"]) / recent3["net_qty"]) * recent3["w"]

base_params = []
for sid, g in recent3.groupby("sku_id"):
    wsum = g["w"].sum()
    # 变动费用率（佣金+FBA+退货损耗-退税占净收入比重，剔除广告与采购头程后按净收入比例联动）
    other_var_cost = (g["referral_rmb"] + g["fba_fee_rmb"] + g["return_loss_rmb"] - g["tax_rebate_rmb"]).sum()
    net_rev_sum = g["net_rev_rmb"].sum()
    ad_rate_avg = (g["ad_spend_rmb"].sum()) / net_rev_sum
    net_ratio = g["net_qty"].sum() / g["gross_qty"].sum()  # 近3个月净销量 / 发货件数
    base_params.append({
        "sku_id": sid,
        "product_line": g["product_line"].iloc[0],
        "base_gross_qty_m": g["w_gross_qty"].sum() / wsum,
        "net_ratio": net_ratio,
        "unit_price_rmb": g["w_unit_price"].sum() / wsum,
        "unit_cogs_hl_rmb": g["w_unit_cogs_hl"].sum() / wsum,
        "ad_rate_base": ad_rate_avg,
        "other_var_ratio": other_var_cost / net_rev_sum,
    })
bp = pd.DataFrame(base_params)

# 三种情景参数（全部为显式假设，可在下方直接修改重跑）
scenarios = {
    "基准情景": {"vol_factor": 1.00, "cost_factor": 1.00, "ad_delta": 0.00},
    "乐观情景": {"vol_factor": 1.05, "cost_factor": 0.97, "ad_delta": -0.03},   # 销量+5%，采购和头程单位成本-3%，广告费率-3个百分点
    "悲观情景": {"vol_factor": 0.90, "cost_factor": 1.05, "ad_delta": 0.03},    # 销量-10%，采购和头程单位成本+5%，广告费率+3个百分点
}
# 月度季节系数（模拟假设：12月延续部分旺季需求，1-2月节后回落）
month_season = {"2026-12": 1.08, "2027-01": 0.85, "2027-02": 0.88}

rows = []
for m, season_f in month_season.items():
    for sname, sp in scenarios.items():
        tmp = bp.copy()
        gross_qty = tmp["base_gross_qty_m"] * season_f * sp["vol_factor"]
        # 按各 SKU 近 3 个月平均净销量率把预测发货件数折算为净销量
        net_qty = gross_qty * tmp["net_ratio"]
        net_rev = net_qty * tmp["unit_price_rmb"]
        cogs_hl = net_qty * tmp["unit_cogs_hl_rmb"] * sp["cost_factor"]
        ad_cost = net_rev * (tmp["ad_rate_base"] + sp["ad_delta"])
        other_var = net_rev * tmp["other_var_ratio"]
        margin = net_rev - cogs_hl - ad_cost - other_var
        for i in range(len(tmp)):
            rows.append({
                "scenario": sname,
                "forecast_month": m,
                "sku_id": tmp.loc[i, "sku_id"],
                "product_line": tmp.loc[i, "product_line"],
                "pred_net_qty": int(round(net_qty.iloc[i])),
                "pred_net_rev_rmb": round(net_rev.iloc[i], 2),
                "pred_ad_spend_rmb": round(ad_cost.iloc[i], 2),
                "pred_margin_profit_rmb": round(margin.iloc[i], 2),
                "pred_margin_rate": round(margin.iloc[i] / net_rev.iloc[i], 4) if net_rev.iloc[i] else 0,
            })

fc = pd.DataFrame(rows)
out_path = os.path.join(OUT_DIR, "rolling_forecast.csv")
fc.to_csv(out_path, index=False, encoding="utf-8-sig")

print("滚动预测已输出：", out_path, f"共 {len(fc)} 行")
print("\n=== 未来 3 个月各情景汇总（全部 SKU 合计） ===")
summary = fc.groupby("scenario")[["pred_net_rev_rmb", "pred_margin_profit_rmb"]].sum()
summary["pred_margin_rate"] = (summary["pred_margin_profit_rmb"] / summary["pred_net_rev_rmb"]).round(4)
print(summary.to_string(formatters={
    "pred_net_rev_rmb": "{:,.2f}".format,
    "pred_margin_profit_rmb": "{:,.2f}".format,
    "pred_margin_rate": "{:.2%}".format,
}))

print("\n=== 基准情景下 2026-12 预计边际亏损的 SKU ===")
dec_base = fc[(fc["scenario"] == "基准情景") & (fc["forecast_month"] == "2026-12")]
loss_dec = dec_base[dec_base["pred_margin_profit_rmb"] < 0]
print(loss_dec[["sku_id", "pred_net_rev_rmb", "pred_margin_profit_rmb", "pred_margin_rate"]].to_string(index=False))
