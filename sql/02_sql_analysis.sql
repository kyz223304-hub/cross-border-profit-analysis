-- =====================================================================
-- 02_sql_analysis.sql
-- 跨境多产品线「毛利与单位成本归因 + 滚动预测」核心分析 SQL
-- 兼容环境：SQLite 3（可直接由 03_run_sql.py 执行，或用 DB Browser for SQLite 打开）/ MySQL 8+
-- 核心防错原则：所有事实表先各自聚合到 [month, sku_id] 粒度，再相互 LEFT JOIN，
--              严禁把订单明细与退货明细直接按 sku_id JOIN（会发生一对多扇出、金额翻倍）。
-- 脚本说明：-- @query: 表名 为分段标记，03_run_sql.py 会逐段执行并把结果存入 t_表名 与同名 CSV。
-- =====================================================================

-- @query: sku_monthly_pnl
-- 第 1 段：SKU × 月度 损益明细表（所有金额单位统一折算为人民币 RMB）
WITH o AS (  -- 订单事实聚合：1 行 = 1 个 SKU 1 个月
    SELECT month, sku_id,
           SUM(qty) AS gross_qty,                  -- 发货件数
           SUM(gross_amount_usd) AS gross_usd       -- 毛销售收入（美元）
    FROM fact_orders
    GROUP BY month, sku_id
),
r AS (       -- 退货事实聚合：1 行 = 1 个 SKU 1 个月
    SELECT month, sku_id,
           SUM(return_qty) AS return_qty,          -- 退货件数
           SUM(refund_usd) AS refund_usd,          -- 退款金额（美元）
           SUM(resellable_qty) AS resellable_qty    -- 可二次销售件数（退回仓库重新入库）
    FROM fact_returns
    GROUP BY month, sku_id
),
a AS (       -- 广告事实本身已是 SKU × 月粒度
    SELECT month, sku_id, ad_spend_usd
    FROM fact_ad_spend
),
l AS (       -- 头程批次按到仓月份聚合为 SKU × 月加权单位头程成本
    SELECT arrival_month AS month, sku_id,
           SUM(ship_qty) AS ship_qty,
           SUM(freight_total_rmb) AS freight_rmb,
           SUM(freight_total_rmb) / SUM(ship_qty) AS raw_headhaul_unit
    FROM fact_logistics_batch
    GROUP BY arrival_month, sku_id
),
base AS (    -- 以月度成本表的完整月份骨架 LEFT JOIN 各聚合结果，保证无缺失月份
    SELECT
        c.month, c.sku_id,
        s.product_line, s.factory_id, s.size_tier,
        s.referral_rate, s.tax_rebate_rate, s.fba_fee_usd,
        fx.usd_to_cny AS fx,
        o.gross_qty,
        COALESCE(r.return_qty, 0) AS return_qty,
        COALESCE(r.resellable_qty, 0) AS resellable_qty,
        o.gross_qty - COALESCE(r.return_qty, 0) AS net_qty,
        o.gross_usd * fx.usd_to_cny AS gross_rev_rmb,
        COALESCE(r.refund_usd, 0) * fx.usd_to_cny AS refund_rmb,
        (o.gross_usd - COALESCE(r.refund_usd, 0)) * fx.usd_to_cny AS net_rev_rmb,
        c.purchase_cost_rmb,
        l.raw_headhaul_unit,
        -- 头程口径补全：当月无到仓批次时，取该 SKU 近 3 个已到仓月份均值（AVG 自动忽略 NULL）
        COALESCE(
            l.raw_headhaul_unit,
            AVG(l.raw_headhaul_unit) OVER (
                PARTITION BY c.sku_id ORDER BY c.month
                ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
            )
        ) AS headhaul_unit_rmb,
        CASE WHEN l.raw_headhaul_unit IS NULL THEN 1 ELSE 0 END AS headhaul_fill_flag,
        COALESCE(a.ad_spend_usd, 0) * fx.usd_to_cny AS ad_spend_rmb
    FROM dim_cost_monthly c
    JOIN dim_sku s ON s.sku_id = c.sku_id
    JOIN dim_fx fx ON fx.month = c.month
    JOIN o ON o.month = c.month AND o.sku_id = c.sku_id
    LEFT JOIN r ON r.month = c.month AND r.sku_id = c.sku_id
    LEFT JOIN l ON l.month = c.month AND l.sku_id = c.sku_id
    LEFT JOIN a ON a.month = c.month AND a.sku_id = c.sku_id
)
SELECT
    month, sku_id, product_line, factory_id, size_tier,
    gross_qty, return_qty, net_qty,
    ROUND(return_qty * 1.0 / gross_qty, 4) AS return_rate,             -- 件数退货率口径
    ROUND(gross_rev_rmb, 2) AS gross_rev_rmb,
    ROUND(refund_rmb, 2) AS refund_rmb,
    ROUND(net_rev_rmb, 2) AS net_rev_rmb,                              -- 净销售收入
    ROUND(net_qty * purchase_cost_rmb, 2) AS cogs_rmb,                 -- 销售采购成本（净销量口径）
    ROUND(net_qty * headhaul_unit_rmb, 2) AS headhaul_rmb,             -- 头程物流成本
    ROUND(net_rev_rmb - net_qty * purchase_cost_rmb - net_qty * headhaul_unit_rmb, 2) AS acct_gross_profit_rmb, -- 会计口径毛利（仅扣采购与头程）
    ROUND(net_rev_rmb * referral_rate, 2) AS referral_rmb,             -- 平台佣金（按净销售额15%计提，假设退款对应佣金退回）
    ROUND(gross_qty * fba_fee_usd * fx, 2) AS fba_fee_rmb,             -- FBA配送费（按发货件数计，退货不退配送费）
    ROUND(ad_spend_rmb, 2) AS ad_spend_rmb,                             -- 广告投流费用
    ROUND((return_qty - resellable_qty) * purchase_cost_rmb + return_qty * 2.0 * fx, 2) AS return_loss_rmb, -- 退货损耗（不可售采购成本+每件$2处理费）
    ROUND(net_qty * purchase_cost_rmb * tax_rebate_rate, 2) AS tax_rebate_rmb, -- 出口退税收益（简化口径：净销量×采购成本×退税率）
    -- 单品边际利润（简历中“净利影响”的严谨口径：扣完全部变动费用，不含总部固定管理费分摊）
    ROUND(net_rev_rmb - net_qty * purchase_cost_rmb - net_qty * headhaul_unit_rmb
          - net_rev_rmb * referral_rate
          - gross_qty * fba_fee_usd * fx
          - ad_spend_rmb
          - ((return_qty - resellable_qty) * purchase_cost_rmb + return_qty * 2.0 * fx)
          + net_qty * purchase_cost_rmb * tax_rebate_rate, 2) AS margin_profit_rmb,
    ROUND(ad_spend_rmb / net_rev_rmb, 4) AS ad_rate,                    -- 广告费率 TACOS 近似
    ROUND((net_rev_rmb - net_qty * purchase_cost_rmb - net_qty * headhaul_unit_rmb) / net_rev_rmb, 4) AS acct_gross_margin,
    headhaul_fill_flag
FROM base;

-- @query: sku_profit_tiers
-- 第 2 段：SKU 盈利分层（基于近 3 个月 2026-09 ~ 2026-11 汇总，平滑单月波动）
WITH agg AS (
    SELECT sku_id, MAX(product_line) AS product_line, MAX(factory_id) AS factory_id,
           SUM(net_qty) AS net_qty_3m,
           SUM(net_rev_rmb) AS net_rev_3m,
           SUM(acct_gross_profit_rmb) AS gross_profit_3m,
           SUM(margin_profit_rmb) AS margin_profit_3m
    FROM t_sku_monthly_pnl
    WHERE month >= '2026-09'
    GROUP BY sku_id
),
ranked AS (
    SELECT agg.*,
           ROUND(margin_profit_3m / net_rev_3m, 4) AS margin_rate_3m,
           -- 按边际利润从高到低计算累计利润占比（帕累托分层）
           SUM(margin_profit_3m) OVER (ORDER BY margin_profit_3m DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               / SUM(margin_profit_3m) OVER () AS cum_profit_share
    FROM agg
)
SELECT r.*,
       CASE
           WHEN margin_profit_3m < 0 THEN 'C-亏损整改'
           WHEN margin_rate_3m < 0.10 THEN 'B-薄利观察'
           WHEN cum_profit_share <= 0.65 THEN 'S-核心利润'
           ELSE 'A-稳健利润'
       END AS profit_tier
FROM ranked r
ORDER BY margin_profit_3m DESC;

-- @query: anomaly_list
-- 第 3 段：异常清单（5 类规则，命中多条规则会分别列出，便于逐条说明异常原因与核查动作）
WITH w AS (
    SELECT t.*,
           LAG(purchase_cost_rmb_avg, 1) OVER (PARTITION BY sku_id ORDER BY month) AS prev_unit_cost,
           purchase_cost_rmb_avg AS unit_cost_now,
           AVG(headhaul_unit_avg) OVER (PARTITION BY sku_id ORDER BY month ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS prev3_headhaul
    FROM (
        SELECT *, cogs_rmb * 1.0 / net_qty AS purchase_cost_rmb_avg,
                  headhaul_rmb * 1.0 / net_qty AS headhaul_unit_avg
        FROM t_sku_monthly_pnl
    ) t
)
SELECT month, sku_id, product_line, 'R1-边际亏损' AS rule_code,
       ROUND(margin_profit_rmb, 2) AS metric_value, '边际利润 < 0 元' AS threshold_desc,
       '检查定价、广告费率与退货损耗是否同时偏高，测算提价或停投底线' AS suggested_action
FROM w WHERE margin_profit_rmb < 0
UNION ALL
SELECT month, sku_id, product_line, 'R2-广告费率过高',
       ROUND(ad_rate, 4), '广告费率 > 25% 且边际利润率 < 5%',
       '拆解广告关键词 ACOS，暂停高点击低转化词，核对自然单占比'
FROM w WHERE ad_rate > 0.25 AND (margin_profit_rmb / net_rev_rmb) < 0.05
UNION ALL
SELECT month, sku_id, product_line, 'R3-退货率异常',
       ROUND(return_rate, 4), '件数退货率 > 15%',
       '核查退货原因标签、尺寸描述与差评集中度，评估不可售损耗'
FROM w WHERE return_rate > 0.15
UNION ALL
SELECT month, sku_id, product_line, 'R4-采购成本跳涨',
       ROUND((unit_cost_now - prev_unit_cost) / prev_unit_cost, 4), '单位采购成本环比涨幅 > 8%',
       '核对供应商调价单与汇率，启动备选工厂询价或重新议价'
FROM w WHERE prev_unit_cost IS NOT NULL AND (unit_cost_now - prev_unit_cost) / prev_unit_cost > 0.08
UNION ALL
SELECT month, sku_id, product_line, 'R5-单位头程异常跳升',
       ROUND(headhaul_unit_avg / prev3_headhaul, 2), '当月单位头程 > 近3月均值 1.8 倍',
       '核对是否发生空运/快船紧急补货，检查安全库存与补货提前期'
FROM w WHERE prev3_headhaul IS NOT NULL AND headhaul_unit_avg / prev3_headhaul > 1.8
ORDER BY month DESC, sku_id, rule_code;

-- @query: factor_bridge
-- 第 4 段：单位边际利润环比差异桥接（2026-11 对比 2026-10，统一除以净销量，数学上精确无残差）
SELECT
    cur.sku_id,
    cur.product_line,
    ROUND(pre.margin_profit_rmb / pre.net_qty, 4) AS start_unit_margin,        -- 基期单位边际利润（10月）
    ROUND(cur.net_rev_rmb / cur.net_qty - pre.net_rev_rmb / pre.net_qty, 4) AS d_unit_price_refund, -- 单位净收入变动（含售价与退款影响）
    ROUND(-(cur.cogs_rmb / cur.net_qty - pre.cogs_rmb / pre.net_qty), 4) AS d_unit_cogs,           -- 单位采购成本变动（成本升则利润减）
    ROUND(-(cur.headhaul_rmb / cur.net_qty - pre.headhaul_rmb / pre.net_qty), 4) AS d_unit_headhaul,
    ROUND(-(cur.referral_rmb / cur.net_qty - pre.referral_rmb / pre.net_qty), 4) AS d_unit_referral,
    ROUND(-(cur.fba_fee_rmb / cur.net_qty - pre.fba_fee_rmb / pre.net_qty), 4) AS d_unit_fba,
    ROUND(-(cur.ad_spend_rmb / cur.net_qty - pre.ad_spend_rmb / pre.net_qty), 4) AS d_unit_ad,
    ROUND(-(cur.return_loss_rmb / cur.net_qty - pre.return_loss_rmb / pre.net_qty), 4) AS d_unit_return_loss,
    ROUND((cur.tax_rebate_rmb / cur.net_qty - pre.tax_rebate_rmb / pre.net_qty), 4) AS d_unit_rebate,
    ROUND(cur.margin_profit_rmb / cur.net_qty, 4) AS end_unit_margin           -- 本期单位边际利润（11月）
FROM t_sku_monthly_pnl cur
JOIN t_sku_monthly_pnl pre ON pre.sku_id = cur.sku_id
WHERE cur.month = '2026-11' AND pre.month = '2026-10'
ORDER BY (cur.margin_profit_rmb / cur.net_qty - pre.margin_profit_rmb / pre.net_qty) ASC;

-- @query: product_line_monthly
-- 第 5 段：产品线 × 月度 汇总表（供 Power BI 总览页使用）
SELECT month, product_line,
       SUM(net_qty) AS net_qty,
       SUM(net_rev_rmb) AS net_rev_rmb,
       SUM(acct_gross_profit_rmb) AS acct_gross_profit_rmb,
       SUM(ad_spend_rmb) AS ad_spend_rmb,
       SUM(margin_profit_rmb) AS margin_profit_rmb,
       ROUND(SUM(margin_profit_rmb) / SUM(net_rev_rmb), 4) AS margin_rate
FROM t_sku_monthly_pnl
GROUP BY month, product_line
ORDER BY month, product_line;
