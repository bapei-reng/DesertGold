# 模板怎么用

[交接清单](../README.md) · [公共字段](../FIELDS.md) · [A](../approximate_q/README.md) · [B](../planning/README.md) · [PPT 与统计](../comparison/README.md)

只复制需要填写的模板到自己的运行目录。这里保留空表头和空 JSON 结构。**给现有评测器传入一个尚不存在的 CSV 路径**，它会拒绝覆盖预先复制的空文件。表格里用完整数值，图表才四舍五入。

| 模板 | 一行或一个文件的含义 | 关联方法 |
|---|---|---|
| [manifest.json](manifest.json) | 一份运行清单。seed_first 和 seed_last 为含端点的实际环境种子范围，training_rng 是模型随机种子 | run_id 与目录名一致。outputs 列出实际存在的相对路径 |
| [validation.csv](validation.csv) | 一个验证检查点或候选配置 | 用 step 或 candidate_id 找回冻结版本。若原表缺少 candidate_id，按运行清单识别版本 |
| [rl_diagnostics.csv](rl_diagnostics.csv) | A 的一个更新区间 | 用 session 与首末更新号接上原始日志，区间含两端。自主选择次数、探索次数和两动作平均 Q 只统计两者都合法的决策，强制返程单列。探索次数是自主选择中的子集 |
| [planning_diagnostics.csv](planning_diagnostics.csv) | B 的一层求解、一次迭代或一次回归验证 | 按 candidate_id 和 method 区分实验。elapsed_seconds 是本行对应阶段的秒数。排序一致率仅在有两个有效候选和参考标签时计算，并报告样本数及平分规则 |
| [episodes.csv](episodes.csv) · [summary.json](summary.json) | 一个种子一行，每份汇总对应整张表 | 和当前评测器原生输出一致。无需改写列顺序 |
| [episode_details.csv](episode_details.csv) | 每局一行附加字段 | 在同一运行内按 split、open、seed 与原表一对一连接 |
| [trajectory_record.json](trajectory_record.json) | 一次原始游戏动作的结构 | 加 step_index，连续从 1 到 steps。action 只保留该动作实际使用的参数 |
| [decision_record.json](decision_record.json) | 一次金山决策的结构，含强制返程 | 对齐轨迹的 step_index。见下方 diagnostics |
| [q_contributions.csv](q_contributions.csv) | A 在一个可比较决策上每个特征一行 | 加 feature，合计 contribution，核对动作估值差 |
| [weather.csv](weather.csv) | B 发出的一条区域天气预测 | 加 horizon 和 region。target_day 等于 day 加 horizon |
| [model_comparison.csv](model_comparison.csv) | 一个冻结版本在一批种子上的结果 | 每个 run_id 一行。score_sd 是样本标准差，比例用小数 |
| [paired.csv](paired.csv) · [paired_summary.json](paired_summary.json) | 一对版本逐局比较、整批配对汇总 | 约定 A 减 B。无分歧时四个分歧字段均留空，区间须另算 |
| [case.md](case.md) | 一局可复现的案例 | 写清证据文件、筛选规则和首次分歧 |

## 决策记录的 diagnostics 建议键名

**A** 使用 `feature_group`、`model_step`、`epsilon`、`exploratory`、`tie_break` 和 `contributions_file`。冻结评测时 epsilon 为 0，exploratory 为 false。实际分值保留在公共字段，完整特征向量和权重在贡献表中。

**B** 使用 `forecast_method`、`forecast_horizon`、`weather_probs`、`value_method`、`followup_policy`、`simulation_budget`。另在 `plans.mine`、`plans.return` 各记录 `expected_food_used`、`expected_water_used`、`expected_settlement_day`、`failure_probability`。说明消耗覆盖的时间段和结算日期是否仅以成功结算为条件。未估计的量写 null，不能填事后实际结果。
