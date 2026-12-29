"""Offline ceiling for the fixed pack/route. Never import from training or inference."""
import csv
from pathlib import Path
from ai.common import FixedAgent
from ai.evaluate import play, summarize
from ai.splits import SPLITS

def main(out):
    best, safe, immediate = [], [], []
    records=[]
    for seed in SPLITS['validation']:
        # Each successful mine consumes at least two food. At 40 initial food
        # with no purchases, the 20th attempt is an absolute upper limit.
        options=[]
        for n in range(21):
            result=play(FixedAgent(n),seed,True)
            options.append(result)
            if not result['reached_mine']:
                break
        immediate.append(options[0])
        selected=max(options,key=lambda x:x['score'])
        best.append(selected)
        safe.append(min(options,key=lambda x:x['end']=='给养耗尽'))
        records.append([seed,options[0]['reached_mine'],options[0]['score'],selected['score'],options.index(selected),len(options)])
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    with (out/'ceiling.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['seed','reached_mine','immediate_score','max_score','best_mine_limit','evaluated_limits'])
        w.writerows(records)
    print('immediate',summarize(immediate))
    print('ceiling',summarize(best))
    print('minimum deaths',sum(g['end']=='给养耗尽' for g in safe))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
