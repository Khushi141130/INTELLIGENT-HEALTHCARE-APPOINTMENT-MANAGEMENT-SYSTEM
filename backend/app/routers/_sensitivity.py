"""Look up the Week 8 weight-sensitivity results (datasets/results/sensitivity/weight_grid.csv)
for a weight setting, so the settings screen can show what those weights did on the synthetic
clinic before an administrator saves them. Read-only; returns None when the file is missing or
the weights are not on the 0.1 grid."""
import csv
from functools import lru_cache

from ..insights import RESULTS_DIR
from ..scheduler import Weights

GRID = RESULTS_DIR / "sensitivity" / "weight_grid.csv"


@lru_cache(maxsize=1)
def _grid():
    if not GRID.exists():
        return {}
    with GRID.open(newline="") as f:
        return {(round(float(r["w_urgency"]), 1), round(float(r["w_waiting"]), 1), round(float(r["w_fit"]), 1)): r
                for r in csv.DictReader(f)}


def _row(w: Weights):
    key = (round(w.urgency, 1), round(w.waiting, 1), round(w.fit, 1))
    if any(abs(a - b) > 1e-6 for a, b in zip(key, (w.urgency, w.waiting, w.fit))):
        return None
    return _grid().get(key)


def lookup(w: Weights):
    row, base = _row(w), _grid().get((0.5, 0.3, 0.2))
    if row is None:
        return None
    keys = ["placed_pct", "critical_placed_pct", "routine_placed_pct", "routine_7d_placed_pct",
            "critical_new_placed_pct", "same_as_default_pct", "invalid"]
    out = {k: float(row[k]) for k in keys}
    out["runs"] = int(row["runs"])
    if base:
        out["vs_default"] = {k: round(float(row[k]) - float(base[k]), 1) for k in keys[:5]}
    return out
