# Cross-border e-commerce profitability

[中文首页](../README.md) · [Monthly SKU results](../data/output/sku_monthly_pnl.csv) · [SQL](../sql/02_sql_analysis.sql) · [Forecast](../scripts/04_rolling_forecast.py)

**Why did profit fall when sales grew?** In this simulated Amazon US case, November net revenue was 19.06% higher than in September 2026, yet contribution profit fell 2.74%. Four SKUs lost a combined CNY 59,472.00 in contribution compared with September. The other 20 gained CNY 52,467.30 in aggregate, leaving a CNY 7,004.70 shortfall.

![Change in contribution profit by SKU, November versus September 2026, in CNY](images/profit-change.svg)

## Decisions to test

- **Investigate returns first on SKU015.** Its unit return rate rose from 8.63% to 36.30%. This SKU alone accounted for CNY 25,490.08 of the decline. Check return reasons and batch quality before attributing the increase to a particular cause.
- **Set ad budgets by SKU.** At November sales and other costs, break-even ad spend was 27.52% of net revenue for SKU003 and 6.72% for SKU004. At an 18% spend ratio, their estimated contributions would be +CNY 6,873 and −CNY 2,954. A controlled test should measure the sales response to lower bids.
- **Separate a monthly loss from a persistent one.** Four SKUs lost money in November, but only SKU004 and SKU018 were negative over September–November combined. Both also show losses in the December base case.

## Method and scope

The sample covers 53,634 synthetic order lines across 24 SKUs and three product lines from June through November 2026. SQLite aggregates orders, returns and inbound freight to one row per SKU per month before joining. Contribution profit deducts purchase costs, inbound freight, commissions, fulfillment fees, advertising and return losses from net revenue, then adds a modeled export rebate. Corporate fixed costs are excluded.

The [three scenarios](../data/output/rolling_forecast.csv) use a common September–November history and fixed seasonality. December 2026 through February 2027 contribution totals are CNY 439,662.68 (downside), 704,323.06 (base) and 936,300.41 (upside). These scenarios illustrate sensitivity to assumptions. All data and business outcomes are simulated.

## Reproduce the analysis

From the repository root, in a Python 3.12 virtual environment, run the following commands.

```sh
python -m pip install -r requirements.txt
python scripts/verify.py
```

The check rebuilds the case in a temporary directory, checks the 12 bundled SQLite tables, all 14 CSVs and the chart, and checks financial identities, table keys and scenario coverage. The [Power BI guide](../powerbi/DAX与看板搭建指南.md) contains modeling instructions and DAX in Chinese. No PBIX file is included.
