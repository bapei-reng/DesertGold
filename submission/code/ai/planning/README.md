# 金山决策策略

## 输入与输出

策略的核心入口是 `Agent.choose_at_mine(state)`。输入为游戏提供的可见状态，输出为 `"mine"` 或 `"return"`。外部程序负责采购、前往金山和执行动作。`"return"` 是决策结果，需要由控制程序转换为逐步返程和结算动作。

```python
from ai.planning.agent import Agent

agent = Agent(samples=256, max_mines=3, seed=17)
agent.reset()  # 每局开始时调用一次

# state 是游戏在金山上返回的可见状态
choice = agent.choose_at_mine(state)
```

状态需要提供日期、位置、金钱、食物、水、黄金、装备、地图、历史天气、当前天气、公开天气转移矩阵和合法动作等字段，格式与公共环境一致。首次接入时使用 `open=True`。如果没有合法采金动作，策略返回 `"return"`。不接收真实未来天气或对局种子。

每次决策估计现在返程、再采 1 次、2 次、3 次后返程的平均得分。每个候选方案使用相同的随机天气样本。智能体只执行当前一次决定，采金后用新状态重新估计。每个候选方案模拟连续采指定次数再返程，这不是对未来所有可能决策的完整搜索。

带指南针时，默认沿公共固定路线返回。没有指南针时，模拟沙尘暴造成的偏移，并从实际落点重新选择到营地的最短时间路径。估计与完整游戏适配器使用相同寻路方式。固定条件 `Agent` 的规划不包括村庄采购或主动绕行补给；自由采购/路径规划是单独扩展，见下文。

## 修改规则配置

[`rules.py`](rules.py) 的 `PlanningRules` 集中了期限、资源消耗、采金量、负重、绿洲补水、金价和终局得分。默认值对应当前游戏规则。构造时可替换个别字段：

```python
from ai.planning.agent import Agent
from ai.planning.rules import PlanningRules

rules = PlanningRules(
    load_limit=None,     # 模拟时取消负重限制
    refill_target=25,    # 绿洲补水目标
    allow_refill=True,
)
agent = Agent(rules=rules, samples=256, max_mines=3)
```

`food_consumption`、`water_consumption`、`water_with_tent` 按晴、高温、沙尘暴的顺序给出普通行动消耗。采金消耗再乘以 `mining_multiplier`。`load_limit=None` 表示无负重上限。食物和水的初始数量来自状态，不在策略中固定。

**这个配置只改变策略内部的预测，不会修改游戏规则、合法动作或初始采购。** 配置必须与真实环境及控制程序一致，否则策略会根据错误的规则评估。`state["legal"]` 仍由环境决定。队友确定规则后，应同时更新环境和策略配置，并用一致性测试核对。

可以通过 `Agent(path=...)` 注入从营地 0 到金山 48 的相邻格路线。当前自定义固定路线要求携带指南针，使用完整游戏适配器时实际行进也沿此路线。默认路线使用公共代码。更复杂的村庄购物、带偏移的自定义路线需要另外实现。

`Agent(weather_model=...)` 可以注入遵守公共天气接口的预测模块。当前天气轨迹生成仍需要状态中有公开转移矩阵；隐藏矩阵模式尚未实现。默认 `Weather` 模块读取可见天气历史并计算各区概率。

## 与完整游戏的关系

`Agent.select_action(state)` 是为当前公共环境保留的适配器。开局沿用 `ai.common.PACK`，没有自主采购算法；默认根据规则在绿洲补水，按路线出发和返程。若队友修改采购方式，可以只使用 `choose_at_mine`，由他们的控制程序完成其余行动。

```bash
python -m unittest ai.tests.test_planning_value -v
python -m unittest discover -s ai/tests -v
```

测试覆盖默认规则、规则参数变化、返程与游戏环境的一致性、无指南针时的天气偏移，以及输入验证。通过测试说明实现与所测规则一致，并不代表已经在新规则下验证策略效果。

## 自由采购与路径规划扩展

`joint_agent.JointAgent` 是独立的 balanced 扩展：第 0 天同时选择采购、帐篷、路径（直达或经村庄/绿洲）和采矿天数，并允许村庄补给与绿洲补水。它只使用公开信息，无可行计划时回退到固定 PACK 的 `Agent`。这是与 `balanced_mining` 固定条件主实验分开的对比实验，不能把两者的分数当作同条件增益。

```python
from ai.planning.joint_agent import JointAgent

agent = JointAgent(samples=64, max_mines=6, seed=17)
agent.reset()
```

实验、复现命令、开发集/验证集结果和限制见 [`experiments/joint_free_supply/README.md`](experiments/joint_free_supply/README.md)。
