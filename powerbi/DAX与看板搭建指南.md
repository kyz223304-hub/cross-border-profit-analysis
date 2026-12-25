# Power BI 搭建指南｜从经营总览到单品决策

[返回首页](../README.md) · [指标口径](../docs/口径字典.md) · [复盘与查询](../docs/经营复盘.md)

本指南提供四页报表的建模方案、DAX 示例和核对值。当前仓库尚未包含 PBIX 文件。数据均为模拟数据，请在报表中标明分析期间、金额单位和模拟性质。

## 1. 导入与关联

在 Power BI Desktop 中从「文本/CSV」导入以下六个文件，表名保留文件名并去掉扩展名。编码使用 UTF-8。先在 Power Query 检查自动生成的类型转换步骤，确保月份是原始的 `yyyy-MM` 文本。

| 文件 | 行数 | 用途 |
|---|---:|---|
| [dim_sku](../data/raw/dim_sku.csv) | 24 | 产品线、SKU、工厂筛选 |
| [sku_monthly_pnl](../data/output/sku_monthly_pnl.csv) | 144 | 6–11 月损益 |
| [sku_profit_tiers](../data/output/sku_profit_tiers.csv) | 24 | 9–11 月固定窗口的盈利分层 |
| [factor_bridge_long](../data/output/factor_bridge_long.csv) | 240 | 10 月至 11 月的单位利润变动 |
| [anomaly_list](../data/output/anomaly_list.csv) | 27 | 规则命中记录 |
| [rolling_forecast](../data/output/rolling_forecast.csv) | 216 | 12 月至次年 2 月的情景测算 |

- 设 `month`、`forecast_month`、`sku_id` 为文本，数量、`sort_order` 和 `headhaul_fill_flag` 为整数，金额及比率为小数。比率如 0.1377 只需设置百分比格式。
- 从 `dim_sku[sku_id]` 向其余五张表的 `sku_id` 分别建立关系，配置为一对多、维表向明细表单向筛选。即使分层表目前每款只有一行，也可把它放在多端。删除自动识别出的明细表间关系。
- 产品线和 SKU 筛选统一使用 `dim_sku` 字段。只在需要的页面同步切片器。月度损益表的月份筛选限于总览页，分层、桥接与预测分别有自己的期间。

## 2. 经营总览

分别创建以下度量值。每次复制一条，先创建基础金额，再创建引用它的比率。上月计算只替换月份筛选，保留产品线和 SKU 条件。

```dax
净销售收入 = SUM('sku_monthly_pnl'[net_rev_rmb])

边际利润 = SUM('sku_monthly_pnl'[margin_profit_rmb])

边际利润率 = DIVIDE([边际利润], [净销售收入])

会计毛利率 = DIVIDE(SUM('sku_monthly_pnl'[acct_gross_profit_rmb]), [净销售收入])

广告费率 = DIVIDE(SUM('sku_monthly_pnl'[ad_spend_rmb]), [净销售收入])

退货率 = DIVIDE(SUM('sku_monthly_pnl'[return_qty]), SUM('sku_monthly_pnl'[gross_qty]))

净销量 = SUM('sku_monthly_pnl'[net_qty])

最新月边际利润 =
VAR LatestMonth = MAX('sku_monthly_pnl'[month])
RETURN
    IF(NOT ISBLANK(LatestMonth),
        CALCULATE([边际利润], 'sku_monthly_pnl'[month] = LatestMonth))

上月边际利润 =
VAR LatestMonth = MAX('sku_monthly_pnl'[month])
RETURN
    IF(NOT ISBLANK(LatestMonth),
        VAR MonthStart = DATE(VALUE(LEFT(LatestMonth, 4)), VALUE(RIGHT(LatestMonth, 2)), 1)
        VAR PrevMonth = FORMAT(EDATE(MonthStart, -1), "yyyy-MM")
        RETURN CALCULATE([边际利润], 'sku_monthly_pnl'[month] = PrevMonth))

边际利润环比差额 =
IF(NOT ISBLANK([上月边际利润]), [最新月边际利润] - [上月边际利润])
```

用组合图展示各月净收入和边际利润率，再用矩阵按产品线和月份列出利润率。卡片展示选定期间的收入、利润、利润率和广告费率。只选 11 月时，卡片应分别为 1,804,512.80 元、248,468.69 元、13.77% 和 11.64%。若只选家居收纳和 11 月，上月边际利润应为 59,033.73 元。

## 3. SKU 盈利分层

此页统一使用 `sku_profit_tiers` 中的三个月累计值。散点图以 `net_rev_3m` 为横轴，`margin_rate_3m` 为纵轴，`sku_id` 区分数据点，`profit_tier` 设置颜色。添加 0% 盈亏线和 10% 薄利线。在右侧表格按 `margin_profit_3m` 降序排列，负值单独标色。

```dax
三个月边际利润率 =
DIVIDE(SUM('sku_profit_tiers'[margin_profit_3m]), SUM('sku_profit_tiers'[net_rev_3m]))
```

全量应有 8 款 S、9 款 A、5 款 B 和 2 款 C。分层和累计贡献占比已由 SQL 在全体 SKU 范围内计算，筛选产品线后不会重新排名。汇总利润率用上述度量值，避免相加或平均单品利润率。

## 4. 单位利润瀑布图

1. 放置 `dim_sku[sku_id]` 单选切片器，先选 SKU003。金额单位为元 / 件。
2. 将 `factor_bridge_long[factor_name]` 设置为按列 `sort_order` 排序。用因素名称作类别，使用下方的「单位利润桥接值」作值，按类别升序显示。
3. **只对瀑布图设置视觉对象级筛选 `sort_order <= 9`**。保留基期和 8 项变动，让图表自动合计得出本期。第 10 行是本期结果，若再作为变动加入，将重复计算。
4. 在旁边用第 10 行的独立度量值核对本期。多选 SKU 时两个度量值均返回空白，避免直接相加不同商品的单位利润。

```dax
单位利润桥接值 =
IF(HASONEVALUE('dim_sku'[sku_id]), SUM('factor_bridge_long'[value_rmb]))

本期单位利润 =
CALCULATE([单位利润桥接值], 'factor_bridge_long'[sort_order] = 10)
```

SKU003 的单位边际利润从 10 月的 −8.42 元降到 11 月的 −14.78 元。其中广告费的单位变动贡献为 −3.33 元。桥接本身可能有微小舍入差异。

## 5. 异常监控与三情景预测

上半页放异常明细，按规则、月份、SKU 筛选。R1 为元，R2–R4 为比例，R5 为倍数。`metric_value` 设置为不汇总。下半页按 `forecast_month` 画折线，用 `scenario` 作为图例，使用「预测边际利润」作值。

```dax
预测边际利润 =
IF(HASONEVALUE('rolling_forecast'[scenario]), SUM('rolling_forecast'[pred_margin_profit_rmb]))

预测净销售收入 =
IF(HASONEVALUE('rolling_forecast'[scenario]), SUM('rolling_forecast'[pred_net_rev_rmb]))

预测边际利润率 = DIVIDE([预测边际利润], [预测净销售收入])

基准情景边际利润 =
CALCULATE([预测边际利润], 'rolling_forecast'[scenario] = "基准情景")
```

预测度量值只在当前上下文包含一个情景时显示金额，避免把互斥情景相加。固定基准卡片使用「基准情景边际利润」。当没有月份或 SKU 筛选时，该卡片应为 704,323.06 元。

保存 PBIX 或导出报告前，检查四页的筛选状态，确认文件路径与连接信息适合公开。需要展示截图时，建议保留可辨认的期间、单位和模拟数据标识。
