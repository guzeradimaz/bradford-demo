from datetime import datetime

from tests.conftest import NOW

# 8 декабря 2026 - вторник: Анна 10-18, Виктория 14-22, Ольга выходной
TUE = datetime(2026, 12, 8).date()


def at(h, m=0):
    return datetime(2026, 12, 8, h, m)


def book(repo, start, master="anna", service="mani", uid=1):
    return repo.create_booking(user_id=uid, client_name="Тест", client_phone="+375291111111",
                               service_id=service, master_id=master, start=start)


def test_master_schedule_from_config(repo):
    assert repo.slots("mani", "olga", TUE) == {}
    s = repo.slots("mani", "anna", TUE)
    assert min(s) == at(10) and max(s) == at(17)


def test_any_master_union_and_service_filter(repo):
    s = repo.slots("mani", None, TUE)
    assert s[at(10)] == "anna" and s[at(21)] == "vika"
    # педикюр Виктория не делает - после 18:00 педикюра нет
    pedi = repo.slots("pedi", None, TUE)
    assert all(t < at(18) for t in pedi)


def test_booking_takes_slot_and_double_booking_rejected(repo):
    b = book(repo, at(12), service="mani_gel")  # 12:00-14:00
    assert b and b.end == at(14)
    free = repo.slots("mani", "anna", TUE)
    assert at(12) not in free and at(13) not in free and at(11, 30) not in free
    assert at(14) in free
    assert book(repo, at(13)) is None


def test_cancel_frees_slot(repo):
    b = book(repo, at(12))
    assert at(12) not in repo.slots("mani", "anna", TUE)
    repo.cancel(b.id)
    assert repo.get_booking(b.id).status == "cancelled"
    assert at(12) in repo.slots("mani", "anna", TUE)
    assert book(repo, at(12), uid=2) is not None


def test_reschedule_frees_old_slot_and_takes_new(repo):
    b = book(repo, at(12))
    moved = repo.reschedule(b.id, at(15))
    assert moved.start == at(15) and moved.end == at(16)
    free = repo.slots("mani", "anna", TUE)
    assert at(12) in free and at(15) not in free
    assert repo.user_bookings(1)[0].id == b.id


def test_reschedule_can_shift_within_own_slot(repo):
    b = book(repo, at(12), service="mani_gel")  # 12-14
    assert repo.reschedule(b.id, at(13)).start == at(13)  # пересекается только сама с собой


def test_reschedule_into_busy_slot_rejected(repo):
    a = book(repo, at(12))
    book(repo, at(15), uid=2)
    assert repo.reschedule(a.id, at(15)) is None
    assert repo.get_booking(a.id).start == at(12)


def test_block_hides_time(repo):
    repo.add_block("anna", at(10), at(12))
    free = repo.slots("mani", "anna", TUE)
    assert at(10) not in free and at(11) not in free and at(12) in free


def test_loyalty_counter(repo, cfg):
    repo.ensure_user(1, visits=4)
    assert repo.loyalty(1) == (4, 5, False)
    repo.add_visit(1)
    assert repo.loyalty(1) == (5, 6, True)
    repo.add_visit(1)
    assert repo.loyalty(1) == (6, 1, False)


def test_seed_relative_to_today(repo, cfg):
    from app.seed import seed_if_empty

    n = seed_if_empty(repo)
    assert n > 20
    assert seed_if_empty(repo) == 0  # второй раз не сидит
    # есть и занятые, и свободные слоты в ближайшие дни
    assert any(repo.slots("mani", None, NOW.date().replace(day=NOW.day + i)) for i in range(1, 4))


def test_parse_contact():
    from app.handlers.booking import parse_contact

    assert parse_contact("Анна +375 29 123-45-67") == ("Анна", "+375 29 123-45-67")
    assert parse_contact("+375291234567", "Оля") == ("Оля", "+375291234567")
    assert parse_contact("просто Анна") is None
