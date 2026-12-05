"""SQLAlchemy models. Ten tables: users, doctors, patients, specialties, availability,
appointment_requests, appointments, scheduling_recommendations, audit_logs, scheduler_settings."""
from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, Time)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .timeutil import now


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), index=True)  # patient | doctor | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    doctor_profile: Mapped["Doctor | None"] = relationship(back_populates="user", uselist=False)
    patient_profile: Mapped["Patient | None"] = relationship(back_populates="user", uselist=False)


class Specialty(Base):
    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")

    doctors: Mapped[list["Doctor"]] = relationship(back_populates="specialty")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"), index=True)
    bio: Mapped[str] = mapped_column(String(500), default="")
    years_experience: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped[User] = relationship(back_populates="doctor_profile")
    specialty: Mapped[Specialty] = relationship(back_populates="doctors")
    availability: Mapped[list["Availability"]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan")
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="doctor")

    @property
    def name(self) -> str:
        return self.user.full_name


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    medical_notes: Mapped[str] = mapped_column(Text, default="")

    user: Mapped[User] = relationship(back_populates="patient_profile")
    requests: Mapped[list["AppointmentRequest"]] = relationship(back_populates="patient")
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="patient")

    @property
    def name(self) -> str:
        return self.user.full_name


class Availability(Base):
    """A weekly recurring block (day_of_week) or a one-off block (specific_date)."""
    __tablename__ = "availability"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"), index=True)
    day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0 = Monday
    specific_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    doctor: Mapped[Doctor] = relationship(back_populates="availability")


class AppointmentRequest(Base):
    __tablename__ = "appointment_requests"
    __table_args__ = (Index("ix_requests_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"))
    preferred_date: Mapped[date] = mapped_column(Date)
    window_start: Mapped[time] = mapped_column(Time)
    window_end: Mapped[time] = mapped_column(Time)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    flexibility_days: Mapped[int] = mapped_column(Integer, default=2)
    urgency: Mapped[str] = mapped_column(String(12), default="medium")  # low|medium|high|critical
    reason: Mapped[str] = mapped_column(Text, default="")
    # pending | recommended | confirmed | rejected | cancelled
    status: Mapped[str] = mapped_column(String(14), default="pending", index=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    patient: Mapped[Patient] = relationship(back_populates="requests")
    specialty: Mapped[Specialty] = relationship()
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="request")
    recommendations: Mapped[list["SchedulingRecommendation"]] = relationship(
        back_populates="request", order_by="SchedulingRecommendation.id")


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (Index("ix_appt_doctor_start", "doctor_id", "start_time"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("appointment_requests.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(12), default="confirmed")  # confirmed|completed|cancelled
    source: Mapped[str] = mapped_column(String(20), default="engine")  # engine | admin_override
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    request: Mapped[AppointmentRequest] = relationship(back_populates="appointments")
    doctor: Mapped[Doctor] = relationship(back_populates="appointments")
    patient: Mapped[Patient] = relationship(back_populates="appointments")


class SchedulingRecommendation(Base):
    __tablename__ = "scheduling_recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("appointment_requests.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    slot_start: Mapped[datetime] = mapped_column(DateTime)
    slot_end: Mapped[datetime] = mapped_column(DateTime)
    urgency_score: Mapped[float] = mapped_column(Float)
    waiting_score: Mapped[float] = mapped_column(Float)
    availability_score: Mapped[float] = mapped_column(Float)
    total_score: Mapped[float] = mapped_column(Float, index=True)
    queue_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="engine")  # engine | admin_override
    # proposed | accepted | rejected | overridden | superseded
    status: Mapped[str] = mapped_column(String(12), default="proposed", index=True)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Weights and engine version that produced this recommendation (Week 8 Recommendation R1),
    # so a past decision can be reproduced after the weights change.
    weight_urgency: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_waiting: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_fit: Mapped[float | None] = mapped_column(Float, nullable=True)
    algorithm_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    request: Mapped[AppointmentRequest] = relationship(back_populates="recommendations")
    doctor: Mapped[Doctor] = relationship()
    decided_by: Mapped[User | None] = relationship(foreign_keys=[decided_by_id])


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(40), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


class SchedulerSettings(Base):
    """One row (id = 1): the scoring weights the engine uses now. Changed only by an administrator,
    with a reason, and every change is written to the audit log."""
    __tablename__ = "scheduler_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    weight_urgency: Mapped[float] = mapped_column(Float, default=0.50)
    weight_waiting: Mapped[float] = mapped_column(Float, default=0.30)
    weight_fit: Mapped[float] = mapped_column(Float, default=0.20)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    updated_by: Mapped[User | None] = relationship()
