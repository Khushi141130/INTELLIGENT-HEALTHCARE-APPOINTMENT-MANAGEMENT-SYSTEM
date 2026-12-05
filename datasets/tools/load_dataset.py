"""Load the Khushi Clinic dataset (datasets/clinic/*.csv) into the app database.

Run with the backend's Python (it imports the app's models):

    backend/.venv/bin/python datasets/tools/load_dataset.py --reset

Options
  --db PATH     SQLite file to load into (default: backend/khushi_healthcare.db)
  --reset       back up the database, wipe every table, re-create the standard demo seed,
                then add the dataset. Without it the loader refuses to load twice.
  --no-backup   skip the backup copy when resetting

Calendar: the CSVs are written against a fixed Monday (manifest.json -> anchor_monday). The loader
shifts dates by whole weeks so weekdays still match each doctor's availability:
  future rows -> the first anchor-aligned Monday on or after tomorrow
  history     -> the latest anchor-aligned Monday on or before today
Pending requests are given created_at = now - waiting_hours.
Safe to run while the API is running: tables are dropped and re-created in the same file.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
DATA = ROOT / "datasets" / "clinic"
PASSWORDS = {"doctor": "Doctor@123", "patient": "Patient@123"}  # demo values, same as backend/app/seed.py


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(BACKEND / "khushi_healthcare.db"))
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    return ap.parse_args()


def rows(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


def main():
    args = parse_args()
    db_path = Path(args.db).resolve()
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    sys.path.insert(0, str(BACKEND))

    from sqlalchemy import select  # noqa: E402
    from app import models as M  # noqa: E402
    from app.database import Base, SessionLocal, engine  # noqa: E402
    from app.security import hash_password  # noqa: E402
    from app.seed import seed  # noqa: E402
    from app.timeutil import now as clock  # noqa: E402

    manifest = json.loads((DATA / "manifest.json").read_text())
    anchor = date.fromisoformat(manifest["anchor_monday"])
    now = clock()
    today = now.date()

    # Whole-week shifts that keep weekdays aligned
    weeks_future = -(-((today + timedelta(days=1)) - anchor).days // 7)   # ceil
    weeks_hist = ((today - anchor).days) // 7                             # floor
    shift_future = timedelta(weeks=weeks_future)
    shift_hist = timedelta(weeks=weeks_hist)

    if args.reset:
        if db_path.exists() and not args.no_backup:
            backup_dir = BACKEND / "backups"
            backup_dir.mkdir(exist_ok=True)
            dest = backup_dir / f"{db_path.stem}-{now:%Y%m%d-%H%M%S}.db"
            src = sqlite3.connect(db_path)
            with sqlite3.connect(dest) as out:
                src.backup(out)
            src.close()
            print(f"Backup written to {dest.relative_to(ROOT)}")
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        seed(db)  # no-op unless the database is empty
        first_new = next(r for r in rows("doctors.csv") if r["source"] == "dataset")["email"]
        if db.scalar(select(M.User.id).where(M.User.email == first_new)):
            sys.exit("Dataset already loaded. Re-run with --reset to rebuild the database.")

        specs = {s.name: s for s in db.scalars(select(M.Specialty))}
        hashes = {k: hash_password(v) for k, v in PASSWORDS.items()}  # hash once; bcrypt is slow

        # Doctors and availability (seed doctors already exist with the same schedules)
        doctors = {d.user.email: d for d in db.scalars(select(M.Doctor))}
        days = {n: i for i, n in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])}
        for r in rows("doctors.csv"):
            if r["source"] != "dataset":
                continue
            u = M.User(email=r["email"], full_name=r["full_name"], hashed_password=hashes["doctor"], role="doctor")
            db.add(u)
            db.flush()
            d = M.Doctor(user_id=u.id, specialty_id=specs[r["specialty"]].id, years_experience=int(r["years_experience"]),
                         bio=f"{r['specialty']} specialist with {r['years_experience']} years of clinical experience.")
            db.add(d)
            db.flush()
            for wd in r["weekdays"].split():
                for blk in r["blocks"].split():
                    a, b = blk.split("-")
                    db.add(M.Availability(doctor_id=d.id, day_of_week=days[wd],
                                          start_time=time.fromisoformat(a), end_time=time.fromisoformat(b)))
            doctors[r["email"]] = d

        # Patients
        patients = {}
        for r in rows("patients.csv"):
            u = M.User(email=r["email"], full_name=r["full_name"], hashed_password=hashes["patient"], role="patient")
            db.add(u)
            db.flush()
            p = M.Patient(user_id=u.id, phone=r["phone"], date_of_birth=date.fromisoformat(r["date_of_birth"]))
            db.add(p)
            patients[r["email"]] = p
        db.flush()

        # Existing bookings (from the standard seed) so dataset visits never double book
        busy_doc, busy_pat = {}, {}
        for a in db.scalars(select(M.Appointment).where(M.Appointment.status != "cancelled")):
            busy_doc.setdefault(a.doctor_id, []).append((a.start_time, a.end_time))
            busy_pat.setdefault(a.patient_id, []).append((a.start_time, a.end_time))

        def clash(lst, s, e):
            return any(s < b and e > a for a, b in lst)

        dt = datetime.fromisoformat
        counts = {"history": 0, "upcoming": 0, "skipped_conflict": 0, "pending": 0, "closed": 0}

        def visit_rows(name, shift, kind):
            for r in rows(name):
                d, p = doctors[r["doctor_email"]], patients[r["patient_email"]]
                s, e = dt(r["appointment_start"]) + shift, dt(r["appointment_end"]) + shift
                if kind == "upcoming" and s <= now:
                    continue
                if kind == "history" and e >= now:
                    continue
                live = r["appointment_status"] != "cancelled"
                if live and (clash(busy_doc.get(d.id, []), s, e) or clash(busy_pat.get(p.id, []), s, e)):
                    counts["skipped_conflict"] += 1
                    continue
                created = min(dt(r["created_at"]) + shift, now - timedelta(hours=1))
                confirmed = min(max(dt(r["confirmed_at"]) + shift, created + timedelta(minutes=30)), now)
                req = M.AppointmentRequest(
                    patient_id=p.id, specialty_id=specs[r["specialty"]].id,
                    preferred_date=date.fromisoformat(r["preferred_date"]) + shift,
                    window_start=time.fromisoformat(r["window_start"]), window_end=time.fromisoformat(r["window_end"]),
                    duration_minutes=int(r["duration_minutes"]), flexibility_days=int(r["flexibility_days"]),
                    urgency=r["urgency"], reason=r["reason"], status=r["request_status"],
                    created_at=created, updated_at=confirmed)
                db.add(req)
                db.flush()
                db.add(M.Appointment(request_id=req.id, doctor_id=d.id, patient_id=p.id, start_time=s, end_time=e,
                                     status=r["appointment_status"], source="engine", created_at=confirmed,
                                     notes="Cancelled by patient" if not live else None))
                if live:
                    busy_doc.setdefault(d.id, []).append((s, e))
                    busy_pat.setdefault(p.id, []).append((s, e))
                counts[kind] += 1

        visit_rows("appointments_history.csv", shift_hist, "history")
        visit_rows("appointments_upcoming.csv", shift_future, "upcoming")

        for r in rows("requests_pending.csv"):
            created = now - timedelta(hours=float(r["waiting_hours"]))
            db.add(M.AppointmentRequest(
                patient_id=patients[r["patient_email"]].id, specialty_id=specs[r["specialty"]].id,
                preferred_date=date.fromisoformat(r["preferred_date"]) + shift_future,
                window_start=time.fromisoformat(r["window_start"]), window_end=time.fromisoformat(r["window_end"]),
                duration_minutes=int(r["duration_minutes"]), flexibility_days=int(r["flexibility_days"]),
                urgency=r["urgency"], reason=r["reason"], status="pending", created_at=created, updated_at=created))
            counts["pending"] += 1

        for r in rows("requests_closed.csv"):
            created = now - timedelta(hours=float(r["age_hours"]))
            db.add(M.AppointmentRequest(
                patient_id=patients[r["patient_email"]].id, specialty_id=specs[r["specialty"]].id,
                preferred_date=date.fromisoformat(r["preferred_date"]) + shift_future,
                window_start=time.fromisoformat(r["window_start"]), window_end=time.fromisoformat(r["window_end"]),
                duration_minutes=int(r["duration_minutes"]), flexibility_days=int(r["flexibility_days"]),
                urgency=r["urgency"], reason=r["reason"], status=r["request_status"],
                rejection_reason=r["rejection_reason"] or None,
                created_at=created, updated_at=created + timedelta(hours=6)))
            counts["closed"] += 1

        db.add(M.AuditLog(actor_email="dataset-loader", actor_role="system", action="dataset.load",
                          entity_type="dataset", details=json.dumps({**counts, "anchor": str(anchor + shift_future)})))
        db.commit()

    print(f"Loaded into {db_path.relative_to(ROOT) if db_path.is_relative_to(ROOT) else db_path}")
    print(f"Calendar: future weeks start {anchor + shift_future}, history ends {anchor + shift_hist}")
    print("  doctors added   :", sum(1 for r in rows('doctors.csv') if r['source'] == 'dataset'))
    print("  patients added  :", len(rows("patients.csv")))
    for k, v in counts.items():
        print(f"  {k:<16}: {v}")


if __name__ == "__main__":
    main()
