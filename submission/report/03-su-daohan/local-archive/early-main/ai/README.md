# 沙漠掘金 AI 开发入口

[分工和实验约定](../AI_COLLABORATION.md) · [原游戏规则](../game.gd) · [接口类型](contracts.py) · [评测器](evaluate.py)

两人共用一份离线环境。A 在 [reinforcement/agent.py](reinforcement/agent.py) 接入学习策略，B 在 [planning/agent.py](planning/agent.py) 接入规划策略，在 [planning/weather.py](planning/weather.py) 实现天气预测。公共包只依赖 Python 3.10+ 标准库。日常开发不用启动 Godot、连接服务器或下载数据。

## 第一次拉取

已有仓库就在仓库根目录更新当前的 main，保留已有工作。如果还没下载，先执行以下命令。

```bash
git clone https://github.com/bapei-reng/DesertGold.git
cd DesertGold
```

以下命令都在含有 `game.gd` 的根目录执行。Windows 也可以用 `py -3` 替代 `python`。

```bash
python -m ai.smoke
python -m unittest discover -s ai/tests -v
```

自测末行应显示 `PASS: cash=965, fixed=-10000`。新采购方案下，示例种子 20261124 在第 15 日到矿，剩 11 食、11 水；固定采三次后返程途中给养耗尽。这个结果只对应演示局。

两人各自在更新后的 main 上建自己的分支。例如 A 用 `git switch -c ai/learning`，B 用 `git switch -c ai/planning`。先在本方目录接入策略，不要复制环境或更改另一方的入口。

## 规划价值估计

`ai.planning.value.estimate_plans(state, max_mines=3, samples=1000, seed=17)` 使用公开天气矩阵采样未来天气，估计再采 0 至 3 次后返程的平均终局得分、标准误和死亡、超时、结算比例。各方案使用相同的采样天气。带指南针时按固定路线返回，不带时模拟风暴偏移并重新寻路。不在村庄采购。`planning.agent.Agent` 默认比较 256 条天气样本，每次采金后根据新观测重新规划；它是有限步的规划策略，尚未实现回归模型。规则配置和接口说明见 [planning/README.md](planning/README.md)。

## 两人先接这一个方法

第一轮只改各自 `Agent.choose_at_mine(state)`。候选值是字符串 `"mine"` 和 `"return"`。前者采一次后再决策，后者按固定路线一直返营并主动结算。没有合法采金机会时公共策略自动返程。游戏客户端只接受单步动作，不能直接把 `"return"` 发给客户端。

- A 负责训练入口和 Q 权重。B 负责规划、天气和回归训练。两人都在各自的 `Agent` 构造时加载冻结版本，评估中关闭探索和参数更新。若覆盖 `reset()`，调用 `super().reset()` 清空返程状态。
- 当前 A 是调用固定采三次基线的占位示例，评测中标为 `a_stub`。B 已接入采样规划策略，评测中标为 `b`。
- 天气模块支持公开矩阵模式，根据初始天气、行动历史和当前观测预测各区天气。每局调用一次 `weather.reset()`。预测只接收可见状态，重复查询同一历史不会重复更新。用 `ai.contracts.validate_forecast(rows)` 检查 4 行 3 列及归一化。行顺序为西北、东北、西南、东南，列顺序为晴、高温、沙尘暴。`horizon` 按行动日计，0 表示今天。隐藏矩阵模式暂不支持。

## 离线开发的两个入口

### 训练或采集金山样本

```python
from ai.common import MineTask, options
from ai.reinforcement.agent import Agent  # B 换成 ai.planning.agent
from ai.splits import SPLITS

agent, task = Agent(), MineTask()
scores = []
for seed in SPLITS["train"][:100]:
    agent.reset()
    s = task.reset(seed, open=True)
    while not s["end"]:
        choices = options(s)
        choice = agent.choose_at_mine(s) if "mine" in choices else "return"
        next_s, reward, done, info = task.step(choice)
        # 各自训练器在这里消费 (s, choice, reward, next_s, done)。
        s = next_s
    scores.append(s["score"])  # 包括尚未到矿就失败的对局
print(len(scores), sum(scores) / len(scores))
```

`MineTask.reset` 从第 0 日开始执行公共决策，返回到矿状态或途中终局。金山上可用 `route(s["map"])` 获取营地至金山的实际路线，函数在 [common.py](common.py)。采购统一为帐篷、指南针、25 食物、10 水。按进入地形耗时求最短路线，等耗时优先经过更多绿洲，再按编号序列字典序取小。原路返回，可补水时自动补。此处的采金决策只有一次或多次，整局模拟并未跳过消耗和失败判定。

### 逐步调试或完整游戏评测

```python
from ai import DesertGoldEnv
from ai.common import FixedAgent
from ai.contracts import legal_actions

env, agent = DesertGoldEnv(), FixedAgent()
agent.reset()
s = env.reset(seed=20261124, open=True)
while not s["end"]:
    action = agent.select_action(s)
    s, reward, done, info = env.step(action)
print(s["end"], env.get_score())
```

| 接口 | 行为 |
|---|---|
| `get_observation()` | 独立副本。按行编号 0–48，位置为 `pos`。历史行动当天的落点天气在 `history`，当前决策日的观测在 `weather`。 |
| `get_legal_actions()` | 与 `state["legal"]` 相同的压缩格式。用 `legal_actions(state)` 展开所有可执行动作及整数购买量。不要把不同状态的列表下标当成固定动作编号。 |
| `step(action)` | 接收字典。如 `{"action":"buy","item":"food","count":40}` 或 `{"action":"move","target":1}`。非法动作抛出 `ValueError`，局面不变。 |
| `reward, done, info` | 中途奖励 0，终局为原始总分。用 done 判断结束，超时奖励也为 0。info 包含 `span, day_delta, end, score`，分别表示耗时、日期差、原因和终分。对组合返程动作，span 累加所有动作耗时。 |
| `open` | 显式传 True 为主实验，原始环境缺省 False。公开时 `matrix` 的每个整数除以 20 得概率，`initial` 是四区第 0 日天气。种子仅终局返回。 |

策略只接收 state。禁止向策略传递环境、种子、恢复文件或未来天气。B 如需模拟备选决策，应独立采样可能的未来。初始采购若将资金花光且缺食物或水会无动作可选，完整游戏自定义采购时需为两者留预算。

## 统一评测与比较

```bash
python -m ai.evaluate --agent fixed --split train --limit 1000
python -m ai.evaluate --agent cash --split demo
python -m ai.evaluate --agent a --split validation --csv runs/a-v1.csv
python -m ai.evaluate --agent b --split validation --csv runs/b-v1.csv
python -m ai.compare runs/a-v1.csv runs/b-v1.csv
```

- 评测从第 0 日开始。默认公开天气模型，`--hidden` 单独评测隐藏模式。CSV 已存在时换一个文件名。配对工具按划分、可见模式、种子对齐，拒绝重复行或错配，输出第一个文件减第二个文件的平均分差及胜平负。
- [splits.json](splits.json) 中区间是 Python 左闭右开范围。训练 0–999999，验证 1000000–1000999，最终测试 2000000–2004999，演示 20261124。模型自己的随机数取 17、29、43。先用验证集选模型，双方冻结后再跑 `--split test`。限时用相同的 `--limit 500`。
- `mean_score` 覆盖全部对局，`mine_count` 和 `mean_score_given_mine` 单列活着抵达金山的样本。带金、空手、死亡、超时四种比例按全部局数计算。决策时间是单步平均毫秒，包含策略内部预测，不含环境推进。
- 新采购条件下，固定采三次在公开模式种子 0–999 的测试中，745 局到矿，0 局带金结算，1000 局给养耗尽，均分 −10000。此采购用尽现金且只有 25 份食物，固定路线往返至少消耗 24 食，采一次再消耗至少 2 食，因而无法带金生还。旧采购的参考值不能与新条件混用。

## 共用日志与断点

[tracking.Run](tracking.py) 是可选的标准库工具，适合小型 JSON 状态。每个实验使用独立的本地目录。每次实际参数更新后立即调用一次 `run.update(loss=..., lr=..., seconds=..., episode=..., snapshot=...)`，目标和步数按参数更新计算。传入本步损失或 TD 误差，耗时单位为秒。snapshot 是无参函数，仅在实际保存时调用。

- 用 `with Run("runs/a-17", target=10000) as run:` 创建新实验。每步刷新 `updates.jsonl`，第 1 步、此后约每 30 分钟及目标步自动原子替换 `latest.json`，与验证无关。可另调 `run.save(snapshot)`。同目录仅允许一个写入者。
- snapshot 返回至少有 `model`、`optimizer`、`sampler` 的字典。无优化器时可用空字典。保存权重、学习率/探索进度、训练配置、数据游标和局中 `task.state_dict()`。还要包含实际使用的调度器、独立 RNG、混合精度等。仅 Python 全局 random 自动保存和恢复。张量、元组键或其他专用状态须由训练器编码并反向恢复，不能直接交给 JSON。
- 用同目录 `Run(..., resume=True)` 读回。根据 `run.restored` 恢复参数和采样器，`task.load_state_dict(...)` 重放金山任务并返回当前状态。`run.step` 为当前完成步，`run.saved_step` 为可恢复步。日志按 session 区分重启前后的重复步号。训练器须从自己的实际入口做一次短跑和恢复后继续更新的检查。
- 断点包含环境种子，仅供训练器恢复，不能作为策略特征。不要提交权重、轨迹或运行目录。

## 与 Godot 核对

可选的离线一致性测试使用 Godot 4.5 或现有桌面程序作为脚本引擎。将路径替换成本机路径。

```bash
python -m ai.tests.parity "path/to/DesertGold.exe" --count 1000
```

脚本直接运行仓库的 `game.gd`，比较整份可见状态与动作是否合法，包括示例局和指定数量的开发局。不会打开主场景或连接玩家存档。可执行文件本身不随仓库分发。

实际游戏联调用 [GodotEnv](godot.py)。先在游戏按 Ctrl+I，使用 `with GodotEnv() as live:`，仅读取时调用 `live.get_observation()`。**调用 live.reset 会替换当前存档，live.step 会改变真实游戏进度。** 不要用它批量训练，也不要在连接期间混入手动操作。
