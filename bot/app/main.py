"""Точка входа. `python -m app.main` - запуск, `python -m app.main --check` - сухая проверка без токена."""
from __future__ import annotations

import asyncio
import logging
import sys
import tempfile

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from .config import Config, load_config
from .db import Repo
from .handlers import admin, booking, client, demo
from .seed import seed_if_empty

log = logging.getLogger("bradford")


def build_dispatcher(cfg: Config, repo: Repo) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp["cfg"] = cfg
    dp["repo"] = repo
    # порядок важен: демо и админка раньше общих клиентских обработчиков
    dp.include_routers(demo.router, admin.router, booking.router, client.router)
    return dp


async def set_commands(bot: Bot, cfg: Config) -> None:
    cmds = [
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="my", description="Мои записи"),
    ]
    if cfg.demo_mode:
        cmds += [
            BotCommand(command="demo", description="Демо-команды"),
            BotCommand(command="demo_admin", description="Режим админа вкл/выкл"),
            BotCommand(command="demo_remind", description="Напоминание сейчас"),
            BotCommand(command="demo_after", description="Визит состоялся"),
            BotCommand(command="today", description="Админ: сегодня"),
        ]
    await bot.set_my_commands(cmds)


def check() -> int:
    """Импорт всех модулей, конфиг, БД во временной папке, сид, расчёт слотов, сборка диспетчера."""
    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(cfg, f"{tmp}/check.db")
        n = seed_if_empty(repo)
        build_dispatcher(cfg, repo)
        today = cfg.now().date()
        free = sum(len(repo.slots(s, None, today)) for s in cfg.services)
        print(f"OK: services={len(cfg.services)} masters={len(cfg.masters)} seeded={n} "
              f"free_starts_today={free} demo_mode={cfg.demo_mode} token={'set' if cfg.token else 'missing'}")
    return 0


async def run() -> None:
    from .scheduler import reminders_loop

    cfg = load_config()
    if not cfg.token:
        sys.exit("BOT_TOKEN не задан. Скопируйте .env.example в .env и вставьте токен от @BotFather.")
    repo = Repo(cfg)
    n = seed_if_empty(repo) if cfg.demo_mode else 0
    if n:
        log.info("demo seed: %s bookings", n)
    bot = Bot(cfg.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(cfg, repo)
    await set_commands(bot, cfg)
    task = asyncio.create_task(reminders_loop(bot, cfg, repo))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        task.cancel()
        await bot.session.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if "--check" in sys.argv:
        sys.exit(check())
    asyncio.run(run())


if __name__ == "__main__":
    main()
