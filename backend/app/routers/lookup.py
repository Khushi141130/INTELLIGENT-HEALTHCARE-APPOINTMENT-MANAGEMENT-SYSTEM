from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Doctor, Specialty, User
from ..serializers import ser_doctor

router = APIRouter(prefix="/api", tags=["lookup"], dependencies=[Depends(get_current_user)])


@router.get("/specialties")
def specialties(db: Session = Depends(get_db)):
    rows = db.scalars(select(Specialty).order_by(Specialty.name)).all()
    return [{"id": s.id, "name": s.name, "description": s.description} for s in rows]


@router.get("/doctors")
def doctors(specialty_id: int | None = None, db: Session = Depends(get_db)):
    q = select(Doctor).join(Doctor.user).where(User.is_active.is_(True)).order_by(User.full_name)
    if specialty_id:
        q = q.where(Doctor.specialty_id == specialty_id)
    return [ser_doctor(d) for d in db.scalars(q)]
