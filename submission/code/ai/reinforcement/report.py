"""Generate A's reproducible bundle. The test split requires an explicit request."""

import argparse
import copy
import csv
import math
import random
import shutil
from pathlib import Path

from ai.common import FixedAgent
from ai.compare import compare
from ai.splits import SPLITS
from ai.tracking import _atomic_json, _timestamp
from .agent import Agent, DEFAULT_RUN
from .audit import audit, audit_training
from .recording import (TEMPLATES, conditions, digest, load, metadata, run_path, table)
from .traces import export_games, training_samples


def bootstrap(delta):
    # Paired resampling of scenarios, conditional on the two frozen models.
    rng = random.Random(17)
    n = len(delta)
    means = sorted(sum(rng.choices(delta, k=n)) / n for _ in range(10000))

    def percentile(p):
        index = (len(means) - 1) * p
        i = int(index)
        return means[i] + (index - i) * (means[i + 1] - means[i])

    return dict(method="paired percentile bootstrap, linear interpolation",
                resamples=10000, rng_seed=17, lower=percentile(.025), upper=percentile(.975))


def paired(folder, a, b):
    ra, da, ma = a
    rb, db, mb = b
    def keyed(rows):
        values = {(r["split"], r["open"], r["seed"]): r["score"] for r in rows}
        if not values or len(values) != len(rows):
            raise ValueError("Empty evaluation or duplicate scenario")
        return values
    scores = compare(keyed(ra), keyed(rb))
    summary = dict(run_id_a=ma["run_id"], run_id_b=mb["run_id"],
                   split=ma["split"], open=ma["open"], **scores)
    peers = {r["seed"]: r for r in rb}
    rows = []
    for x in ra:
        seed = x["seed"]
        y = peers[seed]
        if x["reached_mine"] != y["reached_mine"] or (
                not x["reached_mine"] and x["score"] != y["score"]):
            raise ValueError(f"Incompatible trip to mine on seed {seed}")
        divergence = dict(first_divergence_step=None, first_divergence_day=None,
                          choice_a=None, choice_b=None)
        for u, v in zip(da[seed], db[seed]):
            if any(u[k] != v[k] for k in ("step_index", "day", "food", "water", "gold",
                                          "weather", "choices", "pos")):
                raise ValueError(f"Incompatible decision inputs on seed {seed}")
            if u["choice"] != v["choice"]:
                divergence.update(first_divergence_step=u["step_index"], first_divergence_day=u["day"],
                                  choice_a=u["choice"], choice_b=v["choice"])
                break
        if not divergence["choice_a"] and (len(da[seed]) != len(db[seed]) or x["score"] != y["score"]):
            raise ValueError(f"Unexplained difference on seed {seed}")
        rows.append(dict(run_id_a=ma["run_id"], run_id_b=mb["run_id"], split=x["split"],
                         open=x["open"], seed=seed, score_a=x["score"], score_b=y["score"],
                         delta=x["score"] - y["score"], end_a=x["end"], end_b=y["end"],
                         gold_returned_a=x["gold_returned"], gold_returned_b=y["gold_returned"],
                         **divergence))
    if not math.isclose(ma["mean_score"] - mb["mean_score"], scores["mean_a_minus_b"], abs_tol=1e-8):
        raise ValueError("Paired delta mismatch")
    summary["interval_95"] = bootstrap([r["delta"] for r in rows])
    table(folder, "model_comparison.csv", [ma, mb])
    table(folder, "paired.csv", rows)
    _atomic_json(folder / "paired_summary.json", summary)
    return rows, summary


def cases(folder, pairs, decisions):
    groups = {
        "双方带金，采金次数不同": lambda r: min(r["gold_returned_a"], r["gold_returned_b"]) > 0
            and r["gold_returned_a"] != r["gold_returned_b"],
        "仅 A 带金": lambda r: r["gold_returned_a"] > 0 == r["gold_returned_b"],
        "仅固定策略带金": lambda r: r["gold_returned_b"] > 0 == r["gold_returned_a"],
        "双方均未结算": lambda r: "已结算" not in (r["end_a"], r["end_b"]),
    }
    text = ["# A 与固定采三次的复盘", "",
            "每类选有决策分歧的最小种子。统计范围是本次评测的全部局。"
            "无分歧失败也计入类别总数。固定策略不用 Q 值。", "",
            "按 seed 和 step_index 关联 decisions.jsonl.gz、q_contributions.csv 和轨迹。"
            "模型摘要与重放命令见 manifest.json，完整对照见 paired.csv。"]
    selected = {}
    for label, match in groups.items():
        group = [r for r in pairs if match(r)]
        text.extend(["", f"## {label}（共 {len(group)} 局）", ""])
        first = min((r for r in group if r["choice_a"]), key=lambda r: r["seed"], default=None)
        if first is None:
            text.append("没有符合条件的分歧案例。")
            continue
        seed, step = first["seed"], first["first_divergence_step"]
        selected[seed] = step
        d = next(q for q in decisions[seed] if q["step_index"] == step)
        text.extend([f"- 种子 {seed}，动作 {step}，第 {d['day']} 日，天气编号 {d['weather']}，"
                     f"食物 {d['food']}、水 {d['water']}、黄金 {d['gold']} 磅。",
                     f"- A 选择 {first['choice_a']}，固定策略选择 {first['choice_b']}。"
                     f"Q(mine)={d['value_mine']:.5f}，Q(return)={d['value_return']:.5f}（归一化）。",
                     f"- A {first['end_a']}，得 {first['score_a']} 分。"
                     f"固定策略{first['end_b']}，得 {first['score_b']} 分。差值 {first['delta']:+}。"])
    (folder / "cases.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    return selected


def overview(root, meta, results, summary, selected):
    t, v, ev = meta["training"], meta["validation"], meta["evaluation"]
    with (root / "validation.csv").open(encoding="utf-8-sig") as f:
        last = list(csv.DictReader(f))[-1]
    split = {"validation": "验证集（用于选模）", "test": "测试集", "train": "开发联调",
             "demo": "单局演示"}[ev["split"]]
    lines = [f"# {split} · A 组 {meta['variant']} 与固定采三次", "",
             f"公开天气矩阵，种子 {ev['seed_first']}–{ev['seed_last']}，共 {ev['episodes']:,} 局。"
             "本表只比较 A 和公共基线，同学的 B 组模型需另行配对。", "",
             f"训练种子 {t['training_rng']}，完成 {t['completed_updates']:,} 次更新，"
             f"可恢复至第 {t['checkpoint_step']:,} 步，用时 {t['duration_seconds']:.1f} 秒。"
             f"按全局验证均分选第 {v['chosen_step_or_candidate']:,} 步（{v['mean_score']:,.2f} 分），"
             f"末轮验证均分 {float(last['mean_score']):,.2f} 分。", "",
             "| 策略 | 全局均分 | 到矿 | 带金 | 空手 | 给养耗尽 | 超时 | 每步决策耗时（毫秒） |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in results:
        lines.append(f"| {r['variant']} | {r['mean_score']:,.2f} | {r['mine_rate']:.2%} | "
                     f"{r['gold_rate']:.2%} | {r['empty_rate']:.2%} | {r['death_rate']:.2%} | "
                     f"{r['timeout_rate']:.2%} | {r['mean_decision_ms']:.5f} |")
    ci = summary["interval_95"]
    lines.extend(["", f"A 胜 {summary['a_wins']} 局，平 {summary['ties']} 局，"
                  f"负 {summary['b_wins']} 局。A 减固定策略的平均分差为 {summary['mean_a_minus_b']:+,.2f} 分。"
                  f"配对重采样 95% 区间为 [{ci['lower']:+,.2f}, {ci['upper']:+,.2f}] 分。"
                  "该区间只反映固定版本在这批局面上的波动。所有比率以全体局数为分母。", "",
                  "[验证曲线数据](validation.csv) · [两组总表](model_comparison.csv) · "
                  "[逐局分差](paired.csv) · [分歧复盘](cases.md) · [校验结果](audit.json)"])
    if (root / "figures").is_dir():
        lines += ["", "## 图表", ""]
        for name, label in [("validation", "验证表现"), ("learning", "TD 误差与策略变化"),
                            ("weights", "特征权重"), ("outcomes", "终局分布"), ("paired", "配对分差")]:
            lines.append(f"![{label}](figures/{name}.png)")
        for seed in selected:
            lines += ["", f"### 种子 {seed}", "", f"![金山决策](figures/case-{seed}.png)",
                      f"![特征贡献](figures/contributions-{seed}.png)"]
    lines.extend(meta["missing_fields"])
    (root / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build(run, *, split, limit=None, out=None, plots=True):
    run = Path(run)
    seeds = SPLITS[split]
    if split == "train" and limit != 100:
        raise ValueError("For development only, use --split train --limit 100")
    if limit is not None:
        if not 1 <= limit <= len(seeds):
            raise ValueError("Limit outside split")
        seeds = seeds[:limit]
    if split == "test" and len(seeds) not in (500, 5000):
        raise ValueError("Use the common 500 or 5000 test games")
    path = run / "best.json"
    meta = load(run / "manifest.json")
    if digest(path) != meta["artifacts"]["frozen_model_sha256"]:
        raise ValueError("Frozen model hash mismatch")
    if digest(run / "config.json") != meta["artifacts"]["config_sha256"]:
        raise ValueError("Config hash mismatch")
    training_checks = audit_training(run, meta)
    model = Agent(path)
    root = out or run / f"report-{split}-{len(seeds)}"
    root.mkdir(parents=True, exist_ok=False)
    partial = root / "INCOMPLETE"
    partial.write_text("Unfinished export. Use a new --out to retry.", encoding="utf-8")
    baseline = root / "fixed"
    baseline.mkdir()
    for name in ("config.json", "validation.csv"):
        shutil.copyfile(run / name, root / name)
    shutil.copytree(run / "weights", root / "weights")
    training_samples(root, load(run / "latest.json")["state"]["recording"]["samples"])
    tag = f"{run.name}-{root.name}"
    with (run / "rl_diagnostics.csv").open(encoding="utf-8-sig") as stream:
        table(root, "rl_diagnostics.csv", (dict(r, run_id=tag) for r in csv.DictReader(stream)))
    meta.update(run_id=tag, evaluation=conditions(split, seeds),
                evaluation_source=metadata(), evaluation_started_at=_timestamp())
    meta["trace_coverage"] += " All evaluation actions and all mine decisions, including forced."
    meta["artifacts"].update(frozen_model_path=run_path(path), log_path=run_path(run / "updates.jsonl"))
    command = (f'python -m ai.reinforcement.report --run "{run_path(run)}" '
               f'--split {split} --limit {len(seeds)}')
    meta["commands"].update(evaluate=command, replay=command + ' --out "<NEW_OUTPUT>"')
    fixed = load(TEMPLATES / "manifest.json")
    fixed.update(meta["evaluation_source"], agent="fixed", variant="fixed-3", run_id=tag + "-fixed",
                 model_version="fixed-3", split_version=meta["split_version"],
                 started_at=_timestamp(), evaluation=copy.deepcopy(meta["evaluation"]),
                 trace_coverage="All evaluation actions and decisions. No learned values.",
                 missing_fields=[], notes="Deterministic control, no fitted parameters")
    fixed["commands"].update(evaluate=command, replay=meta["commands"]["replay"])
    fixed["evaluation"]["mining_count_limit"] = 3
    a = export_games(root, model, meta, seeds)
    if split == "validation" and len(seeds) == meta["validation"]["seed_last"] - seeds[0] + 1:
        if not math.isclose(a[2]["mean_score"], meta["validation"]["mean_score"]):
            raise ValueError("Frozen model did not reproduce its selected validation mean")
    b = export_games(baseline, FixedAgent(), fixed, seeds)
    fixed["finished_at"] = _timestamp()
    fixed["artifacts"]["outputs"] = sorted(p.name for p in baseline.iterdir())
    _atomic_json(baseline / "manifest.json", fixed)
    pairs, summary = paired(root, a, b)
    selected = cases(root, pairs, a[1])
    if plots:
        try:
            from .plots import draw, matplotlib
            meta["chart_library"] = f"matplotlib {matplotlib.__version__}"
            draw(root, [a[2], b[2]], a[1], selected, meta)
        except ImportError as error:
            meta["missing_fields"].append(f"Plots unavailable: {error}")
            print("Charts skipped:", error)
    _atomic_json(root / "manifest.json", meta)
    checks = audit(root)
    checks["training"] = training_checks
    _atomic_json(root / "audit.json", checks)
    overview(root, meta, [a[2], b[2]], summary, selected)
    meta["evaluation_finished_at"] = _timestamp()
    meta["artifacts"]["outputs"] = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                                          if p.is_file() and p != partial)
    _atomic_json(root / "manifest.json", meta)
    partial.unlink()
    print(f"Audit passed. Report {root}: {len(pairs)} paired games, A - fixed = {summary['mean_a_minus_b']:+.2f}")
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--split", choices=["train", "validation", "test", "demo"], default="validation")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path, help="fresh output directory")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    build(args.run, split=args.split, limit=args.limit, out=args.out, plots=not args.no_plots)
