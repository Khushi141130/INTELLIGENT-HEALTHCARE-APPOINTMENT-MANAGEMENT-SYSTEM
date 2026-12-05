import json

from sqlalchemy.orm import Session

from .models import AuditLog, User


def log(db: Session, user: User | None, action: str, entity_type: str,
        entity_id: int | None = None, details: dict | None = None) -> None:
    """Add an audit row to the current transaction. The caller commits."""
    db.add(AuditLog(
        user_id=user.id if user else None,
        actor_email=user.email if user else None,
        actor_role=user.role if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=json.dumps(details or {}, default=str),
    ))
