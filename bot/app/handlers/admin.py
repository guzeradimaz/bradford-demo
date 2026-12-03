"""Админ-панель в том же боте: расписание дня, отметка визита, запись по телефону, закрыть время, рассылка окна."""
from __future__ import annotations

from datetime import datetime, timedelta

from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as kb
from .. import texts
from ..calendar import human_date
from ..config import Config
from ..db import Repo
from ..services import free_today_starts, is_admin, send_after_visit, show
from ..slots import _t
from ..states import Flow
from . import booking

router = Router(name="admin")


class AdminOnly(BaseMiddleware):
    """Пускает в роутер только админов (ADMIN_IDS или /demo_admin в демо-режиме)."""

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user and is_admin(data["cfg"], data["repo"], user.id):
            return await handler(event, data)
        if isinstance(event, CallbackQuery):
            await event.answer("Только для администратора", show_alert=True)
        elif isinstance(event, Message):
            await event.answer("Эта команда для администратора салона.")
        return None


router.message.middleware(AdminOnly())
router.callback_query.middleware(AdminOnly())


# ---------- меню и расписание ----------

@router.message(Command("admin"))
async def admin_cmd(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("<b>🛠 Админ-панель</b>\nЧто делаем?", reply_markup=kb.admin_menu())


@router.callback_query(F.data == "adm:menu")
async def admin_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show(cb, "<b>🛠 Админ-панель</b>\nЧто делаем?", kb.admin_menu())
    await cb.answer()


STATUS = {"active": "", "done": " ✅", "noshow": " ❌", "cancelled": " ✖"}


def day_text(cfg: Config, repo: Repo, offset: int) -> tuple[str, list]:
    day = cfg.now().date() + timedelta(days=offset)
    items = repo.day_bookings(day)
    lines = [f"<b>📅 {human_date(day, cfg.now().date()).capitalize()}</b>"]
    if not items:
        lines.append("\nЗаписей нет.")
    by_master: dict[str, list] = {}
    for b in items:
        by_master.setdefault(b.master_id, []).append(b)
    for mid, bs in by_master.items():
        lines.append(f"\n<b>{cfg.masters[mid].name}</b>")
        for b in bs:
            film = cfg.film_title(b.film)
            lines.append(f"{b.start:%H:%M}-{b.end:%H:%M} {cfg.services[b.service_id].name}{STATUS.get(b.status, '')}\n"
                         f"   {b.client_name} · 🎬 {film}")
    active = [b for b in items if b.status == "active"]
    if active:
        lines.append("\nОтметьте визит кнопками ниже:")
    return "\n".join(lines)[:4000], active[:20]


async def render_day(target, cfg: Config, repo: Repo, offset: int) -> None:
    text, active = day_text(cfg, repo, offset)
    await show(target, text, kb.day_kb(active, offset))


@router.message(Command("today"))
async def today_cmd(message: Message, cfg: Config, repo: Repo) -> None:
    await render_day(message, cfg, repo, 0)


@router.message(Command("tomorrow"))
async def tomorrow_cmd(message: Message, cfg: Config, repo: Repo) -> None:
    await render_day(message, cfg, repo, 1)


@router.callback_query(F.data.startswith("adm:day:"))
async def day_cb(cb: CallbackQuery, cfg: Config, repo: Repo) -> None:
    await render_day(cb, cfg, repo, int(cb.data.split(":")[2]))
    await cb.answer()


@router.callback_query(F.data.startswith("att:"))
async def attendance(cb: CallbackQuery, bot: Bot, cfg: Config, repo: Repo) -> None:
    _, kind, bid, offset = cb.data.split(":")
    b = repo.get_booking(int(bid))
    if not b or b.status != "active":
        await cb.answer("Уже отмечено")
        return
    if kind == "done":
        repo.set_status(b.id, "done")
        if b.user_id:
            repo.add_visit(b.user_id)
            await send_after_visit(bot, cfg, repo, b.user_id)
        await cb.answer("Отмечено: пришла. Клиенту ушла просьба об отзыве" if b.user_id else "Отмечено: пришла")
    else:
        repo.set_status(b.id, "noshow")
        await cb.answer("Отмечено: не пришла")
    await render_day(cb, cfg, repo, int(offset))


# ---------- запись по телефону ----------

@router.callback_query(F.data == "adm:add")
async def add_start(cb: CallbackQuery, state: FSMContext, cfg: Config) -> None:
    await state.clear()
    await state.update_data(mode="admin", wishes=[])
    await booking.render_service(cb, state, cfg)
    await cb.answer()


async def manual_save(message: Message, state: FSMContext, bot: Bot, cfg: Config, repo: Repo, _start) -> None:
    data = await state.get_data()
    b = repo.create_booking(
        user_id=None, client_name=data["name"], client_phone=data["phone"], service_id=data["service_id"],
        master_id=data["master_id"], start=datetime.fromisoformat(data["start"]), source="manual",
    )
    await state.clear()
    if not b:
        await message.answer("Это время уже занято, начните заново.", reply_markup=kb.admin_menu())
        return
    await message.answer(texts.admin_card(cfg, b, "➕ Запись добавлена"),
                         reply_markup=kb.ik([[kb.B(text="📅 Расписание дня", callback_data=f"adm:day:{(b.start.date() - cfg.now().date()).days}"),
                                              kb.B(text="← Админка", callback_data="adm:menu")]]))


booking.SLOT_ACTIONS["manual"] = manual_save


# ---------- закрыть время ----------

@router.callback_query(F.data == "adm:block")
async def block_start(cb: CallbackQuery, state: FSMContext, cfg: Config) -> None:
    await state.clear()
    await state.update_data(mode="block")
    await show(cb, "<b>⛔ Закрыть время</b>\nУ какого мастера?", kb.admin_masters_kb(cfg, "blk:m"))
    await cb.answer()


@router.callback_query(F.data.startswith("blk:m:"))
async def block_master(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.update_data(mode="block", master_id=cb.data.split(":")[2])
    await booking.render_date(cb, state, cfg, repo)
    await cb.answer()


async def block_slot(cb: CallbackQuery, state: FSMContext, bot: Bot, cfg: Config, repo: Repo, start: datetime) -> None:
    await state.update_data(start=start.isoformat())
    await state.set_state(Flow.block_dur)
    await show(cb, f"<b>Закрыть с {start:%H:%M}</b> ({human_date(start.date(), cfg.now().date())})\nНа сколько?",
               kb.block_duration_kb())
    await cb.answer()


booking.SLOT_ACTIONS["block"] = block_slot


@router.callback_query(Flow.block_dur, F.data.startswith("blk:"))
async def block_save(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    data = await state.get_data()
    start = datetime.fromisoformat(data["start"])
    m = cfg.masters[data["master_id"]]
    shift_end = datetime.combine(start.date(), _t(m.hours_for(start.weekday())[1]))
    val = cb.data.split(":")[1]
    end = shift_end if val == "end" else min(shift_end, start + timedelta(minutes=int(val)))
    # не наезжаем на существующие записи: режем до ближайшей занятости
    for b0, _ in sorted(repo.busy(m.id, start.date())):
        if start < b0 < end:
            end = b0
    repo.add_block(m.id, start, end, "закрыто админом")
    await state.clear()
    await show(cb, f"⛔ Закрыто: {m.name}, {human_date(start.date(), cfg.now().date())}, {start:%H:%M}-{end:%H:%M}.\n"
                   "Клиенты это время больше не видят.", kb.admin_menu())
    await cb.answer("Готово")


# ---------- рассылка свободного окна ----------

@router.callback_query(F.data == "adm:bcast")
async def bcast_start(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.clear()
    if not free_today_starts(cfg, repo):
        await show(cb, "Сегодня свободных окон уже нет 👌", kb.admin_menu())
        await cb.answer()
        return
    await state.update_data(mode="bcast", day=cfg.now().date().isoformat())
    await booking.render_slots(cb, state, cfg, repo)
    await cb.answer()


async def bcast_slot(cb: CallbackQuery, state: FSMContext, bot: Bot, cfg: Config, repo: Repo, start: datetime) -> None:
    await state.set_state(Flow.bcast_confirm)
    n = len(repo.subscribers())
    await show(cb, "<b>Так увидят подписчики:</b>\n\n" + texts.window_offer(cfg, start), kb.broadcast_confirm_kb(start, n))
    await cb.answer()


booking.SLOT_ACTIONS["bcast"] = bcast_slot


@router.callback_query(Flow.bcast_confirm, F.data.startswith("bc:send:"))
async def bcast_send(cb: CallbackQuery, state: FSMContext, bot: Bot, cfg: Config, repo: Repo) -> None:
    from ..services import broadcast_window

    start = kb.unstamp(cb.data.split(":")[2])
    await state.clear()
    await cb.answer("Отправляем…")
    n = await broadcast_window(bot, cfg, repo, start)
    await show(cb, f"📣 Окно {start:%H:%M} отправлено {n} подписчикам.", kb.admin_menu())
