# 沙漠掘金实验结果｜两人交接清单

**先用同一批局面试记 100 局，确认字段能对上，再开始长训。** 这份约定用于保存实验、复核成绩和准备答辩。当前目录提供规范与空模板，模板不代表任何模型成绩。

| 谁看 | 先打开 | 最终回答的问题 |
|---|---|---|
| A · 近似 Q 学习 | [A 的训练、特征与决策记录](approximate_q/README.md) | 哪组特征让模型在合适的时机返程？ |
| B · 天气预测与规划 | [B 的预测、求解与回归记录](planning/README.md) | 哪些天气信息改变了返程判断？ |
| 两人一起 | [逐局、逐步与决策字段](FIELDS.md) · [配对、统计与 PPT](comparison/README.md) | 在相同条件下谁的整体收益更高，代价是什么？ |

上游约定见 [双人分工](../AI_COLLABORATION.md)、[公共接口](../ai/README.md)、[种子划分](../ai/splits.json)。文件名与字段以此处 v1 为准。规则变动先记录版本，按新条件重新评测双方。

## 一次实验放在哪里

A 在 `results/approximate_q/` 下建目录，B 在 `results/planning/` 下建目录，公共基线和对比放在 [comparison/](comparison/)。**一个运行目录对应一个冻结版本、一种可见模式、一个数据划分、一次重复**。示例目录名可用 `a-risk-v1-r17-open-test` 和 `b-hmm-v1-r17-open-test`。r17 指训练随机种子，确定性求解可用 det。重新跑时用新编号，保留原结果。

| 文件 | 何时记录 | 如何得到 |
|---|---|---|
| [manifest.json](templates/manifest.json) | 开跑前填写，结束后补版本、选模和缺失项 | 复制模板。记录精确提交号、配置、环境、随机种子、运行命令、硬件和产物位置 |
| `updates.jsonl`、`latest.json` | 每次实际更新及恢复点 | 训练器接入 [Run](../ai/tracking.py) 后生成。原始日志与断点留在本地 |
| [validation.csv](templates/validation.csv) | 每轮验证 | 训练器导出或按模板整理。无训练过程的规划器按候选配置记录验证成绩 |
| [episodes.csv](templates/episodes.csv)、[summary.json](templates/summary.json) | 每次正式评测 | [evaluate.py](../ai/evaluate.py) 用 `--csv` 写逐局结果，标准输出另存为 JSON |
| [episode_details.csv](templates/episode_details.csv) | 最终评测每局 | 扩展字段单放一表，通过 seed 对接原表。需要补采或用冻结模型重放 |
| [trajectories.jsonl.gz](templates/trajectory_record.json)、[decisions.jsonl.gz](templates/decision_record.json) | 终测完整行动和每次金山选择 | 需额外记录。完整文件本地归档，仓库放精选复盘或可共享的压缩记录 |
| [配对表](templates/paired.csv)、[复盘](templates/case.md)、图表 | 两人交齐后 | 公共比较命令给出均分差和胜平负。逐局分差、区间、案例和图表需另行整理 |

**当前能力边界**　核对基准为公共提交 `20d5892`。此目录不修改训练器、游戏或评测器。原评测器只自动输出上表中的 11 列逐局数据和终端汇总。运行 `ai.compare` 不会自动创建配对明细。凡名称含 `_stub` 的输出只用于联调。A、B 的新代码在各自分支上确认实现后再填真实模型名称。

## 四个检查点

1. **开训前**　确认双方使用同一版 [公共策略](../ai/common.py)。40 食、20 水、指南针，固定最短路线，能补水就补，原路返程。只比较到矿后 `mine` 与 `return`。先用公开模式、开发种子 0–99。相同种子首次金山决策前的状态必须一致。跑不到金山的局也要在逐局表里。
2. **训练时**　环境种子 0–999999，训练随机数先用 17，有时间加 29、43。优化器每次实际更新立即写日志并刷新。第 1 步保存完整断点，随后约每 30 分钟独立于验证保存，用临时文件原子替换。正式长训前从真实入口读回第 1 步，再继续至少一步。核对实际日志和断点。训练轨迹只需抽样，抽样规则写入清单。
3. **验证选模**　固定种子 1000000–1000999，共 1,000 局。按全局平均原始得分选版本，平分优先较早版本。若比较多组参数，保留各组验证记录。记录选择原因和确切权重，冻结模型、参数、路线、评测模式后再打开测试集。
4. **最终测试**　种子 2000000–2004999，共 5,000 局。若时间紧，事先约定双方都用前 500 局 2000000–2000499，写明实际 N。每局重置记忆，关闭探索、学习和调参。逐步记录建议全量开启。隐藏矩阵模式另列，演示种子 20261124 只用于复盘。区间均包含两端。

## 先验证记录流程

在仓库根目录执行以下 PowerShell 命令。输出在本地 `runs/`，不要把这次联调当作正式成绩。输出目录已存在时改用新名称。

```powershell
python -m ai.smoke
python -m unittest discover -s ai/tests
$dir = "runs/record-check-01"
New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
$report = python -m ai.evaluate --agent fixed --split train --limit 100 --csv "$dir/episodes.csv"
if ($LASTEXITCODE -ne 0) { throw "评测失败" }
$report | Set-Content -Encoding utf8 "$dir/summary.json"
(Import-Csv "$dir/episodes.csv").Count
Get-Content -Raw "$dir/summary.json" | ConvertFrom-Json
```

应读到 100 行数据，且汇总的 `episodes` 等于 100。公共版本 `20d5892` 的 fixed 联调参考如下。运行速度随设备变化，以下得分与局数应可复现。

| 种子 | 活着到矿 | 带金结算 | 空手结算 | 给养耗尽 | 超时 | 全部局均分 |
|---|---:|---:|---:|---:|---:|---:|
| 0–99 | 86 | 10 | 0 | 90 | 0 | −7,950 |

其中 14 局到矿前失败，另有 76 局到矿后失败。全局带金率为 10/100，条件带金率为 10/86。两者不能混用。正式评测更换模型、运行目录和划分，只在双方确认后用 `--split test`。对照 [字段表](FIELDS.md) 和 [提交前核对表](comparison/README.md) 验收。

## 上传边界

仓库公开。提交去除个人路径和设备标识的清单、可复现配置、验证曲线、逐局表、汇总、决策样例和图表。权重、续训断点、大型轨迹与原始逐步训练日志保留在本地持久目录，清单记录相对位置、文件摘要与获取方式。不要提交账号、令牌、私有服务器信息、真实存档。Git 只添加本次确认过的文件。
