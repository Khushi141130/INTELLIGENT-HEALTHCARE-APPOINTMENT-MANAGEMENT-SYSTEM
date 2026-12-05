"""Measure API response times on a private copy of the clinic dataset.

    backend/.venv/bin/python datasets/tools/measure_api.py

Loads datasets/clinic into a throwaway SQLite file (never the demo database), starts the real
FastAPI app with uvicorn on port 8200, and times each endpoint from a client on the same machine:
5 warm-up calls, then 50 timed calls per read endpoint. The scheduler run changes data, so it is
timed 5 times on 5 fresh copies. Writes datasets/results/comparison/api_latency.csv and .json.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
TMP = ROOT / "datasets" / "results" / ".tmp"
OUT = ROOT / "datasets" / "results" / "comparison"
PORT = 8200
BASE = f"http://127.0.0.1:{PORT}/api"
N, WARM = 50, 5


def call(method, path, token=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as r:
        payload = r.read()
        status = r.status
    return (time.perf_counter() - t0) * 1000, status, payload


def fresh_db(name):
    db = TMP / name
    db.unlink(missing_ok=True)
    subprocess.run([PY, str(ROOT / "datasets/tools/load_dataset.py"), "--db", str(db), "--reset", "--no-backup"],
                   check=True, capture_output=True)
    return db


def start(db):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db}", "SECRET_KEY": "latency-only-secret"}
    p = subprocess.Popen([PY, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"),
                          "--port", str(PORT), "--log-level", "warning"], env=env)
    for _ in range(100):
        try:
            urllib.request.urlopen(BASE.replace("/api", "/docs"), timeout=1)
            return p
        except Exception:
            time.sleep(0.2)
    p.kill()
    raise SystemExit("API did not start")


def login(email, pw):
    _, _, body = call("POST", "/auth/login", body={"email": email, "password": pw})
    b = json.loads(body)
    return b.get("access_token") or b.get("token")


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    db = fresh_db("latency.db")
    p = start(db)
    try:
        admin = login("admin@khushi.health", "Admin@123")
        doctor = login("aarav.mehta@khushi.health", "Doctor@123")
        patient = login("naveen.das6@example.com", "Patient@123")
        cases = [
            ("POST /auth/login", "POST", "/auth/login", None, {"email": "patient@khushi.health", "password": "Patient@123"}),
            ("GET /auth/me", "GET", "/auth/me", patient, None),
            ("GET /specialties", "GET", "/specialties", patient, None),
            ("GET /patient/requests", "GET", "/patient/requests", patient, None),
            ("GET /doctor/appointments", "GET", "/doctor/appointments", doctor, None),
            ("GET /doctor/schedule", "GET", "/doctor/schedule?days=7", doctor, None),
            ("GET /admin/analytics", "GET", "/admin/analytics", admin, None),
            ("GET /admin/queue", "GET", "/admin/queue", admin, None),
            ("GET /admin/audit-logs", "GET", "/admin/audit-logs", admin, None),
        ]
        for label, m, path, tok, body in cases:
            for _ in range(WARM):
                call(m, path, tok, body)
            ts = [call(m, path, tok, body)[0] for _ in range(N)]
            rows.append({"endpoint": label, "calls": N, "median_ms": round(statistics.median(ts), 1),
                         "p95_ms": round(pct(ts, 0.95), 1), "max_ms": round(max(ts), 1)})
            print(rows[-1])
        _, _, qb = call("GET", "/admin/queue", admin)
        queue = json.loads(qb)
    finally:
        p.terminate()
        p.wait()

    runs = []
    for i in range(5):
        db = fresh_db(f"latency_run{i}.db")
        p = start(db)
        try:
            admin = login("admin@khushi.health", "Admin@123")
            ms, status, body = call("POST", "/admin/scheduler/run", admin, {"auto_confirm": False})
            runs.append(ms)
        finally:
            p.terminate()
            p.wait()
    rows.append({"endpoint": "POST /admin/scheduler/run (75 pending)", "calls": len(runs),
                 "median_ms": round(statistics.median(runs), 1), "p95_ms": round(pct(runs, 0.95), 1),
                 "max_ms": round(max(runs), 1)})
    print(rows[-1])
    with open(OUT / "api_latency.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "api_latency.json").write_text(json.dumps({"rows": rows, "queue_size": len(queue) if isinstance(queue, list) else None,
                                                       "scheduler_status_last": status}, indent=2))
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
