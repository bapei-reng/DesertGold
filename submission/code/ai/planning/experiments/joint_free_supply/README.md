# 自由采购与路径规划（balanced）

> 本实验是 `ai/planning` 的独立扩展，不属于 `balanced_mining` 固定条件主实验。  
> 按 `AI_COLLABORATION.md` 要求，自由采购、自由行军、村庄补给与固定条件实验必须分栏报告，不能把两种条件下的分数直接当成同条件改进。

## 实验边界

- 规则：`balanced`。
- 初始状态：第 0 天在营地，初始现金 1100，目标金矿固定为公开地图上的 (36, 7)。
- 允许第 0 天自由采购食物 / 水 / 帐篷 / 指南针；允许在村庄按 2 倍价格补货；允许经过绿洲时免费补水。
- 只使用公开地图、公共天气转移矩阵、初始状态、规则和当前可见状态。不读取隐藏天气矩阵或预生成的隐藏天气。
- 固定条件主实验的代理（`Agent` / `AdaptiveAgent`）仍只做“买固定 PACK、走固定路线、不村庄购物、不绕行”的采矿决策；本扩展不改动这些实验的语义。

## 方法

- 第 0 天枚举联合计划：`tent ∈ {0, 1}`，路径为直达或经 1–2 个村庄/绿洲补给点的简单路径，采矿天数 `k = 0..min(max_mines, 剩余可采矿天数)`，食物量在按 25% 风暴/高温余量估算的目标附近按 2 为单位枚举，初始水量取第一段的目标值。
- 路径候选只考虑能在 35 天截止前完成往返的路径；目标配方：
  - 有帐篷：水 `units + 1`，食物 `ceil(1.25 * units + zf * sqrt(0.1875 * squares)) + 1`；
  - 无帐篷：水 `ceil(1.5 * units + zw * sqrt(0.75 * squares)) + 1`，食物 `ceil(1.25 * units + zf * sqrt(0.1875 * squares)) + 1`。
- 每个候选计划先用 8 个天气样本粗筛，保留前 32 个，再用独立抽取的 64 个天气样本精估，选平均分最高者。
- 选择计划后不中途重规划；只执行选定的路径、村庄购买量、采矿天数和返程。无可行计划时回退到现有固定 PACK 的 `Agent`，该局仍计入结果并在 CSV 中标记 `fallback=1`。
- 模拟器会校验预算、容量、负重、购买、补水、采矿、死亡和结算；评测器逐局校验模拟终局与实际 `DesertGoldEnv` 终局一致。

## 复现

在 worktree 根目录：

```bash
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m ai.planning.experiments.joint_free_supply.evaluate \
  --seed-start 0 --seeds 500 --model-seed 17 --split development \
  --out ai/planning/experiments/joint_free_supply/results/free_supply_development_500

PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m ai.planning.experiments.joint_free_supply.evaluate \
  --seed-start 1000000 --seeds 1000 --model-seed 17 --split validation \
  --out ai/planning/experiments/joint_free_supply/results/free_supply_validation_1000
```

输出目录必须不存在。每次运行输出 `episodes.csv`、`plans.csv`、`summary.json`。统一列包含 `agent, split, seed, open, score, end, day, reached_mine, gold_returned, steps, decision_ns`。

测试：

```bash
PYTHONPYCACHEPREFIX=/private/tmp/dg-cache python3 -m unittest discover -s ai/tests
```

## 结果

### 开发集 500 局（seed 0–499）

固定条件主实验（模型种子 17，samples 256）：

| 方案 | mean_score | death_rate | timeout_rate | reached_rate | gold_rate | empty_rate | mean_mining_days | mine decision ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | -3375.68 | 0.562 | 0.0 | 0.88 | 0.31 | 0.128 | 0.626 | 9.157 |
| adaptive | -3375.68 | 0.562 | 0.0 | 0.88 | 0.31 | 0.128 | 0.626 | 9.097 |
| sample1024 | -3385.40 | 0.560 | 0.0 | 0.88 | 0.306 | 0.134 | 0.616 | 36.747 |

自由采购 / 路径扩展（samples 64，tents = [0, 1]）：

| model_seed | mean_score | death_rate | timeout_rate | reached_rate | gold_rate | empty_rate | mean_mining_days | mean_planning_ms | mean_decision_ms | fallback_rate | tent_rate | via_village | via_oasis |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 17 | 5199.30 | 0.202 | 0.0 | 0.86 | 0.738 | 0.060 | 2.300 | 62.52 | 62.63 | 0.014 | 0.904 | 0.636 | 0.846 |
| 29 | 5227.98 | 0.200 | 0.0 | 0.862 | 0.736 | 0.064 | 2.288 | 77.95 | 78.08 | 0.014 | 0.904 | 0.634 | 0.846 |
| 43 | 5132.13 | 0.200 | 0.0 | 0.862 | 0.732 | 0.068 | 2.258 | 77.43 | 77.55 | 0.014 | 0.904 | 0.638 | 0.846 |

说明：固定主实验的 `mine decision ms` 只统计金矿决策；自由扩展的 `mean_decision_ms` 是每局所有 `select_action` 调用的累计耗时，`mean_planning_ms` 是第 0 天联合规划耗时，不能逐毫秒直接比较。两种方案条件不同，上表仅用于展示各自结果，不构成同条件增益。

### 验证集 1000 局（seed 1000000–1000999，模型种子 17）

| 方案 | mean_score | death_rate | timeout_rate | reached_rate | gold_rate | empty_rate | mean_mining_days | 耗时指标 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed baseline（samples 256） | -2813.30 | 0.520 | 0.0 | 0.916 | 0.330 | 0.150 | 0.635 | 6.360 ms/金矿决策 |
| adaptive（samples 256） | -2817.80 | 0.520 | 0.0 | 0.916 | 0.329 | 0.151 | 0.634 | 6.373 ms/金矿决策 |
| sample1024（samples 1024） | -2801.16 | 0.519 | 0.0 | 0.916 | 0.328 | 0.153 | 0.631 | 22.643 ms/金矿决策 |
| 自由采购扩展（samples 64） | 6324.76 | 0.139 | 0.0 | 0.911 | 0.782 | 0.079 | 2.479 | 73.85 ms/局，规划 73.73 ms |

自由扩展在验证集上的补充指标：`death_before_mine = 89`，`fallback_rate = 0.011`，`tent_rate = 0.945`，`via_village = 0.609`，`via_oasis = 0.899`，平均路径长度 13.039，平均计划采矿天数 2.507，平均计划食物 35.901、平均计划水 5.550。开发集 100 局内部 sanity check 为 mean 4610.90、death 0.20、timeout 0.0、reached 0.83、gold 0.70、fallback 0.01，参数选择在开发集上完成，验证集未被用于调参。

### 最终测试集 500 局（seed 2000000–2000499，模型种子 17）

| 方案 | mean_score | death_rate | timeout_rate | reached_rate | gold_rate | empty_rate | mean_decision_ms/行动 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 自由采购扩展（samples 64） | 5657.71 | 0.178 | 0.0 | 0.868 | 0.754 | 0.068 | 1.784 |

冻结提交 `ca0c4cf`；正式记录见 `results/planning/b-joint-free-v1-r17-open-test/`。这是与固定条件主实验不同条件的扩展，不能把分数差当作同条件增益。

## 观察与限制

- 自由扩展在开发集与验证集上都明显减少了死亡和空手回营，代价是更长的单局规划/决策时间和更高的采矿天数；其收益主要来自帐篷、村庄补给和绿洲路线，而不是固定 PACK 下的局部采矿决策。
- 自由扩展仍有约 20% 开发集死亡、13.9% 验证集死亡；验证集中 89/1000 局在到达矿点前死亡。剩余失败可能来自有限路径候选、固定的 25% 余量近似、计划选后不重规划，以及极端天气序列；本实验未对这些失败做逐类归因。
- 当前路径候选只允许最多两个村庄/绿洲补给点，且返回默认沿来路（带指南针）；没有实现途中根据新天气重规划、无指南针天气漂移下的专门联合规划，也没有枚举更复杂的多段采矿路径。
- 开发/验证集计算结果保存在本实验目录的 `results/` 下各目录的 `summary.json` / `episodes.csv` / `plans.csv`。最终测试 500 局已运行，正式记录见 `results/planning/b-joint-free-v1-r17-open-test/`。
