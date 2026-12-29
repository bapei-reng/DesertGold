# Desert Gold · 课程提交材料

- [可运行代码](code/) 和 [复现说明](code/README.md)。这一份合并了两条开发分支的相关代码、训练权重和最终评测记录。根目录的历史开发版本继续保留。
- [四人报告上传区](report/) 和 [章节分工与核对清单](report/ASSIGNMENTS.md)。
- [合稿区](report/final/) 用于存放完成后的统一报告。

## 复现与打包

在仓库根目录运行以下命令。Python 3.10+ 可以直接核对逐局记录，运行智能体另需支持 C++17 的 g++。

```bash
cd submission/code
python verify.py
python -m ai.bellman_planning --seed 65010196
cd ../..
```

如需从当前提交重新打包代码，在本地仓库根目录运行以下命令。它只包含已提交的代码子目录，不包含报告草稿。

```bash
git archive --format=zip --prefix=DesertGold/ -o DesertGold_Code.zip HEAD:submission/code
```

本目录用于组内协作。最终报告和代码仍须由一人在 Gradescope 的 Project - Report and Code Submission 中上传，添加全部四名组员。截止时间为 2027 年 1 月 15 日 23:59 CST，不接受迟交。
