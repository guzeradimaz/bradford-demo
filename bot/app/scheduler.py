"""Фоновая задача напоминаний: раз в 30 секунд проверяет записи и шлёт 24ч/2ч напоминания."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot

from . import keyboards as kb
from . import texts
from .config import Config
from .db import Repo
from .services import safe_send
from .slots import due_reminder

log = logging.getLogger(__name__)


async def tick(bot: Bot, cfg: Config, repo: Repo) -> int:
    sent = 0
    now = cfg.now()
    for b in repo.active_with_user():
        off = due_reminder(b.start, now, cfg.reminders_hours, b.reminders_sent)
        if off is None:
            continue
        repo.mark_reminder(b.id, off)  # сначала помечаем, чтобы не задублировать при ошибке сети
        if await safe_send(bot, b.user_id, texts.reminder(cfg, b, off), kb.reminder_kb(b.id)):
            sent += 1
    return sent


async def reminders_loop(bot: Bot, cfg: Config, repo: Repo, every: int = 30) -> None:
    while True:
        try:
            n = await tick(bot, cfg, repo)
            if n:
                log.info("reminders sent: %s", n)
        except Exception:  # noqa: BLE001 - цикл не должен умирать
            log.exception("reminder tick failed")
        await asyncio.sleep(every)
