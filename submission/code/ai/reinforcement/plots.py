"""Headless PNG figures. All inputs are recorded data, including the selected step."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, PercentFormatter

from .recording import load

INK = "#183349"
TEAL = "#007E77"
AMBER = "#B45A18"
BLUE = "#3564AB"
GREY = "#718698"


def read(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def canvas(title, note, n=2, widths=None):
    fig, axes = plt.subplots(1, n, figsize=(12.8, 7.2), squeeze=False, width_ratios=widths)
    fig.subplots_adjust(left=.085, right=.965, bottom=.18, top=.76, wspace=.35)
    fig.text(.055, .895, title, weight="bold", fontsize=22, color=INK)
    fig.text(.055, .061, note, color="#475F70", fontsize=11)
    for ax in axes[0]:
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.spines["bottom"].set_color("#AABAC4")
        ax.tick_params(length=0, labelsize=11, colors=INK, pad=7)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE7EC")
    return fig, axes[0]


def save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def lines(ax, rows, series, title, *, pct=False, x="step"):
    for key, label, color in series:
        ax.plot([int(r[x]) for r in rows], [float(r[key]) for r in rows],
                label=label, color=color, marker="o", ms=4, lw=2.5)
    if pct:
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_title(title, loc="left", pad=16, color=INK, fontsize=15)
    ax.set_xlabel("Mine decision day" if x == "day" else "Parameter updates", color=INK, labelpad=8)
    if x == "day":
        ax.set_xticks([int(r[x]) for r in rows])
    if len(series) > 1:
        ax.legend(frameon=False, fontsize=10, ncol=2, loc="best")


def draw(root, results, decisions, selected, meta):
    folder = root / "figures"
    folder.mkdir()
    variant = meta["variant"]
    cohort = f"{results[0]['split']}  /  n = {results[0]['episodes']:,}  /  open weather matrix"
    seeds = f"seeds {results[0]['seed_first']}–{results[0]['seed_last']}"
    curve = read(root / "validation.csv")
    best = meta["validation"]["chosen_step_or_candidate"]
    fig, (a, b) = canvas("Validation performance across training",
                         f"Agent A  /  {variant}  /  {curve[0]['episodes']} games per point  /  selected update {best:,}")
    lines(a, curve, [("mean_score", "Mean score", TEAL)], "Mean score across all games")
    a.axvline(best, color=GREY, ls="--")
    lines(b, curve, [("gold_rate", "Gold", TEAL), ("death_rate", "Death", AMBER),
                     ("empty_rate", "Empty", BLUE)], "Outcome rates", pct=True)
    save(fig, folder / "validation.png")

    stats = read(root / "rl_diagnostics.csv")
    fig, (a, b) = canvas("Learning signal and exploration",
                         f"Agent A  /  {variant}  /  interval means exclude forced returns for choice rates")
    lines(a, stats, [("mean_abs_td_error", "TD error", TEAL)], "Mean absolute TD error", x="step_end")
    for r in stats:
        count = int(r["mine_choices"]) + int(r["return_choices"])
        for k in ("mine_choices", "exploratory_choices"):
            r[k] = int(r[k]) / count if count else float("nan")
    lines(b, stats, [("mine_choices", "Mine", TEAL), ("exploratory_choices", "Explore", BLUE)],
          "Observed decision rates", pct=True, x="step_end")
    save(fig, folder / "learning.png")

    snapshots = [load(root / r["weights_file"])["weights"] for r in stats]
    fig, axes = canvas("How the feature weights changed",
                       "Four largest absolute final weights per action  /  linear Q model")
    for ax, action in zip(axes, ("mine", "return")):
        keys = sorted(snapshots[-1][action], key=lambda k: -abs(snapshots[-1][action][k]))[:4]
        for key, color in zip(keys, (TEAL, BLUE, AMBER, GREY)):
            ax.plot([int(r["step_end"]) for r in stats],
                    [s[action].get(key, 0) for s in snapshots],
                    label=key.replace("_", " "), color=color, marker="o", ms=3, lw=2)
        ax.set_title(action.capitalize(), loc="left", pad=16, color=INK, fontsize=15)
        ax.set_xlabel("Parameter updates", color=INK, labelpad=8)
        if keys:
            ax.legend(frameon=False, fontsize=10, loc="best")
    save(fig, folder / "weights.png")

    fig, (ax,) = canvas("How each expedition ended", f"{cohort}  /  {seeds}  /  selected update {best:,}", 1)
    fig.subplots_adjust(left=.22, top=.73, bottom=.22)
    labels = ["Gold cashed out", "Empty settlement", "Supplies depleted", "Timeout"]
    keys = ["gold_rate", "empty_rate", "death_rate", "timeout_rate"]
    for i, r in enumerate(results):
        start = 0
        for key, label, color in zip(keys, labels, [TEAL, BLUE, AMBER, GREY]):
            v = r[key]
            ax.barh(1-i, v, left=start, height=.48, color=color, label=label if i == 0 else None)
            if v >= .08:
                ax.text(start + v / 2, 1-i, f"{v:.1%}", color="white", ha="center",
                        va="center", weight="bold", fontsize=13)
            start += v
    ax.grid(False)
    ax.set_yticks([1, 0], [f"{name}\nMean {r['mean_score']:,.1f}" for name, r in
                          zip([f"A / {variant}", "Fixed 3"], results)])
    ax.set_xlim(0, 1)
    ax.set_xticks([0, .2, .4, .6, .8, 1])
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc="lower left", bbox_to_anchor=(-.01, 1.02), ncol=4, frameon=False, fontsize=11)
    save(fig, folder / "outcomes.png")

    comparison = load(root / "paired_summary.json")
    ci = comparison["interval_95"]
    fig, (a, b) = canvas("Score difference on matched games",
                         f"{cohort}  /  {seeds}  /  95% paired bootstrap interval, 10,000 resamples")
    delta = sorted(int(r["delta"]) for r in read(root / "paired.csv"))
    a.axhline(0, color=GREY, lw=1)
    a.plot(range(1, len(delta) + 1), delta, color=BLUE, lw=2, marker=".", ms=3)
    a.set_title("A minus Fixed 3, in points", loc="left", pad=15, color=INK)
    a.set_xlabel("Game rank by score difference")
    counts = [comparison[k] for k in ("a_wins", "ties", "b_wins")]
    bars = b.barh(["A wins", "Tie", "Fixed 3 wins"], counts, color=[TEAL, GREY, AMBER], height=.55)
    b.bar_label(bars, padding=6, color=INK)
    b.invert_yaxis()
    b.grid(False)
    b.set_xlim(0, max(counts) * 1.24)
    b.set_xlabel("Number of games")
    b.set_title(f"Mean difference {comparison['mean_a_minus_b']:+,.1f} points\n"
                f"95% interval [{ci['lower']:+,.1f}, {ci['upper']:+,.1f}]",
                loc="left", pad=15, color=INK)
    save(fig, folder / "paired.png")

    contrib = {k: [] for k in selected}
    with (root / "q_contributions.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            seed = int(row["seed"])
            if selected.get(seed) == int(row["step_index"]):
                contrib[seed].append((row["feature"], float(row["contribution"])))
    for seed, step in selected.items():
        ds = decisions[seed]
        d = next(r for r in ds if r["step_index"] == step)
        fig, (a, b) = canvas(f"Mine or return?   Day {d['day']}  /  A chose {d['choice']}",
                             f"{cohort}  /  seed {seed}  /  first difference from Fixed 3  /  Q in 10,000 score units")
        lines(a, [r for r in ds if not r["forced"]], [("value_mine", "Mine", TEAL),
              ("value_return", "Return", AMBER)], "Action values", x="day")
        lines(b, ds, [("food", "Food", BLUE), ("water", "Water", TEAL)],
              "Remaining supplies (units)", x="day")
        for axis in (a, b):
            axis.axvline(d["day"], color=GREY, ls="--")
        save(fig, folder / f"case-{seed}.png")

        vals = sorted(contrib[seed], key=lambda pair: abs(pair[1]))[-8:]
        fig, (ax,) = canvas("Which features favored mining or returning?",
                             f"Seed {seed}  /  day {d['day']}  /  top 8 by absolute contribution  /  "
                             f"all features: Q(mine) - Q(return) = {d['value_mine'] - d['value_return']:+.3f}", 1)
        fig.subplots_adjust(left=.28)
        ax.grid(False)
        ax.axvline(0, color=GREY, lw=1)
        ax.barh([k.replace("_", " ") for k, _ in vals], [v for _, v in vals],
                color=[TEAL if v > 0 else AMBER for _, v in vals], height=.66)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6))
        ax.set_title("Negative favors return     /     Positive favors mining", loc="left", color=INK, pad=14)
        save(fig, folder / f"contributions-{seed}.png")


def ablation(paths, out):
    configs = [load(p / "config.json") for p in paths]
    groups = [c.pop("features") for c in configs]
    if len(set(groups)) != len(paths) or any(c != configs[0] for c in configs):
        raise ValueError("Compare different feature sets under identical training settings")
    curves = [read(p / "validation.csv") for p in paths]
    if any([r["step"] for r in c] != [r["step"] for r in curves[0]] for c in curves):
        raise ValueError("Validation intervals differ")
    out.mkdir(parents=True, exist_ok=False)
    for key, title in [("mean_score", "Mean score"), ("gold_rate", "Gold return rate"),
                       ("empty_rate", "Empty settlement rate")]:
        fig, (ax,) = canvas("Feature comparison   /   " + title,
                            f"Validation  /  n = {configs[0]['validation_games']} per point  /  "
                            f"training seed {configs[0]['seed']}", 1)
        for group, rows, color in zip(groups, curves, [BLUE, AMBER, TEAL]):
            lines(ax, rows, [(key, group, color)], title, pct=key.endswith("rate"))
        ax.legend(frameon=False, ncol=3)
        save(fig, out / (key + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    ablation(args.runs, args.out)
