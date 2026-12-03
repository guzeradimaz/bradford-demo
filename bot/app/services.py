"""Общая логика, которой пользуются несколько хендлеров: права, уведомления, рассылки, «после визита»."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from . import keyboards as kb
from . import texts
from .config import Config
from .db import Booking, Repo

log = logging.getLogger(__name__)


def is_admin(cfg: Config, repo: Repo, uid: int) -> bool:
    if uid in cfg.admin_ids:
        return True
    if cfg.demo_mode:
        row = repo.get_user(uid)
        return bool(row and row["demo_admin"])
    return False


def admin_targets(cfg: Config, repo: Repo) -> set[int]:
    return set(cfg.admin_ids) | (repo.demo_admins() if cfg.demo_mode else set())


async def safe_send(bot: Bot, chat_id: int, text: str, reply_markup=None) -> bool:
    for _ in range(2):
        try:
            await bot.send_message(chat_id, text, reply_markup=reply_markup)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            log.info("send to %s failed: %s", chat_id, e)
            return False
    return False


async def notify_admins(bot: Bot, cfg: Config, repo: Repo, text: str, reply_markup=None) -> None:
    for uid in admin_targets(cfg, repo):
        await safe_send(bot, uid, text, reply_markup)


async def show(target: CallbackQuery | Message, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """Редактирует сообщение под кнопкой (если это callback), иначе шлёт новое."""
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=reply_markup)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
        await target.message.answer(text, reply_markup=reply_markup)
    else:
        await target.answer(text, reply_markup=reply_markup)


def day_offset(cfg: Config, start: datetime) -> int:
    return (start.date() - cfg.now().date()).days


async def new_booking_to_admins(bot: Bot, cfg: Config, repo: Repo, b: Booking, title: str = "🆕 Новая запись") -> None:
    off = day_offset(cfg, b.start)
    markup = kb.ik([[kb.B(text="📅 Расписание этого дня", callback_data=f"adm:day:{off}")]])
    await notify_admins(bot, cfg, repo, texts.admin_card(cfg, b, title), markup)


async def broadcast_window(bot: Bot, cfg: Config, repo: Repo, start: datetime, exclude: int | None = None) -> int:
    sent = 0
    for uid in repo.subscribers():
        if uid == exclude:
            continue
        if await safe_send(bot, uid, texts.window_offer(cfg, start), kb.window_kb(start)):
            sent += 1
        await asyncio.sleep(0.05)  # ~20 сообщений/с - ниже лимитов Telegram
    return sent


async def send_after_visit(bot: Bot, cfg: Config, repo: Repo, uid: int) -> None:
    _, n, bonus = repo.loyalty(uid)
    await safe_send(bot, uid, texts.after_visit(cfg, n, bonus), kb.review_kb(cfg))


def free_today_starts(cfg: Config, repo: Repo) -> list[datetime]:
    """Начала окон сегодня, куда влезает хотя бы самая короткая услуга у кого-то из мастеров."""
    today = cfg.now().date()
    shortest = min(s.duration for s in cfg.services.values())
    out: set[datetime] = set()
    for m in cfg.masters.values():
        out.update(repo.master_slots(m.id, today, shortest))
    return sorted(out)
