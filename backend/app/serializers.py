"""Turn ORM objects into JSON friendly dicts for the API."""
from . import scheduler as engine
from .models import (Appointment, AppointmentRequest, AuditLog, Availability, Doctor,
                     SchedulingRecommendation, User)
from .timeutil import now

import json

WEIGHTS = {"urgency": engine.W_URGENCY, "waiting": engine.W_WAITING, "availability": engine.W_FIT}


def rec_weights(r: SchedulingRecommendation) -> engine.Weights:
    """The weights stored with a recommendation (older rows fall back to the defaults)."""
    if r.weight_urgency is None:
        return engine.Weights(0.5, 0.3, 0.2)
    return engine.Weights(r.weight_urgency, r.weight_waiting, r.weight_fit)


def hhmm(t):
    return t.strftime("%H:%M") if t else None


def iso(dt):
    return dt.isoformat() if dt else None


def ser_user(u: User) -> dict:
    out = {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
           "is_active": u.is_active, "created_at": iso(u.created_at)}
    if u.doctor_profile:
        out["doctor_id"] = u.doctor_profile.id
        out["specialty"] = u.doctor_profile.specialty.name
    if u.patient_profile:
        out["patient_id"] = u.patient_profile.id
        out["phone"] = u.patient_profile.phone
    return out


def ser_doctor(d: Doctor) -> dict:
    return {"id": d.id, "user_id": d.user_id, "name": d.user.full_name, "email": d.user.email,
            "specialty_id": d.specialty_id, "specialty": d.specialty.name, "bio": d.bio,
            "years_experience": d.years_experience, "is_active": d.user.is_active}


def ser_availability(a: Availability) -> dict:
    return {"id": a.id, "doctor_id": a.doctor_id, "day_of_week": a.day_of_week,
            "specific_date": iso(a.specific_date), "start_time": hhmm(a.start_time),
            "end_time": hhmm(a.end_time), "is_active": a.is_active}


def ser_appointment(a: Appointment) -> dict:
    return {"id": a.id, "request_id": a.request_id, "doctor_id": a.doctor_id,
            "doctor_name": a.doctor.name, "specialty": a.doctor.specialty.name,
            "patient_id": a.patient_id, "patient_name": a.patient.name,
            "start_time": iso(a.start_time), "end_time": iso(a.end_time),
            "duration_minutes": int((a.end_time - a.start_time).total_seconds() // 60),
            "status": a.status, "source": a.source, "notes": a.notes,
            "urgency": a.request.urgency, "created_at": iso(a.created_at)}


def ser_recommendation(r: SchedulingRecommendation) -> dict:
    weights = rec_weights(r)
    wt = engine.weighted(r.urgency_score, r.waiting_score, r.availability_score, weights)
    req = r.request
    return {"id": r.id, "request_id": r.request_id, "patient_name": req.patient.name,
            "specialty": req.specialty.name, "urgency": req.urgency,
            "request_reason": req.reason, "duration_minutes": req.duration_minutes,
            "doctor_id": r.doctor_id, "doctor_name": r.doctor.name,
            "slot_start": iso(r.slot_start), "slot_end": iso(r.slot_end),
            "urgency_score": r.urgency_score, "waiting_score": r.waiting_score,
            "availability_score": r.availability_score, "total_score": r.total_score,
            "weighted": wt, "weights": weights.as_dict(),
            "algorithm_version": r.algorithm_version or "1.0.0", "queue_rank": r.queue_rank,
            "reason": r.reason, "source": r.source, "status": r.status,
            "decided_by": r.decided_by.full_name if r.decided_by else None,
            "decided_at": iso(r.decided_at), "decision_note": r.decision_note,
            "created_at": iso(r.created_at)}


def ser_request(r: AppointmentRequest) -> dict:
    active = next((a for a in sorted(r.appointments, key=lambda x: x.id, reverse=True)
                   if a.status != "cancelled"), None)
    proposed = next((x for x in sorted(r.recommendations, key=lambda x: x.id, reverse=True)
                     if x.status == "proposed"), None)
    return {"id": r.id, "patient_id": r.patient_id, "patient_name": r.patient.name,
            "specialty_id": r.specialty_id, "specialty": r.specialty.name,
            "preferred_date": iso(r.preferred_date), "window_start": hhmm(r.window_start),
            "window_end": hhmm(r.window_end), "duration_minutes": r.duration_minutes,
            "flexibility_days": r.flexibility_days, "urgency": r.urgency, "reason": r.reason,
            "status": r.status, "rejection_reason": r.rejection_reason,
            "created_at": iso(r.created_at),
            "waiting_hours": round(engine.waiting_hours(r.created_at, now()), 1),
            "appointment": ser_appointment(active) if active else None,
            "recommendation": ser_recommendation(proposed) if proposed else None}


def ser_audit(l: AuditLog) -> dict:
    try:
        details = json.loads(l.details or "{}")
    except ValueError:
        details = {}
    return {"id": l.id, "user_id": l.user_id, "actor_email": l.actor_email,
            "actor_role": l.actor_role, "action": l.action, "entity_type": l.entity_type,
            "entity_id": l.entity_id, "details": details, "created_at": iso(l.created_at)}
