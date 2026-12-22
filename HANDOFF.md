# 交接说明（GPT/Codex → 当前会话）

更新时间：2026-12-22（当前会话续写）

## 1. 现在在哪干活

- 主仓库：`/Users/emmmmmaha/Desktop/ShanghaiTech/人工智能1/DesertGold`（`main`，提交 `acdcdf4`）。工作区里有旧的、未提交的 `ai/planning/` 改动，**不是**当前版本，别把两者混在一起。
- 实际工作目录（worktree）：`/Users/emmmmmaha/Desktop/ShanghaiTech/人工智能1/DesertGold-approx-q`
  - 分支：`codex/approx-q`
  - 最终测试冻结提交：`ca0c4cf Add balanced planning, free-supply extension, and formal final-test runner`（父提交 `c61cc8f` 是规则/实现基线）。冻结提交之后的 `ed38ac9` 包含结果导出清洗、正式结果和文档更新。
  - 相关改动：修改 `ai/planning/agent.py`、`ai/planning/weather.py`；新增 `HANDOFF.md`、`ai/planning/{README.md,dominance.py,joint.py,joint_agent.py,navigation.py,rules.py,value.py}`、`ai/planning/experiments/`（含固定主实验与自由扩展结果）、`ai/tests/test_{balanced_planner,dominance,final_records,joint_planning,planning_value,weather}.py`。
- GPT 会话记录（Codex 台账）：`~/.codex/sessions/2026/12/22/rollout-2026-12-22T12-37-39-019b4451-6f1e-7e40-89b9-8e5d26d3e0da.jsonl`；额度在 14:11 左右耗尽（401）。以后翻它的决定可以读这个文件。
- 详细实验记录与可复现命令：
  - 固定条件主实验：`ai/planning/experiments/balanced_mining/results/`
  - 自由采购扩展：`ai/planning/experiments/joint_free_supply/README.md` 与 `.../results/`
  - 公开结果模板与字段约定仍在 `results/planning/README.md`、`results/FIELDS.md`；正式最终测试结果已导出到 `results/planning/b-*-r17-open-test/`（manifest / episodes / episode_details / decisions / trajectories），见 `results/planning/README.md` 第 4 节。

## 2. 项目与分工（来自 `AI_COLLABORATION.md`）

- Godot 4.5 沙漠掘金。A（姜博文）管训练环境、评测、近似 Q；B 管 `ai/planning/` 的天气预测、返程规划、回归与诊断。
- 主实验固定条件：**40 食、20 水、1 指南针、无帐篷**（支出 1000、负重 1000）；固定公共最短路（耗时优先、平局多绿洲、再字典序，返程原路）；有补水即补满；**不去村庄购物、不等待**；回营立即结算；矿上只选 mine/return；对照组固定采 3 次；死亡 -10000，超时未结算 0，结算=剩余现金+当日金价×金重。
- **自由采购、自由行军、隐藏天气属于扩展实验，必须单列**，不能混进主实验数字。用户在 2026-12-22 已明确允许第 0 天 1100 金采购、村庄补给、绿洲补水。
- 种子：训练 0–999999（开发常用 0–99/0–499）；验证 1000000–1000999；测试 2000000–2004999（可先跑前 500）；演示 20261124；模型随机种子 17/29/43。
- 规则版本：`ai/env.py` 的 `rules="balanced"` 已存在（初始 1100；`BALANCED_WEIGHTS = {"food": 10, "water": 25, "tent": 140, "compass": 40}`）；`ai/planning/rules.py` 的 `PlanningRules` 已增加 `food_price=10, water_price=25, tent_price=400, compass_price=100`，`PlanningRules.balanced()` 设 `tent_weight=140, compass_weight=40, tent_price=150, compass_price=60`。

## 3. 当前实现状态（worktree）

- `ai/planning/agent.py`：`Agent(FixedAgent)`，构造参数 `samples=256, max_mines=3, seed=17, rules=None, path=None, weather_model=None, method='fixed'`；`choose_at_mine` 调 `estimate_plans` / `estimate_adaptive`；`select_action` 支持第 0 天固定 `ai.common.PACK`、绿洲补水、沿路径移动、矿上决策、回营结算。**固定条件 `Agent` 没有村庄买卖，也不主动绕路。**
- `ai/planning/value.py`：`estimate_plans` / `estimate_adaptive`，蒙特卡洛 0..max_mines 次挖矿后的返程期望分；已接入 `unavoidable_death`（`value.py` 顶部导入，两个估计函数中先做确定性必死证明）。
- `ai/planning/dominance.py`：`unavoidable_death(state, rules, max_mines, path=None)`，仅对带指南针的固定路线证明“所有候选返程都会耗尽给养”；已处理绿洲重置，并给出保守时间界避免把超时误判成死亡；测试在 `ai/tests/test_dominance.py`。
- `ai/planning/weather.py`：公开矩阵的边际预测 `Weather.predict(state, horizon) -> 4x3`；隐藏矩阵模式未实现。
- `ai/planning/navigation.py`：`next_step(terrain, start, destination, pass_days=2)`；另有带 `lru_cache` 的 `shortest_path`。
- `ai/planning/joint.py`：自由采购/路径联合规划核心。`JointPlan(path, mines, tent, food, water, compass=1, zf=2.0, zw=2.0)`；`candidate_paths` 枚举直达或经 1–2 个村庄/绿洲的简单路径；`expected_targets`（25% 风暴/高温余量）、`village_purchase`（先水后粮、2× 村庄价、受 CAP/负重/现金约束）、`simulate_joint`、`choose_joint_plan`（8 样本粗筛 top32 + 独立 64 样本精估）。只读公开地图、公共矩阵、初始状态、规则与初始现金。
- `ai/planning/joint_agent.py`：`JointAgent` 完整适配器；第 0 天选择并执行食物/水/帐篷/指南针采购，沿 `plan.path` 移动、绿洲补满、到达金矿后按计划采矿、村庄到站/返程按 `village_purchase` 补货、回营结算。无可行计划时回退到固定 PACK 的 `Agent`（`fallback_rate` 约 0.011–0.014，开发集 seed 44 是无计划案例）。`JointAgent` 的 `max_mines` 默认 6，不同于固定条件 `Agent` 的 3；主实验仍固定采 3 作为对照。
- `ai/planning/experiments/balanced_mining/evaluate.py`：旧固定条件实验入口，兼容 `--method fixed/adaptive`、`--samples`、`--seed-start`、`--seeds`。
- `ai/planning/experiments/joint_free_supply/evaluate.py`：新自由扩展实验入口；输出 `episodes.csv`、`plans.csv`、`summary.json`，逐局校验模拟终局与实际环境一致；命令参数见该目录 README。
- `ai/planning/experiments/final_test.py`：冻结版本的最终测试记录器，支持 `fixed` / `adaptive` / `s1024` / `joint` 四个变体，输出符合 `results/FIELDS.md` 的逐局表、扩展字段、决策记录和完整轨迹；`plans.csv` 仅自由扩展有。
- `ai/planning/experiments/final_export.py`：把 `final_test.py` 的原始目录导出为 `results/planning/<run_id>/`，补 `manifest.json` 与运行 `README.md`；导出时会把 manifest 命令中的本地解释器绝对路径统一为 `python3`，避免公开结果包含个人路径。
- 测试：`PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m unittest discover -s ai/tests` → **70 tests, OK**。测试文件包括 `test_balanced_planner.py`、`test_dominance.py`、`test_final_records.py`、`test_joint_planning.py`、`test_planning_value.py`、`test_weather.py`。

## 4. 当前结果

### 固定条件主实验（条件不变：fixed PACK 40/20/1、无帐篷、固定路线、不村庄购物）

开发集 500 局（seed 0–499，模型种子 17；`ai/planning/experiments/balanced_mining/results/`）：

| 方案 | mean_score | death | reached | gold | empty | mean_mining_days | 金矿决策耗时 |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline（samples 256） | -3375.68 | 0.562 | 0.88 | 0.31 | 0.128 | 0.626 | 9.157 ms |
| adaptive（samples 256） | -3375.68 | 0.562 | 0.88 | 0.31 | 0.128 | 0.626 | 9.097 ms |
| sample1024 | -3385.40 | 0.560 | 0.88 | 0.306 | 0.134 | 0.616 | 36.747 ms |

验证集 1000 局（seed 1000000–1000999，模型种子 17）：

| 方案 | mean_score | death | reached | gold | empty | mean_mining_days |
|---|---:|---:|---:|---:|---:|---:|
| fixed baseline | -2813.30 | 0.520 | 0.916 | 0.330 | 0.150 | 0.635 |
| adaptive | -2817.80 | 0.520 | 0.916 | 0.329 | 0.151 | 0.634 |
| sample1024 | -2801.16 | 0.519 | 0.916 | 0.328 | 0.153 | 0.631 |

旧 HANDOFF 里的“500 验证种子、mean≈-1338.9、death≈0.485”是过时/不一致数字；以上以实际 `summary.json` 为准（seed_start=0，属于开发集）。

最终测试 500 局（test seed 2000000–2000499，模型种子 17，冻结提交 `ca0c4cf`；正式记录在 `results/planning/` 四个目录，汇总见 `results/planning/README.md` 第 4 节）：

| 方案 | mean_score | death | timeout | reached | gold | empty | mean_decision_ms/行动 |
|---|---:|---:|---:|---:|---:|---:|---:|
| fixed baseline（samples 256） | -2472.88 | 0.492 | 0.000 | 0.904 | 0.338 | 0.170 | 0.303 |
| adaptive（samples 256） | -2472.88 | 0.492 | 0.000 | 0.904 | 0.338 | 0.170 | 0.306 |
| sample1024（samples 1024） | -2443.60 | 0.490 | 0.000 | 0.904 | 0.342 | 0.168 | 1.182 |
| 自由采购扩展（samples 64，条件不同） | 5657.71 | 0.178 | 0.000 | 0.868 | 0.754 | 0.068 | 1.784 |

正式结果中 joint 一行的目录是 `results/planning/b-joint-free-v1-r17-open-test/`；前三行保持固定条件。每局累计决策耗时在各自运行目录 README 中另列。

### 自由采购与路径扩展（条件不同，单独报告，不能与上表当作同条件增益）

开发集 500 局（seed 0–499；samples 64，tents=[0,1]）：

| model_seed | mean_score | death | reached | gold | empty | mean_mining_days | mean_planning_ms | mean_decision_ms | fallback |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 17 | 5199.30 | 0.202 | 0.86 | 0.738 | 0.060 | 2.300 | 62.52 | 62.63 | 0.014 |
| 29 | 5227.98 | 0.200 | 0.862 | 0.736 | 0.064 | 2.288 | 77.95 | 78.08 | 0.014 |
| 43 | 5132.13 | 0.200 | 0.862 | 0.732 | 0.068 | 2.258 | 77.43 | 77.55 | 0.014 |

验证集 1000 局（seed 1000000–1000999，模型种子 17）：mean_score **6324.76**，death **0.139**，reached 0.911，gold 0.782，empty 0.079，timeout 0.0，mean_mining_days 2.479，mean_planning_ms 73.73，mean_decision_ms 73.85，fallback 0.011，tent_rate 0.945，via_village 0.609，via_oasis 0.899，death_before_mine 89。

## 5. 关键发现与诊断

- 固定条件主实验开发集 281 次死亡中 60 次在到矿前，其余 221 次在到过矿之后；大部分死亡发生在已到矿后的返程/给养耗尽阶段，但到矿前死亡并非可以忽略。主实验的空手结算率和带金率在 balanced 规则下仍较差。
- 只调路线或矿上采矿决策不足以解决固定 PACK 下的问题：`sample1024` 反而略差，说明加采样不能弥补采购/路线约束。自由扩展的结果说明收益主要来自**自由采购 + 帐篷（tent_rate≈0.90–0.945）+ 村庄补给（via_village≈0.61–0.64）+ 绿洲路线（via_oasis≈0.85–0.90）**，而不是局部矿上决策。
- 自由扩展验证集 139/1000 死亡，其中 89 局在到矿前；开发集 101/500 死亡，其中 70 局在到矿前。失败原因尚未逐类归因，候选限制包括：路径最多两个补给点、固定 25% 余量近似、计划选定后不重规划、极端天气序列、以及固定 `max_mines` 上界。
- 固定条件与自由扩展的时间指标口径不同：旧的 `mean_mine_decision_ms` 只统计金矿决策；新的 `mean_decision_ms` 是整局所有 `select_action` 累计耗时，包含第 0 天规划。不要直接比较毫秒。
- 规则/容量约束仍然成立：装备 180（帐篷+指南针）；营地粮水 1 元/磅、村庄 2 元/磅；水 25 磅/份、粮 10 磅/份；水上限 25 份、总负重 1000；暖阳日耗粮 1.3、耗水 1（有帐篷），挖矿增加消耗。绿洲只能补到负重允许的水量，食物占重会挤掉补水空间。

## 6. 下一步

1. 正式结果已完成：`results/planning/` 下四个目录已包含 `manifest.json`、`episodes.csv`、`episode_details.csv`、`decisions.jsonl.gz`、`trajectories.jsonl.gz`，`results/planning/README.md` 有最终测试汇总表；manifest 的命令字段已去除个人解释器路径。
2. 最终测试已在冻结提交 `ca0c4cf` 上跑完：测试集 2000000–2000499（N=500），不要把最终测试用于调参；验证集用于确认配置，未用于选参。
3. 继续提升时先对自由扩展的死亡案例做归因，重点看：到矿前死亡是路径/预算/绿洲补水顺序问题，还是 `village_purchase` 目标估算问题；再考虑更多路径节点、动态重规划、按公开矩阵的条件概率改进 `expected_targets`，以及无指南针/隐藏矩阵实验。
4. 无指南针时的风暴偏移、隐藏矩阵模式尚未验证；当前 `unavoidable_death` 只适用于带指南针固定路线，不适用于 `JointAgent` 的自由路径。
5. 这些改动都在 worktree 的 `codex/approx-q` 分支上；同步到主仓库前先确认范围，不要覆盖主仓库里旧的未提交 `ai/planning/` 文件。

## 7. 常用命令

```bash
cd "/Users/emmmmmaha/Desktop/ShanghaiTech/人工智能1/DesertGold-approx-q"

# 全部测试
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m unittest discover -s ai/tests

# 固定条件主实验（开发/验证）
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m ai.planning.experiments.balanced_mining.evaluate \
  --seed-start 1000000 --seeds 1000 --samples 256 --horizon 3 --method fixed \
  --out ai/planning/experiments/balanced_mining/results/baseline_validation_1000

# 自由采购/路径扩展（开发）
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m ai.planning.experiments.joint_free_supply.evaluate \
  --seed-start 0 --seeds 500 --model-seed 17 --split development \
  --out ai/planning/experiments/joint_free_supply/results/free_supply_development_500

# 自由采购/路径扩展（验证）
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m ai.planning.experiments.joint_free_supply.evaluate \
  --seed-start 1000000 --seeds 1000 --model-seed 17 --split validation \
  --out ai/planning/experiments/joint_free_supply/results/free_supply_validation_1000

# 最终测试（冻结版本；四个变体分别运行，--out 需新目录）
python3 -m ai.planning.experiments.final_test --variant fixed --split test \
  --seed-start 2000000 --seeds 500 --out runs/final-test/b-planning-v1-r17-open-test
python3 -m ai.planning.experiments.final_test --variant adaptive --split test \
  --seed-start 2000000 --seeds 500 --out runs/final-test/b-planning-adaptive-v1-r17-open-test
python3 -m ai.planning.experiments.final_test --variant s1024 --split test \
  --seed-start 2000000 --seeds 500 --out runs/final-test/b-planning-s1024-v1-r17-open-test
python3 -m ai.planning.experiments.final_test --variant joint --split test \
  --seed-start 2000000 --seeds 500 --out runs/final-test/b-joint-free-v1-r17-open-test

# 导出正式结果（--out 需新目录）
python3 -m ai.planning.experiments.final_export \
  --raw runs/final-test/b-planning-v1-r17-open-test \
  --out results/planning/b-planning-v1-r17-open-test
```

运行实验时 `--out` 必须是不存在的新目录；固定主实验目录已有结果，需要新建目录或先换输出路径。
