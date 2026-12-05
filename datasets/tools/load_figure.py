"""Figure 12: response time and throughput of the load test (datasets/results/load/summary.json).

    backend/.venv/bin/python datasets/tools/load_figure.py   (needs matplotlib)
"""
import json, matplotlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
matplotlib.use("Agg")
import matplotlib.pyplot as plt
d = json.load(open(ROOT / "datasets/results/load/summary.json"))["phase_a"]
u = [r["users"] for r in d]
plt.rcParams.update({"font.family": "Arial", "font.size": 11})
fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.5, 1]})
for key, lab, c, ls in [("light_median_ms", "Light calls, median", "#2b6cb0", "-"), ("light_p95_ms", "Light calls, 95th percentile", "#2b6cb0", "--"),
                        ("heavy_median_ms", "Heavy calls, median", "#c05621", "-"), ("heavy_p95_ms", "Heavy calls, 95th percentile", "#c05621", "--")]:
    y = [r[key] for r in d]
    a.plot(u, y, ls, color=c, marker="o", lw=2, label=lab)
a.set_yscale("log"); a.set_xticks(u); a.set_xlabel("Simultaneous users"); a.set_ylabel("Response time (ms, log scale)")
a.axhline(1000, color="#888", lw=1, ls=":"); a.text(50, 1080, "1 second", ha="right", va="bottom", fontsize=9, color="#555")
a.set_title("A. Response time by call type", loc="left", fontsize=12, fontweight="bold")
a.legend(fontsize=9, frameon=True, framealpha=0.95, edgecolor="#ddd", loc="lower right"); a.grid(axis="y", color="#eee"); a.spines[["top", "right"]].set_visible(False)
tp = [r["throughput_rps"] for r in d]
bars = b.bar([str(x) for x in u], tp, color="#4a5568", width=0.6)
for bb, v in zip(bars, tp): b.text(bb.get_x() + bb.get_width() / 2, v + 3, f"{v:.0f}", ha="center", fontsize=10)
b.set_xlabel("Simultaneous users"); b.set_ylabel("Completed calls per second")
b.set_title("B. Throughput", loc="left", fontsize=12, fontweight="bold"); b.spines[["top", "right"]].set_visible(False); b.set_ylim(0, max(tp) * 1.15)
fig.tight_layout(); fig.savefig(ROOT / "datasets/results/figures/fig12_load_test.png", dpi=200); print("ok")
