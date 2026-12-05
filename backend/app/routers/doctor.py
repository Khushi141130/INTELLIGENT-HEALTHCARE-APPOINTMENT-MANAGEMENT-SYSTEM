from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, services
from ..database import get_db
from ..deps import current_doctor, get_current_user, require_roles
from ..models import Appointment, Availability, Doctor, SchedulingRecommendation, User
from ..schemas import AvailabilityIn, AvailabilityPatch, NoteIn, ReasonIn
from ..serializers import hhmm, iso, ser_appointment, ser_availability, ser_recommendation
from ..timeutil import now as clock

router = APIRouter(prefix="/api/doctor", tags=["doctor"], dependencies=[Depends(require_roles("doctor"))])


# ---------------------------------------------------------------- availability
@router.get("/availability")
def list_availability(doctor: Doctor = Depends(current_doctor), db: Session = Depends(get_db)):
    rows = db.scalars(select(Availability).where(Availability.doctor_id == doctor.id)
                      .order_by(Availability.specific_date.is_(None).desc(),
                                Availability.specific_date, Availability.day_of_week,
                                Availability.start_time))
    return [ser_availability(a) for a in rows]


@router.post("/availability", status_code=201)
def add_availability(body: AvailabilityIn, doctor: Doctor = Depends(current_doctor),
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.specific_date and body.specific_date < clock().date():
        raise HTTPException(422, "Specific date cannot be in the past")
    for a in doctor.availability:
        same_day = (a.specific_date == body.specific_date and a.day_of_week == body.day_of_week)
        if same_day and a.start_time < body.end_time and a.end_time > body.start_time:
            raise HTTPException(409, "This block overlaps an existing availability block")
    row = Availability(doctor_id=doctor.id, day_of_week=body.day_of_week,
                       specific_date=body.specific_date, start_time=body.start_time,
                       end_time=body.end_time, is_active=body.is_active)
    db.add(row)
    db.flush()
    audit.log(db, user, "availability.create", "availability", row.id, body.model_dump(mode="json"))
    db.commit()
    return ser_availability(row)


def _own_block(db: Session, doctor: Doctor, block_id: int) -> Availability:
    row = db.get(Availability, block_id)
    if row is None or row.doctor_id != doctor.id:
        raise HTTPException(404, "Availability block not found")
    return row


@router.patch("/availability/{block_id}")
def update_availability(block_id: int, body: AvailabilityPatch, doctor: Doctor = Depends(current_doctor),
                        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = _own_block(db, doctor, block_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is not None:
            setattr(row, k, v)
    if row.end_time <= row.start_time:
        raise HTTPException(422, "End time must be after start time")
    audit.log(db, user, "availability.update", "availability", row.id, body.model_dump(mode="json", exclude_unset=True))
    db.commit()
    return ser_availability(row)


@router.delete("/availability/{block_id}", status_code=204)
def delete_availability(block_id: int, doctor: Doctor = Depends(current_doctor),
                        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = _own_block(db, doctor, block_id)
    audit.log(db, user, "availability.delete", "availability", row.id, ser_availability(row))
    db.delete(row)
    db.commit()


# ---------------------------------------------------------------- appointments
def _own_appt(db: Session, doctor: Doctor, appt_id: int) -> Appointment:
    appt = db.get(Appointment, appt_id)
    if appt is None or appt.doctor_id != doctor.id:
        raise HTTPException(404, "Appointment not found")
    return appt


@router.get("/appointments")
def appointments(status: str | None = None, doctor: Doctor = Depends(current_doctor),
                 db: Session = Depends(get_db)):
    q = select(Appointment).where(Appointment.doctor_id == doctor.id)
    if status:
        q = q.where(Appointment.status == status)
    return [ser_appointment(a) for a in db.scalars(q.order_by(Appointment.start_time))]


@router.post("/appointments/{appt_id}/complete")
def complete(appt_id: int, doctor: Doctor = Depends(current_doctor),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    appt = _own_appt(db, doctor, appt_id)
    try:
        services.complete_appointment(db, appt, user)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.message)
    db.commit()
    return ser_appointment(appt)


@router.post("/appointments/{appt_id}/cancel")
def cancel(appt_id: int, body: ReasonIn, doctor: Doctor = Depends(current_doctor),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    appt = _own_appt(db, doctor, appt_id)
    try:
        services.cancel_appointment(db, appt, user, body.reason)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.message)
    db.commit()
    return ser_appointment(appt)


# ---------------------------------------------------------------- recommendations
def _own_rec(db: Session, doctor: Doctor, rec_id: int) -> SchedulingRecommendation:
    rec = db.get(SchedulingRecommendation, rec_id)
    if rec is None or rec.doctor_id != doctor.id:
        raise HTTPException(404, "Recommendation not found")
    return rec


@router.get("/recommendations")
def recommendations(status: str | None = None, doctor: Doctor = Depends(current_doctor),
                    db: Session = Depends(get_db)):
    q = select(SchedulingRecommendation).where(SchedulingRecommendation.doctor_id == doctor.id,
                                               SchedulingRecommendation.status != "superseded")
    if status:
        q = q.where(SchedulingRecommendation.status == status)
    rows = db.scalars(q.order_by(SchedulingRecommendation.status != "proposed",
                                 SchedulingRecommendation.queue_rank,
                                 SchedulingRecommendation.id.desc()).limit(100))
    return [ser_recommendation(r) for r in rows]


@router.post("/recommendations/{rec_id}/accept")
def accept(rec_id: int, body: NoteIn | None = None, doctor: Doctor = Depends(current_doctor),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _own_rec(db, doctor, rec_id)
    try:
        appt = services.confirm_recommendation(db, rec, user, body.note if body else None)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.message)
    db.commit()
    return ser_appointment(appt)


@router.post("/recommendations/{rec_id}/reject")
def reject(rec_id: int, body: NoteIn | None = None, doctor: Doctor = Depends(current_doctor),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _own_rec(db, doctor, rec_id)
    try:
        services.reject_recommendation(db, rec, user, body.note if body else None)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.message)
    db.commit()
    return ser_recommendation(rec)


# ---------------------------------------------------------------- schedule
@router.get("/schedule")
def schedule(start: date | None = None, days: int = 7, doctor: Doctor = Depends(current_doctor),
             db: Session = Depends(get_db)):
    days = max(1, min(days, 14))
    start = start or (clock().date() - timedelta(days=clock().date().weekday()))
    end = start + timedelta(days=days)
    appts = db.scalars(select(Appointment).where(
        Appointment.doctor_id == doctor.id, Appointment.status != "cancelled",
        Appointment.start_time >= start, Appointment.start_time < end).order_by(Appointment.start_time)).all()
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        blocks = [{"start": hhmm(a.start_time), "end": hhmm(a.end_time)}
                  for a in doctor.availability if a.is_active and
                  (a.specific_date == d or (a.specific_date is None and a.day_of_week == d.weekday()))]
        blocks.sort(key=lambda b: b["start"])
        out.append({"date": iso(d), "availability": blocks,
                    "appointments": [ser_appointment(a) for a in appts if a.start_time.date() == d]})
    return {"start": iso(start), "days": out}
