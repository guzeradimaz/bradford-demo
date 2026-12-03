"""Чистые функции: свободные слоты, лояльность, напоминания. Без Telegram и БД - легко тестировать."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

Interval = tuple[datetime, datetime]


def _t(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def overlaps(a: Interval, b: Interval) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def free_slots(
    day: date,
    hours: tuple[str, str] | None,
    duration: int,
    busy: list[Interval],
    step: int = 30,
    now: datetime | None = None,
    min_lead: int = 0,
) -> list[datetime]:
    """Начала свободных окон мастера на день.

    hours    - рабочие часы мастера в этот день ("10:00", "18:00") или None (выходной);
    duration - длительность услуги, минуты: процедура должна целиком влезть до конца смены
               и не пересекаться ни с одной занятой записью/блокировкой;
    now      - прошедшее время и ближайшие min_lead минут не предлагаем.
    """
    if not hours:
        return []
    start = datetime.combine(day, _t(hours[0]))
    end = datetime.combine(day, _t(hours[1]))
    earliest = (now + timedelta(minutes=min_lead)) if now else None
    need = timedelta(minutes=duration)
    out: list[datetime] = []
    cur = start
    while cur + need <= end:
        if earliest is None or cur >= earliest:
            if not any(overlaps((cur, cur + need), b) for b in busy):
                out.append(cur)
        cur += timedelta(minutes=step)
    return out


# ---------- лояльность: каждый N-й визит со скидкой ----------

def loyalty_progress(visits: int, every: int) -> tuple[int, bool]:
    """Возвращает (номер следующего визита в цикле 1..every, будет ли он со скидкой)."""
    n = visits % every + 1
    return n, n == every


# ---------- напоминания ----------

def due_reminder(start: datetime, now: datetime, offsets_h: list[int], sent: set[int]) -> int | None:
    """Какое напоминание (в часах до визита) пора отправить сейчас, или None.

    Отправляем только самое «близкое» из наступивших, чтобы запись, созданная за 3 часа,
    не получила разом и 24-часовое, и 2-часовое.
    """
    if now >= start:
        return None
    left = start - now
    due = [h for h in offsets_h if left <= timedelta(hours=h) and h not in sent]
    if not due:
        return None
    smallest = min(due)
    # если уже отправили более близкое - старшее не шлём
    if any(s <= smallest for s in sent):
        return None
    return smallest


def initial_sent(start: datetime, created: datetime, offsets_h: list[int]) -> set[int]:
    """При создании записи помечаем как «отправленные» напоминания, срок которых уже прошёл,
    кроме самого близкого - чтобы запись за 20 часов получила 2-часовое, а не 24-часовое прямо сейчас."""
    left = start - created
    return {h for h in offsets_h if left <= timedelta(hours=h)}
