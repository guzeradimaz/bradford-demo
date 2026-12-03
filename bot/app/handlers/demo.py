"""Демо-команды для показа владельцу. Работают только при DEMO_MODE=1."""
from __future__ import annotations

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message

from .. import keyboards as kb
from .. import texts
from ..config import Config
from ..db import Repo
from ..services import send_after_visit

router = Router(name="demo")

HELP = (
    "<b>Демо-команды</b>\n"
    "/demo_admin - включить/выключить режим админа для себя\n"
    "/demo_remind - прислать напоминание по ближайшей записи прямо сейчас\n"
    "/demo_after - «визит состоялся»: просьба об отзыве + счётчик лояльности\n"
    "/demo_reset - удалить свои записи и вернуть счётчик визитов\n"
    "/today, /tomorrow, /admin - админка (после /demo_admin)"
)


async def _guard(message: Message, cfg: Config, repo: Repo) -> bool:
    if not cfg.demo_mode:
        await message.answer("Демо-команды выключены (DEMO_MODE=0).")
        return False
    visits = int(cfg.demo.get("seed_user_visits", 0))
    repo.ensure_user(message.from_user.id, message.from_user.username, visits=visits)
    return True


@router.message(Command("demo"))
async def demo_help(message: Message, cfg: Config, repo: Repo) -> None:
    if await _guard(message, cfg, repo):
        await message.answer(HELP)


@router.message(Command("demo_admin"))
async def demo_admin(message: Message, cfg: Config, repo: Repo) -> None:
    if not await _guard(message, cfg, repo):
        return
    row = repo.get_user(message.from_user.id)
    new = 0 if row["demo_admin"] else 1
    repo.update_user(message.from_user.id, demo_admin=new)
    if new:
        await message.answer("🛠 Режим администратора включён. Новые записи будут приходить сюда же.",
                             reply_markup=kb.admin_menu())
    else:
        await message.answer("Режим администратора выключен, вы снова обычный клиент.")


@router.message(Command("demo_remind"))
async def demo_remind(message: Message, cfg: Config, repo: Repo) -> None:
    if not await _guard(message, cfg, repo):
        return
    b = repo.nearest_booking(message.from_user.id)
    if not b:
        await message.answer("Сначала запишитесь - напоминание придёт по ближайшей записи.", reply_markup=kb.back_to_menu())
        return
    hours = 24 if (b.start - cfg.now()).total_seconds() >= 12 * 3600 else 2
    await message.answer(texts.reminder(cfg, b, hours), reply_markup=kb.reminder_kb(b.id))


@router.message(Command("demo_after"))
async def demo_after(message: Message, bot: Bot, cfg: Config, repo: Repo) -> None:
    if not await _guard(message, cfg, repo):
        return
    uid = message.from_user.id
    b = repo.nearest_booking(uid)
    if b:
        repo.set_status(b.id, "done")
    repo.add_visit(uid)
    await send_after_visit(bot, cfg, repo, uid)


@router.message(Command("demo_reset"))
async def demo_reset(message: Message, cfg: Config, repo: Repo) -> None:
    if not await _guard(message, cfg, repo):
        return
    uid = message.from_user.id
    repo.conn.execute("DELETE FROM bookings WHERE user_id=?", (uid,))
    repo.conn.commit()
    repo.update_user(uid, visits=int(cfg.demo.get("seed_user_visits", 0)))
    await message.answer("Сброшено: ваши записи удалены, счётчик визитов вернули к демо-значению.",
                         reply_markup=kb.back_to_menu())
