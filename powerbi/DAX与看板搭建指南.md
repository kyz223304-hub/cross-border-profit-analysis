# Power BI Desktop 看板搭建与 DAX 速查指南

## 一、导入数据（10 分钟）

1. 打开 **Power BI Desktop**（微软官方免费版）→「获取数据」→「文本/CSV」。
2. 依次导入 `data/output/` 下的 5 个文件（CSV 已存为 `utf-8-sig` 带 BOM，一般自动识别中文；若乱码，在预览窗口左下角把“文件原始格式”选为 **65001: Unicode (UTF-8)**）：
   - `sku_monthly_pnl`（月度损益明细，144 行）
   - `sku_profit_tiers`（SKU 分层，24 行）
   - `anomaly_list`（异常清单，27 行）
   - `factor_bridge_long`（瀑布图专用因素长表，240 行）
   - `rolling_forecast`（三情景滚动预测，216 行）
3. 导入后检查字段类型：`month` / `forecast_month` 设为文本；金额、比率列设为十进制数；`*_qty` 设为整数；`headhaul_fill_flag` 设为整数。

## 二、表关系（模型视图）

只建一条核心关系即可，简单且不会出循环引用：

- 新建维度表「SKU维表」：建模 → 新建表 → 输入 DAX：
  `SKU维表 = DISTINCT('sku_monthly_pnl'[sku_id])` 不够用（缺产品线字段），推荐改用 Power BI 里「输入数据」或直接从 `dim_sku.csv`（在 `data/raw/dim_sku.csv`）导入！**最简单做法：再导入一次 `data/raw/dim_sku.csv` 作为 `dim_sku` 维表。**
- 建立一对多关系：`dim_sku[sku_id]`（一端）→ 分别关联以下表的 `sku_id`（多端）：
  - `sku_monthly_pnl[sku_id]`
  - `sku_profit_tiers[sku_id]`
  - `anomaly_list[sku_id]`
  - `factor_bridge_long[sku_id]`
  - `rolling_forecast[sku_id]`
- 这样只需在页面放一个来自 `dim_sku[product_line]` 的切片器，就能联动筛选所有页面的产品线。

## 三、可直接复制的核心 DAX 度量值

在 `sku_monthly_pnl` 表上右键「新建度量值」，逐个粘贴（输入名字后按等号粘贴公式）：

```DAX
净销售收入 = SUM('sku_monthly_pnl'[net_rev_rmb])

边际利润 = SUM('sku_monthly_pnl'[margin_profit_rmb])

边际利润率 = DIVIDE([边际利润], [净销售收入])

会计毛利率 = DIVIDE(SUM('sku_monthly_pnl'[acct_gross_profit_rmb]), [净销售收入])

广告费率 = DIVIDE(SUM('sku_monthly_pnl'[ad_spend_rmb]), [净销售收入])

退货率 = DIVIDE(SUM('sku_monthly_pnl'[return_qty]), SUM('sku_monthly_pnl'[gross_qty]))

净销量 = SUM('sku_monthly_pnl'[net_qty])

-- 最新月边际利润（不设月份筛选器时自动取最大月份）
最新月边际利润 =
VAR m = MAX('sku_monthly_pnl'[month])
RETURN CALCULATE([边际利润], FILTER(ALL('sku_monthly_pnl'[month]), 'sku_monthly_pnl'[month] = m))

-- 上月边际利润
上月边际利润 =
VAR m = MAX('sku_monthly_pnl'[month])
VAR prev_m = FORMAT(EDATE(DATEVALUE(m & "-01"), -1), "yyyy-MM")
RETURN CALCULATE([边际利润], FILTER(ALL('sku_monthly_pnl'), 'sku_monthly_pnl'[month] = prev_m))

边际利润环比差额 = [最新月边际利润] - [上月边际利润]
```

在 `rolling_forecast` 表上新建：
```DAX
预测边际利润 = SUM('rolling_forecast'[pred_margin_profit_rmb])

预测净销售收入 = SUM('rolling_forecast'[pred_net_rev_rmb])

预测边际利润率 = DIVIDE([预测边际利润], [预测净销售收入])
```

## 四、4 页看板布局与视觉对象选择

### 第 1 页：经营总览（Overview）
- 顶部标题：`跨境电商单品利润归因看板｜模拟练习数据（2026.06–2026.11）`（**一定在页面显著位置标注“模拟数据”**，体现职业诚信）。
- 顶部 4 张卡片图（KPI Card）：`净销售收入`、`边际利润`、`边际利润率`、`广告费率`（记得把格式改为千分位和百分比）。
- 左侧折线/簇状柱形组合图：X 轴 = `month`，柱 = `净销售收入`，线 = `边际利润率`（看 10 月旺季“增收不增利”现象）。
- 右上堆积柱形图：X 轴 = `month`，Y 轴 = `边际利润`，图例 = `product_line`。
- 下方矩阵表（Matrix）：行 = `product_line`，列 = `month`，值 = `边际利润率`（条件格式背景色渐变）。

### 第 2 页：SKU 盈利分层（Portfolio）
- 四象限散点图：X 轴 = `净销售收入`（或净销量），Y 轴 = `边际利润率`，图例 = `sku_profit_tiers[profit_tier]`（注意：若按表关联，散点图“值/详细信息”放 `dim_sku[sku_id]`，X/Y 用度量值），分析 → 添加恒线 Y = `0`（盈亏平衡线）与 X = 中位数参考线。
- 帕累托柱形折线图：X 轴 = `sku_id`，Y 轴 = `边际利润`，线 = `边际利润` 的快速度量值“累计总额百分比”（或直接用分层表看累计占比）。
- 右侧表格：字段 `sku_id`、`product_line`、`profit_tier`、`margin_rate_3m`、`margin_profit_3m`（来自 `sku_profit_tiers`），对 `margin_profit_3m` 设数据条格式，亏损显示红色。

### 第 3 页：单位成本归因瀑布图（Waterfall）
- **视觉对象选「瀑布图 (Waterfall)」**，数据源选 `factor_bridge_long`：
  - 类别（Category）= `factor_name`，并拖入 `sort_order` 后在右上角「…」→ 排序轴 → 按 `sort_order` 升序（**不按 sort_order 排序瀑布图会乱序**）。
  - 值（Values）= `value_rmb`（字段名“求和”）。
- 添加切片器：`sku_id`（单选，默认选 `SKU003`），以及可选 `product_line` 筛选器。
- 把 `10月单位边际利润` 和 `11月单位边际利润` 两根柱子设为“总计”柱：在格式 → 数据颜色里单独点选设置颜色，或在 Power BI 瀑布图中通过把起点终点放小计逻辑（如觉得麻烦，保留默认颜色、把负向因素设为红色即可，重点是能看清各因素正负贡献）。
- 旁边配一个文本框写**解读结论**：默认 SQL 桥接的是 `2026-11` vs `2026-10`（例如 SKU003 单位边际利润从 -8.42 元进一步恶化到 -14.78 元，其中单位投流费用增加拉低利润 3.33 元）。想看广告费跳涨最明显的那一个月，可在 `sql/02_sql_analysis.sql` 第 4 段末尾把月份条件改为 `cur.month = '2026-10' AND pre.month = '2026-09'`，然后依次运行 `python scripts/03_run_sql.py` 和 `python scripts/05_make_bridge_long.py` 刷新结果与长表 CSV，最后回 Power BI 点「刷新」——此时 SKU003 单位边际利润从 31.58 元跌到 -8.42 元（变动 -40.00 元），仅「单位投流费用变动」一项就拖累 -41.10 元，瀑布图说服力极强。

### 第 4 页：异常监控与滚动预测（Anomaly & Forecast）
- 上半部分：表格放 `anomaly_list` 的 `month`、`sku_id`、`product_line`、`rule_code`、`metric_value`、`threshold_desc`、`suggested_action`；用「规则代码」做切片器方便筛选 R1~R5；按 `metric_value` 设条件格式标红。
- 下半部分折线图：数据源用 `rolling_forecast`（X 轴 = `forecast_month`，Y 轴 = `预测边际利润`，图例 = `scenario`），再单独放一张卡片展示基准情景 3 个月预测总边际利润（约 70.4 万元）。
- 页脚加文本框写明预测假设与局限：基于近 3 个月移动加权与固定季节系数的情景测算，未建模突发断货、价格战等外生冲击。

## 五、成果保存与分享

- 保存 `.pbix` 到项目根目录的 `powerbi/` 文件夹。
- 「文件 → 导出 → PDF」导出 4 页看板为 `PowerBI看板报告.pdf`（**注意：4 页都导出前，确认没有某页被异常筛选器过滤成空白**）。
- 同时截图 4 张清晰 PNG 放入 GitHub 的 `images/` 文件夹，在 README 中展示。简历链接直接指向 **GitHub 仓库链接**（README 里能看到截图、SQL、报告）或 PDF 预览链接，比 Power BI Service 个人试用账号链接更稳定（Power BI 个人账号通常无法直接分享“公开链接”给他人免登录查看，需「发布到 Web」且企业邮箱账号权限常受限）。
