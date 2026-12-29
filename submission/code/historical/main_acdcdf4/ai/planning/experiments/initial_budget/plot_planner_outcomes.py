"""Plot planning-strategy score and mining days from the paired replay."""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT = HERE / 'planner_score_mining_days.csv'
OUTPUT = HERE / 'planner_score_mining_days.svg'


def main():
    with INPUT.open(encoding='utf-8', newline='') as file:
        rows = list(csv.DictReader(file))
    if [int(r['budget']) for r in rows] != list(range(1000, 2001, 25)):
        raise ValueError('Expected the complete 25-yuan budget grid')
    left, width, right = 110, 1010, 1120
    x = lambda value: left + (value - 1000) / 1000 * width
    score_y = lambda value: 150 + (10000 - value) / 20000 * 240
    days_y = lambda value: 468 + (4 - value) / 4 * 240
    if any(not 0 <= float(r['mean_mining_days']) <= 4 for r in rows):
        raise ValueError('Mining-day axis needs adjustment')
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="820" viewBox="0 0 1200 820" role="img" aria-labelledby="title desc">',
        '<title id="title">规划策略：初始资金、平均得分与采金天数</title>',
        '<desc id="desc">1000 至 2000 元，每隔 25 元，规划策略的 100 局平均最终得分和平均采金天数。未到金山的对局以零天计入。</desc>',
        '<rect width="1200" height="820" fill="#fff"/>',
        '<g font-family="Arial, Hiragino Sans GB, sans-serif" fill="#25352f">',
        '<text x="110" y="53" font-size="27" font-weight="700">规划策略的得分与采金天数</text>',
        '<text x="110" y="84" font-size="16" fill="#56675f">每组 100 局 · 每隔 25 元 · 采金天数按全部对局平均，未到矿记为 0</text>',
        '<text x="110" y="108" font-size="15" fill="#56675f">无负重及食物、水数量上限 · 帐篷、指南针必买 · 不使用绿洲或村庄补给</text>',
        '<text x="110" y="137" font-size="17" font-weight="700" fill="#176b69">平均最终得分</text>',
        '<text x="110" y="454" font-size="17" font-weight="700" fill="#b36a19">平均采金天数</text>',
    ]
    for value in (-10000, -5000, 0, 5000, 10000):
        yy = score_y(value)
        elements.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="{"#a8b6ae" if value == 0 else "#e2e9e4"}"/>')
        elements.append(f'<text x="{left-12}" y="{yy+5:.1f}" text-anchor="end" font-size="14" fill="#56675f">{value:,}</text>')
    for value in range(0, 5):
        yy = days_y(value)
        elements.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="#e2e9e4"/>')
        elements.append(f'<text x="{left-12}" y="{yy+5:.1f}" text-anchor="end" font-size="14" fill="#56675f">{value}</text>')
    for budget in range(1000, 2001, 200):
        xx = x(budget)
        elements.append(f'<text x="{xx:.1f}" y="733" text-anchor="middle" font-size="15" fill="#56675f">{budget}</text>')
    for field, yfunc, color in [('mean_score', score_y, '#176b69'), ('mean_mining_days', days_y, '#b36a19')]:
        points = ' '.join(f"{x(int(r['budget'])):.1f},{yfunc(float(r[field])):.1f}" for r in rows)
        elements.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round"/>')
    elements.extend([
        '<text x="615" y="766" text-anchor="middle" font-size="17">初始资金（元）</text>',
        '<text x="110" y="799" font-size="14" fill="#56675f">采金一次耗时一天，未成功结算或随后死亡的采金也计入天数。</text>',
        '</g></svg>',
    ])
    OUTPUT.write_text('\n'.join(elements), encoding='utf-8')
    print(OUTPUT)


if __name__ == '__main__':
    main()
