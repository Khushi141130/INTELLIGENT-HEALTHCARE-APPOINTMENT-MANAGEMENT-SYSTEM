"""Draw the paper's analysis figures from datasets/results/comparison/.

    python datasets/tools/make_figures.py      (needs matplotlib)

Writes PNG files to datasets/results/figures/.
"""
from __future__ import annotations

import csv
import json
import random
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "datasets" / "results" / "comparison"
FIG = ROOT / "datasets" / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
CFG = [("fcfs", "FCFS", AQUA), ("priority_only", "Priority-only", ORANGE), ("proposed", "Proposed engine", BLUE)]
URG = ["routine", "soon", "urgent", "critical"]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 200})

S = json.loads((RES / "summary.json").read_text())
runs = list(csv.DictReader(open(RES / "workload_runs.csv")))
scal = list(csv.DictReader(open(RES / "scaling_runs.csv")))


def grid(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", facecolor="white")
    plt.close(fig)
    print("saved", name)


def pareto(counts, name, xlabel):
    items = sorted(counts.items(), key=lambda kv: -kv[1])
    import textwrap
    labels = ["\n".join(textwrap.wrap(k, 16)) for k, _ in items]
    vals = [v for _, v in items]
    tot = sum(vals)
    cum, acc = [], 0
    for v in vals:
        acc += v
        cum.append(100 * acc / tot)
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    bars = ax.bar(range(len(vals)), vals, color=BLUE, width=0.6)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:,}", ha="center", va="bottom", fontsize=9, color=INK)
    ax.set_xticks(range(len(vals)), labels, fontsize=8.5)
    ax.set_ylabel(xlabel)
    grid(ax)
    ax2 = ax.twinx()  # cumulative percent: the Pareto convention, same categories
    ax2.plot(range(len(vals)), cum, color=INK, marker="o", markersize=5, linewidth=1.6)
    for i, c in enumerate(cum):
        ax2.text(i, c + 3, f"{c:.0f}%", ha="center", fontsize=8.5, color=INK2)
    ax2.set_ylim(0, 112)
    ax2.set_ylabel("Cumulative percent")
    ax2.spines["top"].set_visible(False)
    save(fig, name)


ov = S["loads_detail"]["overload"]
nm = S["loads_detail"]["normal"]

# Figure 1: Pareto of ablation violations (overload)
pareto(ov["priority_only"]["violations_by_rule"], "fig1_pareto_violations", "Broken rules (count)")

# Figure 2: placement by urgency, both loads, three configurations (valid placements only)
fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.7), sharey=True)
for ax, (load, L, title) in zip(axes, [("normal", nm, "Normal load (100 requests)"), ("overload", ov, "Overload (400 requests)")]):
    w = 0.26
    for j, (key, lab, col) in enumerate(CFG):
        vals = [L[key]["by_urgency"][u]["valid_placed_pct"] for u in URG]
        bars = ax.bar([i + (j - 1) * w for i in range(4)], vals, width=w - 0.03, color=col, label=lab)
    ax.set_xticks(range(4), [u.capitalize() for u in URG])
    ax.set_title(title, fontsize=10, color=INK)
    ax.set_ylim(0, 110)
    grid(ax)
axes[0].set_ylabel("Requests given a valid slot (%)")
axes[1].legend(frameon=False, fontsize=8, loc="lower right")
save(fig, "fig2_valid_placement_by_urgency")

# Figure 3: Pareto of unplaced reasons, proposed engine, overload
pareto(ov["proposed"]["unplaced_reasons"], "fig3_pareto_unplaced", "Requests not placed (count)")

# Figure 4: runtime histogram, proposed engine, normal load (30 batches)
rt = [float(r["runtime_ms"]) for r in runs if r["load"] == "normal" and r["config"] == "proposed"]
fig, ax = plt.subplots(figsize=(6.4, 3.4))
ax.hist(rt, bins=10, color=BLUE, edgecolor="white", linewidth=2)
med = statistics.median(rt)
ax.axvline(med, color=INK, linestyle="--", linewidth=1.4)
ax.set_ylim(0, ax.get_ylim()[1] * 1.18)
ax.text(med, ax.get_ylim()[1] * 0.95, f"median {med:.1f} ms", fontsize=9, color=INK, ha="center",
        bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
ax.set_xlabel("Engine runtime per 100-request batch (ms)")
ax.set_ylabel("Batches")
grid(ax)
save(fig, "fig4_runtime_histogram")

# Figure 5: individuals control chart, same runtimes in run order
cc = nm["control_chart"]
fig, ax = plt.subplots(figsize=(7.0, 3.4))
ax.plot(range(1, len(rt) + 1), rt, color=BLUE, marker="o", markersize=5, linewidth=1.6)
for y, lab, st in [(cc["center"], "center", "-"), (cc["ucl"], "UCL", "--"), (cc["lcl"], "LCL", "--")]:
    ax.axhline(y, color=INK2, linestyle=st, linewidth=1.1)
    ax.text(len(rt) + 0.6, y, f"{lab} {y:.1f}", va="center", fontsize=8.5, color=INK2)
ax.set_xlim(0.5, len(rt) + 5)
ax.set_xlabel("Batch in run order (seed)")
ax.set_ylabel("Runtime (ms)")
grid(ax)
save(fig, "fig5_control_chart")

# Figure 6: runtime vs batch size with linear and quadratic fits
xs = [int(r["requests"]) for r in scal]
ys = [float(r["runtime_ms"]) for r in scal]
rng = random.Random(1)
fig, ax = plt.subplots(figsize=(6.6, 3.7))
ax.scatter([x + rng.uniform(-5, 5) for x in xs], ys, s=26, color=BLUE, edgecolor="white", linewidth=0.8, zorder=3)
n = len(xs)
mx, my = statistics.fmean(xs), statistics.fmean(ys)
b1 = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
b0 = my - b1 * mx
# quadratic least squares via normal equations
import numpy as np  # noqa: E402  (ships with matplotlib)
qa, qb, qc = np.polyfit(xs, ys, 2)
xx = np.linspace(min(xs), max(xs), 100)
ax.plot(xx, b0 + b1 * xx, color=INK2, linestyle="--", linewidth=1.4, label="linear fit")
ax.plot(xx, qa * xx ** 2 + qb * xx + qc, color=INK, linewidth=1.6, label="quadratic fit")
ss_tot = sum((y - my) ** 2 for y in ys)
r2_lin = 1 - sum((y - (b0 + b1 * x)) ** 2 for x, y in zip(xs, ys)) / ss_tot
r2_q = 1 - sum((y - (qa * x * x + qb * x + qc)) ** 2 for x, y in zip(xs, ys)) / ss_tot
ax.set_xlabel("Pending requests in the batch")
ax.set_ylabel("Engine runtime (ms)")
ax.legend(frameon=False, fontsize=8.5)
grid(ax, "both")
save(fig, "fig6_scaling")
(RES / "fit.json").write_text(json.dumps({"linear": {"slope": b1, "intercept": b0, "r2": r2_lin},
                                          "quadratic": {"a": qa, "b": qb, "c": qc, "r2": r2_q}}, indent=2))
print({"r2_linear": round(r2_lin, 3), "r2_quadratic": round(r2_q, 3)})
