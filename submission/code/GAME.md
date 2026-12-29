# 沙漠掘金 | Godot 4.5

**AI 开发入口**　[安装与自测、A/B 接入、离线评测](ai/README.md) · [双人分工与实验约定](AI_COLLABORATION.md)

在仓库根目录运行 `python -m ai.smoke` 可离线检查公共接口。Python 3.10+，无需启动游戏或安装第三方包。

导入 project.godot 后按 F5。按 Ctrl+I 开启或关闭本机 AI，或启动时附加 -- --ai。无需安装插件。只允许一个客户端，信任本机程序时开启，关闭接口会断开连接。手动和程序操作共享实时进度，reset 会替换存档。

「设置新远征」默认选择平衡规则。开局 1,100 元，指南针 60 元、40 磅，帐篷 150 元、140 磅。取消勾选即可用经典规则。接口和离线环境的 reset 默认使用经典规则，可显式传入 `rules="balanced"` 试玩。先前的模型和结果使用经典规则。规则明细见 [rules.txt](rules.txt)。

在工程目录运行 python client.py 只读取状态。接入自己的策略时可使用

```python
from client import Expedition
env = Expedition()
s = env.act('reset', seed=20261124, open=True)
env.act('buy', item='food', count=20)
env.act('buy', item='water', count=20)
env.act('buy', item='compass')
s = env.act('begin')
s = env.act('move', target=s['legal']['moves'][0])
print(s['legal'])
env.close()
```

TCP 127.0.0.1:17535，UTF-8，每行一个 JSON，请求后等一行响应。例 {"action":"state"} 返回 {"ok":true,"state":{...}}。非法操作 ok=false，局面不变。其他 action 包括 stay、mine、refill、settle。reset 可省略 seed，open 默认 false。buy 支持 food water tent compass。

legal.moves 是可走目标，legal.buy 为各项最大购买量，legal.actions 为其他当前可执行动作。map 与 pos 按行编号 0 到 48。region 0 到 3 依次西北、东北、西南、东南，行从 3、列从 4 开始分区。weather 0 晴 1 高温 2 沙尘暴。公开局 matrix 每项除以 20 得概率，initial 为初始天气。end 非空表示结束，score 为最终得分。history 是行动记录，extras 是待入账附加操作。无内置模型。


