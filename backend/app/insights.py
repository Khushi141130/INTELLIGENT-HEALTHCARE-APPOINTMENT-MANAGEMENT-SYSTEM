"""Week 7 evaluation insights for the admin Insights page.

Reads the saved evaluation results in datasets/results (written by
datasets/tools/compare_baselines.py, benchmark.py and measure_api.py) and returns
the numbers behind Section 9 of the Week 7 report: Tables 8 to 13 and Figures 1 to 9.
Nothing here touches the application database. The result is cached and rebuilt
whenever one of the source files changes.
"""
import csv
import json
import os
from collections import defaultdict
from pathlib import Path

RESULTS_DIR = Path(os.getenv(
    "RESULTS_DIR", Path(__file__).resolve().parents[2] / "datasets" / "results"))
COMPARISON = RESULTS_DIR / "comparison"

CONFIGS = ("fcfs", "priority_only", "proposed")
URGENCIES = ("routine", "soon", "urgent", "critical")
# hours waited before the scheduler run -> Table 13 band
BANDS = (("Under 1 day", 0, 24), ("1 to 3 days", 24, 72),
         ("3 to 7 days", 72, 168), ("7 days or more", 168, float("inf")))

_SOURCES = ("summary.json", "request_outcomes.csv", "workload_runs.csv",
            "scaling_runs.csv", "fit.json", "api_latency.json", "e2e_results.json")
_cache: dict = {"key": None, "data": None}


class ResultsMissing(Exception):
    pass


def _percentile(sorted_vals: list, p: float):
    """Linear interpolation between closest ranks (the numpy default)."""
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo), 1)


def _pct(part: int, whole: int):
    return round(100 * part / whole, 1) if whole else None


def _band(hours: float) -> str:
    for name, lo, hi in BANDS:
        if lo <= hours < hi:
            return name
    return BANDS[-1][0]


def _outcome_breakdowns() -> dict:
    """Section 9.7 and Table 10, from the overload rows of request_outcomes.csv."""
    band = defaultdict(lambda: [0, 0])          # (urgency, band, config) -> [requests, placed]
    spec = defaultdict(lambda: [0, 0])          # (specialty, config)
    seed = defaultdict(lambda: [0, 0])          # (seed, config) critical only
    hours = defaultdict(list)                   # (urgency, config) valid placements
    with open(COMPARISON / "request_outcomes.csv", newline="") as f:
        for r in csv.DictReader(f):
            if r["load"] != "overload" or r["config"] == "priority_only":
                continue
            cfg, urg = r["config"], r["urgency"]
            ok = r["placed"] == "True" and r["valid"] == "True"
            for key, bucket in (((urg, _band(float(r["waiting_hours"])), cfg), band),
                                ((r["specialty"], cfg), spec)):
                bucket[key][0] += 1
                bucket[key][1] += ok
            if urg == "critical":
                seed[(int(r["seed"]), cfg)][0] += 1
                seed[(int(r["seed"]), cfg)][1] += ok
            if ok:
                hours[(urg, cfg)].append(float(r["hours_to_slot"]))

    by_band = []
    for urg in URGENCIES:
        for name, _lo, _hi in BANDS:
            f_n, f_p = band[(urg, name, "fcfs")]
            p_n, p_p = band[(urg, name, "proposed")]
            fcfs, prop = _pct(f_p, f_n), _pct(p_p, p_n)
            by_band.append({"urgency": urg, "band": name, "requests": f_n, "fcfs": fcfs,
                            "proposed": prop, "diff": round(prop - fcfs, 1)})

    by_specialty = []
    for name in sorted({k[0] for k in spec}):
        n, f_p = spec[(name, "fcfs")]
        p_n, p_p = spec[(name, "proposed")]
        by_specialty.append({"specialty": name, "requests": n,
                             "fcfs": _pct(f_p, n), "proposed": _pct(p_p, p_n)})
    by_specialty.sort(key=lambda s: s["proposed"])

    per_seed = []
    for s in sorted({k[0] for k in seed}):
        f_n, f_p = seed[(s, "fcfs")]
        p_n, p_p = seed[(s, "proposed")]
        per_seed.append({"seed": s, "critical_requests": f_n,
                         "fcfs": _pct(f_p, f_n), "proposed": _pct(p_p, p_n),
                         "diff": round(100 * p_p / p_n - 100 * f_p / f_n, 1)})

    time_to_slot = []
    for urg in URGENCIES:
        row = {"urgency": urg}
        for cfg in ("fcfs", "proposed"):
            v = sorted(hours[(urg, cfg)])
            row[cfg] = {"n": len(v), "p5": _percentile(v, 5), "q1": _percentile(v, 25),
                        "median": _percentile(v, 50), "q3": _percentile(v, 75),
                        "p95": _percentile(v, 95)}
        time_to_slot.append(row)

    return {"by_waiting_band": by_band, "by_specialty": by_specialty,
            "critical_per_seed": per_seed, "time_to_slot": time_to_slot}


def _load_summary(summary: dict) -> dict:
    """Tables 8 and 9, Figures 1 to 3, for both loads."""
    loads = {}
    for load, detail in summary["loads_detail"].items():
        configs = {}
        for cfg in CONFIGS:
            c = detail[cfg]
            configs[cfg] = {
                "requests": c["requests"], "placed": c["placed"], "placed_pct": c["placed_pct"],
                "valid_placed": c["valid_placed"], "valid_placed_pct": c["valid_placed_pct"],
                "invalid": c["invalid"], "invalid_pct_of_placed": c["invalid_pct_of_placed"],
                "invalid_ci": c["invalid_ci"], "overlapping_pct_of_placed": c["overlapping_pct_of_placed"],
                "explained": c["explained"], "reruns_identical": c["reruns_identical"],
                "reruns": c["reruns"], "runtime_ms_median": c["runtime_ms_median"],
                "by_urgency": {u: c["by_urgency"][u] for u in URGENCIES},
            }
        loads[load] = {
            "requests_per_run": summary["loads"][load],
            "configs": configs,
            "violations": sorted(({"rule": k, "count": v} for k, v in
                                  detail["priority_only"]["violations_by_rule"].items()),
                                 key=lambda x: -x["count"]),
            "unplaced_reasons": sorted(({"reason": k, "count": v} for k, v in
                                        detail["proposed"]["unplaced_reasons"].items()),
                                       key=lambda x: -x["count"]),
            "paired": detail["paired_proposed_minus_fcfs"],
            "control_chart": detail["control_chart"],
        }
    return loads


def _runtime() -> dict:
    """Figures 4 to 6 and Table 12."""
    with open(COMPARISON / "workload_runs.csv", newline="") as f:
        runs = [r for r in csv.DictReader(f) if r["config"] == "proposed" and r["load"] == "normal"]
    batches = [{"seed": int(r["seed"]), "ms": round(float(r["runtime_ms"]), 1)}
               for r in sorted(runs, key=lambda r: int(r["seed"]))]
    with open(COMPARISON / "scaling_runs.csv", newline="") as f:
        scaling = [{"requests": int(r["requests"]), "seed": int(r["seed"]),
                    "ms": round(float(r["runtime_ms"]), 1)} for r in csv.DictReader(f)]
    fit = json.loads((COMPARISON / "fit.json").read_text())
    api = json.loads((COMPARISON / "api_latency.json").read_text())["rows"]
    return {"batches_100": batches, "scaling": scaling, "fit": fit, "api_latency": api}


def build() -> dict:
    missing = [n for n in _SOURCES if not (COMPARISON / n).exists()]
    if missing:
        raise ResultsMissing(
            f"Evaluation results not found ({', '.join(missing)}). "
            "Run datasets/tools/compare_baselines.py to create them.")
    key = tuple((COMPARISON / n).stat().st_mtime_ns for n in _SOURCES)
    if _cache["key"] == key:
        return _cache["data"]

    summary = json.loads((COMPARISON / "summary.json").read_text())
    e2e = json.loads((COMPARISON / "e2e_results.json").read_text())["stats"]
    data = {
        "generated": summary["generated"],
        "seeds": summary["seeds"],
        "doctors": summary["doctors"],
        "loads": _load_summary(summary),
        "overload_breakdown": _outcome_breakdowns(),
        "known_answer": summary["known_answer"],
        "scaling_summary": summary["scaling"],
        "e2e": {"passed": e2e["expected"], "failed": e2e["unexpected"],
                "flaky": e2e["flaky"], "skipped": e2e["skipped"],
                "seconds": round(e2e["duration"] / 1000)},
        **_runtime(),
    }
    _cache.update(key=key, data=data)
    return data
