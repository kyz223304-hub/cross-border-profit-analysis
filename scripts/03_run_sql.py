# -*- coding: utf-8 -*-
"""
03_run_sql.py
把 data/raw 下的 7 张 CSV 导入本地 SQLite 数据库，逐段执行 02_sql_analysis.sql，
并将每段结果导出到 data/output/*.csv，同时保存在 profit_project.db 的 t_ 前缀表中。
之后可直接用免费软件 DB Browser for SQLite 打开 data/profit_project.db 修改和调试 SQL。
运行方式：python scripts/03_run_sql.py
"""
import os
import sqlite3
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
OUT_DIR = os.path.join(BASE_DIR, "data", "output")
DB_PATH = os.path.join(BASE_DIR, "data", "profit_project.db")
SQL_PATH = os.path.join(BASE_DIR, "sql", "02_sql_analysis.sql")
os.makedirs(OUT_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

# 1. 导入 7 张原始表
tables = [
    "dim_sku", "dim_fx", "dim_cost_monthly",
    "fact_orders", "fact_returns", "fact_ad_spend", "fact_logistics_batch",
]
for t in tables:
    df = pd.read_csv(os.path.join(RAW_DIR, f"{t}.csv"))
    df.to_sql(t, conn, if_exists="replace", index=False)

# 2. 按标记切分并逐段执行 SQL（后续段可以引用前面结果生成的 t_sku_monthly_pnl）
with open(SQL_PATH, "r", encoding="utf-8") as f:
    content = f.read()

blocks = []
cur_name, cur_lines = None, []
for line in content.splitlines():
    if line.strip().startswith("-- @query:"):
        if cur_name:
            blocks.append((cur_name, "\n".join(cur_lines)))
        cur_name = line.split(":", 1)[1].strip()
        cur_lines = []
    else:
        if cur_name is not None:
            cur_lines.append(line)
if cur_name:
    blocks.append((cur_name, "\n".join(cur_lines)))

for name, sql in blocks:
    sql_clean = sql.strip().rstrip(";")
    df_res = pd.read_sql_query(sql_clean, conn)
    df_res.to_csv(os.path.join(OUT_DIR, f"{name}.csv"), index=False, encoding="utf-8-sig")
    df_res.to_sql(f"t_{name}", conn, if_exists="replace", index=False)
    print(f"已生成 {name}: {len(df_res)} 行 -> data/output/{name}.csv")

# 3. 对账校验：原始订单人民币总额 vs 损益表毛收入合计（防扇出、防漏单核对）
src_gross_rmb = conn.execute("""
    SELECT SUM(o.gross_amount_usd * f.usd_to_cny)
    FROM fact_orders o JOIN dim_fx f ON o.month = f.month
""").fetchone()[0]
pnl_gross_rmb = conn.execute("SELECT SUM(gross_rev_rmb) FROM t_sku_monthly_pnl").fetchone()[0]
diff = abs(src_gross_rmb - pnl_gross_rmb)
print(f"\n对账校验：原始订单折算总额 = {src_gross_rmb:,.2f}，损益表毛收入合计 = {pnl_gross_rmb:,.2f}，差额 = {diff:.4f}")
conn.close()
if diff >= 0.05:
    raise ValueError("毛收入对账差额达到或超过 0.05 元，请检查重复关联或漏行。")
print("全部 SQL 执行完成，数据库已保存：", DB_PATH)
