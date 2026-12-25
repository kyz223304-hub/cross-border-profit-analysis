"""在临时目录完整重跑模拟案例，校验数据快照与财务等式，保留原工作区。"""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STEPS = ["01_generate_data.py", "03_run_sql.py", "04_rolling_forecast.py",
         "05_make_bridge_long.py", "06_review.py"]
KEYS = {
    "raw/dim_sku": ["sku_id"],
    "raw/dim_fx": ["month"],
    "raw/dim_cost_monthly": ["month", "sku_id"],
    "raw/fact_orders": ["order_id"],
    "raw/fact_returns": ["return_id"],
    "raw/fact_ad_spend": ["month", "sku_id"],
    "raw/fact_logistics_batch": ["batch_id"],
    "output/sku_monthly_pnl": ["month", "sku_id"],
    "output/product_line_monthly": ["month", "product_line"],
    "output/sku_profit_tiers": ["sku_id"],
    "output/anomaly_list": ["month", "sku_id", "rule_code"],
    "output/factor_bridge": ["sku_id"],
    "output/factor_bridge_long": ["sku_id", "sort_order"],
    "output/rolling_forecast": ["scenario", "forecast_month", "sku_id"],
}


def read_table(root, name):
    table = pd.read_csv(root / "data" / f"{name}.csv")
    if table.isna().any().any():
        raise ValueError(f"{name} 存在空值")
    return table.set_index(KEYS[name], verify_integrity=True).sort_index()


def compare_snapshots(work):
    for name in KEYS:
        # 不受 CSV 行顺序、换行符、浮点负零等显示差异影响。
        pd.testing.assert_frame_equal(
            read_table(ROOT, name), read_table(work, name), obj=name,
            check_exact=False, rtol=0, atol=1e-7,
        )
    image = Path("docs/images/profit-change.svg")
    if (ROOT / image).read_text(encoding="utf-8") != (work / image).read_text(encoding="utf-8"):
        raise ValueError(f"{image} 与重跑结果不同，请检查数据并刷新图表")


def check_database():
    """以只读方式核对随仓库分发的 SQLite 样例与对应的 12 张 CSV。"""
    uri = (ROOT / "data/profit_project.db").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite 完整性检查失败")
        for name, keys in KEYS.items():
            # 长表和预测在 SQL 之后才生成，仅以 CSV 形式保存。
            if name in {"output/factor_bridge_long", "output/rolling_forecast"}:
                continue
            table = name.replace("raw/", "").replace("output/", "t_")
            data = pd.read_sql_query(f'SELECT * FROM "{table}"', conn)
            pd.testing.assert_frame_equal(
                read_table(ROOT, name), data.set_index(keys, verify_integrity=True).sort_index(),
                obj=table, check_exact=False, rtol=0, atol=1e-7,
            )


def check_finance(work):
    p = read_table(work, "output/sku_monthly_pnl")
    skus = read_table(work, "raw/dim_sku").index
    months = read_table(work, "raw/dim_fx").index
    pd.testing.assert_index_equal(p.index, pd.MultiIndex.from_product([months, skus]))
    if not (p.net_qty == p.gross_qty - p.return_qty).all() or (p.net_qty <= 0).any():
        raise ValueError("净销量不平或存在非正净销量")
    if p.index[p.headhaul_fill_flag == 1].tolist() != [("2026-07", "SKU022")]:
        raise ValueError("头程补全范围与样例不符")

    def reconcile(label, actual, expected, tolerance):
        gap = (actual - expected).abs()
        if gap.isna().any() or gap.max() > tolerance + 1e-8:
            raise ValueError(f"{label} 对账失败，最大差额 {gap.max()}")

    # SQL 先用未舍入值计算利润，再将各字段分别保留两位小数。
    reconcile("净收入", p.net_rev_rmb, p.gross_rev_rmb - p.refund_rmb, 0.01)
    reconcile("毛利", p.acct_gross_profit_rmb, p.net_rev_rmb - p.cogs_rmb - p.headhaul_rmb, 0.02)
    margin = (p.acct_gross_profit_rmb - p.referral_rmb - p.fba_fee_rmb
              - p.ad_spend_rmb - p.return_loss_rmb + p.tax_rebate_rmb)
    reconcile("边际利润", p.margin_profit_rmb, margin, 0.03)
    lines = read_table(work, "output/product_line_monthly")
    totals = p.groupby(["month", "product_line"])[["net_rev_rmb", "margin_profit_rmb"]].sum()
    for field in totals:
        reconcile(f"产品线 {field}", lines[field], totals[field], 1e-6)
    bridge = read_table(work, "output/factor_bridge")
    changes = bridge.filter(regex="^d_unit_").sum(axis=1)
    reconcile("单位利润桥接", bridge.end_unit_margin, bridge.start_unit_margin + changes, 0.001)
    fc = read_table(work, "output/rolling_forecast")
    forecast_keys = pd.MultiIndex.from_product(
        [sorted(["基准情景", "悲观情景", "乐观情景"]), ["2026-12", "2027-01", "2027-02"], skus],
        names=KEYS["output/rolling_forecast"],
    )
    pd.testing.assert_index_equal(fc.index, forecast_keys)
    reconcile("预测利润率", fc.pred_margin_rate, fc.pred_margin_profit_rmb / fc.pred_net_rev_rmb, 0.000051)


def verify():
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "scripts").mkdir()
        (work / "sql").mkdir()
        shutil.copy2(ROOT / "sql/02_sql_analysis.sql", work / "sql")
        for step in STEPS:
            script = shutil.copy2(ROOT / "scripts" / step, work / "scripts")
            subprocess.run([sys.executable, script], cwd=work, check=True)
        check_finance(work)
        compare_snapshots(work)
        check_database()
    print("通过：12 张数据库表、14 张 CSV 与首页图表复现一致，财务等式、粒度和情景覆盖校验通过。")


if __name__ == "__main__":
    verify()
