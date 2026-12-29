# b-joint-free-v1-r17-open-test

- 代理：`b-joint-free-v1`（`joint-free-samples-64`）
- 条件：balanced 规则、公开天气矩阵、test 划分 seed 2000000–2000499，共 500 局
- 方法：separate free-purchase/route extension under balanced rules
- 代码提交：`ca0c4cf63436f400d98faa478a7d057fea4ae0fd`（dirty_tree=False）；规则提交：`c61cc8f8a268bc299d33bbb43668d3c2f72d71b9`
- 验证集参考：mean_score=6324.76，seed 1000000–1000999

## 最终测试结果

| 指标 | 值 |
|---|---:|
| episodes | 500 |
| mean_score | 5657.7100 |
| gold_rate | 0.7540 |
| empty_rate | 0.0680 |
| death_rate | 0.1780 |
| timeout_rate | 0.0000 |
| reached/mine_rate | 0.8680 |
| mean_score_given_mine | 8038.8364055299535 |
| mean_decision_ms（每行动） | 1.784423 |
| mean_episode_decision_ms（每局累计） | 59.5105 |

## 记录说明

- `episodes.csv`：逐局结果，列顺序与 `results/templates/episodes.csv` 一致。
- `episode_details.csv`：逐局附加字段，通过 `(split, open, seed)` 连接逐局表。
- `decisions.jsonl.gz`：每次金山决策（含强制返程），通过 `step_index` 连接轨迹。`value_mine` / `value_return` 为当时规划器输出的原始均分；`diagnostics` 保存预测概率、估值方法、模拟预算和候选计划。
- `trajectories.jsonl.gz`：完整原始动作轨迹，`step_index` 从 1 连续递增。
- `summary.json`：与公共评测器汇总字段一致；`mean_decision_ms` 是总决策纳秒除以总步数。
- `run_stats.json` 和 `config.json` 保存本运行的补充统计与冻结配置。
- `plans.csv`：自由采购扩展每局第 0 天选定的计划及执行统计。

## 限制与缺失

- training logs and weights are null (deterministic planning solver); expected_food_used, expected_water_used and expected_settlement_day are null because the planner does not estimate them
- Balanced rules. Fixed-condition variants keep the common pack, route, and no village purchases; the joint variant is a separate free-purchase/route extension and is not a same-condition gain.
- 未包含天气预测 `weather.csv`；本次记录聚焦策略逐局结果、轨迹和决策。
