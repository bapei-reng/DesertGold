"""Report ranks under the original game score and breakdowns by public map features."""
from pathlib import Path
from collections import Counter
from statistics import mean
import csv
import json

import numpy as np

ROOT=Path(__file__).resolve().parent


def read(path):
    rows={}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            seed=int(row["seed"])
            assert seed not in rows
            score=int(row["score"])
            outcome=row["end"]
            assert score==-10000 if outcome=="给养耗尽" else score==0 if outcome=="超时未结算" else score>=0
            rows[seed]=dict(score=score,mine=row["reached_mine"]=="True",
                            gold=int(row["gold_returned"]),death=outcome=="给养耗尽",
                            route_oases=int(row["route_oases"]),oases=int(row["oases"]),
                            hot=float(row["hot"]),storm=float(row["storm"]),
                            timeout=outcome=="超时未结算")
    return rows


def stats(rows):
    return dict(n=len(rows),score=mean(r["score"] for r in rows),
                mine=mean(r["mine"] for r in rows),gold=mean(r["gold"]>0 for r in rows),
                death=mean(r["death"] for r in rows),timeout=mean(r["timeout"] for r in rows),
                p10=float(np.percentile([r["score"] for r in rows],10)))


def aggregate(split):
    table={f.stem:read(f) for f in (ROOT/split).glob("*.csv")}
    first=next(iter(table.values()))
    assert all(t.keys()==first.keys() for t in table.values())
    assert len(first)==(700 if split=="screen" else 3300)
    assert all(all(t[i]["route_oases"]==first[i]["route_oases"] and
                   t[i]["hot"]==first[i]["hot"] for i in first) for t in table.values())
    keys=sorted(first)
    overall={name:stats(list(t.values())) for name,t in table.items()}
    rank=sorted(overall,key=lambda n:-overall[n]["score"])
    groups={
        "shortest_no_oasis":lambda r:r["route_oases"]==0,
        "shortest_one_oasis":lambda r:r["route_oases"]==1,
        "shortest_multiple_oases":lambda r:r["route_oases"]>=2,
        "hot_weather":lambda r:r["hot"]>=.40,
        "storm_weather":lambda r:r["storm"]>=.40,
    }
    strata={}
    for g,select in groups.items():
        ids=[i for i in keys if select(first[i])]
        if ids:
            strata[g]={name:stats([t[i] for i in ids]) for name,t in table.items()}
    deltas={}
    for name in rank[1:]:
        x=np.array([table[rank[0]][i]["score"]-table[name][i]["score"] for i in keys])
        rng=np.random.default_rng(17)
        sample=np.concatenate([x[rng.integers(0,len(x),(100,len(x)))].mean(1) for _ in range(100)])
        deltas[name]=dict(score=float(x.mean()),interval=np.percentile(sample,[2.5,97.5]).tolist(),
                          wins=int((x>0).sum()),ties=int((x==0).sum()),losses=int((x<0).sum()))
    return dict(rank=rank,overall=overall,strata=strata,delta_from_top=deltas)


if __name__=="__main__":
    import sys
    dest=ROOT/"recomputed"
    dest.mkdir(exist_ok=True)
    for split in sys.argv[1:]:
        if split not in ("confirm","screen"): raise ValueError(split)
        result=aggregate(split)
        (dest/(split+"-summary.json")).write_text(json.dumps(result,indent=2)+"\n")
        with (dest/(split+"-ranking.csv")).open("w",newline="",encoding="utf-8-sig") as f:
            rows=[dict(candidate=n,**result["overall"][n]) for n in result["rank"]]
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        for n in result["rank"]:
            print(split,n,result["overall"][n])
