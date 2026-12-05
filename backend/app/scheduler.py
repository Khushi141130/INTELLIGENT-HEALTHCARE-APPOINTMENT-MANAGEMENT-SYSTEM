"""Explainable priority-based scheduling engine.

Pure Python, no database or web framework imports, so it is easy to test and reason about.

Pipeline for a batch of pending requests
  Step 1  Hard constraints   specialty match, doctor availability, preferred time window,
                             appointment duration, no overlap (doctor and patient)
  Step 2  Priority ranking   score = wU x urgency + wW x waiting + wA x availability fit
                             (default weights 0.50, 0.30, 0.20; an administrator may change them,
                             and every recommendation stores the weights and ALGORITHM_VERSION)
  Step 3  Tie breaking       oldest request wins, then lowest request id wins
  Step 4  Explanation        every decision carries the three scores, the total, the doctor,
                             the slot and a plain language reason

Allocation is greedy: the request whose best feasible slot has the highest score is placed
first, that slot is reserved, remaining requests lose any candidates that now overlap, and the
loop repeats. Because urgency and waiting are properties of the request while availability fit
is a property of the slot, each request is represented by its best slot.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta

# Rules version of this engine. Bump it whenever a hard constraint, the scoring formula, the
# tie rules or the allocation loop change, so a stored recommendation can be reproduced.
ALGORITHM_VERSION = "1.0.0"

# Default weights. Callers may pass their own Weights; when they pass none, these module values
# are read at call time (datasets/tools/weight_sensitivity.py relies on that).
W_URGENCY = 0.50
W_WAITING = 0.30
W_FIT = 0.20

URGENCY_POINTS = {"low": 25.0, "medium": 50.0, "high": 75.0, "critical": 100.0}
WAIT_CAP_HOURS = 7 * 24.0  # a request that has waited a week scores the maximum 100
SLOT_STEP_MINUTES = 15


# ---------------------------------------------------------------- data classes
@dataclass(frozen=True)
class Weights:
    urgency: float
    waiting: float
    fit: float

    def as_dict(self) -> dict:
        return {"urgency": self.urgency, "waiting": self.waiting, "availability": self.fit}


def default_weights() -> Weights:
    return Weights(W_URGENCY, W_WAITING, W_FIT)


def _w(weights: Weights | None) -> Weights:
    return weights if weights is not None else default_weights()


def validate_weights(urgency: float, waiting: float, fit: float) -> Weights:
    """Each weight must lie in [0, 1] and the three must sum to 1 (to within 0.001)."""
    vals = {"urgency": urgency, "waiting": waiting, "availability fit": fit}
    for name, v in vals.items():
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"The {name} weight must be between 0 and 1")
    if abs(urgency + waiting + fit - 1.0) > 1e-3:
        raise ValueError(f"The three weights must add up to 1 (they add up to {urgency + waiting + fit:.2f})")
    return Weights(round(urgency, 4), round(waiting, 4), round(fit, 4))


@dataclass(frozen=True)
class DoctorInfo:
    id: int
    name: str
    specialty_id: int
    specialty_name: str


@dataclass(frozen=True)
class Block:
    """An availability block. Either weekly (day_of_week, 0 = Monday) or on one date."""
    doctor_id: int
    start: time
    end: time
    day_of_week: int | None = None
    specific_date: date | None = None


@dataclass
class RequestInfo:
    id: int
    patient_id: int
    specialty_id: int
    preferred_date: date
    window_start: time
    window_end: time
    duration_minutes: int
    flexibility_days: int
    urgency: str
    created_at: datetime
    excluded: frozenset = frozenset()  # {(doctor_id, slot_start)} that must not be offered again


@dataclass(frozen=True)
class Candidate:
    doctor_id: int
    doctor_name: str
    specialty_name: str
    start: datetime
    end: datetime
    urgency_score: float
    waiting_score: float
    availability_score: float
    total_score: float


@dataclass
class Diagnostics:
    doctors_matching: int = 0
    availability_blocks: int = 0
    slots_in_window: int = 0
    slots_past: int = 0
    slots_excluded: int = 0
    slots_booked: int = 0
    feasible: int = 0


@dataclass
class Decision:
    request_id: int
    rank: int | None
    candidate: Candidate | None
    reason: str
    feasible_count: int
    diagnostics: dict = field(default_factory=dict)
    blocking_code: str | None = None  # set only when no slot was placed (see BLOCKING_REASONS)


Busy = dict  # id -> list[(start, end)]


# ---------------------------------------------------------------- scoring
def urgency_score(level: str) -> float:
    return URGENCY_POINTS.get(level, 50.0)


def waiting_hours(created_at: datetime, now: datetime) -> float:
    return max(0.0, (now - created_at).total_seconds() / 3600.0)


def waiting_score(created_at: datetime, now: datetime) -> float:
    return round(min(100.0, waiting_hours(created_at, now) / WAIT_CAP_HOURS * 100.0), 2)


def weighted(u: float, w: float, f: float, weights: Weights | None = None) -> dict:
    wt = _w(weights)
    return {
        "urgency": round(wt.urgency * u, 2),
        "waiting": round(wt.waiting * w, 2),
        "availability": round(wt.fit * f, 2),
    }


def total_score(u: float, w: float, f: float, weights: Weights | None = None) -> float:
    return round(sum(weighted(u, w, f, weights).values()), 2)


def availability_fit(req: RequestInfo, start: datetime) -> float:
    """0..100. Rewards a slot on the preferred date (70%) and early in the preferred window (30%)."""
    days_off = (start.date() - req.preferred_date).days
    date_part = 100.0 * (1 - days_off / (req.flexibility_days + 1))
    ws = datetime.combine(start.date(), req.window_start)
    we = datetime.combine(start.date(), req.window_end)
    latest = we - timedelta(minutes=req.duration_minutes)
    if latest <= ws:
        pos = 100.0
    else:
        pos = 100.0 * (1 - (start - ws) / (latest - ws))
    date_part = min(100.0, max(0.0, date_part))
    pos = min(100.0, max(0.0, pos))
    return round(0.7 * date_part + 0.3 * pos, 2)


def within_request_bounds(req: RequestInfo, start: datetime, end: datetime) -> bool:
    d = start.date()
    if not (req.preferred_date <= d <= req.preferred_date + timedelta(days=req.flexibility_days)):
        return False
    return (end.date() == d
            and start.time() >= req.window_start and end.time() <= req.window_end)


# ---------------------------------------------------------------- Step 1: hard constraints
def _overlaps(intervals, start: datetime, end: datetime) -> bool:
    return any(start < e and end > s for s, e in intervals)


def _blocks_for(blocks, doctor_id: int, d: date):
    return [b for b in blocks if b.doctor_id == doctor_id and
            (b.specific_date == d or (b.specific_date is None and b.day_of_week == d.weekday()))]


def _snap_up(dt: datetime) -> datetime:
    minutes = dt.hour * 60 + dt.minute + (1 if dt.second or dt.microsecond else 0)
    minutes = -(-minutes // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES
    return datetime.combine(dt.date(), time(0)) + timedelta(minutes=minutes)


def generate_candidates(req: RequestInfo, doctors, blocks, doctor_busy: Busy,
                        patient_busy: Busy, now: datetime, weights: Weights | None = None):
    """Return (candidates, diagnostics) for one request. Candidates satisfy every hard constraint."""
    weights = _w(weights)
    diag = Diagnostics()
    dur = timedelta(minutes=req.duration_minutes)
    step = timedelta(minutes=SLOT_STEP_MINUTES)
    matching = [d for d in doctors if d.specialty_id == req.specialty_id]
    diag.doctors_matching = len(matching)

    u = urgency_score(req.urgency)
    w = waiting_score(req.created_at, now)
    seen: set = set()
    out: list[Candidate] = []

    for offset in range(req.flexibility_days + 1):
        day = req.preferred_date + timedelta(days=offset)
        for doc in matching:
            for blk in _blocks_for(blocks, doc.id, day):
                diag.availability_blocks += 1
                lo = max(datetime.combine(day, blk.start), datetime.combine(day, req.window_start))
                hi = min(datetime.combine(day, blk.end), datetime.combine(day, req.window_end))
                start = _snap_up(lo)
                while start + dur <= hi:
                    end = start + dur
                    key = (doc.id, start)
                    diag.slots_in_window += 1
                    if key in seen:
                        pass
                    elif start <= now:
                        diag.slots_past += 1
                    elif key in req.excluded:
                        diag.slots_excluded += 1
                    elif (_overlaps(doctor_busy.get(doc.id, ()), start, end)
                          or _overlaps(patient_busy.get(req.patient_id, ()), start, end)):
                        diag.slots_booked += 1
                    else:
                        seen.add(key)
                        f = availability_fit(req, start)
                        out.append(Candidate(doc.id, doc.name, doc.specialty_name, start, end,
                                             u, w, f, total_score(u, w, f, weights)))
                    start += step
    diag.feasible = len(out)
    return out, diag


def _cand_key(c: Candidate):
    # best score first; then the earliest slot; then the lowest doctor id (deterministic)
    return (-c.total_score, c.start, c.doctor_id)


# ---------------------------------------------------------------- Steps 2 to 4
def run_scheduler(requests, doctors, blocks, doctor_busy: Busy, patient_busy: Busy,
                  now: datetime, weights: Weights | None = None) -> list[Decision]:
    """Rank and allocate a batch of pending requests. Inputs are not mutated."""
    weights = _w(weights)
    doctor_busy = {k: list(v) for k, v in doctor_busy.items()}
    patient_busy = {k: list(v) for k, v in patient_busy.items()}

    pool: dict[int, list] = {}  # id -> [request, candidates, initial diagnostics]
    for r in requests:
        cands, diag = generate_candidates(r, doctors, blocks, doctor_busy, patient_busy, now, weights)
        pool[r.id] = [r, cands, diag]

    decisions: list[Decision] = []
    rank = 0
    while True:
        live = [(r, min(c, key=_cand_key)) for r, c, _ in pool.values() if c]
        if not live:
            break
        # Step 2 + 3: highest score, then oldest request, then lowest request id
        live.sort(key=lambda x: (-x[1].total_score, x[0].created_at, x[0].id))
        req, best = live[0]
        ties = [(r, c) for r, c in live[1:] if c.total_score == best.total_score]
        rank += 1
        feasible = len(pool[req.id][1])
        decisions.append(Decision(
            request_id=req.id, rank=rank, candidate=best, feasible_count=feasible,
            reason=build_reason(req, best, rank, feasible, ties, now, weights),
            diagnostics=asdict(pool[req.id][2])))

        # reserve the slot and prune everyone else's candidates
        doctor_busy.setdefault(best.doctor_id, []).append((best.start, best.end))
        patient_busy.setdefault(req.patient_id, []).append((best.start, best.end))
        del pool[req.id]
        for other, cands, _ in pool.values():
            cands[:] = [c for c in cands if not (
                (c.doctor_id == best.doctor_id and c.start < best.end and c.end > best.start) or
                (other.patient_id == req.patient_id and c.start < best.end and c.end > best.start))]

    for r, _, diag in pool.values():
        decisions.append(Decision(request_id=r.id, rank=None, candidate=None,
                                  reason=explain_unschedulable(r, diag), feasible_count=0,
                                  diagnostics=asdict(diag), blocking_code=blocking_code(diag)))
    return decisions


# ---------------------------------------------------------------- explanations
def _fmt_wait(hours: float) -> str:
    return f"{hours / 24:.1f} days" if hours >= 48 else f"{hours:.1f} hours"


def build_reason(req: RequestInfo, c: Candidate, rank: int, feasible: int, ties, now: datetime,
                 weights: Weights | None = None) -> str:
    weights = _w(weights)
    wt = weighted(c.urgency_score, c.waiting_score, c.availability_score, weights)
    hrs = waiting_hours(req.created_at, now)
    parts = [
        f"Selected Dr. {c.doctor_name} ({c.specialty_name}) on {c.start:%A %d %b %Y}, "
        f"{c.start:%H:%M} to {c.end:%H:%M}.",
        f"Hard constraints passed: specialty match, doctor availability, preferred window "
        f"{req.window_start:%H:%M} to {req.window_end:%H:%M}, a {req.duration_minutes} minute "
        f"duration, and no overlap with existing appointments.",
        f"{feasible} feasible slot{'s' if feasible != 1 else ''} remained for this request; this one "
        f"has the best availability fit ({c.availability_score:.2f}), because urgency and waiting "
        f"time are identical for every slot of the same request.",
        f"Priority score {c.total_score:.2f} = {weights.urgency:.2f} x urgency {c.urgency_score:.0f} "
        f"({req.urgency}) = {wt['urgency']:.2f}, plus {weights.waiting:.2f} x waiting {c.waiting_score:.2f} "
        f"(waited {_fmt_wait(hrs)}) = {wt['waiting']:.2f}, plus {weights.fit:.2f} x availability "
        f"{c.availability_score:.2f} = {wt['availability']:.2f}.",
        f"Ranked #{rank} in the scheduling queue.",
    ]
    if ties:
        rival = ties[0][0]
        if rival.created_at != req.created_at:
            parts.append(f"Tied on score with request #{rival.id}; the older request won the tie.")
        else:
            parts.append(f"Tied on score and submission time with request #{rival.id}; "
                         f"the lower request ID won the tie.")
    return " ".join(parts)


# Why a request could not be placed. "capacity" marks the reasons that more provider time would fix,
# which the administrator capacity report (Recommendation R2 of the Week 8 report) groups by specialty.
BLOCKING_REASONS = {
    "no_doctor": {"label": "No active doctor for the specialty", "capacity": True},
    "no_availability": {"label": "No doctor working on the requested dates", "capacity": True},
    "window_too_short": {"label": "Window too short for the visit inside doctor hours", "capacity": False},
    "fully_booked": {"label": "Every fitting slot already booked", "capacity": True},
    "rejected_slots": {"label": "Remaining slots already rejected for this request", "capacity": False},
    "past": {"label": "Matching slots are in the past", "capacity": False},
    "outranked": {"label": "Lost every feasible slot to higher-priority requests", "capacity": True},
}


def blocking_code(d: Diagnostics | dict) -> str:
    """Classify an unplaced request from the diagnostics of its candidate search."""
    if isinstance(d, dict):
        d = Diagnostics(**d)
    if d.doctors_matching == 0:
        return "no_doctor"
    if d.availability_blocks == 0:
        return "no_availability"
    if d.slots_in_window == 0:
        return "window_too_short"
    if d.slots_booked and d.feasible == 0 and d.slots_booked >= d.slots_in_window - d.slots_past - d.slots_excluded:
        return "fully_booked"
    if d.slots_excluded and d.feasible == 0:
        return "rejected_slots"
    if d.feasible == 0 and d.slots_past:
        return "past"
    return "outranked"


def explain_unschedulable(req: RequestInfo, d: Diagnostics) -> str:
    code = blocking_code(d)
    why = {
        "no_doctor": "No active doctor matches the requested specialty.",
        "no_availability": ("No matching doctor is available on the preferred date or within the "
                            f"{req.flexibility_days} flexible day(s) after it."),
        "window_too_short": (f"Doctors are available on those dates, but not for a {req.duration_minutes} minute "
                             f"visit inside the preferred window {req.window_start:%H:%M} to {req.window_end:%H:%M}."),
        "fully_booked": "Every slot that fits the window is already booked.",
        "rejected_slots": "The remaining slots were already rejected for this request.",
        "past": "The matching slots are in the past. Try a later preferred date.",
        "outranked": "Every feasible slot was taken by requests with a higher priority score.",
    }[code]
    return f"No slot could be recommended. {why} Widen the window, add flexible days, or schedule manually."


def best_candidate(cands):
    return min(cands, key=_cand_key) if cands else None
