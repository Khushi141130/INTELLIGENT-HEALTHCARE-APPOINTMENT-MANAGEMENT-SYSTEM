"""Load and concurrency test of the whole API with many simultaneous users (report recommendation R3).

    backend/.venv/bin/python datasets/tools/load_test.py            # about two minutes
    backend/.venv/bin/python datasets/tools/load_test.py --quick    # shorter phases

Loads datasets/clinic into a throwaway SQLite file (never the demo database), starts the real
FastAPI app with uvicorn on port 8300 (one process, as in the demo), and runs two phases.

Phase A, throughput: 1, 10, 25 and 50 simulated users for a fixed time each. Every user signs in
once and then calls a realistic mix of read endpoints back to back with no think time (patients
70%, doctors 20%, administrators 10%), so the numbers are a worst case for that many users.

Phase B, integrity under concurrent writes: many patients book into the same scarce specialty at
once, several administrators run the scheduler at the same moment, two staff confirm the same
recommendation at the same moment, and ten overrides race for one doctor and slot. Afterwards the
database is checked directly: no doctor or patient may hold overlapping live appointments, no
request may hold two confirmed appointments, and no two proposed recommendations may overlap.

Writes datasets/results/load/load_test.csv (Phase A) and summary.json (both phases).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
TMP = ROOT / "datasets" / "results" / ".tmp_load"
OUT = ROOT / "datasets" / "results" / "load"
PORT = 8300
BASE = f"http://127.0.0.1:{PORT}/api"
PASSWORD = {"admin": "Admin@123", "doctor": "Doctor@123", "patient": "Patient@123"}  # demo values


# ---------------------------------------------------------------- plumbing
def call(method, path, token=None, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={
        "Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        payload, status = e.read(), e.code
    except Exception as e:  # connection refused, timeout
        payload, status = str(e).encode(), 0
    return (time.perf_counter() - t0) * 1000, status, payload


def fresh_db(name):
    db = TMP / name
    db.unlink(missing_ok=True)
    subprocess.run([PY, str(ROOT / "datasets/tools/load_dataset.py"), "--db", str(db), "--reset", "--no-backup"],
                   check=True, capture_output=True)
    return db


def start(db):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db}", "SECRET_KEY": "load-test-only-secret"}
    p = subprocess.Popen([PY, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"),
                          "--port", str(PORT), "--log-level", "warning"], env=env)
    for _ in range(150):
        if call("GET", "/health", timeout=1)[1] == 200:
            return p
        time.sleep(0.2)
    p.kill()
    raise SystemExit("API did not start")


def login(email, role):
    _, status, body = call("POST", "/auth/login", body={"email": email, "password": PASSWORD[role]})
    if status != 200:
        raise SystemExit(f"login failed for {email}: {status} {body[:200]!r}")
    return json.loads(body)["token"]


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def dataset_logins(n_patients, n_doctors):
    with open(ROOT / "datasets/clinic/patients.csv", newline="") as f:
        patients = [r["email"] for r in csv.DictReader(f)][:n_patients]
    with open(ROOT / "datasets/clinic/doctors.csv", newline="") as f:
        doctors = [r["email"] for r in csv.DictReader(f)][:n_doctors]
    return patients, doctors


# ---------------------------------------------------------------- Phase A
def phase_a(levels, seconds):
    patients, doctors = dataset_logins(30, 8)
    tok = {"admin": [login("admin@khushi.health", "admin")],
           "doctor": [login(e, "doctor") for e in doctors],
           "patient": [login(e, "patient") for e in patients]}
    mix = {
        "patient": ["/auth/me", "/specialties", "/patient/requests", "/patient/appointments", "/patient/recommendations"],
        "doctor": ["/doctor/appointments", "/doctor/recommendations", "/doctor/schedule?days=7", "/doctor/availability"],
        "admin": ["/admin/queue", "/admin/analytics", "/admin/recommendations", "/admin/audit-logs", "/admin/capacity"],
    }
    rows = []
    for users in levels:
        stop = time.perf_counter() + seconds
        lock = threading.Lock()
        samples = []

        def user(i):
            rnd = random.Random(1000 * users + i)
            role = "admin" if i % 10 == 0 else "doctor" if i % 10 in (1, 2) else "patient"
            t = tok[role][i % len(tok[role])]
            local = []
            while time.perf_counter() < stop:
                path = rnd.choice(mix[role])
                ms, status, _ = call("GET", path, t)
                local.append((role, path, ms, status))
            with lock:
                samples.extend(local)

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=users) as ex:
            list(ex.map(user, range(users)))
        wall = time.perf_counter() - t0
        ms = [s[2] for s in samples]
        errors = sum(1 for s in samples if s[3] >= 500 or s[3] == 0)
        refused = sum(1 for s in samples if 400 <= s[3] < 500)
        heavy = [s[2] for s in samples if s[1] in ("/admin/analytics", "/admin/queue", "/admin/capacity")]
        light = [s[2] for s in samples if s[1] not in ("/admin/analytics", "/admin/queue", "/admin/capacity")]
        row = {"users": users, "seconds": round(wall, 1), "requests": len(samples),
               "throughput_rps": round(len(samples) / wall, 1),
               "median_ms": round(statistics.median(ms), 1), "p95_ms": round(pct(ms, 0.95), 1),
               "max_ms": round(max(ms), 1),
               "light_median_ms": round(statistics.median(light), 1) if light else None,
               "light_p95_ms": round(pct(light, 0.95), 1) if light else None,
               "heavy_median_ms": round(statistics.median(heavy), 1) if heavy else None,
               "heavy_p95_ms": round(pct(heavy, 0.95), 1) if heavy else None,
               "server_errors": errors, "client_errors": refused}
        rows.append(row)
        print("A", row, flush=True)
    return rows


# ---------------------------------------------------------------- Phase B
def next_weekday(days_ahead):
    d = datetime.now() + timedelta(days=days_ahead)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.date()


def race(fn, args):
    """Release every call at the same moment."""
    barrier = threading.Barrier(len(args))

    def go(a):
        barrier.wait()
        return fn(a)

    with ThreadPoolExecutor(max_workers=len(args)) as ex:
        return list(ex.map(go, args))


def integrity(db, baseline: dict | None = None) -> dict:
    """Counts of broken rules. With a baseline (the counts before the test), "passed" means the
    test added none; the dataset itself starts with one or two patient overlaps (it depends on the run date) between the built-in seed
    and the loaded upcoming visits, which no API call created."""
    con = sqlite3.connect(db)
    q = con.execute
    out = {
        "doctor_overlaps": q("""SELECT COUNT(*) FROM appointments a JOIN appointments b
            ON a.doctor_id = b.doctor_id AND a.id < b.id AND a.start_time < b.end_time AND a.end_time > b.start_time
            WHERE a.status != 'cancelled' AND b.status != 'cancelled'""").fetchone()[0],
        "patient_overlaps": q("""SELECT COUNT(*) FROM appointments a JOIN appointments b
            ON a.patient_id = b.patient_id AND a.id < b.id AND a.start_time < b.end_time AND a.end_time > b.start_time
            WHERE a.status != 'cancelled' AND b.status != 'cancelled'""").fetchone()[0],
        "requests_with_two_live_appointments": q("""SELECT COUNT(*) FROM (SELECT request_id FROM appointments
            WHERE status != 'cancelled' GROUP BY request_id HAVING COUNT(*) > 1)""").fetchone()[0],
        "overlapping_proposals": q("""SELECT COUNT(*) FROM scheduling_recommendations a JOIN scheduling_recommendations b
            ON a.id < b.id AND a.status = 'proposed' AND b.status = 'proposed'
            AND (a.doctor_id = b.doctor_id OR (SELECT patient_id FROM appointment_requests WHERE id = a.request_id)
                                             = (SELECT patient_id FROM appointment_requests WHERE id = b.request_id))
            AND a.slot_start < b.slot_end AND a.slot_end > b.slot_start""").fetchone()[0],
        "requests_with_two_proposals": q("""SELECT COUNT(*) FROM (SELECT request_id FROM scheduling_recommendations
            WHERE status = 'proposed' GROUP BY request_id HAVING COUNT(*) > 1)""").fetchone()[0],
    }
    con.close()
    base = baseline or {}
    out["new_violations"] = {k: v - base.get(k, 0) for k, v in out.items()}
    out["passed"] = all(v <= 0 for v in out["new_violations"].values())
    return out


def phase_b(db):
    patients, _ = dataset_logins(40, 0)
    admin_tokens = [login("admin@khushi.health", "admin") for _ in range(6)]
    admin = admin_tokens[0]
    ptok = {e: login(e, "patient") for e in patients}
    specs = {s["name"]: s["id"] for s in json.loads(call("GET", "/specialties", admin)[2])}
    day = next_weekday(3)
    base = integrity(db)
    base.pop("new_violations"), base.pop("passed")
    result = {"integrity_before": base}

    # B1. 40 patients book cardiology (two doctors) at the same moment, overlapping windows
    def book(email):
        return call("POST", "/patient/requests", ptok[email], {
            "specialty_id": specs["Cardiology"], "preferred_date": day.isoformat(), "window_start": "09:00",
            "window_end": "12:00", "duration_minutes": 30, "urgency": random.Random(email).choice(
                ["low", "medium", "high", "critical"]), "flexibility_days": 1, "reason": "load test"})
    res = race(book, patients)
    result["concurrent_bookings"] = {"sent": len(res), "created": sum(1 for r in res if r[1] == 201),
                                     "server_errors": sum(1 for r in res if r[1] >= 500 or r[1] == 0),
                                     "median_ms": round(statistics.median(r[0] for r in res), 1)}
    print("B1", result["concurrent_bookings"], flush=True)

    # B2. six administrators press "Run scheduler" at the same moment
    res = race(lambda t: call("POST", "/admin/scheduler/run", t, {"auto_confirm": False}), admin_tokens)
    made = [len(json.loads(r[2])["recommendations"]) for r in res if r[1] == 200]
    result["concurrent_scheduler_runs"] = {
        "sent": len(res), "succeeded": len(made), "recommendations_created": sum(made),
        "server_errors": sum(1 for r in res if r[1] >= 500 or r[1] == 0),
        "statuses": sorted(r[1] for r in res), "integrity_after": integrity(db, base)}
    print("B2", result["concurrent_scheduler_runs"], flush=True)

    # B3. two staff confirm the same recommendation at the same moment, for 15 recommendations
    recs = [r for r in json.loads(call("GET", "/admin/recommendations?status=proposed", admin)[2])][:15]
    double = []
    for r in recs:
        out = race(lambda t: call("POST", f"/admin/recommendations/{r['id']}/confirm", t, {}), admin_tokens[:2])
        double.append(sorted(o[1] for o in out))
    result["double_confirm"] = {
        "recommendations": len(double),
        "exactly_one_confirmed": sum(1 for d in double if d.count(200) == 1),
        "both_confirmed": sum(1 for d in double if d.count(200) == 2),
        "server_errors": sum(1 for d in double for s in d if s >= 500 or s == 0)}
    print("B3", result["double_confirm"], flush=True)

    # B4. ten overrides race for the same doctor and slot. Ten other patients first book general
    # medicine two weeks out (after B1 to B3 the scarce specialty has no free slot left); the race
    # targets the best free slot of the first new request, so exactly one override can win.
    race_day = next_weekday(14)
    race_patients = list(ptok)[:10]
    made_ids = []
    for email in race_patients:
        st, body = call("POST", "/patient/requests", ptok[email], {
            "specialty_id": specs["General Medicine"], "preferred_date": race_day.isoformat(),
            "window_start": "09:00", "window_end": "16:00", "duration_minutes": 30, "urgency": "medium",
            "flexibility_days": 0, "reason": "load test override race"})[1:3]
        if st == 201:
            made_ids.append(json.loads(body)["id"])
    target = json.loads(call("GET", f"/admin/requests/{made_ids[0]}/candidates", admin)[2])["candidates"][0]
    res = race(lambda rid: call("POST", f"/admin/requests/{rid}/override", admin, {
        "doctor_id": target["doctor_id"], "slot_start": target["slot_start"], "reason": "load test override race"}), made_ids)
    result["override_race"] = {"sent": len(res), "succeeded": sum(1 for r in res if r[1] == 200),
                               "refused_409": sum(1 for r in res if r[1] == 409),
                               "server_errors": sum(1 for r in res if r[1] >= 500 or r[1] == 0)}
    print("B4", result["override_race"], flush=True)

    result["integrity_final"] = integrity(db, base)
    print("B integrity", result["integrity_final"], flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="5 second phases instead of 15")
    args = ap.parse_args()
    seconds = 5 if args.quick else 15
    levels = [1, 10, 25, 50]
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    db = fresh_db("load_a.db")
    p = start(db)
    try:
        rows = phase_a(levels, seconds)
    finally:
        p.terminate()
        p.wait()

    db = fresh_db("load_b.db")
    p = start(db)
    try:
        b = phase_b(db)
    finally:
        p.terminate()
        p.wait()

    with open(OUT / "load_test.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summary = {"run_at": datetime.now().isoformat(timespec="seconds"), "seconds_per_level": seconds,
               "server": "one uvicorn process, SQLite, synthetic Khushi Clinic", "phase_a": rows, "phase_b": b}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nWrote {OUT / 'load_test.csv'} and {OUT / 'summary.json'}")
    if not b["integrity_final"]["passed"] or any(r["server_errors"] for r in rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
