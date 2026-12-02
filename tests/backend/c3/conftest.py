"""Isolated C3 candidate fixtures.

The accepted C1+C2 provisioning fixtures are reused, but only through the
disposable C1+C2 database upgraded with the explicitly unassigned C3 candidate
migration. Nothing here registers C3 in the real application composition; the
candidate routes are mounted on a test-only app instance.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from .fixtures import MutableClock

# Reuse the real C1+C2 application/provisioning fixtures, but upgrade only the
# disposable C3 app database with the unassigned local candidate after 08.
pytest_plugins = ("tests.backend.c2.conftest", "tests.backend.c3.route_support")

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


@pytest.fixture
def c2_schema(c2_database_url) -> str:
    """Isolated predecessor head plus the explicitly unassigned C3 candidate."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = c2_database_url
    command.upgrade(config, "head")
    from backend.app.term1_c3_doctor_workflow.migration_candidate import (
        ACCEPTED_PREDECESSORS,
        upgrade_sqlite,
    )

    # Name the actual predecessor head: the pre-A1 head (20261128_08) or Arena
    # 1's linear successor (20261201_09) when this suite runs on a joined tree.
    predecessor = _migration_head(c2_database_url)
    assert predecessor in ACCEPTED_PREDECESSORS, predecessor
    upgrade_sqlite(c2_database_url, predecessor=predecessor)
    return c2_database_url


def _migration_head(database_url: str) -> str:
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            heads = MigrationContext.configure(connection).get_current_heads()
    finally:
        engine.dispose()
    assert len(heads) == 1, heads
    return str(heads[0])


@pytest.fixture
def c2_app(c2_app_factory):
    """C1+C2 app with C3 mounted only for isolated candidate route tests."""
    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )

    app = c2_app_factory()
    integrate_c3_candidate(app)
    return app


@pytest.fixture
def client(c2_app):
    """Test-only HTTP client bound to the C3-mounted candidate application.

    The repository-level ``client`` fixture serves the real composed app, which
    must not expose C3 routes yet, so this fixture overrides it here.
    """
    with TestClient(c2_app) as test_client:
        yield test_client
