# Desert Gold | CS181 project code

We compare learned stopping and travel policies with planning under stochastic weather. The main experiment uses the balanced economy (¥1,100), a 35-day deadline, and a public weather transition matrix. The actual future weather sequence is unavailable to the agent.

## Run from this directory

Extract the entire archive to a writable directory. Use Python 3.10+ and a C++17 compiler named `g++` on PATH (MinGW-w64 on Windows). Tested with Python 3.12.4 and g++ 14.2. First use builds native libraries locally. No GPU, network, Python packages or Godot installation is needed for the commands below.

```sh
python -m ai.smoke
python verify.py
python -m ai.bellman_planning --seed 65010196
python verify.py --replay 3
python -m unittest discover -s ai/tests
```

The demo should reach camp on day 34 with 250 lb of gold and a score of 12,560 for both planners. This scenario is separate from the comparison samples. To play the game, import `project.godot` in Godot 4.5 and press F5. See GAME.md for the optional local client. The offline experiments are independent of the GUI.

## Verify results

- `python verify.py` checks seed identities, disjointness, mean score, mine visits, gold returns and deaths against every archived ranking. It reads 12 × 700 screening rows and 9 × 3,300 confirmation rows without running the agents.
- `python verify.py --replay 3` also runs each finalist on the first three confirmation scenarios and checks individual outcomes. Use `--replay 3300` for the full, much slower comparison. `python verify.py --validation` replays five 1,000-game balanced Trail validation runs.
- `python -m ai.bellman_planning --confirm --csv runs/review/paired.csv` runs both main policies on all confirmation seeds. Add `--limit 20` for a short check. Use a new output path each time.
- `python -m ai.evaluate --agent trail --rules balanced --model runs/trail-1221/flex43/best.json --split validation` evaluates the frozen Trail model. Expected mean 7,199.875 and 1.4% deaths. The general evaluator defaults to classic rules, so specify the economy.
- `python -m runs.score-search.analysis screen confirm` optionally recomputes the detailed statistics in runs/score-search/recomputed. Install NumPy for this command. Matplotlib is only needed for optional plots.

The score planner averaged 8,261.17 with 23 deaths. The risk planner averaged 8,234.40 with 16 deaths. Both were evaluated at −10,000 per death. Only the internal risk objective uses −17,000. The paired 95% interval for the mean difference includes zero. All rates use all games. A timeout scores zero. See runs/score-search/confirm-ranking.csv, confirm-summary.json and confirm/*.csv. These 3,300 scenarios are distinct from the earlier 500-game planning tests in results/planning and the 1,000-game validation sets.

## Training

Training is optional. The Bellman solver needs no weights. Fresh run names protect the packaged checkpoints.

```sh
python -m ai.reinforcement.trail_train --run runs/new43 --updates 120000 --games 500 --every 40000 --visit .35 --penalty 1.25 --epsilon .035 --seed 43 --lr .085
python -m runs.economy-retest.warm_train --run runs/new-balanced43
```

The first command trains from scratch on classic rules. The second starts from the included flex43/best.json, independently of the first command. It applies balanced prices and weights and trains for 80,000 additional updates. For a restart demonstration use `--stop-after 1` on a new run, then invoke the same module with `--run <same directory> --resume`. Original checkpoints contain historical source hashes. Do not resume historical training from a different code version.

## Where to look

| Topic | Files |
|---|---|
| Game logic and shared simulator | game.gd, main.gd, main.tscn, atlas.png, ai/env.py, ai/evaluate.py |
| Approximate Q-learning and features | ai/reinforcement, results/approximate_q, runs/trail-1221 |
| Classic exploration and tuning | runs/tuning-1220, runs/voyager-1220, runs/summit-1221 |
| Weather simulation and joint planning | ai/planning, especially experiments/balanced_mining and experiments/joint_free_supply |
| Final planning policies and assumptions | ai/bellman_planning/ALGORITHMS.md, policy.py, horizon_balanced.cpp |
| Paired comparison and replay | verify.py, runs/score-search/race.py, screen/, confirm/ |
| Earlier budget and terrain experiments | historical/main_acdcdf4/ai/planning, isolated from the current code |

The code snapshot is based on f995e54 with locally archived model files, experiment records and verification tools. The earlier main branch experiments are included for reference only. The comparison runner imports the packaged planner and writes new results under rerun/. The warm-start entry uses the current balanced Trail interface in place of historical C++ source substitutions. Earlier collaboration notes refer to private training folders and planned test sizes. Follow this README for the submitted snapshot. Full training logs, operating-system binaries and caches are omitted.
