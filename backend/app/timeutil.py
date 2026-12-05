from datetime import datetime


def now() -> datetime:
    """Clinic-local wall clock time (naive). Every datetime in the system is clinic-local."""
    return datetime.now().replace(microsecond=0)
