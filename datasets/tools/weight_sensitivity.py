"""Weight-sensitivity analysis of the proposed engine.

    python datasets/tools/weight_sensitivity.py

Reruns the proposed engine on the 30 overload workloads of compare_baselines.py
(same clinic, same seeds, same independent validator) for every weight set on a
0.1 grid of the simplex w_urgency + w_waiting + w_fit = 1 (66 sets, the default
0.50 / 0.30 / 0.20 included). The engine code is not modified: the three weight
constants of app.scheduler are set before each run.

Writes datasets/results/sensitivity/:
    weight_runs.csv     one row per weight set and seed
    weight_grid.csv     one row per weight set, pooled over the 30 seeds
    summary.json        default-weight check, named weight sets, bootstrap intervals
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_baselines as cb  # noqa: E402
from compare_baselines import engine  # noqa: E402

OUT = cb.ROOT / "datasets" / "results" / "sensitivity"
N = cb.LOADS["overload"]
GRID = [(u / 10, w / 10, round(1 - u / 10 - w / 10, 1) + 0.0) for u in range(11) for w in range(11 - u)]
DEFAULT = (0.5, 0.3, 0.2)
NAMED = {"Default (0.50 / 0.30 / 0.20)": DEFAULT, "Urgency-heavy (0.70 / 0.20 / 0.10)": (0.7, 0.2, 0.1),
         "Waiting-heavy (0.30 / 0.50 / 0.20)": (0.3, 0.5, 0.2), "Fit-heavy (0.30 / 0.20 / 0.50)": (0.3, 0.2, 0.5),
         "Urgency only (1.00 / 0 / 0)": (1.0, 0.0, 0.0), "Waiting only (0 / 1.00 / 0)": (0.0, 1.0, 0.0)}
WORLD = None


def _world():
    global WORLD
    if WORLD is None:
        WORLD = cb.load_world()
    return WORLD


def run_seed(args):
    """Run every weight set on one seed; return per-run rows."""
    seed = args
    anchor, now, docs, blocks, dbusy, pbusy, n_pat = _world()
    reqs = cb.workload(seed, N, anchor, now, n_pat)
    by_id = {r.id: r for r in reqs}
    fc = cb.fcfs(reqs, docs, blocks, dbusy, pbusy, now)
    out, base_assign = [], None
    for wts in [DEFAULT] + [g for g in GRID if g != DEFAULT]:
        engine.W_URGENCY, engine.W_WAITING, engine.W_FIT = wts
        assign, _ = cb.proposed(reqs, docs, blocks, dbusy, pbusy, now)
        if wts == DEFAULT:
            base_assign = assign
        bad = cb.validate(reqs, assign, docs, blocks, dbusy, pbusy, now)
        row = {"w_urgency": wts[0], "w_waiting": wts[1], "w_fit": wts[2], "seed": seed,
               "requests": len(reqs), "placed": sum(1 for a in assign.values() if a[0] is not None),
               "invalid": sum(1 for v in bad.values() if v),
               "same_as_default": sum(1 for rid, a in assign.items() if a[0] is not None and a[:2] == base_assign[rid][:2])}
        for u in cb.URG:
            ids = [r.id for r in reqs if r.urgency == u]
            row[f"{cb.URG_LABEL[u]}_n"] = len(ids)
            row[f"{cb.URG_LABEL[u]}_placed"] = sum(1 for i in ids if assign[i][0] is not None)
        old = [r.id for r in reqs if r.urgency == "low" and engine.waiting_hours(r.created_at, now) >= 168]
        new = [r.id for r in reqs if r.urgency == "critical" and engine.waiting_hours(r.created_at, now) < 24]
        row.update(routine_7d_n=len(old), routine_7d_placed=sum(1 for i in old if assign[i][0] is not None),
                   critical_new_n=len(new), critical_new_placed=sum(1 for i in new if assign[i][0] is not None))
        hrs = [(assign[r.id][1] - now).total_seconds() / 3600 for r in reqs if r.urgency == "critical" and assign[r.id][0] is not None]
        row["critical_hours_to_slot_sum"] = round(sum(hrs), 3)
        row["critical_hours_list"] = " ".join(f"{h:.2f}" for h in hrs)
        out.append(row)
    engine.W_URGENCY, engine.W_WAITING, engine.W_FIT = DEFAULT
    fc_crit = [r.id for r in reqs if r.urgency == "critical"]
    fc_row = {"seed": seed, "fcfs_placed": sum(1 for a in fc.values() if a[0] is not None),
              "fcfs_critical_placed": sum(1 for i in fc_crit if fc[i][0] is not None), "critical_n": len(fc_crit)}
    return out, fc_row


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(run_seed, cb.SEEDS))
    runs = [r for rows, _ in res for r in rows]
    fcfs_rows = [f for _, f in res]
    keys = [k for k in runs[0] if k != "critical_hours_list"]
    with open(OUT / "weight_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(runs)

    def pooled(wts):
        rs = [r for r in runs if (r["w_urgency"], r["w_waiting"], r["w_fit"]) == wts]
        s = lambda k: sum(r[k] for r in rs)
        hrs = [float(x) for r in rs for x in r["critical_hours_list"].split()]
        g = {"w_urgency": wts[0], "w_waiting": wts[1], "w_fit": wts[2], "runs": len(rs),
             "placed_pct": pct(s("placed"), s("requests")), "invalid": s("invalid"),
             "same_as_default_pct": pct(s("same_as_default"), s("placed"))}
        for lab in cb.URG_LABEL.values():
            g[f"{lab}_placed_pct"] = pct(s(f"{lab}_placed"), s(f"{lab}_n"))
        g["routine_7d_placed_pct"] = pct(s("routine_7d_placed"), s("routine_7d_n"))
        g["critical_new_placed_pct"] = pct(s("critical_new_placed"), s("critical_new_n"))
        g["critical_median_hours_to_slot"] = round(statistics.median(hrs), 1) if hrs else None
        g["_per_seed_critical"] = [100 * r["critical_placed"] / r["critical_n"] for r in sorted(rs, key=lambda r: r["seed"])]
        g["_per_seed_routine"] = [100 * r["routine_placed"] / r["routine_n"] for r in sorted(rs, key=lambda r: r["seed"])]
        return g

    grid = [pooled(g) for g in GRID]
    with open(OUT / "weight_grid.csv", "w", newline="") as f:
        cols = [k for k in grid[0] if not k.startswith("_")]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(grid)
    base = next(g for g in grid if (g["w_urgency"], g["w_waiting"], g["w_fit"]) == DEFAULT)
    named = {}
    for name, wts in NAMED.items():
        g = next(x for x in grid if (x["w_urgency"], x["w_waiting"], x["w_fit"]) == wts)
        dc = [a - b for a, b in zip(g["_per_seed_critical"], base["_per_seed_critical"])]
        dr = [a - b for a, b in zip(g["_per_seed_routine"], base["_per_seed_routine"])]
        named[name] = {k: v for k, v in g.items() if not k.startswith("_")}
        named[name]["critical_diff_vs_default"] = round(statistics.fmean(dc), 1)
        named[name]["critical_diff_ci"] = cb.boot_ci(dc)
        named[name]["routine_diff_vs_default"] = round(statistics.fmean(dr), 1)
        named[name]["routine_diff_ci"] = cb.boot_ci(dr)
    fc_total = sum(f["fcfs_placed"] for f in fcfs_rows)
    summary = {
        "seeds": len(cb.SEEDS), "requests_per_batch": N, "weight_sets": len(GRID), "runs": len(runs),
        "invalid_total": sum(r["invalid"] for r in runs),
        "fcfs": {"placed_pct": pct(fc_total, N * len(cb.SEEDS)),
                 "critical_placed_pct": pct(sum(f["fcfs_critical_placed"] for f in fcfs_rows), sum(f["critical_n"] for f in fcfs_rows))},
        "default": {k: v for k, v in base.items() if not k.startswith("_")},
        "named": named,
        "ranges": {k: [min(g[k] for g in grid), max(g[k] for g in grid)]
                   for k in ["placed_pct", "critical_placed_pct", "routine_placed_pct", "routine_7d_placed_pct",
                             "critical_new_placed_pct", "same_as_default_pct"]},
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: summary[k] for k in ("runs", "invalid_total", "fcfs", "default", "ranges")}, indent=1))


if __name__ == "__main__":
    main()
