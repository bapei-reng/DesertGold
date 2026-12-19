# A 组｜近似 Q 学习与特征工程

**实验目标**　按 [双人实验约定](../../AI_COLLABORATION.md)，统一采购、路线和补水。到达金山时决定再采一次还是立即返营。训练中只读取合法观测。预设路线、购买和返程控制继续由 [公共模块](../common.py) 负责。

## 1. 笔记本启动

Python 3.10+ 标准库，单进程 CPU。先在含有 `game.gd` 的根目录打开 PowerShell，无需游戏或 GPU。

```powershell
python -m ai.smoke
python -m unittest discover -s ai/tests
python -m ai.reinforcement.train
```

默认训练 100,000 次参数更新，使用风险特征，随机种子 17，结果写入 `runs/aq-17/`。第一次跑完后不要对同一个目录重新开跑。恢复原实验用下面的命令。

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
| `updates.jsonl` | 每个更新立即写入并刷新，含 UTC 时间、完成与目标步数、损失、学习率、耗时和对局编号 |
| `latest.json` | 恢复专用。第 1 步、之后约每 30 分钟、验证后和计划暂停时原子保存。含模型、更新计划进度、随机状态、当前局种子与动作序列、验证历史。线性更新没有额外的动量或混合精度状态 |
| `validation.csv` | 每次验证的均分、带金率、空手率、死亡率等，适合在 PPT 中绘图 |
| `best.json` | 验证集均分最高的冻结模型，第一次验证后才出现 |
| `final.json` | 达到目标更新数时的末轮冻结模型 |

控制台的 `step` 为已完成更新，`saved` 为当时可恢复更新。恢复后日志保留原记录，新进程有新的 session。更新耗时不含验证和磁盘保存，末行吞吐量包含本次运行期间的验证耗时。训练目录受 Git 忽略，不会随代码提交。
