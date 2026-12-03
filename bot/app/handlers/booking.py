"""Запись: услуга → мастер → день → время → фильм → пожелания → контакт → подтверждение.
Те же шаги дня/времени переиспользуют перенос и админские сценарии (см. SLOT_ACTIONS)."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Awaitable, Callable

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from .. import keyboards as kb
from .. import texts
from ..calendar import human_date
from ..config import Config
from ..db import Repo
from ..services import free_today_starts, is_admin, new_booking_to_admins, show
from ..states import Flow

router = Router(name="booking")

ADMIN_MODES = {"admin", "block", "bcast"}
# Админский модуль регистрирует сюда действия на выбор времени для своих сценариев.
SLOT_ACTIONS: dict[str, Callable[..., Awaitable[None]]] = {}


def cancel_target(data: dict) -> str:
    return "adm:menu" if data.get("mode") in ADMIN_MODES else "bk:cancel"


# ---------- расчёт доступности ----------

def starts_for(cfg: Config, repo: Repo, data: dict, day: date) -> list[datetime]:
    mode = data.get("mode")
    if mode == "block":
        return repo.master_slots(data["master_id"], day, cfg.slot_step)
    if mode == "bcast":
        return free_today_starts(cfg, repo)
    return list(repo.slots(data["service_id"], data.get("master_id"), day, data.get("booking_id")))


def available_days(cfg: Config, repo: Repo, data: dict) -> set[date]:
    today = cfg.now().date()
    return {d for d in (today + timedelta(days=i) for i in range(cfg.booking_days)) if starts_for(cfg, repo, data, d)}


def _subtitle(cfg: Config, data: dict) -> str:
    parts = []
    if data.get("service_id"):
        parts.append(cfg.services[data["service_id"]].name)
    if data.get("mode") != "bcast":
        mid = data.get("master_id")
        parts.append(cfg.masters[mid].name if mid else "любой мастер")
    return " · ".join(parts)


# ---------- рендер шагов ----------

async def render_service(target, state: FSMContext, cfg: Config) -> None:
    data = await state.get_data()
    await state.set_state(Flow.service)
    back = "adm:menu" if data.get("mode") == "admin" else "menu:main"
    title = "Запись клиента по телефону. Какая услуга?" if data.get("mode") == "admin" else "Что делаем? 💅"
    await show(target, f"<b>{title}</b>\n\n<i>{cfg.price_note}</i>", kb.services_kb(cfg, back=back, cancel=cancel_target(data)))


async def render_master(target, state: FSMContext, cfg: Config) -> None:
    data = await state.get_data()
    await state.set_state(Flow.master)
    sv = cfg.services[data["service_id"]]
    m = kb.masters_kb(cfg, sv.id)
    m.inline_keyboard[-1] = kb.nav("bk:back:svc", cancel_target(data))
    await show(target, f"<b>{sv.name}</b>\n\nК какому мастеру записать?", m)


async def render_date(target, state: FSMContext, cfg: Config, repo: Repo) -> None:
    data = await state.get_data()
    await state.set_state(Flow.date)
    days = available_days(cfg, repo, data)
    back = {"move": "menu:my", "block": "adm:block"}.get(data.get("mode"), "bk:back:master")
    markup = kb.calendar_kb(cfg.now().date(), cfg.booking_days, days, back)
    markup.inline_keyboard[-1] = kb.nav(back, cancel_target(data))
    head = "Перенос записи. Выберите новый день" if data.get("mode") == "move" else "Выберите день"
    note = "" if days else "\n\nНа ближайшие 2 недели свободных окон нет - попробуйте другого мастера."
    await show(target, f"<b>{head} 🗓</b>\n{_subtitle(cfg, data)}\n\n<i>· - нет свободного времени</i>{note}", markup)


async def render_slots(target, state: FSMContext, cfg: Config, repo: Repo) -> None:
    data = await state.get_data()
    await state.set_state(Flow.slot)
    day = date.fromisoformat(data["day"])
    starts = starts_for(cfg, repo, data, day)
    back = "adm:menu" if data.get("mode") == "bcast" else "bk:back:date"
    markup = kb.slots_kb(starts, back)
    markup.inline_keyboard[-1] = kb.nav(back, cancel_target(data))
    if data.get("mode") == "bcast":
        head = "Какое окно сегодня разослать подписчикам?"
    elif data.get("mode") == "block":
        head = "С какого времени закрыть?"
    else:
        head = "Свободное время"
    body = f"<b>{head}</b>\n{human_date(day, cfg.now().date())}"
    if data.get("mode") != "bcast":
        body += f"\n{_subtitle(cfg, data)}"
    if not starts:
        body += "\n\nВ этот день всё занято 😔 Выберите другой."
    await show(target, body, markup)


async def render_quick(target, state: FSMContext, cfg: Config, repo: Repo) -> None:
    """Запись в освободившееся окно: показываем только услуги, которые туда помещаются."""
    data = await state.get_data()
    await state.set_state(Flow.service)
    start = datetime.fromisoformat(data["start"])
    allowed = [sid for sid, sv in cfg.services.items()
               if any(repo.is_free(m.id, start, sv.duration) for m in cfg.masters_for(sid))]
    if not allowed:
        await state.clear()
        await show(target, f"Окно в {start:%H:%M} уже заняли 😔 Посмотрите другое время.", kb.back_to_menu())
        return
    await show(target, f"<b>Окно сегодня в {start:%H:%M}</b>\nЧто делаем? 💅",
               kb.services_kb(cfg, allowed=allowed, back="menu:main"))


async def render_film(target, state: FSMContext, cfg: Config) -> None:
    await state.set_state(Flow.film)
    await show(target,
               "<b>Что посмотрим во время процедуры? 🎬</b>\n\n"
               "У нас маникюр под фильм: выберите жанр или напишите название - включим к вашему приходу.",
               kb.films_kb(cfg))


async def render_wishes(target, state: FSMContext, cfg: Config) -> None:
    data = await state.get_data()
    await state.set_state(Flow.wishes)
    await show(target, "<b>Пожелания</b>\n\nОтметьте, что приготовить. Можно несколько, потом «Готово».",
               kb.wishes_kb(cfg, data.get("wishes", [])))


async def render_contact(target, state: FSMContext, cfg: Config, repo: Repo, uid: int) -> None:
    data = await state.get_data()
    await state.set_state(Flow.contact)
    if data.get("mode") == "admin":
        await show(target, "<b>Имя и телефон клиента</b>\nНапишите одним сообщением, например:\n<code>Мария +375 29 123-45-67</code>",
                   kb.ik([kb.nav("bk:back:date", "adm:menu")]))
        return
    row = repo.get_user(uid)
    if row and row["name"] and row["phone"]:
        await show(target, "<b>Как с вами связаться?</b>\nНажмите, если данные те же, или напишите новые имя и телефон.",
                   kb.saved_contact_kb(row["name"], row["phone"]))
        return
    await show(target, "<b>Почти готово!</b>\nОставьте имя и телефон - мастер свяжется, если что-то изменится.")
    msg = target.message if isinstance(target, CallbackQuery) else target
    await msg.answer("Нажмите кнопку ниже или напишите, например: <code>Анна +375 29 123-45-67</code>",
                     reply_markup=kb.contact_reply_kb())


async def render_confirm(target, state: FSMContext, cfg: Config, repo: Repo, uid: int) -> None:
    data = await state.get_data()
    _, _, bonus = repo.loyalty(uid)
    # скидку получает только одна будущая запись, а не все сразу
    already = any(b.discount for b in repo.user_bookings(uid) if b.id != data.get("booking_id"))
    await state.update_data(discount=cfg.loyalty_percent if bonus and not already else 0)
    await state.set_state(Flow.confirm)
    await show(target, texts.draft_card(cfg, await state.get_data()), kb.confirm_kb())


# ---------- входы в сценарий ----------

@router.callback_query(F.data == "menu:book")
async def book_start(cb: CallbackQuery, state: FSMContext, cfg: Config) -> None:
    await state.clear()
    await state.update_data(mode="new", wishes=[])
    await render_service(cb, state, cfg)
    await cb.answer()


@router.callback_query(F.data.startswith("quick:"))
async def quick_start(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    start = kb.unstamp(cb.data.split(":")[1])
    if start <= cfg.now():
        await cb.answer("Это окно уже прошло", show_alert=True)
        return
    repo.ensure_user(cb.from_user.id, cb.from_user.username)
    await state.clear()
    await state.update_data(mode="quick", start=start.isoformat(), day=start.date().isoformat(), wishes=[])
    await render_quick(cb, state, cfg, repo)
    await cb.answer()


@router.callback_query(F.data.startswith("my:move:"))
async def move_start(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    b = repo.get_booking(int(cb.data.split(":")[2]))
    if not b or b.user_id != cb.from_user.id or b.status != "active":
        await cb.answer("Запись уже неактуальна", show_alert=True)
        return
    await state.clear()
    await state.update_data(mode="move", booking_id=b.id, service_id=b.service_id, master_id=b.master_id)
    await render_date(cb, state, cfg, repo)
    await cb.answer()


@router.callback_query(F.data == "bk:cancel")
async def flow_cancel(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.clear()
    row = repo.get_user(cb.from_user.id)
    await show(cb, "Хорошо, отменили. Если что - мы здесь 💛",
               kb.main_menu(bool(row and row["subscribed"]), is_admin(cfg, repo, cb.from_user.id)))
    await cb.answer()


@router.callback_query(F.data.startswith("bk:back:"))
async def flow_back(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    step = cb.data.split(":")[2]
    data = await state.get_data()
    if not data:
        await cb.answer("Сессия устарела, начните заново", show_alert=True)
        return
    quick = data.get("mode") == "quick"
    if step == "svc":
        await (render_quick(cb, state, cfg, repo) if quick else render_service(cb, state, cfg))
    elif step == "master":
        await render_master(cb, state, cfg)
    elif step == "date":
        await render_date(cb, state, cfg, repo)
    elif step == "slot":
        await (render_quick(cb, state, cfg, repo) if quick else render_slots(cb, state, cfg, repo))
    elif step == "film":
        await render_film(cb, state, cfg)
    elif step == "wish":
        await render_wishes(cb, state, cfg)
    await cb.answer()


# ---------- шаги ----------

@router.callback_query(Flow.service, F.data.startswith("bk:svc:"))
async def pick_service(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    sid = cb.data.split(":")[2]
    await state.update_data(service_id=sid)
    data = await state.get_data()
    if data.get("mode") == "quick":
        start = datetime.fromisoformat(data["start"])
        free = [m for m in cfg.masters_for(sid) if repo.is_free(m.id, start, cfg.services[sid].duration)]
        if not free:
            await cb.answer("Эта услуга в окно уже не помещается", show_alert=True)
            return
        await state.update_data(master_id=free[0].id)
        await render_film(cb, state, cfg)
    else:
        await render_master(cb, state, cfg)
    await cb.answer()


@router.callback_query(Flow.master, F.data.startswith("bk:m:"))
async def pick_master(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    mid = cb.data.split(":")[2]
    await state.update_data(master_id=None if mid == "any" else mid)
    await render_date(cb, state, cfg, repo)
    await cb.answer()


@router.callback_query(Flow.date, F.data.startswith("cal:"))
async def pick_date(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.update_data(day=cb.data.split(":")[1])
    await render_slots(cb, state, cfg, repo)
    await cb.answer()


@router.callback_query(Flow.slot, F.data.startswith("slot:"))
async def pick_slot(cb: CallbackQuery, state: FSMContext, bot: Bot, cfg: Config, repo: Repo) -> None:
    start = kb.unstamp(cb.data.split(":")[1])
    data = await state.get_data()
    mode = data.get("mode")
    if mode in SLOT_ACTIONS:
        await SLOT_ACTIONS[mode](cb, state, bot, cfg, repo, start)
        return
    day = start.date()
    options = repo.slots(data["service_id"], data.get("master_id"), day, data.get("booking_id"))
    if start not in options:
        await cb.answer("Это время только что заняли, выберите другое", show_alert=True)
        await render_slots(cb, state, cfg, repo)
        return
    master_id = data.get("master_id") or options[start]
    if mode == "move":
        b = repo.reschedule(data["booking_id"], start, master_id)
        await state.clear()
        if not b:
            await show(cb, "Не получилось перенести, попробуйте другое время.", kb.back_to_menu())
        else:
            await show(cb, texts.booking_card(cfg, b, "🔁 Запись перенесена"), kb.back_to_menu())
            await new_booking_to_admins(bot, cfg, repo, b, "🔁 Перенос записи")
        await cb.answer()
        return
    await state.update_data(start=start.isoformat(), master_id=master_id)
    if mode == "admin":
        await render_contact(cb, state, cfg, repo, cb.from_user.id)
    else:
        await render_film(cb, state, cfg)
    await cb.answer()


@router.callback_query(Flow.film, F.data.startswith("film:"))
async def pick_film(cb: CallbackQuery, state: FSMContext, cfg: Config) -> None:
    fid = cb.data.split(":")[1]
    if fid == "custom":
        await state.set_state(Flow.film_custom)
        await show(cb, "Напишите фильм или сериал, который хотите посмотреть ✍️",
                   kb.ik([kb.nav("bk:back:film")]))
    else:
        await state.update_data(film=fid)
        await render_wishes(cb, state, cfg)
    await cb.answer()


@router.message(Flow.film_custom, F.text)
async def film_custom(message: Message, state: FSMContext, cfg: Config) -> None:
    await state.update_data(film=message.text.strip()[:60])
    await render_wishes(message, state, cfg)


@router.callback_query(Flow.wishes, F.data.startswith("wish:"))
async def pick_wish(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    wid = cb.data.split(":")[1]
    if wid == "done":
        await render_contact(cb, state, cfg, repo, cb.from_user.id)
        await cb.answer()
        return
    data = await state.get_data()
    chosen = list(data.get("wishes", []))
    chosen.remove(wid) if wid in chosen else chosen.append(wid)
    if wid == "coffee" and "tea" in chosen:
        chosen.remove("tea")
    if wid == "tea" and "coffee" in chosen:
        chosen.remove("coffee")
    await state.update_data(wishes=chosen)
    await cb.message.edit_reply_markup(reply_markup=kb.wishes_kb(cfg, chosen))
    await cb.answer()


PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{7,}\d")


def parse_contact(text: str, fallback_name: str = "") -> tuple[str, str] | None:
    m = PHONE_RE.search(text)
    if not m or len(re.sub(r"\D", "", m.group())) < 9:
        return None
    name = (text[:m.start()] + text[m.end():]).strip(" ,.;-\n") or fallback_name
    return name[:40], m.group().strip()


@router.callback_query(Flow.contact, F.data == "bk:saved")
async def use_saved(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    row = repo.get_user(cb.from_user.id)
    await state.update_data(name=row["name"], phone=row["phone"])
    await render_confirm(cb, state, cfg, repo, cb.from_user.id)
    await cb.answer()


@router.message(Flow.contact, F.contact)
async def got_contact(message: Message, state: FSMContext, cfg: Config, repo: Repo) -> None:
    c = message.contact
    phone = c.phone_number if c.phone_number.startswith("+") else f"+{c.phone_number}"
    await state.update_data(name=c.first_name or message.from_user.first_name, phone=phone)
    await message.answer("Принято ✨", reply_markup=ReplyKeyboardRemove())
    await render_confirm(message, state, cfg, repo, message.from_user.id)


@router.message(Flow.contact, F.text)
async def got_contact_text(message: Message, state: FSMContext, bot: Bot, cfg: Config, repo: Repo) -> None:
    data = await state.get_data()
    admin_mode = data.get("mode") == "admin"
    parsed = parse_contact(message.text, "" if admin_mode else message.from_user.first_name)
    if not parsed or not parsed[0]:
        await message.answer("Не вижу имени или телефона 🙈 Напишите так: <code>Анна +375 29 123-45-67</code>")
        return
    name, phone = parsed
    if admin_mode:
        if "manual" in SLOT_ACTIONS:
            await state.update_data(name=name, phone=phone)
            await SLOT_ACTIONS["manual"](message, state, bot, cfg, repo, None)
        return
    await state.update_data(name=name, phone=phone)
    await message.answer("Принято ✨", reply_markup=ReplyKeyboardRemove())
    await render_confirm(message, state, cfg, repo, message.from_user.id)


@router.callback_query(Flow.confirm, F.data == "bk:ok")
async def confirm(cb: CallbackQuery, state: FSMContext, bot: Bot, cfg: Config, repo: Repo) -> None:
    data = await state.get_data()
    uid = cb.from_user.id
    b = repo.create_booking(
        user_id=uid, client_name=data["name"], client_phone=data["phone"],
        service_id=data["service_id"], master_id=data["master_id"], start=datetime.fromisoformat(data["start"]),
        film=data.get("film"), wishes=data.get("wishes", []), discount=data.get("discount", 0),
    )
    if not b:
        await cb.answer("Ой, это время только что заняли. Выберите другое", show_alert=True)
        await render_slots(cb, state, cfg, repo)
        return
    await state.clear()
    repo.update_user(uid, name=data["name"], phone=data["phone"])
    pending = [h for h in cfg.reminders_hours if h not in b.reminders_sent]
    remind = ("Напомним за " + " и за ".join("день" if h == 24 else f"{h} ч" for h in pending) + ". ") if pending else ""
    tail = f"\n\n{remind}Перенести или отменить можно в «Мои записи» в два касания."
    await show(cb, texts.booking_card(cfg, b, "🎉 Вы записаны!") + tail,
               kb.ik([[kb.B(text="🗓 Мои записи", callback_data="menu:my"), kb.B(text="← В меню", callback_data="menu:main")]]))
    await new_booking_to_admins(bot, cfg, repo, b)
    await cb.answer("Готово!")
