# -*- coding: utf-8 -*-
"""
05_make_bridge_long.py
把 SQL 输出的宽表 factor_bridge.csv 转成 Power BI 瀑布图直接可用的长表 factor_bridge_long.csv。
当你修改 SQL 里的桥接对比月份并重跑 03_run_sql.py 后，再运行本脚本即可刷新瀑布图数据。
"""
import os
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "data", "output")

br = pd.read_csv(os.path.join(OUT_DIR, "factor_bridge.csv"))
factors = [
    ("start_unit_margin", "基期单位边际利润", 1),
    ("d_unit_price_refund", "单位净收入变动(售价/退款)", 2),
    ("d_unit_cogs", "单位采购成本变动", 3),
    ("d_unit_headhaul", "单位头程成本变动", 4),
    ("d_unit_referral", "单位平台佣金变动", 5),
    ("d_unit_fba", "单位FBA配送费变动", 6),
    ("d_unit_ad", "单位投流费用变动", 7),
    ("d_unit_return_loss", "单位退货损耗变动", 8),
    ("d_unit_rebate", "单位退税收益变动", 9),
    ("end_unit_margin", "本期单位边际利润", 10),
]
rows = []
for _, r in br.iterrows():
    for col, label, order in factors:
        rows.append({
            "sku_id": r["sku_id"],
            "product_line": r["product_line"],
            "factor_name": label,
            "value_rmb": r[col],
            "sort_order": order,
        })

out_path = os.path.join(OUT_DIR, "factor_bridge_long.csv")
pd.DataFrame(rows).to_csv(out_path, index=False, encoding="utf-8-sig")
print(f"瀑布图长表已刷新：{out_path}（{len(rows)} 行，标签统一显示为基期/本期，避免改月份后标签过时）")
