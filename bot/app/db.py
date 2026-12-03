"""SQLite-хранилище: клиенты, записи, блокировки. Время хранится строкой ISO в часовом поясе салона."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import Config
from .slots import Interval, free_slots, initial_sent, loyalty_progress

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT, phone TEXT, username TEXT,
    subscribed INTEGER NOT NULL DEFAULT 1,
    visits INTEGER NOT NULL DEFAULT 0,
    demo_admin INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    client_name TEXT, client_phone TEXT,
    service_id TEXT NOT NULL, master_id TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',   -- active | cancelled | done | noshow
    film TEXT, wishes TEXT NOT NULL DEFAULT '[]',
    discount INTEGER NOT NULL DEFAULT 0,
    confirmed INTEGER NOT NULL DEFAULT 0,
    reminders_sent TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'bot',      -- bot | manual | seed
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bookings_master_start ON bookings(master_id, start);
CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_id TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, reason TEXT
);
"""

FMT = "%Y-%m-%dT%H:%M"


def ts(d: datetime) -> str:
    return d.strftime(FMT)


def pt(s: str) -> datetime:
    return datetime.strptime(s, FMT)


@dataclass
class Booking:
    id: int
    user_id: int | None
    client_name: str
    client_phone: str
    service_id: str
    master_id: str
    start: datetime
    end: datetime
    status: str
    film: str | None
    wishes: list[str]
    discount: int
    confirmed: bool
    reminders_sent: set[int]
    source: str

    @classmethod
    def from_row(cls, r: sqlite3.Row) -> "Booking":
        return cls(
            r["id"], r["user_id"], r["client_name"] or "", r["client_phone"] or "",
            r["service_id"], r["master_id"], pt(r["start"]), pt(r["end"]), r["status"],
            r["film"], json.loads(r["wishes"]), r["discount"], bool(r["confirmed"]),
            set(json.loads(r["reminders_sent"])), r["source"],
        )


class Repo:
    def __init__(self, cfg: Config, path: str | None = None):
        self.cfg = cfg
        path = path or cfg.db_path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- users ----------
    def get_user(self, uid: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()

    def ensure_user(self, uid: int, username: str | None = None, visits: int = 0) -> tuple[sqlite3.Row, bool]:
        row = self.get_user(uid)
        if row:
            return row, False
        self.conn.execute(
            "INSERT INTO users(id, username, visits, created) VALUES (?,?,?,?)",
            (uid, username, visits, ts(self.cfg.now())),
        )
        self.conn.commit()
        return self.get_user(uid), True

    def update_user(self, uid: int, **fields) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE users SET {cols} WHERE id=?", (*fields.values(), uid))
        self.conn.commit()

    def subscribers(self) -> list[int]:
        return [r["id"] for r in self.conn.execute("SELECT id FROM users WHERE subscribed=1")]

    def demo_admins(self) -> set[int]:
        return {r["id"] for r in self.conn.execute("SELECT id FROM users WHERE demo_admin=1")}

    def add_visit(self, uid: int) -> int:
        self.conn.execute("UPDATE users SET visits = visits + 1 WHERE id=?", (uid,))
        self.conn.commit()
        return self.get_user(uid)["visits"]

    def loyalty(self, uid: int) -> tuple[int, int, bool]:
        """(всего визитов, номер следующего в цикле, следующий со скидкой?)"""
        row = self.get_user(uid)
        visits = row["visits"] if row else 0
        n, bonus = loyalty_progress(visits, self.cfg.loyalty_every)
        return visits, n, bonus

    # ---------- занятость ----------
    def busy(self, master_id: str, day: date, exclude_booking: int | None = None) -> list[Interval]:
        lo, hi = ts(datetime.combine(day, datetime.min.time())), ts(datetime.combine(day + timedelta(days=1), datetime.min.time()))
        out: list[Interval] = []
        for r in self.conn.execute(
            "SELECT id, start, end FROM bookings WHERE master_id=? AND status IN ('active','done') AND start<? AND end>?",
            (master_id, hi, lo),
        ):
            if r["id"] != exclude_booking:
                out.append((pt(r["start"]), pt(r["end"])))
        for r in self.conn.execute(
            "SELECT start, end FROM blocks WHERE master_id=? AND start<? AND end>?", (master_id, hi, lo)
        ):
            out.append((pt(r["start"]), pt(r["end"])))
        return out

    def master_slots(self, master_id: str, day: date, duration: int, exclude_booking: int | None = None) -> list[datetime]:
        m = self.cfg.masters[master_id]
        return free_slots(
            day, m.hours_for(day.weekday()), duration, self.busy(master_id, day, exclude_booking),
            self.cfg.slot_step, self.cfg.now(), self.cfg.min_lead,
        )

    def slots(self, service_id: str, master_id: str | None, day: date, exclude_booking: int | None = None) -> dict[datetime, str]:
        """Свободные начала -> id мастера (для «любого мастера» берём первого свободного)."""
        duration = self.cfg.services[service_id].duration
        masters = [self.cfg.masters[master_id]] if master_id else self.cfg.masters_for(service_id)
        out: dict[datetime, str] = {}
        for m in masters:
            if service_id not in m.services:
                continue
            for s in self.master_slots(m.id, day, duration, exclude_booking):
                out.setdefault(s, m.id)
        return dict(sorted(out.items()))

    def is_free(self, master_id: str, start: datetime, duration: int, exclude_booking: int | None = None) -> bool:
        return start in self.master_slots(master_id, start.date(), duration, exclude_booking)

    # ---------- записи ----------
    def create_booking(
        self, *, user_id: int | None, client_name: str, client_phone: str, service_id: str, master_id: str,
        start: datetime, film: str | None = None, wishes: list[str] | None = None, discount: int = 0,
        source: str = "bot", check: bool = True,
    ) -> Booking | None:
        duration = self.cfg.services[service_id].duration
        if check and not self.is_free(master_id, start, duration):
            return None
        end = start + timedelta(minutes=duration)
        now = self.cfg.now()
        sent = initial_sent(start, now, self.cfg.reminders_hours)
        cur = self.conn.execute(
            "INSERT INTO bookings(user_id, client_name, client_phone, service_id, master_id, start, end, film, wishes,"
            " discount, reminders_sent, source, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, client_name, client_phone, service_id, master_id, ts(start), ts(end), film,
             json.dumps(wishes or [], ensure_ascii=False), discount, json.dumps(sorted(sent)), source, ts(now)),
        )
        self.conn.commit()
        return self.get_booking(cur.lastrowid)

    def get_booking(self, bid: int) -> Booking | None:
        r = self.conn.execute("SELECT * FROM bookings WHERE id=?", (bid,)).fetchone()
        return Booking.from_row(r) if r else None

    def user_bookings(self, uid: int, upcoming: bool = True) -> list[Booking]:
        if upcoming:
            q = "SELECT * FROM bookings WHERE user_id=? AND status='active' AND end>? ORDER BY start"
            return [Booking.from_row(r) for r in self.conn.execute(q, (uid, ts(self.cfg.now())))]
        q = "SELECT * FROM bookings WHERE user_id=? ORDER BY start DESC"
        return [Booking.from_row(r) for r in self.conn.execute(q, (uid,))]

    def nearest_booking(self, uid: int) -> Booking | None:
        items = self.user_bookings(uid)
        return items[0] if items else None

    def day_bookings(self, day: date) -> list[Booking]:
        lo, hi = ts(datetime.combine(day, datetime.min.time())), ts(datetime.combine(day + timedelta(days=1), datetime.min.time()))
        q = "SELECT * FROM bookings WHERE start>=? AND start<? AND status!='cancelled' ORDER BY start, master_id"
        return [Booking.from_row(r) for r in self.conn.execute(q, (lo, hi))]

    def cancel(self, bid: int) -> Booking | None:
        self.conn.execute("UPDATE bookings SET status='cancelled' WHERE id=? AND status='active'", (bid,))
        self.conn.commit()
        return self.get_booking(bid)

    def reschedule(self, bid: int, start: datetime, master_id: str | None = None) -> Booking | None:
        b = self.get_booking(bid)
        if not b or b.status != "active":
            return None
        master_id = master_id or b.master_id
        duration = self.cfg.services[b.service_id].duration
        if not self.is_free(master_id, start, duration, exclude_booking=bid):
            return None
        sent = initial_sent(start, self.cfg.now(), self.cfg.reminders_hours)
        self.conn.execute(
            "UPDATE bookings SET start=?, end=?, master_id=?, confirmed=0, reminders_sent=? WHERE id=?",
            (ts(start), ts(start + timedelta(minutes=duration)), master_id, json.dumps(sorted(sent)), bid),
        )
        self.conn.commit()
        return self.get_booking(bid)

    def set_status(self, bid: int, status: str) -> Booking | None:
        self.conn.execute("UPDATE bookings SET status=? WHERE id=?", (status, bid))
        self.conn.commit()
        return self.get_booking(bid)

    def confirm(self, bid: int) -> None:
        self.conn.execute("UPDATE bookings SET confirmed=1 WHERE id=?", (bid,))
        self.conn.commit()

    def mark_reminder(self, bid: int, offset: int) -> None:
        b = self.get_booking(bid)
        sent = sorted(b.reminders_sent | {offset})
        self.conn.execute("UPDATE bookings SET reminders_sent=? WHERE id=?", (json.dumps(sent), bid))
        self.conn.commit()

    def active_with_user(self) -> list[Booking]:
        q = "SELECT * FROM bookings WHERE status='active' AND user_id IS NOT NULL AND start>?"
        return [Booking.from_row(r) for r in self.conn.execute(q, (ts(self.cfg.now()),))]

    # ---------- блокировки ----------
    def add_block(self, master_id: str, start: datetime, end: datetime, reason: str = "") -> None:
        self.conn.execute("INSERT INTO blocks(master_id, start, end, reason) VALUES (?,?,?,?)",
                          (master_id, ts(start), ts(end), reason))
        self.conn.commit()

    def count_future(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM bookings WHERE start>?", (ts(self.cfg.now()),)).fetchone()[0]
