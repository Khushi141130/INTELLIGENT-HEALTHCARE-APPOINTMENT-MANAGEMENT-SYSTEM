"""Business logic that connects the database to the pure scheduling engine."""
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import audit
from . import scheduler as engine
from .models import (Appointment, AppointmentRequest, Availability, Doctor, Patient,
                     SchedulerSettings, SchedulingRecommendation, Specialty, User)
from .timeutil import now as clock


class ServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ------------------------------------------------------------------ scheduler settings
def get_settings(db: Session) -> SchedulerSettings:
    """The single settings row, created with the default weights the first time it is needed."""
    row = db.get(SchedulerSettings, 1)
    if row is None:
        # Two first requests can race to create the row; the loser re-reads the winner's row.
        try:
            with db.begin_nested():
                db.add(SchedulerSettings(id=1, weight_urgency=engine.W_URGENCY, weight_waiting=engine.W_WAITING,
                                         weight_fit=engine.W_FIT, note="Default weights", updated_at=clock()))
        except IntegrityError:
            pass
        row = db.get(SchedulerSettings, 1, populate_existing=True)
    return row


def current_weights(db: Session) -> engine.Weights:
    row = get_settings(db)
    return engine.Weights(row.weight_urgency, row.weight_waiting, row.weight_fit)


def update_weights(db: Session, actor: User, urgency: float, waiting: float, fit: float,
                   reason: str) -> SchedulerSettings:
    """Change the scoring weights. Proposed recommendations keep the weights that produced them."""
    try:
        new = engine.validate_weights(urgency, waiting, fit)
    except ValueError as e:
        raise ServiceError(str(e), 422)
    row = get_settings(db)
    old = engine.Weights(row.weight_urgency, row.weight_waiting, row.weight_fit)
    if old == new:
        raise ServiceError("These are already the current weights", 409)
    row.weight_urgency, row.weight_waiting, row.weight_fit = new.urgency, new.waiting, new.fit
    row.note, row.updated_by_id, row.updated_at = reason, actor.id, clock()
    audit.log(db, actor, "settings.weights", "settings", row.id, {
        "from": old.as_dict(), "to": new.as_dict(), "reason": reason,
        "algorithm_version": engine.ALGORITHM_VERSION})
    return row


def _stamp(rec: SchedulingRecommendation, weights: engine.Weights) -> None:
    rec.weight_urgency, rec.weight_waiting, rec.weight_fit = weights.urgency, weights.waiting, weights.fit
    rec.algorithm_version = engine.ALGORITHM_VERSION


# ------------------------------------------------------------------ engine inputs
def _doctor_infos(db: Session):
    rows = db.scalars(select(Doctor).join(Doctor.user).where(User.is_active.is_(True))).all()
    return [engine.DoctorInfo(d.id, d.user.full_name, d.specialty_id, d.specialty.name) for d in rows]


def _blocks(db: Session):
    rows = db.scalars(select(Availability).where(Availability.is_active.is_(True))).all()
    return [engine.Block(a.doctor_id, a.start_time, a.end_time, a.day_of_week, a.specific_date)
            for a in rows]


def _busy(db: Session, now: datetime, exclude_request_id: int | None = None):
    """Slots already taken: live appointments plus slots reserved by proposed recommendations."""
    doctor_busy: dict = {}
    patient_busy: dict = {}
    appts = db.scalars(select(Appointment).where(
        Appointment.status != "cancelled", Appointment.end_time > now)).all()
    for a in appts:
        if exclude_request_id and a.request_id == exclude_request_id:
            continue
        doctor_busy.setdefault(a.doctor_id, []).append((a.start_time, a.end_time))
        patient_busy.setdefault(a.patient_id, []).append((a.start_time, a.end_time))
    recs = db.scalars(select(SchedulingRecommendation).where(
        SchedulingRecommendation.status == "proposed",
        SchedulingRecommendation.slot_end > now)).all()
    for r in recs:
        if exclude_request_id and r.request_id == exclude_request_id:
            continue
        doctor_busy.setdefault(r.doctor_id, []).append((r.slot_start, r.slot_end))
        patient_busy.setdefault(r.request.patient_id, []).append((r.slot_start, r.slot_end))
    return doctor_busy, patient_busy


def _excluded(db: Session, request_ids):
    out = {rid: set() for rid in request_ids}
    if not out:
        return out
    for r in db.scalars(select(SchedulingRecommendation).where(
            SchedulingRecommendation.request_id.in_(list(out)),
            SchedulingRecommendation.status == "rejected")):
        out[r.request_id].add((r.doctor_id, r.slot_start))
    for a in db.scalars(select(Appointment).where(
            Appointment.request_id.in_(list(out)), Appointment.status == "cancelled")):
        out[a.request_id].add((a.doctor_id, a.start_time))
    return out


def request_info(r: AppointmentRequest, excluded=()) -> engine.RequestInfo:
    return engine.RequestInfo(
        id=r.id, patient_id=r.patient_id, specialty_id=r.specialty_id,
        preferred_date=r.preferred_date, window_start=r.window_start, window_end=r.window_end,
        duration_minutes=r.duration_minutes, flexibility_days=r.flexibility_days,
        urgency=r.urgency, created_at=r.created_at, excluded=frozenset(excluded))


# ------------------------------------------------------------------ planning
def plan_pending(db: Session, now: datetime | None = None, weights: engine.Weights | None = None):
    """Dry run of the scheduler for every pending request. Nothing is written."""
    now = now or clock()
    weights = weights or current_weights(db)
    reqs = db.scalars(select(AppointmentRequest).where(AppointmentRequest.status == "pending")
                      .order_by(AppointmentRequest.created_at, AppointmentRequest.id)).all()
    excluded = _excluded(db, [r.id for r in reqs])
    infos = [request_info(r, excluded[r.id]) for r in reqs]
    doctor_busy, patient_busy = _busy(db, now)
    decisions = engine.run_scheduler(infos, _doctor_infos(db), _blocks(db),
                                     doctor_busy, patient_busy, now, weights)
    return reqs, decisions


def run_and_persist(db: Session, actor: User, auto_confirm: bool = False):
    now = clock()
    weights = current_weights(db)
    reqs, decisions = plan_pending(db, now, weights)
    by_id = {r.id: r for r in reqs}
    created, blocked = [], []
    for d in decisions:
        req = by_id[d.request_id]
        if d.candidate is None:
            blocked.append({"request_id": req.id, "reason": d.reason, "code": d.blocking_code,
                            "specialty": req.specialty.name})
            continue
        c = d.candidate
        rec = SchedulingRecommendation(
            request_id=req.id, doctor_id=c.doctor_id, slot_start=c.start, slot_end=c.end,
            urgency_score=c.urgency_score, waiting_score=c.waiting_score,
            availability_score=c.availability_score, total_score=c.total_score,
            queue_rank=d.rank, reason=d.reason, source="engine", status="proposed")
        _stamp(rec, weights)
        db.add(rec)
        req.status = "recommended"
        req.updated_at = now
        db.flush()
        audit.log(db, actor, "scheduler.recommend", "recommendation", rec.id, {
            "request_id": req.id, "doctor_id": c.doctor_id, "slot_start": c.start,
            "total_score": c.total_score, "queue_rank": d.rank, "weights": weights.as_dict(),
            "algorithm_version": engine.ALGORITHM_VERSION})
        created.append(rec)
    if auto_confirm:
        for rec in created:
            confirm_recommendation(db, rec, actor, "Auto confirmed by administrator")
    audit.log(db, actor, "scheduler.run", "scheduler", None, {
        "pending_considered": len(reqs), "recommended": len(created),
        "unschedulable": len(blocked), "auto_confirm": auto_confirm,
        "weights": weights.as_dict(), "algorithm_version": engine.ALGORITHM_VERSION})
    db.commit()
    return created, blocked


# ------------------------------------------------------------------ conflicts
def slot_is_free(db: Session, doctor_id: int, patient_id: int, start: datetime, end: datetime,
                 ignore_rec_id: int | None = None, ignore_request_id: int | None = None) -> bool:
    q = select(Appointment.id).where(
        Appointment.status != "cancelled",
        or_(Appointment.doctor_id == doctor_id, Appointment.patient_id == patient_id),
        Appointment.start_time < end, Appointment.end_time > start)
    if ignore_request_id:
        q = q.where(Appointment.request_id != ignore_request_id)
    if db.scalar(q.limit(1)) is not None:
        return False
    rq = select(SchedulingRecommendation.id).join(SchedulingRecommendation.request).where(
        SchedulingRecommendation.status == "proposed",
        or_(SchedulingRecommendation.doctor_id == doctor_id,
            AppointmentRequest.patient_id == patient_id),
        SchedulingRecommendation.slot_start < end, SchedulingRecommendation.slot_end > start)
    if ignore_rec_id:
        rq = rq.where(SchedulingRecommendation.id != ignore_rec_id)
    if ignore_request_id:
        rq = rq.where(SchedulingRecommendation.request_id != ignore_request_id)
    return db.scalar(rq.limit(1)) is None


# ------------------------------------------------------------------ decisions
def confirm_recommendation(db: Session, rec: SchedulingRecommendation, actor: User,
                           note: str | None = None) -> Appointment:
    req = rec.request
    if rec.status != "proposed":
        raise ServiceError("This recommendation has already been decided", 409)
    if req.status not in ("pending", "recommended"):
        raise ServiceError(f"The request is {req.status} and can no longer be scheduled", 409)
    now = clock()
    if rec.slot_start <= now:
        raise ServiceError("This slot has already started. Reject it so the request can be rescheduled.", 409)
    if not slot_is_free(db, rec.doctor_id, req.patient_id, rec.slot_start, rec.slot_end,
                        ignore_rec_id=rec.id, ignore_request_id=req.id):
        raise ServiceError("This slot was taken by another appointment. Reject it and run the scheduler again.", 409)

    appt = Appointment(request_id=req.id, doctor_id=rec.doctor_id, patient_id=req.patient_id,
                       start_time=rec.slot_start, end_time=rec.slot_end, status="confirmed",
                       source=rec.source, confirmed_by_id=actor.id, created_at=now)
    db.add(appt)
    rec.status = "accepted"
    rec.decided_by_id, rec.decided_at, rec.decision_note = actor.id, now, note
    req.status, req.updated_at = "confirmed", now
    db.flush()
    audit.log(db, actor, "recommendation.accept", "recommendation", rec.id, {
        "request_id": req.id, "appointment_id": appt.id, "doctor_id": rec.doctor_id,
        "slot_start": rec.slot_start, "note": note})
    return appt


def reject_recommendation(db: Session, rec: SchedulingRecommendation, actor: User,
                          note: str | None = None) -> None:
    if rec.status != "proposed":
        raise ServiceError("This recommendation has already been decided", 409)
    now = clock()
    rec.status = "rejected"
    rec.decided_by_id, rec.decided_at, rec.decision_note = actor.id, now, note
    req = rec.request
    if req.status == "recommended":
        req.status, req.updated_at = "pending", now
    audit.log(db, actor, "recommendation.reject", "recommendation", rec.id, {
        "request_id": req.id, "doctor_id": rec.doctor_id, "slot_start": rec.slot_start, "note": note})


def _supersede_proposed(req: AppointmentRequest, actor: User, why: str, status="superseded"):
    now = clock()
    for r in req.recommendations:
        if r.status == "proposed":
            r.status, r.decided_by_id, r.decided_at, r.decision_note = status, actor.id, now, why


def cancel_request(db: Session, req: AppointmentRequest, actor: User, reason: str | None = None):
    if req.status in ("cancelled", "rejected"):
        raise ServiceError(f"This request is already {req.status}", 409)
    now = clock()
    _supersede_proposed(req, actor, "Request cancelled")
    for a in req.appointments:
        if a.status == "confirmed":
            a.status, a.notes = "cancelled", reason or "Cancelled by patient"
    req.status, req.updated_at = "cancelled", now
    audit.log(db, actor, "request.cancel", "request", req.id, {"reason": reason})


def reject_request(db: Session, req: AppointmentRequest, actor: User, reason: str):
    if req.status not in ("pending", "recommended"):
        raise ServiceError("Only pending or recommended requests can be rejected", 409)
    _supersede_proposed(req, actor, "Request rejected by administrator")
    req.status, req.rejection_reason, req.updated_at = "rejected", reason, clock()
    audit.log(db, actor, "request.reject", "request", req.id, {"reason": reason})


def cancel_appointment(db: Session, appt: Appointment, actor: User, reason: str):
    """Cancel a confirmed appointment and put its request back in the queue."""
    if appt.status != "confirmed":
        raise ServiceError("Only confirmed appointments can be cancelled", 409)
    appt.status, appt.notes = "cancelled", reason
    req = appt.request
    if req.status == "confirmed":
        req.status, req.updated_at = "pending", clock()
    audit.log(db, actor, "appointment.cancel", "appointment", appt.id, {
        "request_id": req.id, "reason": reason, "requeued": True})


def complete_appointment(db: Session, appt: Appointment, actor: User):
    if appt.status != "confirmed":
        raise ServiceError("Only confirmed appointments can be completed", 409)
    appt.status = "completed"
    audit.log(db, actor, "appointment.complete", "appointment", appt.id, {"request_id": appt.request_id})


def candidates_for_request(db: Session, req: AppointmentRequest, limit: int = 12):
    now = clock()
    excluded = _excluded(db, [req.id])[req.id]
    doctor_busy, patient_busy = _busy(db, now, exclude_request_id=req.id)
    info = request_info(req, excluded)
    cands, diag = engine.generate_candidates(info, _doctor_infos(db), _blocks(db),
                                             doctor_busy, patient_busy, now, current_weights(db))
    cands.sort(key=lambda c: (-c.total_score, c.start, c.doctor_id))
    return cands[:limit], diag


def override_schedule(db: Session, req: AppointmentRequest, doctor: Doctor, slot_start: datetime,
                      reason: str, actor: User) -> Appointment:
    """Administrator places a request manually. Non-overlap is always enforced;
    availability, window and specialty may be overridden (and are logged)."""
    if req.status in ("cancelled", "rejected"):
        raise ServiceError(f"The request is {req.status} and cannot be scheduled", 409)
    now = clock()
    slot_start = slot_start.replace(second=0, microsecond=0)
    if slot_start <= now:
        raise ServiceError("Choose a slot in the future", 400)
    slot_end = slot_start + timedelta(minutes=req.duration_minutes)
    if not slot_is_free(db, doctor.id, req.patient_id, slot_start, slot_end, ignore_request_id=req.id):
        raise ServiceError("That slot overlaps another appointment or a pending recommendation", 409)

    info = request_info(req)
    in_bounds = engine.within_request_bounds(info, slot_start, slot_end)
    on_schedule = any(
        a.is_active and (a.specific_date == slot_start.date() or
                         (a.specific_date is None and a.day_of_week == slot_start.weekday()))
        and a.start_time <= slot_start.time() and a.end_time >= slot_end.time()
        for a in doctor.availability)
    weights = current_weights(db)
    u = engine.urgency_score(req.urgency)
    w = engine.waiting_score(req.created_at, now)
    f = engine.availability_fit(info, slot_start) if in_bounds else 0.0
    total = engine.total_score(u, w, f, weights)

    previous = {"appointments": [a.id for a in req.appointments if a.status == "confirmed"],
                "recommendations": [r.id for r in req.recommendations if r.status == "proposed"]}
    _supersede_proposed(req, actor, f"Overridden by administrator: {reason}", status="overridden")
    for a in req.appointments:
        if a.status == "confirmed":
            a.status, a.notes = "cancelled", f"Replaced by administrator override: {reason}"

    flags = []
    if doctor.specialty_id != req.specialty_id:
        flags.append("specialty differs from the request")
    if not on_schedule:
        flags.append("outside the doctor's published availability")
    if not in_bounds:
        flags.append("outside the patient's preferred date or window")
    text = (f"Administrator override by {actor.full_name}: {reason}. Placed with Dr. {doctor.name} "
            f"({doctor.specialty.name}) on {slot_start:%A %d %b %Y}, {slot_start:%H:%M} to "
            f"{slot_end:%H:%M}. Non-overlap with existing bookings was verified. "
            f"Scores for reference: urgency {u:.2f}, waiting {w:.2f}, availability {f:.2f}, "
            f"total {total:.2f}.")
    if flags:
        text += " Constraints bypassed: " + "; ".join(flags) + "."

    rec = SchedulingRecommendation(
        request_id=req.id, doctor_id=doctor.id, slot_start=slot_start, slot_end=slot_end,
        urgency_score=u, waiting_score=w, availability_score=f, total_score=total,
        queue_rank=None, reason=text, source="admin_override", status="accepted",
        decided_by_id=actor.id, decided_at=now, decision_note=reason)
    _stamp(rec, weights)
    db.add(rec)
    appt = Appointment(request_id=req.id, doctor_id=doctor.id, patient_id=req.patient_id,
                       start_time=slot_start, end_time=slot_end, status="confirmed",
                       source="admin_override", confirmed_by_id=actor.id, created_at=now)
    db.add(appt)
    req.status, req.updated_at = "confirmed", now
    db.flush()
    audit.log(db, actor, "schedule.override", "request", req.id, {
        "doctor_id": doctor.id, "slot_start": slot_start, "reason": reason,
        "bypassed": flags, "replaced": previous, "appointment_id": appt.id,
        "recommendation_id": rec.id})
    return appt


def create_request(db: Session, patient: Patient, data, actor: User) -> AppointmentRequest:
    req = AppointmentRequest(
        patient_id=patient.id, specialty_id=data.specialty_id, preferred_date=data.preferred_date,
        window_start=data.window_start, window_end=data.window_end,
        duration_minutes=data.duration_minutes, flexibility_days=data.flexibility_days,
        urgency=data.urgency, reason=data.reason.strip(), status="pending")
    db.add(req)
    db.flush()
    audit.log(db, actor, "request.create", "request", req.id, {
        "specialty_id": data.specialty_id, "urgency": data.urgency,
        "preferred_date": data.preferred_date, "duration_minutes": data.duration_minutes})
    return req


# ------------------------------------------------------------------ capacity report (R2)
def available_minutes(doctor: Doctor, days) -> int:
    total = 0
    for day in days:
        for a in doctor.availability:
            if a.is_active and (a.specific_date == day or
                                (a.specific_date is None and a.day_of_week == day.weekday())):
                total += (a.end_time.hour * 60 + a.end_time.minute) - (a.start_time.hour * 60 + a.start_time.minute)
    return total


def capacity_report(db: Session, horizon_days: int = 14) -> dict:
    """Why pending requests cannot be placed, grouped by specialty, next to each specialty's
    provider hours. A dry run: nothing is written."""
    now = clock()
    weights = current_weights(db)
    reqs, decisions = plan_pending(db, now, weights)
    by_id = {r.id: r for r in reqs}
    today = now.date()
    days = [today + timedelta(days=i) for i in range(horizon_days)]
    end = today + timedelta(days=horizon_days)

    doctors = db.scalars(select(Doctor).join(Doctor.user).where(User.is_active.is_(True))).all()
    booked = {}
    for a in db.scalars(select(Appointment).where(Appointment.status != "cancelled")):
        if today <= a.start_time.date() < end:
            booked[a.doctor_id] = booked.get(a.doctor_id, 0) + int((a.end_time - a.start_time).total_seconds() // 60)
    for r in db.scalars(select(SchedulingRecommendation).where(SchedulingRecommendation.status == "proposed")):
        if today <= r.slot_start.date() < end:
            booked[r.doctor_id] = booked.get(r.doctor_id, 0) + int((r.slot_end - r.slot_start).total_seconds() // 60)

    rows = {}
    for sp in db.scalars(select(Specialty).order_by(Specialty.name)):
        rows[sp.id] = {"specialty_id": sp.id, "specialty": sp.name, "doctors": 0,
                       "available_hours": 0.0, "booked_hours": 0.0, "pending": 0, "placeable": 0,
                       "blocked": 0, "blocked_critical": 0, "reasons": {}}
    for d in doctors:
        row = rows[d.specialty_id]
        row["doctors"] += 1
        row["available_hours"] += available_minutes(d, days) / 60
        row["booked_hours"] += booked.get(d.id, 0) / 60

    blocked_list = []
    for dec in decisions:
        req = by_id[dec.request_id]
        row = rows[req.specialty_id]
        row["pending"] += 1
        if dec.candidate is not None:
            row["placeable"] += 1
            continue
        row["blocked"] += 1
        row["blocked_critical"] += req.urgency == "critical"
        row["reasons"][dec.blocking_code] = row["reasons"].get(dec.blocking_code, 0) + 1
        blocked_list.append({"request_id": req.id, "patient_name": req.patient.name,
                             "specialty": req.specialty.name, "urgency": req.urgency,
                             "duration_minutes": req.duration_minutes,
                             "preferred_date": req.preferred_date.isoformat(),
                             "waiting_hours": round(engine.waiting_hours(req.created_at, now), 1),
                             "code": dec.blocking_code, "reason": dec.reason})

    out = []
    for row in rows.values():
        avail, used = row["available_hours"], min(row["booked_hours"], row["available_hours"])
        capacity_blocked = sum(n for c, n in row["reasons"].items() if engine.BLOCKING_REASONS[c]["capacity"])
        row.update({
            "available_hours": round(avail, 1), "booked_hours": round(used, 1),
            "free_hours": round(max(0.0, avail - used), 1),
            "utilization": round(used / avail * 100, 1) if avail else None,
            "blocked_pct": round(row["blocked"] / row["pending"] * 100, 1) if row["pending"] else 0.0,
            "capacity_blocked": capacity_blocked,
            "reasons": [{"code": c, "label": engine.BLOCKING_REASONS[c]["label"], "count": n,
                         "capacity": engine.BLOCKING_REASONS[c]["capacity"]}
                        for c, n in sorted(row["reasons"].items(), key=lambda x: -x[1])],
        })
        row["advice"] = _capacity_advice(row)
        if row["doctors"] or row["pending"]:
            out.append(row)
    out.sort(key=lambda r: (-r["blocked"], -r["pending"], r["specialty"]))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    blocked_list.sort(key=lambda b: (order.get(b["urgency"], 9), -b["waiting_hours"]))
    total_pending = sum(r["pending"] for r in out)
    total_blocked = sum(r["blocked"] for r in out)
    return {
        "generated_at": now.isoformat(), "horizon_days": horizon_days,
        "weights": weights.as_dict(), "algorithm_version": engine.ALGORITHM_VERSION,
        "totals": {"pending": total_pending, "placeable": total_pending - total_blocked,
                   "blocked": total_blocked,
                   "capacity_blocked": sum(r["capacity_blocked"] for r in out),
                   "blocked_critical": sum(r["blocked_critical"] for r in out)},
        "reason_labels": {c: v["label"] for c, v in engine.BLOCKING_REASONS.items()},
        "specialties": out, "blocked_requests": blocked_list,
    }


def _capacity_advice(row: dict) -> str:
    if row["blocked"] == 0:
        return "Enough provider time for every pending request."
    if row["doctors"] == 0:
        return "No active doctor offers this specialty. Add a doctor before changing the weights."
    if row["capacity_blocked"] >= row["blocked"] / 2:
        need = row["capacity_blocked"]
        return (f"Provider time is short: {need} request{'s' if need != 1 else ''} could be placed with "
                f"more hours. Add hours here before adjusting the weights.")
    return "Most blocked requests have windows or dates that do not fit. Ask patients for wider windows."
