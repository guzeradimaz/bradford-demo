"""Демо-наполнение: занятые слоты на 2 недели вперёд от сегодняшней даты.

Запускается при старте, если в будущем нет ни одной записи, - демо всегда выглядит «живым».
Ручной запуск: python -m app.seed
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from .config import load_config
from .db import Repo
from .slots import _t

DEMO_CLIENTS = ["Клиент (демо)", "Марина (демо)", "Ирина (демо)", "Катя (демо)", "Наталья (демо)", "Юлия (демо)"]


def seed(repo: Repo) -> int:
    cfg = repo.cfg
    ratio = float(cfg.demo.get("seed_busy_ratio", 0.45))
    today = cfg.now().date()
    now = cfg.now()
    films = [f["id"] for f in cfg.films if f["id"] not in ("custom",)]
    created = 0
    for d in range(cfg.booking_days):
        day = today + timedelta(days=d)
        rnd = random.Random(day.toordinal())  # одинаковая картинка при пересоздании за день
        for m in cfg.masters.values():
            hours = m.hours_for(day.weekday())
            if not hours:
                continue
            cur = datetime.combine(day, _t(hours[0]))
            end = datetime.combine(day, _t(hours[1]))
            while cur < end:
                sid = rnd.choice(m.services)
                dur = cfg.services[sid].duration
                if cur + timedelta(minutes=dur) <= end and rnd.random() < ratio:
                    b = repo.create_booking(
                        user_id=None, client_name=rnd.choice(DEMO_CLIENTS), client_phone="+375 29 000-00-00",
                        service_id=sid, master_id=m.id, start=cur, film=rnd.choice(films),
                        wishes=rnd.sample(["coffee", "tea", "quiet"], k=rnd.randint(0, 2)),
                        source="seed", check=False,
                    )
                    if cur < now:
                        repo.set_status(b.id, "done")
                    created += 1
                    cur += timedelta(minutes=dur)
                else:
                    cur += timedelta(minutes=cfg.slot_step * rnd.choice([1, 2, 3]))
    return created


def seed_if_empty(repo: Repo) -> int:
    return seed(repo) if repo.count_future() == 0 else 0


if __name__ == "__main__":
    r = Repo(load_config())
    print("seeded bookings:", seed_if_empty(r))
