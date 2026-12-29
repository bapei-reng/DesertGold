"""Candidate evaluation under one rule set on disjoint external scenario samples."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import argparse
import csv
import ctypes as c
import json
import random
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from ai.common import route
from ai.env import DesertGoldEnv
from ai.evaluate import make_agent, play
from ai.reinforcement import summit
from ai.reinforcement.qlearning import LinearQ
from ai.reinforcement.supply import weather_rates

ROOT = Path(__file__).resolve().parent
REGISTRY = {
    "trail17": ("trail", "runs/trail-1221/flex17/best.json"),
    "trail29": ("trail", "runs/trail-1221/flex29/best.json"),
    "trail43": ("trail", "runs/trail-1221/flex43/best.json"),
    "warm20k": ("trail", "runs/economy-retest/warm-1100-43/best.json"),
    "warm80k": ("trail", "runs/economy-retest/warm-1100-43/final.json"),
    "supply17": ("a", "runs/tuning-1220/s-fast17/best.json"),
    "joint": ("joint", None), "planning-fixed": ("planning", None),
    "summit-adapted": ("summit", (4000,1700,22000,.95,False)),
    "bellman-score": ("summit", (0,0,0,1.,True)),
    "bellman-risk": ("summit", (0,0,7000,1.,True)),
    "bellman-tent-mix": ("summit", (2000,600,7000,.95,True)),
}


def build_native_source():
    source = summit.SOURCE.read_text(encoding="utf-8")
    patches = [
        ("900 - 400 * tent", "960 - 140 * tent", 2),
        ("400 * tent + 100 <= 950", "140 * tent + 40 <= 950", 1),
        ("int money = 900 - a->tent * 400 - f * 10 - w * 25;",
         "int money = 1040 - a->tent * 150 - f * 10 - w * 25;\n"
         "            if (f * 10 + w * 25 > 960 - a->tent * 140) break;", 1),
    ]
    for old,new,n in patches:
        assert source.count(old)==n
        source=source.replace(old,new)
    path=ROOT/"horizon_balanced.cpp"
    if not path.exists() or path.read_text(encoding="utf8") != source:
        path.write_text(source,encoding="utf8")
    with patch.object(summit,"SOURCE",path):
        summit.library.cache_clear()
        summit.library()
        summit.library.cache_clear()


class SummitBalanced(summit.Summit):
    def __init__(self, options):
        arrival,bonus,penalty,blend,combined=options
        with patch.object(summit,"SOURCE",ROOT/"horizon_balanced.cpp"):
            summit.library.cache_clear()
            model = LinearQ("supply") if blend == 1.0 else summit.DEFAULT
            super().__init__(model, budgets=(60,120,200,300,420))
            summit.library.cache_clear()
        self.options=dict(arrival=arrival,gold_bonus=bonus,extra_loss=penalty,detours=1)
        self.blend=blend
        self.combined=combined

    def prepare(self,s):
        assert s["rules"]=="balanced" and s["day"]==0 and s["money"]==1100
        codes={"rock":-1,"cliff":-1,"oasis":1,"pass":2,"village":3}
        args=((c.c_int*49)(*(codes.get(t,0) for t in s["map"])),
              (c.c_int*9)(*sum(s["matrix"],[])),*self.options.values())
        initial=s["initial"][0]
        out=(c.c_float*3)()
        best=None
        for tent in (1,0):
            self.lib.configure(self.plain,*args,tent)
            self.lib.configure(self.shop,*args,tent)
            for cost in (0,*self.budgets) if not tent or self.combined else (0,):
                if cost:
                    self.lib.reserve(self.shop,self.plain,cost)
                self.lib.pack(self.shop if cost else self.plain,initial,1,out)
                if best is None or out[2]>best[0]:
                    best=(out[2],tent,cost,int(out[0]),int(out[1]))
        _,tent,self.reserve,food,water=best
        self.lib.configure(self.plain,*args,tent)
        if self.reserve:
            self.lib.configure(self.shop,*args,tent)
            self.lib.reserve(self.shop,self.plain,self.reserve)
        self.plan=dict(food=food,water=water,compass=1,tent=tent)


@lru_cache(None)
def make_policy(name):
    kind, options=REGISTRY[name]
    if kind=="summit":
        return SummitBalanced(options)
    if kind in ("joint","planning"):
        if kind=="joint":
            from ai.planning.joint_agent import JointAgent
            return JointAgent()
        from ai.planning.agent import Agent
        return Agent()
    return make_agent(kind,Path(options),rules="balanced")


def batch(task):
    name,seeds=task
    policy=make_policy(name)
    games=[]
    env=DesertGoldEnv()
    for seed in seeds:
        state=env.reset(seed,open=True,rules="balanced")
        oases=state["map"].count("oasis")
        on_route=sum(state["map"][i]=="oasis" for i in route(state["map"]))
        hot,storm=weather_rates(tuple(map(tuple,state["matrix"])))
        moves=[]
        def track(_,before,action,after,*rest):
            if action["action"]=="move": moves.append(after["pos"])
        row=play(policy,seed,rules="balanced",observer=track)
        assert any(moves),(name,seed)
        games.append(dict(row,oases=oases,route_oases=on_route,hot=hot,storm=storm))
    return name,games


def scenarios():
    # Outside both teams' training, validation and agreed formal test ranges.
    ids=random.Random(514503).sample(range(3000000,8000000),4000)
    return {"screen":ids[:700],"confirm":ids[700:]}


def main(split,names,workers):
    if any(n.startswith(("summit","bellman")) for n in names):
        build_native_source()
    dest=ROOT/"rerun"/split
    dest.mkdir(parents=True,exist_ok=True)
    all_seeds=scenarios()[split]
    pending=[n for n in names if not (dest/f"{n}.csv").exists()]
    tasks=[(name,all_seeds[i:i+70]) for name in pending for i in range(0,len(all_seeds),70)]
    rows=defaultdict(list)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for name,batch_rows in pool.map(batch,tasks):
            rows[name].extend(batch_rows)
            if len(rows[name])==len(all_seeds):
                with (dest/f"{name}.csv").open("x",newline="",encoding="utf-8-sig") as f:
                    w=csv.DictWriter(f,fieldnames=rows[name][0])
                    w.writeheader()
                    w.writerows(rows[name])
                print(name,len(rows[name]),round(mean(g["score"] for g in rows[name]),3),
                      round(mean(g["score"]==-10000 for g in rows[name]),5),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("split",choices=("screen","confirm"))
    p.add_argument("candidates",nargs="+",choices=tuple(REGISTRY))
    p.add_argument("--workers",type=int,default=6)
    a=p.parse_args()
    main(a.split,a.candidates,a.workers)
