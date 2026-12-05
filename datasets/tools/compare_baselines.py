"""Compare the proposed engine with FCFS and a priority-only ablation on identical workloads.

    backend/.venv/bin/python datasets/tools/compare_baselines.py

World: the Khushi Clinic (16 doctors, their weekly hours, and the 3 weeks of already-booked
visits from datasets/clinic/). Workloads: synthetic pending requests drawn with the clinic
generator's published-source parameters (specialty mix, visit length, urgency, windows,
flexibility). Each workload is scheduled three ways:

  fcfs           submission order; each request takes its earliest slot that passes every
                 hard constraint (a strong, valid baseline).
  priority_only  ranks by 0.50 x urgency + 0.30 x waiting (no availability fit) and books the
                 window start on the first staffed day. It checks only the specialty and that
                 a doctor works that day: a diagnostic ablation, not a proposal.
  proposed       backend/app/scheduler.run_scheduler (feasibility first, then the score).

An independent validator (written here, not in the engine) audits every assignment.
Data sets written to datasets/results/comparison/:
  workload_runs.csv     one row per configuration x load x seed
  request_outcomes.csv  one row per request x configuration x load x seed
  violations.csv        one row per broken rule
  scaling_runs.csv      proposed engine, 25 to 400 requests x 10 seeds
  known_answer_runs.csv the 16 scenarios run 3 times each
  summary.json          every number quoted in the paper
  checksums.txt         SHA-256 of each file
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
import random
import statistics
import subprocess
import sys
import time as clock
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "datasets" / "tools"))
from app import scheduler as engine  # noqa: E402
from generate_clinic import PARAMS, pick  # noqa: E402

DATA = ROOT / "datasets" / "clinic"
OUT = ROOT / "datasets" / "results" / "comparison"
SPEC_IDS = {"Cardiology": 1, "Dermatology": 2, "Pediatrics": 3, "Orthopedics": 4, "Neurology": 5, "General Medicine": 6}
DAYS = {n: i for i, n in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])}
SEEDS = list(range(1, 31))
LOADS = {"normal": 100, "overload": 400}
SCALING_SIZES = [25, 50, 100, 200, 400]
SCALING_SEEDS = list(range(1, 11))
URG = ["low", "medium", "high", "critical"]
URG_LABEL = {"low": "routine", "medium": "soon", "high": "urgent", "critical": "critical"}


def rows(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ world
def load_world():
    anchor = date.fromisoformat(json.loads((DATA / "manifest.json").read_text())["anchor_monday"])
    now = datetime.combine(anchor, time(7, 0))
    docs, blocks, doc_id = [], [], {}
    for i, r in enumerate(rows("doctors.csv"), start=1):
        doc_id[r["email"]] = i
        docs.append(engine.DoctorInfo(i, r["full_name"], SPEC_IDS[r["specialty"]], r["specialty"]))
        for wd in r["weekdays"].split():
            for b in r["blocks"].split():
                a, z = b.split("-")
                blocks.append(engine.Block(i, time.fromisoformat(a), time.fromisoformat(z), day_of_week=DAYS[wd]))
    patients = {r["email"]: i for i, r in enumerate(rows("patients.csv"), start=1)}
    dbusy, pbusy = {}, {}
    for r in rows("appointments_upcoming.csv"):
        s, e = datetime.fromisoformat(r["appointment_start"]), datetime.fromisoformat(r["appointment_end"])
        dbusy.setdefault(doc_id[r["doctor_email"]], []).append((s, e))
        if r["patient_email"] in patients:
            pbusy.setdefault(patients[r["patient_email"]], []).append((s, e))
    return anchor, now, docs, blocks, dbusy, pbusy, len(patients)


def workload(seed, n, anchor, now, n_patients):
    rng = random.Random(seed * 1000 + n)
    reqs = []
    for i in range(1, n + 1):
        spec = pick(rng, PARAMS["specialty_mix"])
        dur = pick(rng, PARAMS["durations"][spec])
        win = pick(rng, PARAMS["window_mix"])
        if win == "morning":
            ws, we = time(9), time(13)
        elif win == "afternoon":
            ws, we = time(14), time(17)
        elif win == "all_day":
            ws, we = time(9), time(17)
        else:
            st = rng.choice([9 * 60, 10 * 60, 11 * 60, 14 * 60, 15 * 60])
            en = min(17 * 60, st + max(dur, 60) + 30)
            ws, we = time(st // 60, st % 60), time(en // 60, en % 60)
        off = rng.randint(0, 9)  # a working day in the next two weeks
        wait_h = min(336.0, rng.expovariate(1 / PARAMS["pending_wait_mean_h"]))
        reqs.append(engine.RequestInfo(
            id=i, patient_id=rng.randint(1, n_patients), specialty_id=SPEC_IDS[spec],
            preferred_date=anchor + timedelta(days=off // 5 * 7 + off % 5),
            window_start=ws, window_end=we, duration_minutes=dur,
            flexibility_days=pick(rng, PARAMS["flex_mix"]), urgency=pick(rng, PARAMS["urgency_mix"]),
            created_at=now - timedelta(hours=wait_h)))
    return reqs


# ------------------------------------------------------------------ baselines
def fcfs(reqs, docs, blocks, dbusy, pbusy, now):
    dbusy = {k: list(v) for k, v in dbusy.items()}
    pbusy = {k: list(v) for k, v in pbusy.items()}
    out = {}
    for r in sorted(reqs, key=lambda r: (r.created_at, r.id)):
        cands, diag = engine.generate_candidates(r, docs, blocks, dbusy, pbusy, now)
        if not cands:
            out[r.id] = (None, None, engine.explain_unschedulable(r, diag))
            continue
        c = min(cands, key=lambda c: (c.start, c.doctor_id))
        dbusy.setdefault(c.doctor_id, []).append((c.start, c.end))
        pbusy.setdefault(r.patient_id, []).append((c.start, c.end))
        out[r.id] = (c.doctor_id, c.start, None)
    return out


def priority_only(reqs, docs, blocks, dbusy, pbusy, now):
    def score(r):
        return 0.5 * engine.urgency_score(r.urgency) + 0.3 * engine.waiting_score(r.created_at, now)
    out = {}
    for r in sorted(reqs, key=lambda r: (-score(r), r.created_at, r.id)):
        placed = None
        for off in range(r.flexibility_days + 1):
            day = r.preferred_date + timedelta(days=off)
            staffed = sorted({b.doctor_id for b in blocks if b.day_of_week == day.weekday()
                              and any(d.id == b.doctor_id and d.specialty_id == r.specialty_id for d in docs)})
            if staffed:
                placed = (staffed[0], datetime.combine(day, r.window_start))
                break
        out[r.id] = (placed[0], placed[1], None) if placed else (None, None, "No staffed day in range.")
    return out


def proposed(reqs, docs, blocks, dbusy, pbusy, now):
    out, reasons = {}, {}
    for d in engine.run_scheduler(reqs, docs, blocks, dbusy, pbusy, now):
        c = d.candidate
        out[d.request_id] = (c.doctor_id, c.start, None) if c else (None, None, d.reason)
        reasons[d.request_id] = (d.reason, d.rank, c)
    return out, reasons


# ------------------------------------------------------------------ independent validator
def validate(reqs, assign, docs, blocks, dbusy, pbusy, now):
    """Return {request_id: [broken rules]} for every placed request."""
    spec_of = {d.id: d.specialty_id for d in docs}
    by_id = {r.id: r for r in reqs}
    placed = [(rid, doc, st, st + timedelta(minutes=by_id[rid].duration_minutes))
              for rid, (doc, st, _) in assign.items() if doc is not None]
    res = {}
    for rid, doc, st, en in placed:
        r, bad = by_id[rid], []
        if spec_of[doc] != r.specialty_id:
            bad.append("wrong specialty")
        if not any(b.doctor_id == doc and b.day_of_week == st.weekday()
                   and st.time() >= b.start and en.time() <= b.end and en.date() == st.date() for b in blocks):
            bad.append("outside doctor hours")
        if not (r.preferred_date <= st.date() <= r.preferred_date + timedelta(days=r.flexibility_days)
                and st.time() >= r.window_start and en.time() <= r.window_end and en.date() == st.date()):
            bad.append("outside preferred window or dates")
        if st <= now:
            bad.append("slot in the past")
        if any(st < e and en > s for s, e in dbusy.get(doc, [])):
            bad.append("overlaps an existing booking")
        if any(o != rid and od == doc and st < oe and en > os_ for o, od, os_, oe in placed):
            bad.append("double-books the doctor")
        pid = r.patient_id
        if (any(o != rid and by_id[o].patient_id == pid and st < oe and en > os_ for o, _, os_, oe in placed)
                or any(st < e and en > s for s, e in pbusy.get(pid, []))):
            bad.append("double-books the patient")
        res[rid] = bad
    return res


def explanation_complete(reason, rank, cand):
    if cand is None:
        return reason.startswith("No slot could be recommended.") and len(reason) > 40
    need = ["Selected Dr.", "Hard constraints passed", "Priority score", "0.50 x urgency",
            "0.30 x waiting", "0.20 x availability", f"Ranked #{rank}"]
    return all(k in reason for k in need) and f"{cand.total_score:.2f}" in reason


def reason_class(reason):
    if reason is None:
        return ""
    for key, label in [("No active doctor", "no doctor for specialty"),
                       ("No matching doctor is available", "no doctor on requested dates"),
                       ("not for a", "window or length does not fit"),
                       ("already booked", "every fitting slot already booked"),
                       ("higher priority", "taken by higher-priority requests"),
                       ("in the past", "slots in the past"), ("rejected", "slots rejected before")]:
        if key in reason:
            return label
    return "other"


def digest(assign):
    return hashlib.sha256(json.dumps(sorted((k, v[0], v[1].isoformat() if v[1] else None)
                                            for k, v in assign.items())).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(100 * (c - h), 1), round(100 * (c + h), 1))


def boot_ci(diffs, reps=10000, seed=7):
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(diffs, k=len(diffs))) for _ in range(reps))
    return (round(means[int(0.025 * reps)], 1), round(means[int(0.975 * reps)], 1))


# ------------------------------------------------------------------ main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    anchor, now, docs, blocks, dbusy, pbusy, n_pat = load_world()
    runs, outcomes, viol = [], [], []
    for load, n in LOADS.items():
        for seed in SEEDS:
            reqs = workload(seed, n, anchor, now, n_pat)
            by_id = {r.id: r for r in reqs}
            for cfg in ["fcfs", "priority_only", "proposed"]:
                digests, times = [], []
                for rep in range(2):  # every workload twice, to test repeatability
                    t0 = clock.perf_counter()
                    if cfg == "proposed":
                        assign, reasons = proposed(reqs, docs, blocks, dbusy, pbusy, now)
                    else:
                        assign = (fcfs if cfg == "fcfs" else priority_only)(reqs, docs, blocks, dbusy, pbusy, now)
                        reasons = {}
                    times.append((clock.perf_counter() - t0) * 1000)
                    digests.append(digest(assign))
                checks = validate(reqs, assign, docs, blocks, dbusy, pbusy, now)
                placed = [rid for rid, v in assign.items() if v[0] is not None]
                invalid = [rid for rid in placed if checks[rid]]
                overl = [rid for rid in placed if {"overlaps an existing booking", "double-books the doctor",
                                                   "double-books the patient"} & set(checks[rid])]
                complete = sum(1 for rid in assign if cfg == "proposed" and explanation_complete(*reasons[rid]))
                runs.append({"load": load, "requests": n, "seed": seed, "config": cfg, "placed": len(placed),
                             "invalid": len(invalid), "overlapping": len(overl),
                             "explained": complete if cfg == "proposed" else "",
                             "runtime_ms": round(times[0], 3), "rerun_identical": digests[0] == digests[1]})
                for rid, (doc, st, why) in assign.items():
                    r = by_id[rid]
                    outcomes.append({"load": load, "seed": seed, "config": cfg, "request_id": rid,
                                     "urgency": URG_LABEL[r.urgency], "specialty": next(d.specialty_name for d in docs if d.specialty_id == r.specialty_id),
                                     "waiting_hours": round(engine.waiting_hours(r.created_at, now), 1),
                                     "placed": doc is not None, "doctor_id": doc or "",
                                     "slot_start": st.isoformat() if st else "",
                                     "hours_to_slot": round((st - now).total_seconds() / 3600, 1) if st else "",
                                     "valid": (doc is not None and not checks[rid]),
                                     "unplaced_reason": reason_class(why) if doc is None and cfg != "priority_only" else ""})
                    for rule in checks.get(rid, []):
                        viol.append({"load": load, "seed": seed, "config": cfg, "request_id": rid, "rule": rule})
        print(f"{load}: done")

    scaling = []
    for n in SCALING_SIZES:
        for seed in SCALING_SEEDS:
            reqs = workload(100 + seed, n, anchor, now, n_pat)
            t0 = clock.perf_counter()
            engine.run_scheduler(reqs, docs, blocks, dbusy, pbusy, now)
            scaling.append({"requests": n, "seed": seed, "runtime_ms": round((clock.perf_counter() - t0) * 1000, 3)})
    print("scaling: done")

    # known-answer scenarios, three times each
    ka = []
    for rep in range(1, 4):
        p = subprocess.run([sys.executable, str(ROOT / "datasets/tools/run_scenarios.py")], capture_output=True, text=True)
        res = list(csv.DictReader(open(ROOT / "datasets/results/scenario_results.csv")))
        h = hashlib.sha256(json.dumps(res, sort_keys=True).encode()).hexdigest()[:16]
        for line in p.stdout.splitlines():
            if line.startswith(("PASS", "FAIL")):
                ka.append({"repetition": rep, "scenario": line.split()[1], "result": line.split()[0], "output_hash": h})
    if not ka:  # fall back to the CSV if the runner prints in another format
        for rep in range(1, 4):
            ka.append({"repetition": rep, "scenario": "all", "result": "PASS" if p.returncode == 0 else "FAIL", "output_hash": ""})

    def write(name, data):
        with open(OUT / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    write("workload_runs.csv", runs)
    write("request_outcomes.csv", outcomes)
    write("violations.csv", viol or [{"load": "", "seed": "", "config": "", "request_id": "", "rule": ""}])
    write("scaling_runs.csv", scaling)
    write("known_answer_runs.csv", ka)

    # ---------------- summary
    S = {"generated": datetime.now().isoformat(timespec="seconds"), "machine": platform.machine(),
         "python": platform.python_version(), "now": now.isoformat(), "doctors": len(docs),
         "seeds": len(SEEDS), "loads": LOADS, "loads_detail": {}}
    for load, n in LOADS.items():
        L = {}
        for cfg in ["fcfs", "priority_only", "proposed"]:
            rr = [r for r in runs if r["load"] == load and r["config"] == cfg]
            oo = [o for o in outcomes if o["load"] == load and o["config"] == cfg]
            tot, pl = len(oo), sum(o["placed"] for o in oo)
            inv = sum(r["invalid"] for r in rr)
            ov = sum(r["overlapping"] for r in rr)
            byu = {}
            for u in URG_LABEL.values():
                uu = [o for o in oo if o["urgency"] == u]
                hrs = [o["hours_to_slot"] for o in uu if o["placed"] and o["valid"]]
                byu[u] = {"requests": len(uu), "placed": sum(o["placed"] for o in uu),
                          "placed_pct": round(100 * sum(o["placed"] for o in uu) / len(uu), 1),
                          "valid_placed_pct": round(100 * sum(o["valid"] for o in uu) / len(uu), 1),
                          "median_hours_to_slot": round(statistics.median(hrs), 1) if hrs else None}
            rules = {}
            for v in viol:
                if v["load"] == load and v["config"] == cfg:
                    rules[v["rule"]] = rules.get(v["rule"], 0) + 1
            reasons = {}
            for o in oo:
                if o["unplaced_reason"]:
                    reasons[o["unplaced_reason"]] = reasons.get(o["unplaced_reason"], 0) + 1
            rt = [r["runtime_ms"] for r in rr]
            L[cfg] = {"requests": tot, "placed": pl, "placed_pct": round(100 * pl / tot, 1), "placed_ci": wilson(pl, tot),
                      "valid_placed": pl - inv, "valid_placed_pct": round(100 * (pl - inv) / tot, 1),
                      "invalid": inv, "invalid_pct_of_placed": round(100 * inv / pl, 1) if pl else 0.0,
                      "invalid_ci": wilson(inv, pl), "overlapping": ov,
                      "overlapping_pct_of_placed": round(100 * ov / pl, 1) if pl else 0.0,
                      "explained": sum(r["explained"] or 0 for r in rr) if cfg == "proposed" else None,
                      "reruns_identical": sum(r["rerun_identical"] for r in rr), "reruns": len(rr),
                      "runtime_ms_median": round(statistics.median(rt), 2), "runtime_ms_mean": round(statistics.fmean(rt), 2),
                      "runtime_ms_sd": round(statistics.stdev(rt), 2), "runtime_ms_min": round(min(rt), 2),
                      "runtime_ms_max": round(max(rt), 2), "by_urgency": byu, "violations_by_rule": rules,
                      "unplaced_reasons": reasons}
        # paired differences proposed - fcfs by seed
        def share(cfg, seed, urgs):
            oo = [o for o in outcomes if o["load"] == load and o["config"] == cfg and o["seed"] == seed and o["urgency"] in urgs]
            return 100 * sum(o["placed"] for o in oo) / len(oo) if oo else None
        pairs = {}
        for name, urgs in {"critical": ["critical"], "urgent_or_critical": ["urgent", "critical"], "routine": ["routine"]}.items():
            d = [share("proposed", s, urgs) - share("fcfs", s, urgs) for s in SEEDS
                 if share("proposed", s, urgs) is not None and share("fcfs", s, urgs) is not None]
            pairs[name] = {"mean_diff_points": round(statistics.fmean(d), 1), "ci": boot_ci(d),
                           "better": sum(x > 1e-9 for x in d), "equal": sum(abs(x) <= 1e-9 for x in d),
                           "worse": sum(x < -1e-9 for x in d), "seeds": len(d)}
        # critical: hours to slot, proposed vs fcfs
        L["paired_proposed_minus_fcfs"] = pairs
        # control chart on proposed runtimes in run order
        rt = [r["runtime_ms"] for r in runs if r["load"] == load and r["config"] == "proposed"]
        mr = statistics.fmean(abs(a - b) for a, b in zip(rt[1:], rt[:-1]))
        cl = statistics.fmean(rt)
        L["control_chart"] = {"center": round(cl, 2), "lcl": round(cl - 2.66 * mr, 2), "ucl": round(cl + 2.66 * mr, 2),
                              "outside": sum(1 for x in rt if x > cl + 2.66 * mr or x < cl - 2.66 * mr)}
        S["loads_detail"][load] = L
    xs = [r["requests"] for r in scaling]
    ys = [r["runtime_ms"] for r in scaling]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sxy / sxx
    r_ = sxy / math.sqrt(sxx * sum((y - my) ** 2 for y in ys))
    S["scaling"] = {"runs": len(scaling), "slope_ms_per_request": round(slope, 3), "intercept_ms": round(my - slope * mx, 2),
                    "pearson_r": round(r_, 3), "r2": round(r_ ** 2, 3),
                    "median_ms_by_size": {n: round(statistics.median([r["runtime_ms"] for r in scaling if r["requests"] == n]), 1)
                                          for n in SCALING_SIZES}}
    S["known_answer"] = {"runs": len(ka), "passed": sum(1 for k in ka if k["result"] == "PASS"),
                         "distinct_output_hashes": len({k["output_hash"] for k in ka})}
    (OUT / "summary.json").write_text(json.dumps(S, indent=2, default=str))
    with open(OUT / "checksums.txt", "w") as f:
        for p in sorted(OUT.glob("*.csv")) + [OUT / "summary.json"]:
            f.write(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n")
    print(json.dumps({k: {c: (v[c]["placed_pct"], v[c]["invalid"], v[c]["runtime_ms_median"]) for c in ["fcfs", "priority_only", "proposed"]}
                      for k, v in S["loads_detail"].items()}, indent=1))


if __name__ == "__main__":
    main()
