# -*- coding: utf-8 -*-
"""
01_generate_data.py
生成「多产品线毛利与单位成本归因 + 滚动预测」练习项目的模拟原始数据。
平台设定：亚马逊美国站 FBA；采购与头程以人民币计价，销售与广告以美元计价，按月均汇率折算。
数据性质：纯模拟数据，含固定随机种子（seed=42），结果可复现。
说明：脚本中故意埋入了 4 类典型业务异常，供后续 SQL 与看板“异常验证”练习使用（见注释标记【埋点】）。
"""
import os
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "data", "raw")
os.makedirs(OUT_DIR, exist_ok=True)

rng = np.random.default_rng(42)
MONTHS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
FX_USD_CNY = {  # 月均汇率（模拟值）
    "2026-06": 7.18, "2026-07": 7.15, "2026-08": 7.12,
    "2026-09": 7.16, "2026-10": 7.22, "2026-11": 7.20,
}

# 1. SKU 主数据：3 条产品线 × 各 8 个 SKU，对应 3 家工厂
sku_rows = []
lines = [
    ("P1-家居收纳", "F001", 8, 13.99, 24.99),
    ("P2-宠物用品", "F002", 8, 17.99, 29.99),
    ("P3-厨房小工具", "F003", 8, 14.99, 26.99),
]
sku_id_num = 1
for line_name, main_factory, count, pmin, pmax in lines:
    for i in range(count):
        # 每条线前 2 个 SKU 设为低客单价款（FBA 配送费占比高、利润偏薄）
        if i < 2:
            price = round(rng.uniform(13.99, 15.99), 2)
            tier, fba_fee, weight = "小号标准", 4.25, round(rng.uniform(0.2, 0.5), 2)
        else:
            price = round(rng.uniform(pmin + 2, pmax), 2)
            tier, fba_fee, weight = "大号标准", round(rng.uniform(5.4, 7.2), 2), round(rng.uniform(0.6, 1.4), 2)
        # 工厂分配：主线工厂为主，穿插少量外厂
        factory = main_factory if rng.random() < 0.8 else rng.choice(["F001", "F002", "F003"])
        purchase_cost = round(price * FX_USD_CNY["2026-06"] * rng.uniform(0.20, 0.25), 2)
        sku_rows.append({
            "sku_id": f"SKU{sku_id_num:03d}",
            "sku_name": f"{line_name[:2]}-{sku_id_num:03d}款",
            "product_line": line_name,
            "factory_id": factory,
            "size_tier": tier,
            "fba_fee_usd": fba_fee,
            "referral_rate": 0.15,
            "tax_rebate_rate": float(rng.choice([0.09, 0.13], p=[0.25, 0.75])),
            "list_price_usd": price,
            "unit_weight_kg": weight,
            "base_purchase_cost_rmb": purchase_cost,
        })
        sku_id_num += 1

dim_sku = pd.DataFrame(sku_rows)
dim_sku.to_csv(os.path.join(OUT_DIR, "dim_sku.csv"), index=False, encoding="utf-8-sig")

# 2. 汇率表与月度采购成本表（SKU × 月粒度，一行一 SKU 一月，避免关联重复）
fx_df = pd.DataFrame([{"month": m, "usd_to_cny": v} for m, v in FX_USD_CNY.items()])
fx_df.to_csv(os.path.join(OUT_DIR, "dim_fx.csv"), index=False, encoding="utf-8-sig")

cost_rows = []
for _, r in dim_sku.iterrows():
    for mi, m in enumerate(MONTHS):
        cost = r["base_purchase_cost_rmb"]
        # 【埋点2】F002 工厂供应的部分宠物用品 2026-09 起采购价上调 12%
        if r["factory_id"] == "F002" and r["product_line"] == "P2-宠物用品" and mi >= 3 and r["sku_id"] in ("SKU009", "SKU010", "SKU011"):
            cost = round(cost * 1.12, 2)
        cost_rows.append({"month": m, "sku_id": r["sku_id"], "purchase_cost_rmb": cost})
pd.DataFrame(cost_rows).to_csv(os.path.join(OUT_DIR, "dim_cost_monthly.csv"), index=False, encoding="utf-8-sig")

# 3. 订单、退货、广告、头程物流数据
order_rows, return_rows, ad_rows, batch_rows = [], [], [], []
oid = 1
rid = 1
# 每个 SKU 的基准月销量与价格/退货/投流参数
sku_base = {}
for idx, r in dim_sku.iterrows():
    sku_base[r["sku_id"]] = {
        "base_qty": float(rng.uniform(180, 650)),  # 月销量基准
        "return_rate": float(rng.uniform(0.045, 0.075)),
        "tacos": float(rng.uniform(0.08, 0.12)),   # 广告花费 / 净销售收入
    }

for mi, m in enumerate(MONTHS):
    fx = FX_USD_CNY[m]
    # 简单季节性：10、11 月黑五网一整体销量上浮（仅作模拟假设）
    season = {0: 1.00, 1: 1.03, 2: 1.06, 3: 1.05, 4: 1.18, 5: 1.28}[mi]
    days_in_month = 30 if m in ("2026-06", "2026-09", "2026-11") else 31

    for _, s in dim_sku.iterrows():
        sid = s["sku_id"]
        p = sku_base[sid]
        # 单量：基准 × 季节 × 随机波动，再按每单 1.25 件估算订单数
        expected_qty = p["base_qty"] * season * rng.uniform(0.94, 1.06)
        n_orders = max(20, int(round(expected_qty / 1.25)))
        day_offsets = rng.integers(1, days_in_month + 1, size=n_orders)
        qty_arr = rng.choice([1, 2, 3], size=n_orders, p=[0.72, 0.23, 0.05])
        # 售价：在挂牌价基础上 0%~8% 小幅折扣波动
        price_arr = np.round(s["list_price_usd"] * rng.uniform(0.92, 1.0, size=n_orders), 2)
        month_gross_usd = 0.0
        for d, q, pr in zip(day_offsets, qty_arr, price_arr):
            oid_str = f"O{oid:06d}"
            order_rows.append({
                "order_id": oid_str, "order_date": f"{m}-{d:02d}", "month": m,
                "sku_id": sid, "qty": int(q), "unit_price_usd": float(pr),
                "gross_amount_usd": round(float(q * pr), 2),
            })
            month_gross_usd += q * pr

            # 按订单生成退货（假定当月发生，件数退货率 = 退货件数 / 发货件数）
            ret_rate = p["return_rate"]
            # 【埋点3】SKU015、SKU018 在 10-11 月的退货触发参数升至 0.22，实际件数退货率另行统计
            if sid in ("SKU015", "SKU018") and m in ("2026-10", "2026-11"):
                ret_rate = 0.22
            if rng.random() < ret_rate * 2.2 and q >= 1:  # 放大触发频率后按退货件数截断
                rq = int(rng.integers(1, q + 1)) if rng.random() < min(0.9, ret_rate * 10) else 0
                if rq > 0:
                    resell_ratio = 0.4 if sid in ("SKU015", "SKU018") and m >= "2026-10" else 0.75
                    resell_qty = int(round(rq * resell_ratio))
                    resell_qty = min(rq, resell_qty)
                    refund_usd = round(rq * pr, 2)
                    return_rows.append({
                        "return_id": f"R{rid:06d}", "month": m, "order_id": oid_str,
                        "sku_id": sid, "return_qty": rq, "refund_usd": refund_usd,
                        "resellable_qty": resell_qty,
                    })
                    rid += 1
            oid += 1

        # 广告花费：按目标 TACOS 计算（加少量随机噪声）
        tacos = p["tacos"] * rng.uniform(0.9, 1.1)
        # 【埋点1】SKU003、SKU004 在 10-11 月的目标广告费率为 30%~36%，实际费率按净收入计算
        if sid in ("SKU003", "SKU004") and m in ("2026-10", "2026-11"):
            tacos = rng.uniform(0.30, 0.36)
        ad_spend_usd = round(month_gross_usd * (1 - p["return_rate"]) * tacos, 2)
        ad_rows.append({
            "month": m, "sku_id": sid, "ad_spend_usd": ad_spend_usd,
            "ad_orders_attributed": int(round(ad_spend_usd / (s["list_price_usd"] * tacos * 2.5))),
        })

        # 头程批次：每月 1~2 个海运批次；少量批次为空运补货
        batch_n = int(rng.choice([1, 2], p=[0.65, 0.35]))
        # 【口径补全案例】SKU022 在 2026-07 无头程到仓批次（演示无当月批次时的补全口径）
        if sid == "SKU022" and m == "2026-07":
            batch_n = 0
        total_ship_qty = int(expected_qty * rng.uniform(1.05, 1.35))
        weights = rng.dirichlet(np.ones(batch_n)) if batch_n > 0 else []
        for b in range(batch_n):
            bq = max(10, int(round(total_ship_qty * weights[b])))
            mode = "海运"
            unit_frt_usd = rng.uniform(0.85, 1.25) * (s["unit_weight_kg"] + 0.4)
            # 【埋点4】2026-08 SKU007 与 SKU020 因断货紧急空运补货，头程单价约为海运 4 倍
            if m == "2026-08" and sid in ("SKU007", "SKU020") and b == 0:
                mode = "空运"
                unit_frt_usd = rng.uniform(3.8, 4.6)
            frt_rmb = round(bq * unit_frt_usd * fx, 2)
            batch_rows.append({
                "batch_id": f"B{m[5:7]}{sid[-3:]}{b}", "arrival_month": m, "sku_id": sid,
                "factory_id": s["factory_id"], "transport_mode": mode,
                "ship_qty": bq, "freight_total_rmb": frt_rmb,
            })

pd.DataFrame(order_rows).to_csv(os.path.join(OUT_DIR, "fact_orders.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(return_rows).to_csv(os.path.join(OUT_DIR, "fact_returns.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(ad_rows).to_csv(os.path.join(OUT_DIR, "fact_ad_spend.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(batch_rows).to_csv(os.path.join(OUT_DIR, "fact_logistics_batch.csv"), index=False, encoding="utf-8-sig")

print("原始数据生成完成，目录：", OUT_DIR)
for name, df in [("dim_sku", dim_sku), ("dim_fx", fx_df), ("dim_cost_monthly", pd.DataFrame(cost_rows)),
                 ("fact_orders", pd.DataFrame(order_rows)),
                 ("fact_returns", pd.DataFrame(return_rows)), ("fact_ad_spend", pd.DataFrame(ad_rows)),
                 ("fact_logistics_batch", pd.DataFrame(batch_rows))]:
    print(f"  {name}: {len(df)} 行")
