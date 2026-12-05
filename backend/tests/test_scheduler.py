"""Run with: pytest  (or: python tests/run_tests.py)"""
from datetime import date, datetime, time, timedelta

from app import scheduler as s

NOW = datetime(2026, 11, 16, 8, 0)   # a Monday morning
TUE = date(2026, 11, 17)


def doc(i=1, spec=1, name="Mehta"):
    return s.DoctorInfo(i, name, spec, "Cardiology")


def blocks_for(doc_ids, start=time(9), end=time(13)):
    return [s.Block(d, start, end, day_of_week=1) for d in doc_ids]  # Tuesdays


def req(i, urgency="medium", created=NOW - timedelta(hours=10), patient=None, **kw):
    base = dict(id=i, patient_id=patient or i, specialty_id=1, preferred_date=TUE,
                window_start=time(9), window_end=time(12), duration_minutes=30,
                flexibility_days=0, urgency=urgency, created_at=created)
    base.update(kw)
    return s.RequestInfo(**base)


def run(requests, doctors=None, blocks=None, dbusy=None, pbusy=None):
    doctors = doctors or [doc()]
    blocks = blocks if blocks is not None else blocks_for([d.id for d in doctors])
    return s.run_scheduler(requests, doctors, blocks, dbusy or {}, pbusy or {}, NOW)


def test_weights_sum_to_one_and_formula():
    assert abs(s.W_URGENCY + s.W_WAITING + s.W_FIT - 1.0) < 1e-9
    assert s.total_score(100, 100, 100) == 100.0
    assert s.total_score(75, 50, 100) == round(0.5 * 75 + 0.3 * 50 + 0.2 * 100, 2)


def test_waiting_score_caps_at_100():
    assert s.waiting_score(NOW - timedelta(days=30), NOW) == 100.0
    assert s.waiting_score(NOW, NOW) == 0.0


def test_higher_urgency_gets_the_better_slot():
    d = run([req(1, "low"), req(2, "critical")])
    by_id = {x.request_id: x for x in d}
    assert by_id[2].rank == 1 and by_id[1].rank == 2
    assert by_id[2].candidate.start < by_id[1].candidate.start   # best slot (09:00) to urgent one


def test_no_double_booking_inside_a_batch():
    d = run([req(i) for i in range(1, 9)])
    slots = [(x.candidate.doctor_id, x.candidate.start, x.candidate.end) for x in d if x.candidate]
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            assert not (a[0] == b[0] and a[1] < b[2] and a[2] > b[1])


def test_specialty_match_is_a_hard_constraint():
    d = run([req(1)], doctors=[doc(1, spec=2)])
    assert d[0].candidate is None and "specialty" in d[0].reason


def test_preferred_window_and_duration_are_hard_constraints():
    # block is 09:00-13:00 but the patient only accepts 12:00-12:20 and needs 30 minutes
    d = run([req(1, window_start=time(12), window_end=time(12, 20))])
    assert d[0].candidate is None
    d = run([req(1, window_start=time(11), window_end=time(12), duration_minutes=60)])
    c = d[0].candidate
    assert c.start == datetime.combine(TUE, time(11)) and c.end == datetime.combine(TUE, time(12))


def test_availability_is_a_hard_constraint():
    d = run([req(1)], blocks=[])
    assert d[0].candidate is None and "available" in d[0].reason


def test_existing_appointment_blocks_the_slot():
    busy = {1: [(datetime.combine(TUE, time(9)), datetime.combine(TUE, time(10)))]}
    d = run([req(1)], dbusy=busy)
    assert d[0].candidate.start >= datetime.combine(TUE, time(10))


def test_patient_cannot_be_double_booked():
    d = run([req(1, patient=7), req(2, patient=7)], doctors=[doc(1), doc(2)])
    a, b = [x.candidate for x in d]
    assert not (a.start < b.end and a.end > b.start)


def test_past_slots_are_never_offered():
    late = datetime(2026, 11, 17, 10, 0)
    d = s.run_scheduler([req(1)], [doc()], blocks_for([1]), {}, {}, late)
    assert d[0].candidate.start > late


def test_excluded_slots_are_skipped():
    first = datetime.combine(TUE, time(9))
    d = run([req(1, excluded=frozenset({(1, first)}))])
    assert d[0].candidate.start != first


def test_tie_break_oldest_request_wins():
    old = req(2, "high", created=NOW - timedelta(days=12))
    older = req(5, "high", created=NOW - timedelta(days=10))
    # both waited more than the 7 day cap, same urgency, same fit => equal totals
    d = {x.request_id: x for x in run([older, old])}
    assert d[2].rank == 1 and d[5].rank == 2
    assert "older request won" in d[2].reason


def test_tie_break_lowest_request_id_wins():
    c = NOW - timedelta(hours=5)
    d = {x.request_id: x for x in run([req(9, created=c), req(3, created=c)])}
    assert d[3].rank == 1 and d[9].rank == 2
    assert "lower request ID" in d[3].reason


def test_explanation_contains_all_scores():
    d = run([req(1, "high")])[0]
    assert d.candidate.urgency_score == 75.0
    for token in ("Priority score", "urgency", "waiting", "availability", "Dr. Mehta", "#1"):
        assert token in d.reason


def test_flexibility_days_extend_the_search_and_lower_the_fit():
    busy_all_tue = {1: [(datetime.combine(TUE, time(0)), datetime.combine(TUE, time(23, 59)))]}
    wed = TUE + timedelta(days=1)
    blocks = blocks_for([1]) + [s.Block(1, time(9), time(13), day_of_week=2)]
    d = run([req(1, flexibility_days=1)], blocks=blocks, dbusy=busy_all_tue)
    assert d[0].candidate.start.date() == wed
    assert d[0].candidate.availability_score < 100


def test_specific_date_availability_block():
    blocks = [s.Block(1, time(9), time(10), specific_date=TUE)]
    d = run([req(1)], blocks=blocks)
    assert d[0].candidate.start.date() == TUE


# ---------------------------------------------------------------- Week 9: configurable weights (R1)
def test_default_weights_match_module_constants():
    a = run([req(1, "high"), req(2, "low")])
    b = s.run_scheduler([req(1, "high"), req(2, "low")], [doc()], blocks_for([1]), {}, {}, NOW,
                        s.Weights(0.5, 0.3, 0.2))
    assert [(x.request_id, x.rank, x.candidate.start, x.candidate.total_score, x.reason) for x in a] == \
           [(x.request_id, x.rank, x.candidate.start, x.candidate.total_score, x.reason) for x in b]


def test_custom_weights_change_the_score_and_the_stated_formula():
    w = s.Weights(0.7, 0.2, 0.1)
    d = s.run_scheduler([req(1, "high")], [doc()], blocks_for([1]), {}, {}, NOW, w)[0]
    c = d.candidate
    assert c.total_score == round(round(0.7 * c.urgency_score, 2) + round(0.2 * c.waiting_score, 2)
                                  + round(0.1 * c.availability_score, 2), 2)
    assert "0.70 x urgency" in d.reason and "0.20 x waiting" in d.reason and "0.10 x availability" in d.reason


def test_waiting_only_weights_serve_the_oldest_request_first():
    fresh_critical = req(1, "critical", created=NOW - timedelta(hours=1))
    old_routine = req(2, "low", created=NOW - timedelta(days=3))
    d = {x.request_id: x for x in s.run_scheduler([fresh_critical, old_routine], [doc()], blocks_for([1]),
                                                  {}, {}, NOW, s.Weights(0.0, 1.0, 0.0))}
    assert d[2].rank == 1 and d[1].rank == 2


def test_weights_never_make_an_infeasible_slot_feasible():
    busy = {1: [(datetime.combine(TUE, time(9)), datetime.combine(TUE, time(13)))]}
    for w in (s.Weights(1, 0, 0), s.Weights(0, 1, 0), s.Weights(0, 0, 1)):
        d = s.run_scheduler([req(1, "critical")], [doc()], blocks_for([1]), busy, {}, NOW, w)[0]
        assert d.candidate is None and d.blocking_code == "fully_booked"


def test_validate_weights():
    assert s.validate_weights(0.6, 0.2, 0.2) == s.Weights(0.6, 0.2, 0.2)
    for bad in ((0.5, 0.5, 0.5), (1.2, -0.1, -0.1), (0.3, 0.3, 0.3)):
        try:
            s.validate_weights(*bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad} should be refused")


# ---------------------------------------------------------------- Week 9: blocking codes (R2)
def test_blocking_codes_name_the_constraint_that_blocked():
    assert run([req(1)], doctors=[doc(1, spec=2)])[0].blocking_code == "no_doctor"
    assert run([req(1)], blocks=[])[0].blocking_code == "no_availability"
    assert run([req(1, window_start=time(12), window_end=time(12, 20))])[0].blocking_code == "window_too_short"
    # one 30 minute slot (09:00-09:30), two requests: the lower score loses it to the higher one
    one_slot = [s.Block(1, time(9), time(9, 30), day_of_week=1)]
    d = {x.request_id: x for x in run([req(1, "critical"), req(2, "low")], blocks=one_slot)}
    assert d[1].blocking_code is None and d[2].blocking_code == "outranked"
    assert set(s.BLOCKING_REASONS) >= {"no_doctor", "no_availability", "window_too_short",
                                       "fully_booked", "rejected_slots", "past", "outranked"}
