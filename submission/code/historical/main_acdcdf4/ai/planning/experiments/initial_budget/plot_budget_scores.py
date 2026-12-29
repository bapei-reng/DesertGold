"""Create a standalone SVG line chart from the budget experiment summary."""
import csv
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'unlimited_supplies_budget_100seeds.csv'
OUTPUT = HERE / 'initial_budget_mean_score.svg'


def main():
    with SOURCE.open(encoding='utf-8', newline='') as file:
        rows = list(csv.DictReader(file))
    series = {
        'planner': ('规划策略', '#176b69'),
        'fixed1': ('固定采 1 次', '#c87820'),
        'fixed3': ('固定采 3 次', '#a24355'),
    }
    for name in series:
        points = [r for r in rows if r['strategy'] == name]
        if len(points) != 41 or [int(r['budget']) for r in points] != list(range(1000, 2001, 25)):
            raise ValueError(f'Unexpected budget grid for {name}')

    left, top, width, height = 110, 175, 1020, 430
    x = lambda budget: left + (budget - 1000) / 1000 * width
    y = lambda score: top + (10000 - score) / 20000 * height
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="730" viewBox="0 0 1200 730" role="img" aria-labelledby="title desc">',
        '<title id="title">初始资金与平均最终得分</title>',
        '<desc id="desc">1000 到 2000 元，每隔 25 元，比较规划、固定采一次和固定采三次三种策略。每个点包含相同的 100 个游戏种子。</desc>',
        '<rect width="1200" height="730" fill="#fff"/>',
        '<g font-family="Arial, Hiragino Sans GB, sans-serif" fill="#25352f">',
        '<text x="110" y="61" font-size="28" font-weight="700">初始资金与平均最终得分</text>',
        '<text x="110" y="93" font-size="17" fill="#56675f">每组 100 局 · 资金每次增加 25 元 · 无负重及食物、水数量上限</text>',
        '<text x="110" y="117" font-size="16" fill="#56675f">帐篷和指南针必买 · 食物与水等份 · 不使用绿洲或村庄补给</text>',
    ]
    for score in (-10000, -5000, 0, 5000, 10000):
        cy = y(score)
        stroke = '#a8b6ae' if score == 0 else '#e2e9e4'
        svg.append(f'<line x1="{left}" y1="{cy:.1f}" x2="{left + width}" y2="{cy:.1f}" stroke="{stroke}"/>')
        svg.append(f'<text x="{left - 14}" y="{cy + 5:.1f}" text-anchor="end" font-size="15" fill="#56675f">{score:,}</text>')
    for budget in range(1000, 2001, 200):
        cx = x(budget)
        svg.append(f'<line x1="{cx:.1f}" y1="{top}" x2="{cx:.1f}" y2="{top + height}" stroke="#eef1ee"/>')
        svg.append(f'<text x="{cx:.1f}" y="{top + height + 27}" text-anchor="middle" font-size="15" fill="#56675f">{budget}</text>')
    for name, (label, color) in series.items():
        points = sorted((int(r['budget']), float(r['mean_score'])) for r in rows if r['strategy'] == name)
        coords = ' '.join(f'{x(b):.1f},{y(s):.1f}' for b, s in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>')
    for i, (_, (label, color)) in enumerate(series.items()):
        lx = 110 + i * 230
        svg.append(f'<line x1="{lx}" y1="148" x2="{lx + 32}" y2="148" stroke="{color}" stroke-width="4"/>')
        svg.append(f'<text x="{lx + 42}" y="154" font-size="16">{label}</text>')
    svg.extend([
        f'<text x="{left + width / 2}" y="{top + height + 60}" text-anchor="middle" font-size="17">初始资金（元）</text>',
        f'<text transform="translate(25 {top + height / 2}) rotate(-90)" text-anchor="middle" font-size="17">平均最终得分</text>',
        '<text x="110" y="713" font-size="14" fill="#56675f">注：得分包含剩余现金；未到金山或死亡的对局也计入平均分。</text>',
        '</g></svg>',
    ])
    OUTPUT.write_text('\n'.join(svg), encoding='utf-8')
    print(OUTPUT)


if __name__ == '__main__':
    main()
