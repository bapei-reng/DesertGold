"""Read-only verification of recorded games. Optionally replay a prefix with each finalist."""
import argparse,csv,math
from pathlib import Path
from statistics import mean
from importlib import import_module
root=Path(__file__).resolve().parent
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def check(split,limit):
    data=root/'runs/score-search'
    seeds=[int(r['seed']) for r in rows(data/(split+'-scenario-seeds.csv'))]
    ranking=rows(data/(split+'-ranking.csv'))
    assert len(set(seeds))==len(seeds)==dict(screen=700,confirm=3300)[split]
    if split=='confirm':
        assert seeds==[int(r['seed']) for r in rows(root/'ai/bellman_planning/confirm-seeds.csv')]
    if limit:
        race=import_module('runs.score-search.race')
    assert len(ranking)==dict(screen=12,confirm=9)[split]
    assert {r['candidate'] for r in ranking}=={p.stem for p in (data/split).glob('*.csv')}
    for ref in ranking:
        name=ref['candidate']
        games=rows(data/split/(name+'.csv'))
        assert [int(g['seed']) for g in games]==seeds
        scores=[int(g['score']) for g in games]
        vals=[mean(scores),mean(g['reached_mine']=='True' for g in games),
              mean(int(g['gold_returned'])>0 for g in games),mean(v==-10000 for v in scores)]
        for key,val in zip(('score','mine','gold','death'),vals):
            assert math.isclose(val,float(ref[key]),abs_tol=1e-10),(name,key,val,ref[key])
        if limit:
            from ai.evaluate import play
            if name in ('bellman-score','bellman-risk'):
                from ai.bellman_planning.policy import BellmanPolicy
                agent=BellmanPolicy(name)
            else:
                agent=race.make_policy(name)
            for old in games[:limit]:
                got=play(agent,int(old['seed']),open=True,rules='balanced')
                for key in ['seed','score','end','gold_returned','reached_mine','day']:
                    assert str(got[key])==old[key],(name,key,old[key],got[key],old['seed'])
        print(split,name,len(games),round(vals[0],2),'OK',flush=True)
    return set(seeds)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--replay',type=int,default=0,help='replay first N scenarios per finalist')
    p.add_argument('--validation',action='store_true',help='also check the five balanced Trail validation runs')
    args=p.parse_args()
    n=args.replay
    if not 0<=n<=3300 or not __debug__:p.error('Use Python without -O and 0 to 3300 scenarios.')
    screen=check('screen',0)
    confirm=check('confirm',n)
    assert not screen.intersection(confirm)
    if args.validation:
        from ai.reinforcement.trail import Trail
        from ai.evaluate import play
        data=root/'results/approximate_q/balanced-1100'
        checks={f'trail-1221/flex{i}/best.json':f'retest/trail-{i}-validation-balanced-aligned.csv' for i in (17,29,43)}
        for name,result in [('best','dev_selected'),('final','final_update')]:
            checks[f'economy-retest/warm-1100-43/{name}.json']=f'warm-start/validation-{result}.csv'
        for model,path in checks.items():
            agent=Trail(root/'runs'/model,rules='balanced')
            records=rows(data/path)
            assert len(records)==1000
            for old in records:
                got=play(agent,int(old['seed']),open=True,rules='balanced')
                for key in ('score','end','reached_mine','gold_returned','day'):
                    assert str(got[key])==old[key],(model,key,old['seed'])
            print('validated',model,flush=True)
    print('All recorded metrics agree. Replayed',n,'games per finalist.')
