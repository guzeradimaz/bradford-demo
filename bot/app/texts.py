"""Все тексты бота. Тон: тёплый, короткий, без канцелярита."""
from __future__ import annotations

from html import escape

from .calendar import human_date
from .config import Config
from .db import Booking

DEMO_LINE = "<i>Демо-версия: мастера, цены и график условные.</i>"


def welcome(cfg: Config, name: str | None) -> str:
    s = cfg.salon
    hi = f"Привет, {escape(name)}! " if name else "Привет! "
    return (
        f"<b>{s['name']} · {s['tagline']}</b>\n\n"
        f"{hi}Здесь можно записаться на маникюр и педикюр за минуту, без переписки.\n"
        "Пока мастер работает, вы смотрите фильм, а мы варим кофе ☕\n\n"
        f"📍 {s['address']} · {s['hours']}\n\n{DEMO_LINE}"
    )


def prices(cfg: Config) -> str:
    lines = ["<b>Услуги и цены</b>\n"]
    for sv in cfg.services.values():
        lines.append(f"• {sv.name} - {duration(sv.duration)}, <b>{price(sv.price)} {cfg.currency}</b>")
    lines.append(f"\n<i>{cfg.price_note}</i>")
    lines.append(f"🎁 Каждый {cfg.loyalty_every}-й визит со скидкой {cfg.loyalty_percent}%.")
    return "\n".join(lines)


def route(cfg: Config) -> str:
    s = cfg.salon
    return (
        f"<b>Как добраться</b>\n\n📍 {s['address']}\n🕙 {s['hours']}\n📞 {s['phone']}\n\n"
        "Откройте карту кнопкой ниже - точка уже стоит."
    )


def price(v: float) -> str:
    return f"{v:g}"


def duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h} ч {m} мин"
    return f"{h} ч" if h else f"{m} мин"


def when(cfg: Config, b_start) -> str:
    return f"{human_date(b_start.date(), cfg.now().date())}, {b_start:%H:%M}"


def booking_card(cfg: Config, b: Booking, title: str = "Ваша запись") -> str:
    sv = cfg.services[b.service_id]
    total = sv.price * (100 - b.discount) / 100
    price_line = f"{price(sv.price)} {cfg.currency}"
    if b.discount:
        price_line = f"<s>{price(sv.price)}</s> <b>{price(round(total, 2))} {cfg.currency}</b> (скидка {b.discount}% 🎁)"
    return (
        f"<b>{title}</b>\n\n"
        f"💅 {sv.name}\n"
        f"👩 {cfg.masters[b.master_id].name}\n"
        f"🗓 {when(cfg, b.start)}\n"
        f"🎬 {escape(cfg.film_title(b.film))}\n"
        f"📝 {escape(cfg.wish_titles(b.wishes))}\n"
        f"💳 {price_line}"
    )


def draft_card(cfg: Config, data: dict) -> str:
    from datetime import datetime

    sv = cfg.services[data["service_id"]]
    start = datetime.fromisoformat(data["start"])
    discount = data.get("discount", 0)
    cost = f"{price(sv.price)} {cfg.currency}"
    if discount:
        cost = f"<s>{price(sv.price)}</s> <b>{price(round(sv.price * (100 - discount) / 100, 2))} {cfg.currency}</b> - {cfg.loyalty_every}-й визит, скидка {discount}% 🎁"
    return (
        "<b>Проверьте, всё верно?</b>\n\n"
        f"💅 {sv.name} · {duration(sv.duration)}\n"
        f"👩 {cfg.masters[data['master_id']].name}\n"
        f"🗓 {when(cfg, start)}\n"
        f"🎬 {escape(cfg.film_title(data.get('film')))}\n"
        f"📝 {escape(cfg.wish_titles(data.get('wishes', [])))}\n"
        f"🙋 {escape(data.get('name', ''))}, {escape(data.get('phone', ''))}\n"
        f"💳 {cost}\n\n<i>{cfg.price_note}</i>"
    )


def admin_card(cfg: Config, b: Booking, title: str = "🆕 Новая запись") -> str:
    sv = cfg.services[b.service_id]
    src = {"bot": "через бота", "manual": "добавлена админом", "seed": "демо"}.get(b.source, b.source)
    disc = f"\n🎁 Скидка лояльности {b.discount}%" if b.discount else ""
    return (
        f"<b>{title}</b> ({src})\n\n"
        f"🗓 {when(cfg, b.start)}-{b.end:%H:%M}\n"
        f"💅 {sv.name}\n"
        f"👩 {cfg.masters[b.master_id].name}\n"
        f"🎬 Фильм: <b>{escape(cfg.film_title(b.film))}</b>\n"
        f"📝 Пожелания: {escape(cfg.wish_titles(b.wishes))}\n"
        f"🙋 {escape(b.client_name)} · {escape(b.client_phone)}{disc}"
    )


def reminder(cfg: Config, b: Booking, hours: int) -> str:
    sv = cfg.services[b.service_id]
    days = (b.start.date() - cfg.now().date()).days
    lead = {0: "Сегодня ждём вас", 1: "Завтра ждём вас"}.get(days, "Ждём вас")
    film = cfg.film_title(b.film)
    film_line = f"\n🎬 Фильм уже выбран: {escape(film)}. Кофе сварим к приходу ☕" if b.film and b.film != "none" else ""
    return (
        f"⏰ <b>{lead} в {cfg.salon['name']}</b>\n\n"
        f"{when(cfg, b.start)}\n💅 {sv.name}\n👩 {cfg.masters[b.master_id].name}\n"
        f"📍 {cfg.salon['address']}{film_line}\n\nВсё в силе?"
    )


def loyalty_line(cfg: Config, visits: int, n: int, bonus: bool) -> str:
    bar = "●" * (n - 1) + "○" * (cfg.loyalty_every - n + 1)
    if bonus:
        return f"🎁 {bar} Следующий визит {n} из {cfg.loyalty_every} - со скидкой {cfg.loyalty_percent}%!"
    return f"🎁 {bar} Следующий визит {n} из {cfg.loyalty_every}. Каждый {cfg.loyalty_every}-й - скидка {cfg.loyalty_percent}%."


def after_visit(cfg: Config, n: int, bonus: bool) -> str:
    tail = (f"\n\n🎁 Следующий визит будет со скидкой {cfg.loyalty_percent}% - это ваш {cfg.loyalty_every}-й!"
            if bonus else f"\n\n🎁 Следующий визит {n} из {cfg.loyalty_every}, каждый {cfg.loyalty_every}-й со скидкой {cfg.loyalty_percent}%.")
    return (
        "Спасибо, что были у нас сегодня 💛\n\n"
        "Как вам маникюр и фильм? Если понравилось - пара слов на картах очень поможет мастеру. "
        "Если что-то не так - напишите сюда, разберёмся." + tail
    )


def window_offer(cfg: Config, start) -> str:
    return (
        f"✨ <b>Освободилось окно сегодня в {start:%H:%M}</b>\n\n"
        f"{cfg.salon['name']}, {cfg.salon['address']}. Успейте занять - запись в два касания."
    )
