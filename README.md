# 跨境电商利润分析｜旺季多卖了，为什么反而少赚了？

[English overview](docs/README.en.md) · [经营复盘与查询](docs/经营复盘.md) · [核心 SQL](sql/02_sql_analysis.sql) · [指标口径](docs/口径字典.md) · [Power BI 指南](powerbi/DAX与看板搭建指南.md)

2026 年 11 月与 9 月相比，净销售收入增长 **19.06%**，边际利润却下降 **2.74%**。在 24 款商品中，4 款商品的边际利润合计减少 59,472.00 元，抵消了其余 20 款合计增加的 52,467.30 元，最终少赚 **7,004.70 元**。

![11 月对比 9 月，净销售收入升至 180.45 万元，边际利润降至 24.85 万元，边际利润率下降 3.09 个百分点。SKU015 的利润降幅最大。](docs/images/profit-change.svg)

> 本案例使用 Python 生成的**模拟数据**，覆盖亚马逊美国站 2026 年 6–11 月的 53,634 条订单明细、3 条产品线和 24 个 SKU。金额均为人民币。边际利润扣除了模型内的变动费用，未分摊总部固定开支。图表由[复盘脚本](scripts/06_review.py)生成。

## 应该先处理哪几款商品？

| 商品 | 11 月较 9 月的边际利润变动 | 数据中的信号 | 建议先验证的动作 |
|---|---:|---|---|
| SKU015 | −25,490.08 元 | 件数退货率从 8.63% 升至 36.30% | 优先抽查退货批次，区分质量问题与商品描述偏差 |
| SKU003 | −17,362.65 元 | 广告费率从 9.96% 升至 36.30% | 分组下调广告出价，跟踪净销量和边际利润 |
| SKU018 | −11,499.98 元 | 件数退货率从 2.69% 升至 33.65% | 核查退货原因和可二次销售比例 |
| SKU004 | −5,119.29 元 | 6 个月持续亏损，11 月配送费占净收入 47.15% | 同时测算调价、组合装和配送方案 |

**两款高广告费商品能用同一条费率红线吗？** 假设 11 月净销售收入与其他成本不变，广告费率降至 18% 后，SKU003 的边际利润约为 **+6,873 元**，SKU004 仍约为 **−2,954 元**。两款的保本广告费率分别为 27.52% 和 6.72%。实际缩减投放可能影响销量，需先做小范围测试。[查看测算公式与 SQL](docs/经营复盘.md)

**单月亏损与近三个月累计亏损要分开看。** 11 月有 4 款亏损。按 9–11 月累计，[分层表](data/output/sku_profit_tiers.csv)中只有 SKU004 和 SKU018 亏损，8 款核心商品贡献了同期边际利润总额的 62.28%。

## 未来三个月的利润有多大波动空间？

以 9–11 月为观察期，预测 2026 年 12 月至 2027 年 2 月。表中金额为三个月合计，各情景互斥。

| 情景 | 销量系数 | 单位采购与头程成本系数 | 广告费率变化 | 净销售收入 | 边际利润 | 边际利润率 |
|---|---:|---:|---:|---:|---:|---:|
| 悲观 | 0.90 | 1.05 | +3 个百分点 | 434.30 万 | 43.97 万 | 10.12% |
| 基准 | 1.00 | 1.00 | 不变 | 482.55 万 | 70.43 万 | 14.60% |
| 乐观 | 1.05 | 0.97 | −3 个百分点 | 506.68 万 | 93.63 万 | 18.48% |

基准情景下，12 月预计仍亏损的两款商品是 SKU004 和 SKU018。模型共用一个历史窗口，另设月度季节系数，适合比较经营假设。现有数据尚不足以检验跨年预测精度。[参数与代码](scripts/04_rolling_forecast.py) · [预测明细](data/output/rolling_forecast.csv)

## 如何复现

**直接查数**　下载仓库后，用 DB Browser for SQLite 打开 [profit_project.db](data/profit_project.db)，在「执行 SQL」中运行[复盘查询](docs/经营复盘.md)。也可以直接查看 [SKU 月度损益表](data/output/sku_monthly_pnl.csv) 和 [27 条异常记录](data/output/anomaly_list.csv)。

**完整验证**　在项目根目录运行以下命令。示例使用 Windows PowerShell 和 Python 3.12，无需激活虚拟环境。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/verify.py
```

macOS 或 Linux 可用 `python3.12 -m venv .venv` 创建环境，之后将解释器路径换成 `.venv/bin/python`。验证程序在临时目录重建 SQLite 数据库，只读核对仓库中原数据库的 12 张表，检查 14 张 CSV、损益等式、单位利润桥接、预测覆盖和首页图表，不覆盖工作区文件。

<details>
<summary>修改数据或参数后，如何刷新本地结果？</summary>

以下步骤会写入项目目录。请先备份本地修改。使用现有原始数据时跳过第一步。若只调整预测参数，可单独运行 `scripts/04_rolling_forecast.py`。

```powershell
.\.venv\Scripts\python.exe scripts/01_generate_data.py
.\.venv\Scripts\python.exe scripts/03_run_sql.py
.\.venv\Scripts\python.exe scripts/04_rolling_forecast.py
.\.venv\Scripts\python.exe scripts/05_make_bridge_long.py
.\.venv\Scripts\python.exe scripts/06_review.py
```

[数据生成脚本](scripts/01_generate_data.py)固定随机种子为 42。[SQL 执行脚本](scripts/03_run_sql.py)导入 7 张源表，按月和 SKU 先聚合再关联，生成 5 张结果表并对账。[长表脚本](scripts/05_make_bridge_long.py)为 Power BI 转换单位利润桥接数据。修改分析期间时，需同步调整 SQL、预测、复盘和校验脚本中的案例月份，并更新文档数字。

</details>

## 项目文件

| 路径 | 内容 |
|---|---|
| [data/raw](data/raw) · [data/output](data/output) | 原始模拟数据和可直接分析的结果表 |
| [sql](sql) · [scripts](scripts) | SQLite 查询、Python 数据处理、情景测算与复现校验 |
| [docs](docs) | 经营复盘、指标口径、英文概览和图表 |
| [powerbi](powerbi) | 四页报表的建模说明与 DAX 示例，尚未提供 PBIX 或导出报告 |

项目使用 Codex 和 DeepSeek 辅助编写代码草稿、排查报错和整理文档。分析结果仅用于个人作品集展示。
