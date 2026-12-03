import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import load_config  # noqa: E402
from app.db import Repo  # noqa: E402

# фиксированное «сейчас»: понедельник 7 декабря 2026, 09:00 по Минску
NOW = datetime(2026, 12, 7, 9, 0)


@pytest.fixture
def cfg(monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    c = load_config(env_file=tmp_path / "none.env")
    monkeypatch.setattr(type(c), "now", lambda self: NOW)
    return c


@pytest.fixture
def repo(cfg, tmp_path):
    return Repo(cfg, str(tmp_path / "t.db"))
