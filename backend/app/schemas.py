"""Request payload schemas (responses are built by app/serializers.py)."""
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .timeutil import now

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
Urgency = Literal["low", "medium", "high", "critical"]


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=30)


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=72)


class RequestCreate(BaseModel):
    specialty_id: int
    preferred_date: date
    window_start: time
    window_end: time
    duration_minutes: int = Field(ge=15, le=180)
    urgency: Urgency = "medium"
    flexibility_days: int = Field(default=2, ge=0, le=7)
    reason: str = Field(default="", max_length=1000)

    @field_validator("preferred_date")
    @classmethod
    def not_in_past(cls, v: date) -> date:
        if v < now().date():
            raise ValueError("Preferred date cannot be in the past")
        return v

    @field_validator("duration_minutes")
    @classmethod
    def multiple_of_15(cls, v: int) -> int:
        if v % 15:
            raise ValueError("Duration must be a multiple of 15 minutes")
        return v

    @model_validator(mode="after")
    def window_fits_duration(self):
        start = self.window_start.hour * 60 + self.window_start.minute
        end = self.window_end.hour * 60 + self.window_end.minute
        if end <= start:
            raise ValueError("Window end must be after window start")
        if end - start < self.duration_minutes:
            raise ValueError("The time window is shorter than the appointment duration")
        return self


class AvailabilityIn(BaseModel):
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    specific_date: date | None = None
    start_time: time
    end_time: time
    is_active: bool = True

    @model_validator(mode="after")
    def check(self):
        if (self.day_of_week is None) == (self.specific_date is None):
            raise ValueError("Provide either a weekday or a specific date")
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time")
        return self


class AvailabilityPatch(BaseModel):
    is_active: bool | None = None
    start_time: time | None = None
    end_time: time | None = None


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class UrgencyPatch(BaseModel):
    urgency: Urgency


class OverrideIn(BaseModel):
    doctor_id: int
    slot_start: datetime
    reason: str = Field(min_length=5, max_length=500)


class RunSchedulerIn(BaseModel):
    auto_confirm: bool = False


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=8, max_length=72)
    role: Literal["patient", "doctor", "admin"]
    specialty_id: int | None = None
    phone: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def doctor_needs_specialty(self):
        if self.role == "doctor" and self.specialty_id is None:
            raise ValueError("A specialty is required for doctors")
        return self


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    is_active: bool | None = None


class WeightsIn(BaseModel):
    urgency: float = Field(ge=0, le=1)
    waiting: float = Field(ge=0, le=1)
    availability: float = Field(ge=0, le=1)
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def sums_to_one(self):
        total = self.urgency + self.waiting + self.availability
        if abs(total - 1.0) > 1e-3:
            raise ValueError(f"The three weights must add up to 1 (they add up to {total:.2f})")
        return self
