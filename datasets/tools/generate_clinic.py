"""Generate the synthetic 'Khushi Clinic' dataset (datasets/clinic/*.csv).

Deterministic: the same seed always produces byte-identical files.
Standard library only. Run:  python datasets/tools/generate_clinic.py

All people are fictional. Emails use @example.com (reserved, RFC 2606) for patients and
@khushi.health for staff; phone numbers use the 555-01xx fictional range.

Calendar model
  Every date is written relative to ANCHOR, a Monday. The loader shifts the calendar by whole
  weeks when it loads, so weekdays (and therefore doctor availability) always line up:
    * future items (upcoming visits, pending preferred dates) land on/after the next Monday-aligned
      anchor that is still in the future;
    * history lands before today.
  Pending requests store `waiting_hours` (time since submission) instead of a date, because
  waiting time is what the engine scores.

The numbers that drive the generator are in PARAMS below; datasets/README.md explains which ones
come from published sources and which are labelled assumptions.
"""
from __future__ import annotations

import csv
import json
import math
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

SEED = 20261116
ANCHOR = date(2026, 11, 16)  # a Monday; "week 0" of the future calendar
OUT = Path(__file__).resolve().parents[1] / "clinic"

PARAMS = {
    # Share of requests by specialty. Shape follows NAMCS office-visit mix: ~51-55% primary care
    # (General Medicine + Pediatrics), ~25% medical specialties, ~19% surgical (Orthopedics).
    "specialty_mix": {"General Medicine": 0.42, "Pediatrics": 0.14, "Orthopedics": 0.19,
                      "Cardiology": 0.10, "Dermatology": 0.09, "Neurology": 0.06},
    # Visit length (minutes). Established visits ~22 min and new visits ~30 min in published
    # visit-duration data, rounded up to the 15-minute booking grid; specialist visits run longer.
    "durations": {"General Medicine": {15: 0.25, 30: 0.65, 45: 0.10},
                  "Pediatrics": {15: 0.35, 30: 0.65},
                  "Orthopedics": {30: 0.50, 45: 0.30, 60: 0.20},
                  "Cardiology": {30: 0.40, 45: 0.35, 60: 0.25},
                  "Dermatology": {15: 0.40, 30: 0.60},
                  "Neurology": {45: 0.55, 60: 0.45}},
    # Urgency mix (ASSUMPTION). Outpatient clinics have no national triage standard; shaped like
    # ED acuity data where the middle level dominates (~42% ESI 3), with few critical cases.
    "urgency_mix": {"low": 0.30, "medium": 0.45, "high": 0.20, "critical": 0.05},
    # Patient age bands (approx. US population shape: ~22% under 18, ~17% 65+).
    "age_mix": {"0-17": 0.22, "18-44": 0.38, "45-64": 0.23, "65+": 0.17},
    # Booked share of each doctor's hours, by week ahead (ASSUMPTION: near weeks fill first),
    # scaled by specialty demand pressure. Cardiology is deliberately the tightest so the demo
    # shows contention and an explained "could not place" outcome.
    "booking_curve": [0.72, 0.48, 0.25],
    "specialty_pressure": {"General Medicine": 1.0, "Pediatrics": 0.9, "Orthopedics": 1.0,
                           "Cardiology": 1.25, "Dermatology": 0.85, "Neurology": 1.0},
    "history_weeks": 2,
    "history_utilization": 0.55,
    "history_cancel_rate": 0.08,           # ASSUMPTION: late cancellations
    "confirm_delay_median_h": 18.0,        # ASSUMPTION: request -> confirmed, log-normal
    "confirm_delay_sigma": 0.8,
    "pending_requests": 60,
    "pending_wait_mean_h": 60.0,           # ASSUMPTION: exponential, capped at 14 days
    "flex_mix": {0: 0.15, 1: 0.20, 2: 0.30, 3: 0.20, 5: 0.15},
    "window_mix": {"morning": 0.35, "afternoon": 0.25, "all_day": 0.30, "narrow": 0.10},
    "patients": 150,
}

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
AM, PM = ("09:00", "13:00"), ("14:00", "17:00")

# The 8 doctors from backend/app/seed.py (already in every database) + 8 added by this dataset.
SEED_DOCTORS = [
    ("Aarav Mehta", "Cardiology", 14, [0, 1, 2, 3, 4], [AM, PM]),
    ("Priya Nair", "Cardiology", 9, [0, 2, 4], [PM]),
    ("Rohan Iyer", "Dermatology", 11, [1, 3], [AM, PM]),
    ("Meera Kapoor", "Pediatrics", 12, [0, 1, 2, 3, 4], [AM]),
    ("Sanjay Rao", "Orthopedics", 16, [0, 1, 3, 4], [AM, PM]),
    ("Anika Sharma", "Neurology", 8, [1, 2, 3], [AM, PM]),
    ("Vikram Desai", "General Medicine", 10, [0, 1, 2, 3, 4], [AM, PM]),
    ("Leela Menon", "General Medicine", 6, [0, 2, 4], [AM]),
]
NEW_DOCTORS = [
    ("Farah Siddiqui", "General Medicine", 13, [0, 1, 2, 3, 4], [AM, PM]),
    ("Arjun Bhat", "General Medicine", 7, [0, 1, 3, 4], [AM, PM]),
    ("Neha Kulkarni", "General Medicine", 4, [1, 2, 3], [PM]),
    ("Kavya Pillai", "Pediatrics", 9, [0, 1, 2, 3, 4], [PM]),
    ("Imran Qureshi", "Pediatrics", 15, [1, 3], [AM, PM]),
    ("Tara Fernandes", "Orthopedics", 11, [0, 2, 4], [AM, PM]),
    ("Nikhil Chawla", "Orthopedics", 5, [1, 3], [AM]),
    ("Zoya Mirza", "Dermatology", 8, [0, 2, 4], [AM]),
]

FIRST = ["Aanya", "Aditya", "Aisha", "Alejandro", "Amara", "Amit", "Ana", "Arnav", "Ava", "Benjamin",
         "Bhavya", "Carlos", "Chen", "Chloe", "Daniel", "Deepa", "Diego", "Divya", "Elena", "Emily",
         "Ethan", "Fatima", "Gabriel", "Grace", "Hana", "Harsh", "Ibrahim", "Isabella", "Ishaan", "Jacob",
         "Jaya", "Jin", "Kabir", "Kenji", "Lakshmi", "Leo", "Lucia", "Maya", "Mei", "Mohammed",
         "Nadia", "Naveen", "Nia", "Noah", "Olivia", "Omar", "Pooja", "Rafael", "Riya", "Sam",
         "Samuel", "Sana", "Sofia", "Tanvi", "Theo", "Uma", "Varun", "Wei", "Yara", "Zain"]
LAST = ["Agarwal", "Ahmed", "Banerjee", "Brown", "Chatterjee", "Chen", "Costa", "Das", "Dubey", "Garcia",
        "Ghosh", "Hassan", "Hernandez", "Jain", "Johnson", "Kim", "Kumar", "Lee", "Lopez", "Mishra",
        "Mukherjee", "Nguyen", "Okafor", "Pandey", "Park", "Patil", "Rodriguez", "Saxena", "Shah", "Silva",
        "Singh", "Sinha", "Smith", "Tan", "Thomas", "Tiwari", "Trivedi", "Wang", "Williams", "Yadav"]

REASONS = {
    "General Medicine": ["Annual physical and blood work", "Persistent cough for two weeks", "Fatigue and low energy",
                         "Blood pressure follow-up", "Seasonal allergy flare", "Diabetes medication review",
                         "Sore throat and fever", "Travel vaccination consult"],
    "Pediatrics": ["Well-child visit", "Recurring ear infection", "Fever and cough", "School sports physical",
                   "Asthma check", "Vaccination catch-up", "Rash on arms"],
    "Orthopedics": ["Knee pain after running", "Lower back pain", "Shoulder stiffness", "Ankle sprain follow-up",
                    "Wrist pain when typing", "Hip pain on stairs"],
    "Cardiology": ["Chest tightness on exertion", "Palpitations at night", "Post-stent follow-up",
                   "High cholesterol review", "Shortness of breath climbing stairs"],
    "Dermatology": ["Changing mole check", "Persistent eczema", "Acne treatment review", "Psoriasis flare",
                    "Itchy rash on forearm"],
    "Neurology": ["Frequent migraines", "Numbness in fingers", "Dizziness episodes", "Memory concerns",
                  "Tremor in right hand"],
}
REJECT_REASONS = ["Cosmetic procedures are not offered at this clinic.",
                  "Duplicate of an existing request.",
                  "Referred to the emergency department instead.",
                  "Requires a specialist referral first."]


# ---------------------------------------------------------------- helpers
def pick(rng, mix: dict):
    r, acc = rng.random(), 0.0
    for k, w in mix.items():
        acc += w
        if r < acc:
            return k
    return list(mix)[-1]


def t(s: str) -> time:
    return time.fromisoformat(s)


def minutes(x: time) -> int:
    return x.hour * 60 + x.minute


def at(d: date, m: int) -> datetime:
    return datetime.combine(d, time(0)) + timedelta(minutes=m)


def email_for(name: str, domain: str, n: int | None = None) -> str:
    first, last = name.lower().split(" ", 1)
    return f"{first}.{last.replace(' ', '')}{'' if n is None else n}@{domain}"


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def write(name: str, header: list[str], rows: list[list]):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- build
def main():
    rng = random.Random(SEED)
    P = PARAMS

    # Doctors -----------------------------------------------------------------------------------
    doctors = []
    for source, group in (("seed", SEED_DOCTORS), ("dataset", NEW_DOCTORS)):
        for name, spec, years, days, blocks in group:
            doctors.append({"name": name, "email": email_for(name, "khushi.health"), "specialty": spec,
                            "years": years, "days": days, "blocks": blocks, "source": source})
    write("doctors.csv", ["full_name", "email", "specialty", "years_experience", "weekdays", "blocks", "source"],
          [[d["name"], d["email"], d["specialty"], d["years"], " ".join(DAY_NAMES[i] for i in d["days"]),
            " ".join(f"{a}-{b}" for a, b in d["blocks"]), d["source"]] for d in doctors])

    # Patients ----------------------------------------------------------------------------------
    patients, used = [], set()
    while len(patients) < P["patients"]:
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        if name in used:
            continue
        used.add(name)
        band = pick(rng, P["age_mix"])
        lo, hi = {"0-17": (1, 17), "18-44": (18, 44), "45-64": (45, 64), "65+": (65, 88)}[band]
        age = rng.randint(lo, hi)
        dob = ANCHOR - timedelta(days=age * 365 + rng.randint(0, 364))
        patients.append({"name": name, "email": email_for(name, "example.com", len(patients) + 1),
                         "phone": f"+1 617 555 01{rng.randint(0, 99):02d}", "dob": dob.isoformat(),
                         "age": age, "band": band})
    write("patients.csv", ["full_name", "email", "phone", "date_of_birth", "age_band"],
          [[p["name"], p["email"], p["phone"], p["dob"], p["band"]] for p in patients])

    kids = [p for p in patients if p["age"] < 18]
    adults = [p for p in patients if p["age"] >= 18]

    def patient_for(spec):
        if spec == "Pediatrics":
            return rng.choice(kids)
        if spec == "General Medicine":
            return rng.choice(patients)
        return rng.choice(adults)

    patient_busy: dict[str, list] = {}

    def patient_free(p, s, e):
        return all(not (s < b and e > a) for a, b in patient_busy.get(p["email"], ()))

    def fill_calendar(day0: date, n_days: int, util_for_day):
        """Pack visits into every doctor's blocks. Returns list of (doctor, patient, start, end)."""
        out = []
        for i in range(n_days):
            day = day0 + timedelta(days=i)
            for d in doctors:
                if day.weekday() not in d["days"]:
                    continue
                u = min(0.95, util_for_day(i) * P["specialty_pressure"][d["specialty"]])
                for a, b in d["blocks"]:
                    m, end = minutes(t(a)), minutes(t(b))
                    while m < end:
                        dur = pick(rng, P["durations"][d["specialty"]])
                        if m + dur > end:
                            break
                        # Book with probability p, else skip 15 min. Booked share of minutes is
                        # p*dur / (p*dur + (1-p)*15); solving for share = u gives:
                        p_book = 15 * u / (15 * u + (1 - u) * dur)
                        if rng.random() < p_book:
                            for _ in range(8):  # find a patient free at that time
                                pt = patient_for(d["specialty"])
                                s, e = at(day, m), at(day, m + dur)
                                if patient_free(pt, s, e):
                                    patient_busy.setdefault(pt["email"], []).append((s, e))
                                    out.append((d, pt, s, e))
                                    break
                            m += dur
                        else:
                            m += 15
        return out

    def request_row(kind, d, pt, s, e, status, created, confirmed=None, appt_status="", reason=None,
                    note=""):
        spec = d["specialty"]
        block = next(((a, b) for a, b in d["blocks"] if t(a) <= s.time() and e.time() <= t(b)), d["blocks"][0])
        return [kind, pt["email"], spec, d["email"], s.date().isoformat(), block[0], block[1],
                int((e - s).total_seconds() // 60), pick(rng, P["flex_mix"]), pick(rng, P["urgency_mix"]),
                reason or rng.choice(REASONS[spec]), status, iso(created), iso(confirmed) if confirmed else "",
                iso(s), iso(e), appt_status, note]

    header = ["kind", "patient_email", "specialty", "doctor_email", "preferred_date", "window_start",
              "window_end", "duration_minutes", "flexibility_days", "urgency", "reason", "request_status",
              "created_at", "confirmed_at", "appointment_start", "appointment_end", "appointment_status", "note"]

    def lognormal_delay():
        return math.exp(math.log(P["confirm_delay_median_h"]) + rng.gauss(0, P["confirm_delay_sigma"]))

    # History: completed / cancelled visits in the weeks before ANCHOR -------------------------
    hist_start = ANCHOR - timedelta(weeks=P["history_weeks"])
    history = fill_calendar(hist_start, 7 * P["history_weeks"], lambda i: P["history_utilization"])
    hist_rows = []
    for d, pt, s, e in history:
        lead_h = rng.uniform(24, 24 * 10)
        created = s - timedelta(hours=lead_h)
        confirmed = min(created + timedelta(hours=lognormal_delay()), s - timedelta(hours=2))
        cancelled = rng.random() < P["history_cancel_rate"]
        hist_rows.append(request_row("history", d, pt, s, e, "cancelled" if cancelled else "confirmed",
                                     created, confirmed, "cancelled" if cancelled else "completed"))
    write("appointments_history.csv", header, hist_rows)

    # Upcoming: confirmed visits in the 3 weeks from ANCHOR ------------------------------------
    curve = P["booking_curve"]
    upcoming = fill_calendar(ANCHOR, 21, lambda i: curve[min(i // 7, len(curve) - 1)])
    up_rows = []
    for d, pt, s, e in upcoming:
        # Submitted 1-10 days before ANCHOR (the loader clamps anything that would be in the future)
        created = at(ANCHOR, 8 * 60) - timedelta(hours=rng.uniform(24, 240))
        confirmed = created + timedelta(hours=lognormal_delay())
        up_rows.append(request_row("upcoming", d, pt, s, e, "confirmed", created, confirmed, "confirmed"))
    write("appointments_upcoming.csv", header, up_rows)

    # Pending queue ----------------------------------------------------------------------------
    specs = list(P["specialty_mix"])
    pend_rows = []
    pend_header = ["kind", "patient_email", "specialty", "preferred_date", "window_start", "window_end",
                   "duration_minutes", "flexibility_days", "urgency", "reason", "waiting_hours", "note"]
    for _ in range(P["pending_requests"]):
        spec = pick(rng, P["specialty_mix"])
        pt = patient_for(spec)
        offset = rng.randint(0, 9)  # weekday index from ANCHOR
        day = ANCHOR + timedelta(days=offset // 5 * 7 + offset % 5)
        win = pick(rng, P["window_mix"])
        dur = pick(rng, P["durations"][spec])
        if win == "morning":
            ws, we = "09:00", "13:00"
        elif win == "afternoon":
            ws, we = "14:00", "17:00"
        elif win == "all_day":
            ws, we = "09:00", "17:00"
        else:
            start = rng.choice([9 * 60, 10 * 60, 11 * 60, 14 * 60, 15 * 60])
            ws = f"{start // 60:02d}:{start % 60:02d}"
            end = start + max(dur, 60) + 30
            we = f"{end // 60:02d}:{end % 60:02d}"
        wait = min(24 * 14, rng.expovariate(1 / P["pending_wait_mean_h"]))
        pend_rows.append(["pending", pt["email"], spec, day.isoformat(), ws, we, dur, pick(rng, P["flex_mix"]),
                          pick(rng, P["urgency_mix"]), rng.choice(REASONS[spec]), round(wait, 1), ""])

    # Edge cases for the demo: each produces an explained "could not place" or a hard choice
    adult = adults[0]
    pend_rows += [
        ["pending", adult["email"], "Neurology", ANCHOR.isoformat(), "09:00", "13:00", 45, 0, "high",
         "Sudden severe headaches", 30.0, "EDGE: neurologist does not work Mondays and no flexible days"],
        ["pending", adults[1]["email"], "Dermatology", (ANCHOR + timedelta(days=5)).isoformat(), "10:00", "12:00",
         30, 0, "medium", "Rash on both hands", 12.0, "EDGE: Saturday preference, clinic closed"],
        ["pending", adults[2]["email"], "Cardiology", (ANCHOR + timedelta(days=1)).isoformat(), "16:00", "17:00",
         60, 0, "critical", "Fainting episode yesterday", 3.0, "EDGE: critical but only one hour, one day"],
        ["pending", adults[3]["email"], "Orthopedics", (ANCHOR + timedelta(days=2)).isoformat(), "13:00", "14:00",
         45, 1, "low", "Old wrist injury check", 300.0, "EDGE: window is the lunch break of every orthopedist"],
        ["pending", adults[4]["email"], "General Medicine", (ANCHOR + timedelta(days=3)).isoformat(), "09:00",
         "17:00", 30, 5, "low", "Routine follow-up", 330.0, "EDGE: low urgency but waited ~14 days (anti-starvation)"],
    ]
    write("requests_pending.csv", pend_header, pend_rows)

    # Closed requests for the status chart -----------------------------------------------------
    closed = []
    for i in range(10):
        spec = rng.choice(specs)
        pt = patient_for(spec)
        status = "rejected" if i < 4 else "cancelled"
        day = ANCHOR + timedelta(days=rng.randint(0, 4))
        closed.append([status, pt["email"], spec, day.isoformat(), "09:00", "13:00", 30, 1,
                       pick(rng, P["urgency_mix"]), rng.choice(REASONS[spec]),
                       round(rng.uniform(24, 200), 1), REJECT_REASONS[i] if i < 4 else ""])
    write("requests_closed.csv", ["request_status", "patient_email", "specialty", "preferred_date",
                                  "window_start", "window_end", "duration_minutes", "flexibility_days",
                                  "urgency", "reason", "age_hours", "rejection_reason"], closed)

    # Manifest with realised statistics (handy for slides) -------------------------------------
    def booked_share(rows, day0, n_days):
        avail = booked = 0
        for i in range(n_days):
            day = day0 + timedelta(days=i)
            for d in doctors:
                if day.weekday() in d["days"]:
                    avail += sum(minutes(t(b)) - minutes(t(a)) for a, b in d["blocks"])
        for d, _, s, e in rows:
            if day0 <= s.date() < day0 + timedelta(days=n_days):
                booked += (e - s).total_seconds() / 60
        return round(100 * booked / avail, 1)

    from collections import Counter
    manifest = {
        "seed": SEED, "anchor_monday": ANCHOR.isoformat(), "params": {k: (v if not isinstance(v, dict) else
                                                                           {str(a): b for a, b in v.items()})
                                                                       for k, v in P.items()},
        "counts": {"doctors_total": len(doctors), "doctors_added": len(NEW_DOCTORS), "patients": len(patients),
                   "history_visits": len(hist_rows), "upcoming_visits": len(up_rows),
                   "pending_requests": len(pend_rows), "closed_requests": len(closed)},
        "realised": {
            "upcoming_booked_pct_by_week": [booked_share(upcoming, ANCHOR + timedelta(weeks=w), 7) for w in range(3)],
            "history_booked_pct": booked_share(history, hist_start, 7 * P["history_weeks"]),
            "pending_by_specialty": dict(Counter(r[2] for r in pend_rows)),
            "pending_by_urgency": dict(Counter(r[8] for r in pend_rows)),
            "history_cancelled": sum(1 for r in hist_rows if r[16] == "cancelled"),
        },
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["counts"], indent=2))
    print(json.dumps(manifest["realised"], indent=2))


if __name__ == "__main__":
    main()
