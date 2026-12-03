import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

from app import scheduler
from tests.conftest import NOW


def test_reminders_sent_once_each(repo, cfg, monkeypatch):
    start = NOW + timedelta(hours=30)
    b = repo.create_booking(user_id=7, client_name="Т", client_phone="+375291111111",
                            service_id="mani", master_id="anna", start=datetime(2026, 12, 8, 15, 0))
    assert b.start == start
    bot = AsyncMock()
    clock = {"now": NOW}
    monkeypatch.setattr(type(cfg), "now", lambda self: clock["now"])

    assert asyncio.run(scheduler.tick(bot, cfg, repo)) == 0          # за 30 ч - рано
    clock["now"] = start - timedelta(hours=23)
    assert asyncio.run(scheduler.tick(bot, cfg, repo)) == 1          # 24-часовое
    assert asyncio.run(scheduler.tick(bot, cfg, repo)) == 0          # не дублируем
    clock["now"] = start - timedelta(hours=1, minutes=50)
    assert asyncio.run(scheduler.tick(bot, cfg, repo)) == 1          # 2-часовое
    assert bot.send_message.await_count == 2
    repo.cancel(b.id)
    clock["now"] = start - timedelta(minutes=30)
    assert asyncio.run(scheduler.tick(bot, cfg, repo)) == 0          # отменённым не пишем
