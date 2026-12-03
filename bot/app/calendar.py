"""Инлайн-календарь на N дней вперёд (по умолчанию 14), неделя с понедельника."""
from __future__ import annotations

from datetime import date, timedelta

from aiogram.types import InlineKeyboardButton as B

WEEK = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]
WEEK_FULL = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def human_date(d: date, today: date | None = None) -> str:
    base = f"{d.day} {MONTHS[d.month - 1]}, {WEEK_FULL[d.weekday()]}"
    if today:
        if d == today:
            return f"сегодня, {base}"
        if d == today + timedelta(days=1):
            return f"завтра, {base}"
    return base


def calendar_rows(today: date, days: int, available: set[date]) -> list[list[B]]:
    """Сетка дней. Доступный день - кнопка с числом, недоступный - «·», вне диапазона - пусто."""
    noop = "noop"
    rows: list[list[B]] = [[B(text=w, callback_data=noop) for w in WEEK]]
    last = today + timedelta(days=days - 1)
    cur = today - timedelta(days=today.weekday())
    while cur <= last:
        row = []
        for i in range(7):
            d = cur + timedelta(days=i)
            if d < today or d > last:
                row.append(B(text=" ", callback_data=noop))
            elif d in available:
                label = f"{d.day}" if d != today else f"•{d.day}•"
                row.append(B(text=label, callback_data=f"cal:{d.isoformat()}"))
            else:
                row.append(B(text="·", callback_data=noop))
        rows.append(row)
        cur += timedelta(days=7)
    return rows
