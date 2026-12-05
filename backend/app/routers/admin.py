from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import audit, insights, scheduler as engine, services
from ..database import get_db
from ..deps import get_current_user, require_roles
from ..models import (Appointment, AppointmentRequest, AuditLog, Doctor, Patient,
                      SchedulingRecommendation, Specialty, User)
from ..schemas import (NoteIn, OverrideIn, ReasonIn, RunSchedulerIn, UrgencyPatch, UserCreate,
                       UserPatch, WeightsIn)
from ..security import hash_password
from ..serializers import (iso, ser_appointment, ser_audit, ser_recommendation, ser_request,
                           ser_user, WEIGHTS)
from . import _sensitivity
from ..timeutil import now as clock

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


def _fail(e: services.ServiceError):
    raise HTTPException(e.status_code, e.message)


def _req(db: Session, request_id: int) -> AppointmentRequest:
    req = db.get(AppointmentRequest, request_id)
    if req is None:
        raise HTTPException(404, "Request not found")
    return req


# ---------------------------------------------------------------- evaluation insights (Week 7)
@router.get("/insights")
def evaluation_insights():
    """Saved evaluation results (FCFS vs priority-only vs proposed engine), not live data."""
    try:
        return insights.build()
    except insights.ResultsMissing as e:
        raise HTTPException(404, str(e))


# ---------------------------------------------------------------- scheduler settings (R1)
def _settings_out(db: Session) -> dict:
    row = services.get_settings(db)
    w = engine.Weights(row.weight_urgency, row.weight_waiting, row.weight_fit)
    return {"weights": w.as_dict(), "defaults": WEIGHTS, "algorithm_version": engine.ALGORITHM_VERSION,
            "note": row.note, "updated_at": iso(row.updated_at),
            "updated_by": row.updated_by.full_name if row.updated_by else None,
            "sensitivity": _sensitivity.lookup(w)}


@router.get("/settings/scheduler")
def get_scheduler_settings(db: Session = Depends(get_db)):
    out = _settings_out(db)
    db.commit()  # keeps the default row if it was just created
    return out


@router.get("/settings/scheduler/sensitivity")
def weight_sensitivity(urgency: float, waiting: float, availability: float):
    """What the Week 8 sensitivity runs measured for these weights on the synthetic clinic."""
    return {"sensitivity": _sensitivity.lookup(engine.Weights(urgency, waiting, availability))}


@router.put("/settings/scheduler")
def put_scheduler_settings(body: WeightsIn, user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    try:
        services.update_weights(db, user, body.urgency, body.waiting, body.availability, body.reason.strip())
    except services.ServiceError as e:
        db.rollback()
        _fail(e)
    db.commit()
    return _settings_out(db)


@router.get("/settings/scheduler/history")
def weight_history(db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "settings.weights")
                      .order_by(AuditLog.id.desc()).limit(50))
    return [ser_audit(r) for r in rows]


# ---------------------------------------------------------------- capacity report (R2)
@router.get("/capacity")
def capacity(db: Session = Depends(get_db)):
    out = services.capacity_report(db)
    db.commit()
    return out


# ---------------------------------------------------------------- analytics
@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    now = clock()
    today = now.date()
    reqs = db.scalars(select(AppointmentRequest)).all()
    appts = db.scalars(select(Appointment)).all()
    status_counts = defaultdict(int)
    for r in reqs:
        status_counts[r.status] += 1
    live_appts = [a for a in appts if a.status != "cancelled"]

    # doctor utilisation over the next 14 days
    window_days = [today + timedelta(days=i) for i in range(14)]
    window_end = today + timedelta(days=14)
    util = []
    doctors = db.scalars(select(Doctor).join(Doctor.user).where(User.is_active.is_(True))).all()
    total_avail = total_booked = 0.0
    for d in doctors:
        avail_min = services.available_minutes(d, window_days)
        booked_min = sum(int((a.end_time - a.start_time).total_seconds() // 60) for a in live_appts
                         if a.doctor_id == d.id and today <= a.start_time.date() < window_end)
        total_avail += avail_min
        total_booked += booked_min
        util.append({"doctor_id": d.id, "doctor": d.user.full_name, "specialty": d.specialty.name,
                     "available_hours": round(avail_min / 60, 1), "booked_hours": round(booked_min / 60, 1),
                     "utilization": round(min(100.0, booked_min / avail_min * 100), 1) if avail_min else 0.0})
    util.sort(key=lambda x: -x["utilization"])

    # waiting time trend, by day the request was created (last 14 days)
    trend = []
    for i in range(13, -1, -1):
        day = today - timedelta(days=i)
        day_reqs = [r for r in reqs if r.created_at.date() == day and r.status != "cancelled"]
        confirmed, pending = [], []
        for r in day_reqs:
            first = min((a for a in r.appointments), key=lambda a: a.created_at, default=None)
            if first is not None:
                confirmed.append((first.created_at - r.created_at).total_seconds() / 3600)
            elif r.status in ("pending", "recommended"):
                pending.append(engine.waiting_hours(r.created_at, now))
        trend.append({
            "date": iso(day), "label": day.strftime("%d %b"), "requests": len(day_reqs),
            "avg_wait_confirmed_h": round(sum(confirmed) / len(confirmed), 1) if confirmed else None,
            "avg_wait_pending_h": round(sum(pending) / len(pending), 1) if pending else None})

    waits = [(min(r.appointments, key=lambda a: a.created_at).created_at - r.created_at).total_seconds() / 3600
             for r in reqs if r.appointments]
    by_spec = defaultdict(int)
    for r in reqs:
        by_spec[r.specialty.name] += 1
    pending_urg = defaultdict(int)
    for r in reqs:
        if r.status == "pending":
            pending_urg[r.urgency] += 1

    return {
        "kpis": {
            "total_requests": len(reqs),
            "total_appointments": len(appts),
            "pending_requests": status_counts["pending"],
            "recommended_requests": status_counts["recommended"],
            "confirmed_appointments": sum(1 for a in appts if a.status in ("confirmed", "completed")),
            "upcoming_appointments": sum(1 for a in appts if a.status == "confirmed" and a.start_time > now),
            "rejected_requests": status_counts["rejected"],
            "cancelled_requests": status_counts["cancelled"],
            "avg_utilization": round(total_booked / total_avail * 100, 1) if total_avail else 0.0,
            "avg_wait_hours": round(sum(waits) / len(waits), 1) if waits else 0.0,
        },
        "status_breakdown": [{"status": k, "count": v} for k, v in status_counts.items()],
        "doctor_utilization": util,
        "waiting_trend": trend,
        "requests_by_specialty": sorted(({"specialty": k, "count": v} for k, v in by_spec.items()),
                                        key=lambda x: -x["count"]),
        "pending_by_urgency": [{"urgency": u, "count": pending_urg.get(u, 0)}
                               for u in ("critical", "high", "medium", "low")],
    }


# ---------------------------------------------------------------- queue and scheduler
@router.get("/queue")
def queue(db: Session = Depends(get_db)):
    """Priority queue preview: a dry run of the engine over every pending request."""
    now = clock()
    weights = services.current_weights(db)
    reqs, decisions = services.plan_pending(db, now, weights)
    by_id = {r.id: r for r in reqs}
    items = []
    for d in decisions:
        r = by_id[d.request_id]
        u = engine.urgency_score(r.urgency)
        w = engine.waiting_score(r.created_at, now)
        item = ser_request(r)
        item["priority"] = {
            "rank": d.rank, "urgency_score": u, "waiting_score": w,
            "availability_score": d.candidate.availability_score if d.candidate else None,
            "total_score": d.candidate.total_score if d.candidate else round(
                weights.urgency * u + weights.waiting * w, 2),
            "weighted": engine.weighted(u, w, d.candidate.availability_score if d.candidate else 0.0, weights),
            "weights": weights.as_dict(), "algorithm_version": engine.ALGORITHM_VERSION,
            "blocking_code": d.blocking_code,
            "doctor_id": d.candidate.doctor_id if d.candidate else None,
            "doctor_name": d.candidate.doctor_name if d.candidate else None,
            "slot_start": iso(d.candidate.start) if d.candidate else None,
            "slot_end": iso(d.candidate.end) if d.candidate else None,
            "feasible_slots": d.feasible_count, "reason": d.reason,
            "blocked": d.candidate is None,
        }
        items.append(item)
    return items


@router.post("/scheduler/run")
def run_scheduler(body: RunSchedulerIn | None = None, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    try:
        created, blocked = services.run_and_persist(db, user, auto_confirm=bool(body and body.auto_confirm))
    except services.ServiceError as e:
        db.rollback()
        _fail(e)
    return {"recommended": len(created), "unschedulable": blocked,
            "recommendations": [ser_recommendation(r) for r in created]}


# ---------------------------------------------------------------- requests
@router.get("/requests")
def list_requests(status: str | None = None, db: Session = Depends(get_db)):
    q = select(AppointmentRequest)
    if status:
        q = q.where(AppointmentRequest.status == status)
    rows = db.scalars(q.order_by(AppointmentRequest.created_at.desc(), AppointmentRequest.id.desc()).limit(300))
    return [ser_request(r) for r in rows]


@router.post("/requests/{request_id}/reject")
def reject_request(request_id: int, body: ReasonIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    req = _req(db, request_id)
    try:
        services.reject_request(db, req, user, body.reason)
    except services.ServiceError as e:
        _fail(e)
    db.commit()
    return ser_request(req)


@router.patch("/requests/{request_id}/urgency")
def set_urgency(request_id: int, body: UrgencyPatch, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    req = _req(db, request_id)
    if req.status != "pending":
        raise HTTPException(409, "Urgency can only be changed while a request is pending")
    old, req.urgency = req.urgency, body.urgency
    audit.log(db, user, "request.urgency", "request", req.id, {"from": old, "to": body.urgency})
    db.commit()
    return ser_request(req)


@router.get("/requests/{request_id}/candidates")
def candidates(request_id: int, db: Session = Depends(get_db)):
    req = _req(db, request_id)
    cands, diag = services.candidates_for_request(db, req)
    return {"candidates": [{
        "doctor_id": c.doctor_id, "doctor_name": c.doctor_name, "specialty": c.specialty_name,
        "slot_start": iso(c.start), "slot_end": iso(c.end), "availability_score": c.availability_score,
        "total_score": c.total_score} for c in cands],
        "reason": None if cands else engine.explain_unschedulable(services.request_info(req), diag)}


@router.post("/requests/{request_id}/override")
def override(request_id: int, body: OverrideIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    req = _req(db, request_id)
    doctor = db.get(Doctor, body.doctor_id)
    if doctor is None:
        raise HTTPException(404, "Doctor not found")
    try:
        appt = services.override_schedule(db, req, doctor, body.slot_start, body.reason, user)
    except services.ServiceError as e:
        db.rollback()
        _fail(e)
    db.commit()
    return ser_appointment(appt)


# ---------------------------------------------------------------- recommendations
@router.get("/recommendations")
def recommendations(status: str | None = None, db: Session = Depends(get_db)):
    q = select(SchedulingRecommendation).where(SchedulingRecommendation.status != "superseded")
    if status:
        q = q.where(SchedulingRecommendation.status == status)
    rows = db.scalars(q.order_by(SchedulingRecommendation.status != "proposed",
                                 SchedulingRecommendation.queue_rank,
                                 SchedulingRecommendation.id.desc()).limit(150))
    return [ser_recommendation(r) for r in rows]


def _rec(db: Session, rec_id: int) -> SchedulingRecommendation:
    rec = db.get(SchedulingRecommendation, rec_id)
    if rec is None:
        raise HTTPException(404, "Recommendation not found")
    return rec


@router.post("/recommendations/{rec_id}/confirm")
def confirm(rec_id: int, body: NoteIn | None = None, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    rec = _rec(db, rec_id)
    try:
        appt = services.confirm_recommendation(db, rec, user, body.note if body else None)
    except services.ServiceError as e:
        _fail(e)
    db.commit()
    return ser_appointment(appt)


@router.post("/recommendations/{rec_id}/reject")
def reject_rec(rec_id: int, body: NoteIn | None = None, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    rec = _rec(db, rec_id)
    try:
        services.reject_recommendation(db, rec, user, body.note if body else None)
    except services.ServiceError as e:
        _fail(e)
    db.commit()
    return ser_recommendation(rec)


# ---------------------------------------------------------------- appointments
@router.get("/appointments")
def appointments(status: str | None = None, db: Session = Depends(get_db)):
    q = select(Appointment)
    if status:
        q = q.where(Appointment.status == status)
    return [ser_appointment(a) for a in db.scalars(q.order_by(Appointment.start_time.desc()).limit(300))]


@router.post("/appointments/{appt_id}/cancel")
def cancel_appointment(appt_id: int, body: ReasonIn, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    appt = db.get(Appointment, appt_id)
    if appt is None:
        raise HTTPException(404, "Appointment not found")
    try:
        services.cancel_appointment(db, appt, user, body.reason)
    except services.ServiceError as e:
        _fail(e)
    db.commit()
    return ser_appointment(appt)


# ---------------------------------------------------------------- audit logs
@router.get("/audit-logs")
def audit_logs(action: str | None = None, entity_type: str | None = None, q: str | None = None,
               limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    cond = []
    if action:
        cond.append(AuditLog.action.like(f"{action}%"))
    if entity_type:
        cond.append(AuditLog.entity_type == entity_type)
    if q:
        like = f"%{q}%"
        cond.append(or_(AuditLog.actor_email.like(like), AuditLog.action.like(like),
                        AuditLog.details.like(like)))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*cond))
    rows = db.scalars(select(AuditLog).where(*cond).order_by(AuditLog.id.desc())
                      .limit(limit).offset(max(0, offset)))
    return {"total": total, "items": [ser_audit(r) for r in rows]}


# ---------------------------------------------------------------- users
@router.get("/users")
def users(role: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if q:
        stmt = stmt.where(or_(User.email.like(f"%{q}%"), User.full_name.like(f"%{q}%")))
    return [ser_user(u) for u in db.scalars(stmt.order_by(User.role, User.full_name))]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    if body.role == "doctor" and db.get(Specialty, body.specialty_id) is None:
        raise HTTPException(422, "Unknown specialty")
    user = User(email=email, full_name=body.full_name.strip(),
                hashed_password=hash_password(body.password), role=body.role)
    db.add(user)
    db.flush()
    if body.role == "doctor":
        db.add(Doctor(user_id=user.id, specialty_id=body.specialty_id))
    elif body.role == "patient":
        db.add(Patient(user_id=user.id, phone=body.phone))
    audit.log(db, actor, "user.create", "user", user.id, {"email": email, "role": body.role})
    db.commit()
    db.refresh(user)
    return ser_user(user)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserPatch, actor: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if body.is_active is False and user.id == actor.id:
        raise HTTPException(409, "You cannot deactivate your own account")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is not None:
            setattr(user, k, v)
    audit.log(db, actor, "user.update", "user", user.id, changes)
    db.commit()
    db.refresh(user)
    return ser_user(user)
