"""Загрузка config.json и переменных окружения."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _load_dotenv(path: Path) -> None:
    """Мини-загрузчик .env без внешних зависимостей (не перезаписывает уже заданные переменные)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Service:
    id: str
    name: str
    duration: int  # минуты
    price: float


@dataclass
class Master:
    id: str
    name: str
    services: list[str]
    schedule: dict[str, list[str] | None]

    def hours_for(self, weekday: int) -> tuple[str, str] | None:
        day = self.schedule.get(WEEKDAYS[weekday])
        return (day[0], day[1]) if day else None


@dataclass
class Config:
    raw: dict
    salon: dict
    tz: ZoneInfo
    currency: str
    price_note: str
    booking_days: int
    slot_step: int
    min_lead: int
    services: dict[str, Service]
    masters: dict[str, Master]
    films: list[dict]
    wishes: list[dict]
    reminders_hours: list[int]
    loyalty_every: int
    loyalty_percent: int
    reviews: dict
    demo: dict
    # окружение
    token: str = ""
    admin_ids: set[int] = field(default_factory=set)
    demo_mode: bool = False
    db_path: str = "data/bradford.db"

    def now(self) -> datetime:
        """Текущее время в Минске без tzinfo (в БД всё хранится в локальном времени салона)."""
        return datetime.now(self.tz).replace(tzinfo=None, second=0, microsecond=0)

    def masters_for(self, service_id: str) -> list[Master]:
        return [m for m in self.masters.values() if service_id in m.services]

    def film_title(self, film: str | None) -> str:
        if not film:
            return "-"
        for f in self.films:
            if f["id"] == film:
                return f["title"]
        return film  # свой вариант - свободный текст

    def wish_titles(self, ids: list[str]) -> str:
        names = {w["id"]: w["title"] for w in self.wishes}
        return ", ".join(names.get(i, i) for i in ids) if ids else "-"


def load_config(path: str | Path | None = None, env_file: str | Path | None = None) -> Config:
    _load_dotenv(Path(env_file) if env_file else BASE_DIR / ".env")
    path = Path(path or os.getenv("CONFIG_PATH") or BASE_DIR / "config.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    services = {s["id"]: Service(s["id"], s["name"], int(s["duration"]), s["price"]) for s in data["services"]}
    masters = {m["id"]: Master(m["id"], m["name"], m["services"], m["schedule"]) for m in data["masters"]}
    for m in masters.values():
        unknown = set(m.services) - set(services)
        if unknown:
            raise ValueError(f"config.json: мастер {m.id} ссылается на неизвестные услуги {unknown}")
    admin_ids = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
    return Config(
        raw=data,
        salon=data["salon"],
        tz=ZoneInfo(data.get("timezone", "Europe/Minsk")),
        currency=data.get("currency", "BYN"),
        price_note=data.get("price_note", ""),
        booking_days=int(data.get("booking_days", 14)),
        slot_step=int(data.get("slot_step_min", 30)),
        min_lead=int(data.get("min_lead_min", 30)),
        services=services,
        masters=masters,
        films=data["films"],
        wishes=data["wishes"],
        reminders_hours=sorted((int(h) for h in data.get("reminders_hours", [24, 2])), reverse=True),
        loyalty_every=int(data["loyalty"]["every"]),
        loyalty_percent=int(data["loyalty"]["discount_percent"]),
        reviews=data["reviews"],
        demo=data.get("demo", {}),
        token=os.getenv("BOT_TOKEN", ""),
        admin_ids=admin_ids,
        demo_mode=os.getenv("DEMO_MODE", "0") == "1",
        db_path=os.getenv("DB_PATH", str(BASE_DIR / "data" / "bradford.db")),
    )
