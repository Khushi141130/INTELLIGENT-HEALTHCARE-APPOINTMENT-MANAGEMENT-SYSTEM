from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services
from ..database import get_db
from ..deps import current_patient, require_roles
from ..models import Appointment, AppointmentRequest, Patient, SchedulingRecommendation, Specialty, User
from ..schemas import NoteIn, RequestCreate
from ..serializers import ser_appointment, ser_recommendation, ser_request

router = APIRouter(prefix="/api/patient", tags=["patient"], dependencies=[Depends(require_roles("patient"))])


def _own_request(db: Session, patient: Patient, request_id: int) -> AppointmentRequest:
    req = db.get(AppointmentRequest, request_id)
    if req is None or req.patient_id != patient.id:
        raise HTTPException(404, "Request not found")
    return req


@router.post("/requests", status_code=201)
def create_request(body: RequestCreate, patient: Patient = Depends(current_patient),
                   db: Session = Depends(get_db)):
    if db.get(Specialty, body.specialty_id) is None:
        raise HTTPException(422, "Unknown specialty")
    req = services.create_request(db, patient, body, patient.user)
    db.commit()
    db.refresh(req)
    return ser_request(req)


@router.get("/requests")
def my_requests(patient: Patient = Depends(current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(AppointmentRequest).where(AppointmentRequest.patient_id == patient.id)
                      .order_by(AppointmentRequest.created_at.desc(), AppointmentRequest.id.desc()))
    return [ser_request(r) for r in rows]


@router.get("/requests/{request_id}")
def request_detail(request_id: int, patient: Patient = Depends(current_patient),
                   db: Session = Depends(get_db)):
    return ser_request(_own_request(db, patient, request_id))


@router.post("/requests/{request_id}/cancel")
def cancel(request_id: int, body: NoteIn | None = None, patient: Patient = Depends(current_patient),
           db: Session = Depends(get_db)):
    req = _own_request(db, patient, request_id)
    try:
        services.cancel_request(db, req, patient.user, body.note if body else None)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.message)
    db.commit()
    db.refresh(req)
    return ser_request(req)


@router.get("/recommendations")
def my_recommendations(patient: Patient = Depends(current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(SchedulingRecommendation).join(SchedulingRecommendation.request)
                      .where(AppointmentRequest.patient_id == patient.id,
                             SchedulingRecommendation.status != "superseded")
                      .order_by(SchedulingRecommendation.id.desc()))
    return [ser_recommendation(r) for r in rows]


@router.get("/appointments")
def my_appointments(patient: Patient = Depends(current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(Appointment).where(Appointment.patient_id == patient.id)
                      .order_by(Appointment.start_time.desc()))
    return [ser_appointment(a) for a in rows]
