from datetime import date, datetime

from app.slots import due_reminder, free_slots, initial_sent, loyalty_progress

D = date(2026, 12, 8)


def dt(h, m=0):
    return datetime(2026, 12, 8, h, m)


def test_day_off_has_no_slots():
    assert free_slots(D, None, 60, []) == []


def test_duration_must_fit_before_shift_end():
    s = free_slots(D, ("10:00", "13:00"), 120, [], step=30)
    assert s[0] == dt(10) and s[-1] == dt(11)  # 11:00 + 2ч = 13:00, а 11:30 уже не влезает


def test_busy_intervals_are_respected():
    busy = [(dt(11), dt(12))]
    s = free_slots(D, ("10:00", "14:00"), 60, busy, step=30)
    assert dt(10) in s
    assert dt(10, 30) not in s  # 10:30-11:30 пересекается
    assert dt(11) not in s and dt(11, 30) not in s
    assert dt(12) in s  # сразу после занятого


def test_past_and_lead_time_excluded():
    s = free_slots(D, ("10:00", "14:00"), 60, [], step=30, now=dt(10, 40), min_lead=30)
    assert s[0] == dt(11, 30)


def test_loyalty_every_sixth():
    assert loyalty_progress(0, 6) == (1, False)
    assert loyalty_progress(4, 6) == (5, False)
    assert loyalty_progress(5, 6) == (6, True)
    assert loyalty_progress(6, 6) == (1, False)  # после бонусного цикл начинается заново
    assert loyalty_progress(11, 6) == (6, True)


def test_reminders_24_then_2():
    start = dt(18)
    created = datetime(2026, 12, 6, 12, 0)  # за 30 часов
    sent = initial_sent(start, created, [24, 2])
    assert sent == set()
    assert due_reminder(start, datetime(2026, 12, 7, 17, 0), [24, 2], sent) is None
    assert due_reminder(start, datetime(2026, 12, 7, 18, 0), [24, 2], sent) == 24
    assert due_reminder(start, dt(16), [24, 2], {24}) == 2
    assert due_reminder(start, dt(17), [24, 2], {24, 2}) is None
    assert due_reminder(start, dt(18, 30), [24, 2], set()) is None  # визит уже начался


def test_late_booking_skips_24h_reminder():
    start = dt(18)
    sent = initial_sent(start, dt(9), [24, 2])  # запись за 9 часов
    assert sent == {24}
    assert due_reminder(start, dt(16), [24, 2], sent) == 2
