"""用月度损益生成 README 的利润变动图，并测算广告费率上限。"""
from html import escape
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
START, END = "2026-09", "2026-11"
TARGET_AD_RATE = 0.18  # 静态测试，保持净销售收入和其余成本不变


def review(pnl):
    start, end = [pnl[pnl.month == m].set_index("sku_id") for m in (START, END)]
    diff = end.margin_profit_rmb - start.margin_profit_rmb
    if diff.isna().any() or len(diff) < 5 or not diff.index.is_unique:
        raise ValueError("请检查两期 SKU 是否齐全且唯一")
    worst = diff.nsmallest(4)
    rest = diff.drop(worst.index)
    changes = [(f"其余 {len(rest)} 款", rest.sum()), *worst.items(), ("合计变动", diff.sum())]

    revenue = [t.net_rev_rmb.sum() for t in (start, end)]
    profit = [t.margin_profit_rmb.sum() for t in (start, end)]
    rates = [p / r for p, r in zip(profit, revenue)]
    kpis = [
        ("净销售收入", f"{revenue[1]/10000:.2f} 万", f"{revenue[1]/revenue[0]-1:+.2%}"),
        ("边际利润", f"{profit[1]/10000:.2f} 万", f"{profit[1]/profit[0]-1:+.2%}"),
        ("边际利润率", f"{rates[1]:.2%}", f"{100*(rates[1]-rates[0]):+.2f} 个百分点"),
    ]
    # R2 规则按损益表中已保留四位小数的广告费率筛选。
    ads = end[(end.ad_rate > 0.25) & (end.margin_profit_rmb / end.net_rev_rmb < 0.05)]
    before_ads = ads.margin_profit_rmb + ads.ad_spend_rmb
    print(f"{END} 广告费率敏感性（其他条件不变，金额单位为元）")
    for sku, row in ads.iterrows():
        limit = before_ads[sku] / row.net_rev_rmb
        test = before_ads[sku] - row.net_rev_rmb * TARGET_AD_RATE
        print(f"{sku}  保本费率 {limit:.2%}  费率降至 {TARGET_AD_RATE:.0%} 后边际利润 {test:,.0f}")
    return kpis, changes


def waterfall(kpis, changes):
    """正负变动从上一个累计值开始，合计柱从零开始。"""
    ink, muted, green, red = "#153049", "#50687b", "#087767", "#bd482c"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="552" viewBox="0 0 1120 552" role="img">',
        f'<title>边际利润变化 · {END} 对比 {START}</title>',
        '<rect width="1120" height="552" rx="18" fill="#f5f8fa"/>',
        '<g font-family="Arial, Microsoft YaHei, Noto Sans CJK SC, sans-serif">',
    ]

    def label(x, y, value, size=19, color=ink, weight=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
                   f'fill="{color}" text-anchor="{anchor}">{escape(value)}</text>')

    def line(x1, y1, x2, y2, color="#cddae1", dash="none"):
        svg.append(f'<line x1="{x1}" y1="{y1:.1f}" x2="{x2}" y2="{y2:.1f}" '
                   f'stroke="{color}" stroke-width="1.5" stroke-dasharray="{dash}"/>')

    label(42, 43, f"{END}   /   对比 {START}", 19, muted, 600)
    label(1078, 43, "亚马逊美国站  ·  模拟数据  ·  人民币", 18, muted, anchor="end")
    for x, (name, number, change) in zip([42, 410, 758], kpis):
        label(x, 90, name, 20, muted)
        label(x, 138, number, 38, ink, 700)
        label(x + (160 if name == "边际利润率" else 190), 135, change, 19,
              green if change.startswith("+") else red, 600)
    line(377, 75, 377, 142)
    line(726, 75, 726, 142)
    line(42, 171, 1078, 171)
    label(42, 214, "各款商品对边际利润变动的贡献", 25, ink, 700)
    label(1078, 214, "单位  /  元", 18, muted, anchor="end")

    levels = [0]
    for _, amount in changes[:-1]:
        levels.append(levels[-1] + amount)
    scale = 192 / (max(levels) - min(levels) or 1)
    zero = 282 + max(levels) * scale
    line(40, zero, 1080, zero, "#92a9b7")
    label(30, zero + 6, "0", 16, muted, anchor="middle")
    for i, (name, amount) in enumerate(changes):
        total = i == len(changes) - 1
        x = 125 + 174 * i
        top = zero - (0 if total else levels[i]) * scale
        bottom = top - amount * scale
        color = ink if total else (green if amount >= 0 else red)
        if not total:
            line(x + 58, bottom, x + 116, bottom, "#8da4b3", "5 4")
        svg.append(f'<rect x="{x-58}" y="{min(top,bottom):.1f}" width="116" '
                   f'height="{abs(top-bottom):.1f}" rx="3" fill="{color}"/>')
        label(x, min(top, bottom) - 13, f"{amount:+,.2f}", 20, color, 700, "middle")
        label(x, 522, name, 20, ink, 600, "middle")
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    data = pd.read_csv(ROOT / "data/output/sku_monthly_pnl.csv")
    image = ROOT / "docs/images/profit-change.svg"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_text(waterfall(*review(data)), encoding="utf-8")
