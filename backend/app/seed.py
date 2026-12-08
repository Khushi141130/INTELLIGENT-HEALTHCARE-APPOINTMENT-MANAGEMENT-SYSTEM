"""Demo data. Runs once, on an empty database."""
import random
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (Appointment, AppointmentRequest, Availability, Doctor, Patient,
                     Specialty, User)
from .security import hash_password
from .timeutil import now as clock

SPECIALTIES = [
    ("Cardiology", "Heart and circulation"),
    ("Dermatology", "Skin, hair and nails"),
    ("Pediatrics", "Care for children and teenagers"),
    ("Orthopedics", "Bones, joints and muscles"),
    ("Neurology", "Brain and nervous system"),
    ("General Medicine", "Everyday health concerns and check-ups"),
]

# name, email, specialty, years, weekdays (0=Mon), blocks
MORNING, AFTERNOON = (time(9), time(13)), (time(14), time(17))
DOCTORS = [
    ("Aarav Mehta", "aarav.mehta@khushi.health", "Cardiology", 14, [0, 1, 2, 3, 4], [MORNING, AFTERNOON]),
    ("Priya Nair", "priya.nair@khushi.health", "Cardiology", 9, [0, 2, 4], [AFTERNOON]),
    ("Rohan Iyer", "rohan.iyer@khushi.health", "Dermatology", 11, [1, 3], [MORNING, AFTERNOON]),
    ("Meera Kapoor", "meera.kapoor@khushi.health", "Pediatrics", 12, [0, 1, 2, 3, 4], [MORNING]),
    ("Sanjay Rao", "sanjay.rao@khushi.health", "Orthopedics", 16, [0, 1, 3, 4], [MORNING, AFTERNOON]),
    ("Anika Sharma", "anika.sharma@khushi.health", "Neurology", 8, [1, 2, 3], [MORNING, AFTERNOON]),
    ("Vikram Desai", "vikram.desai@khushi.health", "General Medicine", 10, [0, 1, 2, 3, 4], [MORNING, AFTERNOON]),
    ("Leela Menon", "leela.menon@khushi.health", "General Medicine", 6, [0, 2, 4], [MORNING]),
]
PATIENTS = [
    ("Ananya Verma", "patient@khushi.health"), ("Rahul Joshi", "rahul.joshi@example.com"),
    ("Sara Khan", "sara.khan@example.com"), ("Dev Patel", "dev.patel@example.com"),
    ("Isha Gupta", "isha.gupta@example.com"), ("Karan Malhotra", "karan.malhotra@example.com"),
]
REASONS = {
    "Cardiology": "Chest tightness during exercise", "Dermatology": "Persistent rash on forearm",
    "Pediatrics": "Recurring fever and cough", "Orthopedics": "Knee pain after a fall",
    "Neurology": "Frequent migraines", "General Medicine": "Annual check-up and blood work",
}


def next_weekday(d: date, offset: int = 0) -> date:
    """The first weekday on or after d, then `offset` further weekdays."""
    while d.weekday() >= 5:
        d += timedelta(days=1)
    for _ in range(offset):
        d += timedelta(days=1)
        while d.weekday() >= 5:
            d += timedelta(days=1)
    return d


def seed(db: Session) -> None:
    if db.scalar(select(User.id).limit(1)) is not None:
        return
    rng = random.Random(7)
    now = clock()

    specs = {n: Specialty(name=n, description=d) for n, d in SPECIALTIES}
    db.add_all(specs.values())
    db.add(User(email="admin@khushi.health", full_name="Nisha Reddy",
                hashed_password=hash_password("Admin@123"), role="admin"))

    doctors = []
    for name, email, spec, years, days, blocks in DOCTORS:
        u = User(email=email, full_name=f"{name}", hashed_password=hash_password("Doctor@123"), role="doctor")
        db.add(u)
        db.flush()
        d = Doctor(user_id=u.id, specialty_id=specs[spec].id, years_experience=years,
                   bio=f"{spec} specialist with {years} years of clinical experience.")
        db.add(d)
        db.flush()
        for dow in days:
            for s, e in blocks:
                db.add(Availability(doctor_id=d.id, day_of_week=dow, start_time=s, end_time=e))
        doctors.append(d)

    patients = []
    for name, email in PATIENTS:
        u = User(email=email, full_name=name, hashed_password=hash_password("Patient@123"), role="patient")
        db.add(u)
        db.flush()
        p = Patient(user_id=u.id, phone=f"+1 555 01{rng.randint(10, 99)}")
        db.add(p)
        db.flush()
        patients.append(p)
    db.flush()

    # ---- history: completed appointments over the last 14 days (feeds the trend charts)
    for i in range(14):
        doc = doctors[i % len(doctors)]
        pat = patients[i % len(patients)]
        created = now - timedelta(days=13 - i, hours=rng.randint(0, 6))
        wait_h = rng.randint(4, 60) - i  # waiting times trend down as the system "learns"
        wait_h = max(3, wait_h)
        confirmed_at = min(created + timedelta(hours=wait_h), now)
        day = (confirmed_at + timedelta(hours=24)).date()
        start = datetime.combine(day, time(9 + (i % 6), 0))
        if start >= now:
            start -= timedelta(days=7)
        urg = rng.choice(["low", "medium", "medium", "high", "critical"])
        req = AppointmentRequest(
            patient_id=pat.id, specialty_id=doc.specialty_id, preferred_date=day,
            window_start=time(9), window_end=time(15), duration_minutes=30, flexibility_days=2,
            urgency=urg, reason=REASONS[doc.specialty.name], status="confirmed",
            created_at=created, updated_at=confirmed_at)
        db.add(req)
        db.flush()
        db.add(Appointment(request_id=req.id, doctor_id=doc.id, patient_id=pat.id, start_time=start,
                           end_time=start + timedelta(minutes=30), status="completed",
                           created_at=confirmed_at))

    # ---- upcoming confirmed appointments (feeds utilisation)
    # (doctor index, patient index, how many working days ahead)
    upcoming = [(0, 0, 0), (0, 1, 0), (0, 2, 1), (1, 3, 0), (2, 1, 0), (3, 2, 0), (3, 4, 1),
                (4, 5, 1), (5, 0, 0), (6, 3, 0), (6, 1, 1), (7, 4, 0)]
    booked: dict = {}
    patient_busy: dict = {}  # patient id -> [(start, end)], so no demo patient is double booked
    for di, pi, ahead in upcoming:
        doc, pat = doctors[di], patients[pi]
        working = {a.day_of_week for a in doc.availability}
        day = now.date() + timedelta(days=1)
        seen = -1
        while True:  # walk forward to the `ahead`-th day this doctor works
            if day.weekday() in working:
                seen += 1
                if seen >= ahead:
                    break
            day += timedelta(days=1)
        first = min((a for a in doc.availability if a.day_of_week == day.weekday()),
                    key=lambda a: a.start_time)
        n = booked.get((doc.id, day), 0)
        start = datetime.combine(day, first.start_time) + timedelta(minutes=30 * n)
        busy = patient_busy.setdefault(pat.id, [])
        while any(start < e and start + timedelta(minutes=30) > s for s, e in busy):
            n += 1  # the patient already has a visit then: take this doctor's next half hour
            start = datetime.combine(day, first.start_time) + timedelta(minutes=30 * n)
        booked[(doc.id, day)] = n + 1
        busy.append((start, start + timedelta(minutes=30)))
        created = now - timedelta(hours=rng.randint(6, 70))
        req = AppointmentRequest(
            patient_id=pat.id, specialty_id=doc.specialty_id, preferred_date=day,
            window_start=time(9), window_end=time(17), duration_minutes=30, flexibility_days=1,
            urgency=rng.choice(["medium", "high"]), reason=REASONS[doc.specialty.name],
            status="confirmed", created_at=created, updated_at=created + timedelta(hours=3))
        db.add(req)
        db.flush()
        db.add(Appointment(request_id=req.id, doctor_id=doc.id, patient_id=pat.id, start_time=start,
                           end_time=start + timedelta(minutes=30), status="confirmed",
                           created_at=created + timedelta(hours=3)))
    db.flush()

    # ---- pending queue: different urgencies and ages, so the ranking is visible
    tomorrow = next_weekday(now.date() + timedelta(days=1))
    pending = [
        # patient, specialty, urgency, age_hours, window, duration, flex
        (0, "Cardiology", "critical", 5, (9, 13), 45, 2),
        (1, "Cardiology", "medium", 80, (9, 13), 30, 2),
        (2, "Cardiology", "high", 30, (9, 12), 30, 1),
        (3, "Dermatology", "low", 150, (9, 17), 30, 3),
        (4, "Pediatrics", "high", 12, (9, 13), 30, 2),
        (5, "Orthopedics", "medium", 52, (9, 17), 60, 2),
        (0, "Neurology", "high", 96, (10, 17), 45, 3),
        (2, "General Medicine", "low", 20, (9, 17), 30, 3),
        (1, "General Medicine", "medium", 8, (14, 17), 30, 2),
        (3, "Cardiology", "low", 200, (14, 17), 30, 0),
    ]
    for pi, spec, urg, age, (ws, we), dur, flex in pending:
        db.add(AppointmentRequest(
            patient_id=patients[pi].id, specialty_id=specs[spec].id, preferred_date=tomorrow,
            window_start=time(ws), window_end=time(we), duration_minutes=dur, flexibility_days=flex,
            urgency=urg, reason=REASONS[spec], status="pending",
            created_at=now - timedelta(hours=age), updated_at=now - timedelta(hours=age)))

    # ---- one rejected and one cancelled request for the status charts
    db.add(AppointmentRequest(
        patient_id=patients[4].id, specialty_id=specs["Dermatology"].id, preferred_date=tomorrow,
        window_start=time(9), window_end=time(10), duration_minutes=30, flexibility_days=0,
        urgency="low", reason="Cosmetic consultation", status="rejected",
        rejection_reason="Cosmetic procedures are not offered at this clinic.",
        created_at=now - timedelta(days=2), updated_at=now - timedelta(days=1)))
    db.add(AppointmentRequest(
        patient_id=patients[5].id, specialty_id=specs["General Medicine"].id, preferred_date=tomorrow,
        window_start=time(9), window_end=time(12), duration_minutes=30, flexibility_days=1,
        urgency="low", reason="Follow-up visit", status="cancelled",
        created_at=now - timedelta(days=3), updated_at=now - timedelta(days=2)))
    db.commit()
