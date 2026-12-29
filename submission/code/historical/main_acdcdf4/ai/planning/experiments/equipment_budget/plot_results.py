"""Plot mean score and gold-return rate for the equipment budget experiment."""
import csv
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'train_100seeds.csv'
DEST = HERE / 'equipment_budget_results.svg'
COLORS = {'none': ('无装备', '#7652a1'), 'tent': ('仅帐篷', '#c47725'),
          'compass': ('仅指南针', '#4578a3'), 'both': ('帐篷和指南针', '#13766c')}


def main():
    with SOURCE.open(encoding='utf-8', newline='') as file:
        rows = list(csv.DictReader(file))
    data = {key: sorted((r for r in rows if r['equipment'] == key),
                        key=lambda r: int(r['budget'])) for key in COLORS}
    for key, records in data.items():
        if [int(r['budget']) for r in records] != list(range(1000, 2001, 25)):
            raise ValueError('unexpected budget grid: ' + key)
    ymax = max(5000, math.ceil(max(float(r['mean_score']) for r in rows) / 5000) * 5000)
    left, width = 120, 1000
    x = lambda amount: left + (amount - 1000) / 1000 * width
    ys = lambda value: 160 + (ymax - value) / (ymax + 10000) * 250
    yr = lambda value: 500 + (100 - value) / 100 * 250
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="850" viewBox="0 0 1200 850" role="img" aria-labelledby="title desc">',
           '<title id="title">不同装备选择下的资金与收益</title>',
           '<desc id="desc">比较初始资金从 1000 到 2000 元时，四种装备组合的平均最终分数和带金结算率。每组 100 局。</desc>',
           '<rect width="1200" height="850" fill="#fff"/>',
           '<g font-family="Arial, Hiragino Sans GB, sans-serif" fill="#25352f">',
           '<text x="120" y="47" font-size="27" font-weight="700">装备选择与初始资金</text>',
           '<text x="120" y="77" font-size="16" fill="#56675f">每组 100 局 · 资金间隔 25 元 · 天气模拟规划策略</text>',
           '<text x="120" y="102" font-size="15" fill="#56675f">无负重、食物或水数量上限 · 食物与水等份购买 · 无途中补给</text>',
           '<text x="120" y="147" font-size="17" font-weight="700">平均最终得分</text>',
           '<text x="120" y="483" font-size="17" font-weight="700">带金结算率</text>']
    for score in range(-10000, ymax + 1, 5000):
        y = ys(score)
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+width}" y2="{y:.1f}" stroke="{"#a8b6ae" if score == 0 else "#e2e9e4"}"/>')
        svg.append(f'<text x="{left-14}" y="{y+5:.1f}" text-anchor="end" font-size="14" fill="#56675f">{score:,}</text>')
    for percent in (0, 25, 50, 75, 100):
        y = yr(percent)
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+width}" y2="{y:.1f}" stroke="#e2e9e4"/>')
        svg.append(f'<text x="{left-14}" y="{y+5:.1f}" text-anchor="end" font-size="14" fill="#56675f">{percent}%</text>')
    for amount in range(1000, 2001, 200):
        svg.append(f'<text x="{x(amount):.1f}" y="774" text-anchor="middle" font-size="14" fill="#56675f">{amount}</text>')
    for i, (key, (label, color)) in enumerate(COLORS.items()):
        cx = 120 + i * 230
        svg.append(f'<line x1="{cx}" y1="125" x2="{cx+25}" y2="125" stroke="{color}" stroke-width="3.5"/>')
        svg.append(f'<text x="{cx+32}" y="130" font-size="15">{label}</text>')
        for field, yfn in [('mean_score', ys), ('gold_settled', yr)]:
            points = ' '.join(f"{x(int(r['budget'])):.1f},{yfn(float(r[field]) * (100 / int(r['episodes'])) if field == 'gold_settled' else float(r[field])):.1f}" for r in data[key])
            svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    svg.extend(['<text x="620" y="807" text-anchor="middle" font-size="17">初始资金（元）</text>',
                '<text x="120" y="834" font-size="13" fill="#56675f">平均分包含剩余现金；未到矿或死亡的局计入全部统计。</text>',
                '</g></svg>'])
    DEST.write_text('\n'.join(svg), encoding='utf-8')
    print(DEST)


if __name__ == '__main__':
    main()
