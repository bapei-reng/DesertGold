# 1,100 元平衡规则 · A 组交接

**全程自主决策版本冻结为 Trail 43。** 载入经典规则训练所得第 40,000 步权重，采购和补给计算使用平衡规则中的价格与重量。训练后的权重和续训的候选权重均保存在 A 组本地。要复跑相同策略，请从 A 组获取原文件并核对 [manifest.json](manifest.json) 的 SHA-256，放在仓库根目录相对路径 `runs/trail-1221/flex43/best.json`。已有验证逐局表可直接参与联调，不依赖权重。

## 拿到 B 组策略后先跑验证

将本分支的评测接口与 B 组实现放在同一份 checkout。确认 `ai/planning/agent.py` 的 `Agent()` 能加载 B 组冻结策略，使用公开天气，并关闭学习和探索。若只实现了矿点的继续采金与返程选择，按下方固定条件说明进行对比。若实现了全程采购、移动和补给，使用 Trail 43 对比。

从仓库根目录运行。输出文件应为新路径。Trail 需要支持 C++17 的 g++。B 可以直接使用已提交的 A 表，也可以在有权重时复跑生成 A 表。

```powershell
python -m ai.evaluate --agent b --require-ready --rules balanced --split validation --csv runs/b-1100-validation.csv
python -m ai.compare results/approximate_q/balanced-1100/warm-start/validation-frozen.csv runs/b-1100-validation.csv --metrics
```

复跑 A 组验证表的命令如下。

```powershell
python -m ai.evaluate --agent trail --model runs/trail-1221/flex43/best.json --rules balanced --split validation --csv runs/a-1100-validation.csv
```

验证范围为 1000000–1000999。对比按规则、数据划分、天气可见性和种子配对，输出双方均分、到矿、带金、死亡等指标和 A 减 B 的均分差与胜平负。发生给养耗尽和超时的局也计入分母。B 仍为占位策略时，`--require-ready` 会拒绝运行。

## 双方冻结后跑正式对比

正式测试全部使用同一组 5,000 个种子（2000000–2004999），公开天气、平衡规则、原始游戏评分。双方记录各自模型文件的摘要、代码提交号与输出表。命令中的 A 全程策略为 Trail 43，B 也应采用全程策略。

```powershell
python -m ai.evaluate --agent trail --model runs/trail-1221/flex43/best.json --rules balanced --split test --csv runs/a-1100-test.csv
python -m ai.evaluate --agent b --require-ready --rules balanced --split test --csv runs/b-1100-test.csv
python -m ai.compare runs/a-1100-test.csv runs/b-1100-test.csv --metrics
```

如果 B 使用固定背包与路线，只负责矿点决策，主实验的 A 命令改为 `--agent a --model runs/tuning-1220/s-fast17/best.json`。其余参数沿用，既有 A 验证表使用 [Supply 17 固定条件结果](retest/controlled-17-validation-balanced-direct.csv)。全程结果可作为扩展展示。双方使用 [原始对比协议](../../comparison/README.md) 记录配对与案例。

## 复测和续训结果

同一批 1,000 局，Trail 17、29、43 的均值如下。

| 评测方式 | 均分 | 到矿率 | 带金率 | 死亡率 |
|---|---:|---:|---:|---:|
| 经典规则 | 2,996.89 | 54.3% | 42.5% | 3.3% |
| 平衡规则，旧价格重量估计 | 3,616.28 | 58.6% | 48.2% | 3.93% |
| 平衡规则，正确价格重量估计 | 7,212.48 | 78.9% | 72.2% | 1.10% |

Trail 43 在平衡规则下从冻结权重续训 80,000 步，每 20,000 步在独立开发集评估，选出第 20,000 步参与同场景比较。

| Trail 43 | 验证均分 | 到矿率 | 带金率 | 死亡率 |
|---|---:|---:|---:|---:|
| 冻结权重，适配 1,100 元 | 7,199.88 | 79.0% | 72.3% | 1.4% |
| 续训第 20,000 步 | 7,207.08 | 79.4% | 72.4% | 1.5% |
| 续训第 80,000 步 | 7,192.52 | 80.0% | 72.5% | 1.6% |

第 20,000 步的均分差是 +7.205 分，按配对种子重采样的 95% 区间为 −22.00 至 +32.62 分。另 2,000 局复核的均分差为 −1.77 分，死亡率为 1.1%，冻结权重为 1.0%。因此选定冻结权重。正式测试在本次验证之外。

- [规则复测汇总](retest/summary.csv) · [配对区间](retest/validation-paired.json)
- [续训配置](warm-start/config.json) · [开发曲线数据](warm-start/development.csv) · [完整指标](warm-start/summary.json)
- [续训验证逐局配对](warm-start/validation-paired.csv) · [额外复核逐局配对](warm-start/repeat-paired.csv)

公开目录保存配置、学习曲线数据、汇总、配对和逐局结果。私下交接权重时按清单校验文件摘要。正式入口通过 Python 环境的规则参数配置 C++ 采购估计。旧版训练断点及本地实验脚本的源码摘要对应 c61cc8f 时代的源码，复查旧断点时应使用归档源码。新入口已逐局核对冻结版和续训两档权重在原验证集上的成绩。
