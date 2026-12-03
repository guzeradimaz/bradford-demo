"""Клавиатуры. Callback-данные - короткие строки с префиксами (лимит Telegram 64 байта)."""
from __future__ import annotations

from datetime import date, datetime

from aiogram.types import (
    InlineKeyboardButton as B,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .calendar import calendar_rows
from .config import Config
from .db import Booking
from .texts import duration, price


def ik(rows: list[list[B]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def chunks(items: list, n: int) -> list[list]:
    return [items[i:i + n] for i in range(0, len(items), n)]


def stamp(d: datetime) -> str:
    return d.strftime("%Y%m%d%H%M")


def unstamp(s: str) -> datetime:
    return datetime.strptime(s, "%Y%m%d%H%M")


def nav(back: str | None = None, cancel: str = "bk:cancel") -> list[B]:
    row = []
    if back:
        row.append(B(text="← Назад", callback_data=back))
    row.append(B(text="✖ Отмена", callback_data=cancel))
    return row


def main_menu(subscribed: bool, is_admin: bool) -> InlineKeyboardMarkup:
    rows = [
        [B(text="💅 Записаться", callback_data="menu:book")],
        [B(text="📋 Услуги и цены", callback_data="menu:prices"), B(text="🗓 Мои записи", callback_data="menu:my")],
        [B(text="📍 Как добраться", callback_data="menu:route"),
         B(text=("🔔 Окна дня: вкл" if subscribed else "🔕 Окна дня: выкл"), callback_data="menu:sub")],
    ]
    if is_admin:
        rows.append([B(text="🛠 Админ-панель", callback_data="adm:menu")])
    return ik(rows)


def back_to_menu() -> InlineKeyboardMarkup:
    return ik([[B(text="💅 Записаться", callback_data="menu:book"), B(text="← В меню", callback_data="menu:main")]])


def route_kb(cfg: Config) -> InlineKeyboardMarkup:
    maps = cfg.salon["maps"]
    return ik([
        [B(text="Google Карты", url=maps["google"]), B(text="Яндекс Карты", url=maps["yandex"])],
        [B(text="← В меню", callback_data="menu:main")],
    ])


def services_kb(cfg: Config, prefix: str = "bk:svc", allowed: list[str] | None = None, back: str | None = "menu:main", cancel: str = "bk:cancel") -> InlineKeyboardMarkup:
    rows = []
    for sv in cfg.services.values():
        if allowed is not None and sv.id not in allowed:
            continue
        rows.append([B(text=f"{sv.name} · {duration(sv.duration)} · {price(sv.price)} {cfg.currency}",
                       callback_data=f"{prefix}:{sv.id}")])
    rows.append(nav(back, cancel))
    return ik(rows)


def masters_kb(cfg: Config, service_id: str, allow_any: bool = True, prefix: str = "bk:m", back: str = "bk:back:svc") -> InlineKeyboardMarkup:
    rows = []
    if allow_any:
        rows.append([B(text="✨ Любой свободный мастер", callback_data=f"{prefix}:any")])
    for m in cfg.masters_for(service_id):
        rows.append([B(text=m.name, callback_data=f"{prefix}:{m.id}")])
    rows.append(nav(back))
    return ik(rows)


def calendar_kb(today: date, days: int, available: set[date], back: str) -> InlineKeyboardMarkup:
    rows = calendar_rows(today, days, available)
    rows.append(nav(back))
    return ik(rows)


def slots_kb(starts: list[datetime], back: str) -> InlineKeyboardMarkup:
    btns = [B(text=s.strftime("%H:%M"), callback_data=f"slot:{stamp(s)}") for s in starts]
    rows = chunks(btns, 4)
    rows.append(nav(back))
    return ik(rows)


def films_kb(cfg: Config) -> InlineKeyboardMarkup:
    btns = [B(text=f["title"], callback_data=f"film:{f['id']}") for f in cfg.films]
    rows = chunks(btns, 2)
    rows.append(nav("bk:back:slot"))
    return ik(rows)


def wishes_kb(cfg: Config, chosen: list[str]) -> InlineKeyboardMarkup:
    btns = [B(text=("✅ " if w["id"] in chosen else "") + w["title"], callback_data=f"wish:{w['id']}") for w in cfg.wishes]
    rows = chunks(btns, 2)
    rows.append([B(text="Готово →", callback_data="wish:done")])
    rows.append(nav("bk:back:film"))
    return ik(rows)


def contact_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Поделиться контактом", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True, input_field_placeholder="Имя и телефон",
    )


def saved_contact_kb(name: str, phone: str) -> InlineKeyboardMarkup:
    return ik([[B(text=f"✅ {name}, {phone}", callback_data="bk:saved")], nav("bk:back:wish")])


def confirm_kb() -> InlineKeyboardMarkup:
    return ik([[B(text="✅ Подтвердить запись", callback_data="bk:ok")], nav("bk:back:wish")])


def my_bookings_kb(items: list[Booking]) -> InlineKeyboardMarkup:
    rows = []
    for b in items:
        t = b.start.strftime("%d.%m %H:%M")
        rows.append([B(text=f"🔁 Перенести {t}", callback_data=f"my:move:{b.id}"),
                     B(text="✖ Отменить", callback_data=f"my:cancel:{b.id}")])
    rows.append([B(text="💅 Новая запись", callback_data="menu:book"), B(text="← В меню", callback_data="menu:main")])
    return ik(rows)


def cancel_confirm_kb(bid: int) -> InlineKeyboardMarkup:
    return ik([[B(text="Да, отменить", callback_data=f"my:cancel_yes:{bid}"), B(text="Нет, оставить", callback_data="menu:my")]])


def reminder_kb(bid: int) -> InlineKeyboardMarkup:
    return ik([
        [B(text="✅ Подтверждаю", callback_data=f"rm:ok:{bid}")],
        [B(text="🔁 Перенести", callback_data=f"my:move:{bid}"), B(text="✖ Отменить", callback_data=f"my:cancel:{bid}")],
    ])


def review_kb(cfg: Config) -> InlineKeyboardMarkup:
    return ik([
        [B(text="⭐ Отзыв в Google", url=cfg.reviews["google"])],
        [B(text="⭐ Отзыв в Яндексе", url=cfg.reviews["yandex"])],
        [B(text="💅 Записаться снова", callback_data="menu:book")],
    ])


def window_kb(start: datetime) -> InlineKeyboardMarkup:
    return ik([[B(text=f"💅 Записаться на {start:%H:%M}", callback_data=f"quick:{stamp(start)}")]])


# ---------- админка ----------

def admin_menu() -> InlineKeyboardMarkup:
    return ik([
        [B(text="📅 Сегодня", callback_data="adm:day:0"), B(text="📅 Завтра", callback_data="adm:day:1")],
        [B(text="➕ Запись по телефону", callback_data="adm:add")],
        [B(text="⛔ Закрыть время", callback_data="adm:block")],
        [B(text="📣 Разослать свободное окно", callback_data="adm:bcast")],
        [B(text="← Клиентское меню", callback_data="menu:main")],
    ])


def day_kb(items: list[Booking], offset: int) -> InlineKeyboardMarkup:
    rows = []
    for b in items:
        if b.status != "active":
            continue
        t = b.start.strftime("%H:%M")
        rows.append([B(text=f"✅ {t} пришла", callback_data=f"att:done:{b.id}:{offset}"),
                     B(text="❌ не пришла", callback_data=f"att:no:{b.id}:{offset}")])
    rows.append([B(text="🔄 Обновить", callback_data=f"adm:day:{offset}"), B(text="← Админка", callback_data="adm:menu")])
    return ik(rows)


def admin_masters_kb(cfg: Config, prefix: str, service_id: str | None = None) -> InlineKeyboardMarkup:
    ms = cfg.masters_for(service_id) if service_id else list(cfg.masters.values())
    rows = [[B(text=m.name, callback_data=f"{prefix}:{m.id}")] for m in ms]
    rows.append(nav("adm:menu", cancel="adm:menu"))
    return ik(rows)


def block_duration_kb() -> InlineKeyboardMarkup:
    return ik([
        [B(text="30 мин", callback_data="blk:30"), B(text="1 ч", callback_data="blk:60"), B(text="2 ч", callback_data="blk:120")],
        [B(text="До конца смены", callback_data="blk:end")],
        [B(text="✖ Отмена", callback_data="adm:menu")],
    ])


def broadcast_confirm_kb(start: datetime, n: int) -> InlineKeyboardMarkup:
    return ik([[B(text=f"📣 Отправить ({n} подписч.)", callback_data=f"bc:send:{stamp(start)}")],
               [B(text="✖ Отмена", callback_data="adm:menu")]])
