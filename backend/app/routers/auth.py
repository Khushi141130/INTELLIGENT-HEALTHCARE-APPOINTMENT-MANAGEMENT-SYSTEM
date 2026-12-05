from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..database import get_db
from ..deps import get_current_user
from ..models import Patient, User
from ..schemas import LoginIn, RegisterIn
from ..security import create_access_token, hash_password, verify_password
from ..serializers import ser_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, full_name=body.full_name.strip(),
                hashed_password=hash_password(body.password), role="patient")
    db.add(user)
    db.flush()
    db.add(Patient(user_id=user.id, phone=body.phone))
    audit.log(db, user, "user.register", "user", user.id, {"role": "patient"})
    db.commit()
    db.refresh(user)
    return {"token": create_access_token(user.id, user.role), "user": ser_user(user)}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(403, "This account has been deactivated. Contact an administrator.")
    audit.log(db, user, "auth.login", "user", user.id)
    db.commit()
    return {"token": create_access_token(user.id, user.role), "user": ser_user(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return ser_user(user)
