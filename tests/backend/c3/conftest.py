from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from .fixtures import MutableClock

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def clock() -> MutableClock:
    return MutableClock()


@pytest.fixture
def c2_safe_scope_database(tmp_path) -> str:
    """Disposable test DB only: migrate the accepted existing chain through 08."""
    database_url = f"sqlite:///{(tmp_path / 'c2-safe-scope.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    return database_url
