# A 组｜近似 Q 学习与特征工程

## Trail 全程近似 Q 学习

评测可加 `--rules balanced`，采购特征将使用 1,100 元版的装备价格和重量。推荐冻结权重、逐局复测及双方对比命令见 [平衡规则交接](../../results/approximate_q/balanced-1100/README.md)。经典训练入口沿用经典规则。

独立入口保留了固定条件的 a 主实验和混合策略 summit。首次编译特征提取器需要 g++ 和 C++17。以下命令从项目根目录运行。新训练和报告使用新目录，中断后加 --resume 使用原配置恢复。

```powershell
python -m ai.evaluate --agent trail --split validation
python -m ai.reinforcement.trail_train --run runs/trail-repeat43 --updates 120000 --games 500 --every 40000 --visit .35 --penalty 1.25 --epsilon .035 --seed 43 --lr .085
python -m ai.reinforcement.trail_train --run runs/trail-repeat43 --resume
python -m ai.reinforcement.trail_report --run runs/trail-repeat43 --out runs/trail-repeat43-validation
python -m ai.evaluate --agent trail --model runs/trail-repeat43/best.json --split validation
```

默认模型位于本机 runs/trail-1221/main/best.json，对应 flex43/best.json。训练从零初始化，各阶段共享八维线性函数 Q(s,a) = w·x(s,a)。每次从候选组合中选择行动，执行下一步后重新选择。用 ε-greedy 探索，按实际环境返回计算 TD 误差，γ 为 1，学习率按特征平方范数归一化。训练和推理均不调用 Summit。

- 营地决策选择食物、水量、是否带帐篷和预留资金。指南针固定，起始采购与出发作为组合动作。每次经过村庄可选择采购并移动，也可直接通过。绿洲有空位就免费取水。
- 枚举几何最短路线与到第 7 格的通道。Q 值决定下一步方向，距营地至少 7 格才可主动折返。在矿点可选择再采一次或返程。返程时持续选择方向，回营自动结算。
- 特征描述公开天气下物资覆盖度、额外开采余量、可携资产、现金和风险，包含对村庄换购、负重和金价的近似估计。候选集和这些估算都属于人工先验。最终动作得分完全由训练权重与特征的内积给出。
- 每步刷新 updates.jsonl，首步保留 first.json，latest.json 原子写入恢复状态。训练配置记录核心源码的哈希，恢复需使用原版源文件。开发集从 50000 起，选模时死亡率超过 4% 的部分每个百分点扣 180 分。训练用 100000–999999。报告包含原始得分、完整轨迹、每阶段动作的特征与 Q 值、矿点贡献和独立回放核验。

## Summit 全程决策扩展

公开天气模式下，Summit 将冻结的 supply Approximate Q-Learning 模型与有限时域动态规划结合。它沿用原始游戏结算规则。采购、行程、补给、撤退和采金均参与决策，适合与 Ranger 比较。双方固定背包、固定路线的主实验仍使用原有 a 入口。

首次调用需要可执行的 g++ 和 C++17，自动编译 horizon.cpp 到本机 runs/native。权重默认读取 runs/tuning-1220/s-fast17/best.json，可用 --model 指定其他 supply 模型。以下命令均在项目根目录运行，完整报告需提供包含训练记录的模型目录及新的输出目录。

```powershell
python -m ai.evaluate --agent summit --split validation
python -m ai.reinforcement.summit_report --run runs/tuning-1220/s-fast17 --out runs/summit-repeat-17
```

策略固定购买指南针，可选帐篷。规划会比较食物、水、一次村庄补给预算和绿洲绕行，至少距营地 7 格才允许主动撤退。跨区天气采用稳态近似。内部到矿和带金奖励、额外死亡惩罚仅用于选动作。矿点以 95% 规划估值和 5% 冻结 Q 值选动作，使用标准 UCS 参考路线提取 Q 特征。报告保留逐步回放、原始 Q 贡献和混合估值。voyages.csv 记录实际采购和路线，audit.json 记录回放核验结果。


## Ranger 公开模式扩展

在 Voyager 上加入采购时的退路评估、金山两种行动的天气转移估值和返程动态改道。保持每局出发、主动撤回前距营地至少 7 格。该版本用已有的 Supply 权重，在推理时融合 15% 冻结 Q 值和 85% 返程估值。使用独立目录与固定规则对照组分开报告。仅需 Python 标准库。

```powershell
python -m ai.evaluate --agent ranger --split validation
python -m ai.reinforcement.voyage_report --ranger --run runs/tuning-1220/s-fast17 --out runs/ranger-repeat-17
python -m ai.reinforcement.voyage_report --ranger --threshold 0.10 --run runs/tuning-1220/s-fast17 --out runs/active-repeat-17
```

第一条复查公开验证成绩，第二条生成完整报告数据，第三条沿用旧版 10% 的途中撤回阈值以提高到矿率。Ranger 默认阈值 25%。同一批环境种子和三份模型可复查 `runs/ranger-1220/REPORT.md`。使用自己的冻结权重时给公共入口传 `--model`，给完整报告入口传 `--run`。

`voyages.csv` 的 replans 记录改道时的日期、位置、库存、旧路线及新路线。决策记录的 value_mine 和 value_return 是混合后的分数。diagnostics 含 raw_q、forecast_weight 和 forecast。特征贡献表解释 raw_q 的差值。规划只用公开信息，假设当前路线、未来没有村庄采购和风暴偏航，跨区域用最近一次观测向前推算。实际执行仍按原游戏规则。

## 自主采购与每局出发

独立扩展策略 `Voyager` 在公开模式下搜索出发物资和往返路线，实际出发后才能根据风险撤回。到矿后沿用冻结的 Supply 线性 Q 权重。默认使用本地 `runs/tuning-1220/s-fast17/best.json`。请在仓库根目录运行。完整报告使用新目录，避免覆盖旧记录。

```powershell
python -m ai.evaluate --agent voyager --split validation
python -m ai.reinforcement.voyage_report --run runs/tuning-1220/s-fast17 --out runs/voyager-repeat-17
```

将 `s-fast17` 换成 `s-fast29` 或 `s-fast43` 可使用其他重复的模型。若从新克隆的代码重训，先执行下节的 Supply 训练命令，再把产出的目录传给 `--run`，或向公共评测器显式传 `--model 路径/best.json`。

平衡版默认 `--progress 7 --threshold 0.10`，表示离营地的曼哈顿距离达到 7 格，且继续去矿、采一次再返营的存活估计低于 10% 时可以撤回。深入版为 `--progress 8 --threshold 0.05`，禁止提前返营的版本为 `--threshold 0`。所有版本都需要离开营地，有机会就补水。估算采用公开天气频率和资源消耗近似，真实结算按原环境规则。规划器尝试多种采购与路线组合，给定食物量时优先保障首段用水，未实现村庄采购。

查看 `voyages.csv` 可核对每局采购、计划路线、实际落点、风暴偏移、补水、撤回时的日期、位置、剩余资源和风险估计。检查 `audit.json` 中的 departed、min_distance、retreat、retreat_safe 和 reached。扩展实验和固定路线的 A/B 主实验单列。

## 12 月 20 日新增实验

原默认配置和目录不变。新特征组 `supply` 只适用于公开矩阵模式，在原有风险特征上增加粮水存活概率、到达下个绿洲的风险、负重约束下补水能力与黄金收益的交互。以公开转移矩阵估算天气频率，用二项分布近似每段的额外消耗次数。首个落点在当前区域时，返程使用当天已知天气，多采一次后使用一步转移概率。概率是线性模型的输入，禁止用真实后续天气校正。

下列命令在仓库根目录执行，使用全新目录。训练组按 17、29、43 三个种子重复。每次先完成该组训练再导出可选扩展结果。

```powershell
python -m ai.reinforcement.train --run runs/supply-repeat-17 --features supply --lr 0.035 --epsilon 0.6 --epsilon-end 0.03 --seed 17
python -m ai.reinforcement.expedition --run runs/supply-repeat-17 --out runs/extension-repeat-17 --reroute --gate
python -m ai.reinforcement.ceiling runs/ceiling-repeat
```

若只复核已有主实验，运行 `python -m ai.reinforcement.audit runs/tuning-1220/s-fast17/report-validation-1000`。用 `Agent("runs/tuning-1220/s-fast17/best.json")` 可直接加载固定条件候选，加载其他种子时替换编号。

扩展实验单独使用 `ai.reinforcement.expedition.Expedition`。参数 `--reroute` 允许在等长路线中根据补水机会选择路线，`--gate` 允许估计收益不为正时直接在营地结算 0 分。未出发的局均保留，见 `departures.csv`。对照时可单独启用一个参数。两者使用规则做行程筛选，到矿后才使用同一冻结 Q 模型。扩展入口仅用于开发和验证。双人主实验使用原固定采购和路线，禁止混入扩展结果。

`ceiling` 单独枚举验证集的全部采金上限，事后取每局最高分，只用于判断固定规则下的可行性。不能把这份逐局表当作可部署策略或训练特征。

**实验目标**　按 [双人实验约定](../../AI_COLLABORATION.md)，统一采购、路线和补水。到达金山时决定再采一次还是立即返营。训练中只读取合法观测。预设路线、购买和返程控制继续由 [公共模块](../common.py) 负责。

## 1. 笔记本启动

Python 3.10+，单进程 CPU。训练、评测和数据核对只依赖标准库。生成 PNG 另需 Matplotlib 3.6+，缺包时保留数据并在清单注明。先在含有 `game.gd` 的根目录打开 PowerShell，无需游戏或 GPU。

```powershell
python -m ai.smoke
python -m unittest discover -s ai/tests
python -m ai.reinforcement.train
```

默认训练 100,000 次参数更新，使用风险特征，随机种子 17，结果写入 `runs/aq-17/`。训练结束自动用最佳权重和固定采三次基线跑完 1,000 局公开验证，导出报告并校验。看到 `Audit passed` 后打开 `runs/aq-17/report-validation-1000/REPORT.md`。测试集保持封存。第一次跑完后不要对同一个目录重新开跑。恢复原实验用下面的命令。

```powershell
python -m ai.reinforcement.train --resume
```

如需先验证自己的环境，可以分两次完成独立的短测。第一条执行一次实际更新并退出，第二条从第一个断点继续。短测结果与默认正式实验目录隔离。

```powershell
python -m ai.reinforcement.train --run runs/aq-smoke --updates 5000 --validate-every 1000 --stop-after 1
Get-Content runs/aq-smoke/updates.jsonl -Tail 1
python -m ai.reinforcement.train --run runs/aq-smoke --resume
```

`--stop-after` 是计划暂停的绝对更新步号，不改变探索和学习率计划。恢复时仅传 `--run`、`--resume` 和可选的 `--stop-after`。更新总数及其余设置自动读取。强制中断后从最近的完整断点恢复，之后未保存的更新会重算。每个运行目录只开一个进程。若日志停更，先检查进程和磁盘空间，勿用新进程覆盖目录。

## 2. 学到了什么

沿用课内 Project 4 的特征向量与线性权重更新。两个动作各有一套权重，相当于按动作展开特征。每次只更新所选动作的权重。

- 预测值 `Q(s,a) = Σ w[a,i] × f_i(s,a)`。
- 误差 `δ = reward / 10000 + γ × max Q(next, legal_action) − Q(s,a)`。终局时后续价值直接取零。γ 固定为 1，游戏的结算日金价已反映延迟成本。
- 参数更新 `w[a,i] += lr × δ × f_i(s,a)`，日志的 loss 为 `δ² / 2`。没有额外奖励或额外动作屏蔽。
- 训练按 ε-greedy 从当前合法动作探索，ε 在前 80% 更新内由 1 降到 0.05，学习率从 0.01 线性降至 0.001。冻结评测只取最大值，平局选返程。
- `mine` 对应一次决策，`return` 会一直运行到终局。到矿前失败局计入整局评测和训练对局数，但没有金山动作，因此不更新权重。对局数和更新次数不同。

| 特征组 | 相比上一组新增内容 |
|---|---|
| `basic` | 偏置、剩余时间、食物、水、黄金、剩余负重、当天高温与风暴指示 |
| `route` | 回程首段和后续最长无补水路段、是否有绿洲、时间余量、结算价值、粮水余量 |
| `risk` | 历史观测高温和风暴比例、预计消耗、即时耗尽标记、补给紧张程度及其与黄金收益的交互 |

对 `mine` 的路线特征先扣掉今天采金的消耗，估计明天返程的余量。对 `return` 则按今天出发估计。两者都按实际步数估算资源，按含栈道的行动天数估算价格。估算后续绿洲能补满水，实际执行仍受负重和存活判定约束。历史频率来自已观测的行动落点及当前天气，没有调用 B 的预测模块或读取未来天气。首次模型只学习这两个动作，不能改变已发生的去程损失。

## 3. 验证、复盘与特征对照

每 5,000 步及最后一步按完整的 1,000 局验证集选最高均分，平分保留早期权重。每次评测都从第 0 日开始，CSV 必须指定新文件名。

```powershell
python -m ai.evaluate --agent a --split validation --csv runs/aq-17/policy.csv
python -m ai.evaluate --agent fixed --split validation --csv runs/aq-17/fixed.csv
python -m ai.evaluate --agent return --split validation --csv runs/aq-17/return.csv
python -m ai.compare runs/aq-17/policy.csv runs/aq-17/fixed.csv
python -m ai.compare runs/aq-17/policy.csv runs/aq-17/return.csv
```

`fixed` 采三次，`return` 到矿就返营。两者与 A 的起始条件完全相同。另有 `cash` 购买 1 食 1 水后立即结算 965 分，属于不同的采购与行程条件。检查带金率和空手率，防止平均分提高只因放弃了采金。

运行基础和路线组时只换特征和目录，保留相同更新预算、随机种子和验证频率。每组独立取最佳权重。需要多次重复时，使用 `--seed 29` 和 `--seed 43` 并指定各自的新目录。相同随机种子不能保证不同策略探索时走过完全相同的训练局，评测按相同验证种子逐局配对。

```powershell
python -m ai.reinforcement.train --features basic --run runs/aq-basic-17
python -m ai.reinforcement.train --features route --run runs/aq-route-17
python -m ai.evaluate --agent a --model runs/aq-basic-17/best.json --split validation --csv runs/aq-basic-17/policy.csv
python -m ai.evaluate --agent a --model runs/aq-route-17/best.json --split validation --csv runs/aq-route-17/policy.csv
```

模型冻结后再和 B 一起使用 `--split test`。不要按测试集反复挑选版本。评测器和真实游戏都可以用 `Agent("runs/aq-17/best.json")` 加载推理策略。显式指定 `final.json` 可检查末轮表现。

## 4. 查看训练输出

| 本地文件 | 用途 |
|---|---|
| `config.json` | 固定的超参数和种子划分版本 |
| `manifest.json` | 代码版本、环境、训练参数、命令、会话起止进度、恢复时采样状态、训练耗时、最佳步与文件 SHA-256 |
| `updates.jsonl` | 每次更新立即写入并刷新，含 UTC 时间、会话、完成与目标步数、损失、学习率、耗时、对局编号、ε、有符号 δ、动作、更新前 Q、随机探索标志、强制标志、原始奖励和终局标志 |
| `first.json` | 首步完整恢复点，独立保留。日常续训读取 latest.json |
| `latest.json` | 恢复专用。第 1 步、之后约每 30 分钟、验证后和计划暂停时原子保存。含模型、更新计划进度、随机状态、当前局种子与动作序列、验证历史。线性更新没有额外的动量或混合精度状态 |
| `validation.csv` | 每次验证的均分、带金率、空手率、死亡率等，适合在 PPT 中绘图 |
| `rl_diagnostics.csv`、`weights/` | 验证、暂停或恢复分界处的区间统计及权重。平均绝对 TD 误差覆盖所有更新，Q 均值和自主选择、探索次数只统计两种动作都可用时，强制返程另计 |
| `best.json` | 验证集均分最高的冻结模型，第一次验证后才出现 |
| `final.json` | 达到目标更新数时的末轮冻结模型 |

控制台的 `step` 为已完成更新，`saved` 为当时可恢复更新。恢复后日志保留原记录，新进程有新的 session。更新耗时不含验证和磁盘保存，末行吞吐量包含本次运行期间的验证耗时。训练目录受 Git 忽略，不会随代码提交。

训练时可用 `Get-Content runs/aq-17/updates.jsonl -Tail 1` 查看最近完成的步数和时间。用 `(Get-Content -Raw -Encoding UTF8 runs/aq-17/latest.json | ConvertFrom-Json).step` 查看可恢复步数。异常重启后日志中可能有旧会话的重复步号，分析按诊断表的 session 和闭区间 step_start 到 step_end 取对应行。合并区间均值需按实际分母加权。

## 5. 自动报告与 PPT

依照 [A 组记录规范](../../results/approximate_q/README.md) 和 [公共字段](../../results/FIELDS.md)。默认报告目录中 A 在根目录，固定采三次在 `fixed/`，对照表中 b 列代表该基线。B 组模型交付后另按 [配对规范](../../results/comparison/README.md) 用真实结果比较。

| 要回答的问题 | 报告里的证据 |
|---|---|
| 模型怎么选出来的 | `manifest.json`、`validation.csv`、`rl_diagnostics.csv`，以及 figures 下的 validation、learning、weights 三张图 |
| 每局发生了什么 | `episodes.csv`、`episode_details.csv`、`summary.json`，含到矿前失败。完整评测的每个原始动作见 `trajectories.jsonl.gz`，从第 0 天开始。训练只抽取第 1 局及每 1,000 局中已完成的指定局，按原始选择重放并检查动作和终分，写入 `training_samples.jsonl.gz` |
| 为什么返程 | `decisions.jsonl.gz`、`q_contributions.csv`、`cases.md` 和对应案例图。用 run_id、split、open、seed、step_index 关联。评测 ε=0，Q 的单位是原始分除以 10,000，强制动作无双动作估值。贡献和等于两动作 Q 差，正值支持采金，负值支持返程 |
| 两个冻结版本差在哪 | `model_comparison.csv`、`paired.csv`、`paired_summary.json`、`figures/outcomes.png`、`figures/paired.png`。每局按同一环境种子配对，区间使用种子 17 重采样 10,000 次 |
| 能否复查 | `audit.json` 含更新、断点、验证、逐步轨迹、特征贡献和配对核对结果。出现 `INCOMPLETE` 时不要引用报告，先看报错。程序会拒绝覆盖已有报告 |

下方命令按需独立使用。第一条重查已导出的评测数据。第二条读回训练记录和最佳权重，在新目录重建整份验证报告，无需重训。第三条复查开发种子 0–99。最后一条在三个特征组都跑完后对比同预算、同训练种子的验证均分、带金率与空手率。

```powershell
python -m ai.reinforcement.audit runs/aq-17/report-validation-1000
python -m ai.reinforcement.report --run runs/aq-17 --split validation --out runs/aq-17/validation-copy
python -m ai.reinforcement.report --run runs/aq-17 --split train --limit 100
python -m ai.reinforcement.plots runs/aq-basic-17 runs/aq-route-17 runs/aq-17 --out runs/ablation-17
```

**双方冻结模型、约定样本数后再执行终测。** 选定的目录若为 `runs/aq-17`，使用 `python -m ai.reinforcement.report --run runs/aq-17 --split test`。默认完整 5,000 局；仅在双方事先约好缩减时加 `--limit 500`。保留本地原始目录，按 [上传边界](../../results/README.md) 挑选脱敏后的结果。权重、原始日志、断点和完整大轨迹留在本地。
