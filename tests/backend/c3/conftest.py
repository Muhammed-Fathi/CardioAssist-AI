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

# Reuse the real C1+C2 application/provisioning fixtures and this package's own
# route helpers. They are re-exported explicitly rather than via
# ``pytest_plugins``: pytest only permits ``pytest_plugins`` in the rootdir
# conftest, and declaring it here breaks whole-tree collection
# (``pytest tests/backend``). Re-exporting the fixture objects keeps the exact
# same fixture graph while remaining collectable from any rootdir.
from tests.backend.c1.conftest import test_settings  # noqa: F401
from tests.backend.c2.conftest import c2_app_factory as _c2_app_factory
from tests.backend.c2.conftest import c2_database_url as _c2_database_url
from tests.backend.c2.conftest import (  # noqa: F401
    c2_schema,
    doc_store,
    document_service,
    manifest,
    ocr_worker,
    patient,
)
from tests.backend.c3.route_support import (  # noqa: F401
    prepared,
    reviewable,
)

c2_app_factory = _c2_app_factory
c2_database_url = _c2_database_url

from .fixtures import MutableClock

ROOT = Path(__file__).resolve().parents[3]
#: The operative C3 Alembic revision on the unified integration branch.
C3_REVISION = "20261202_10"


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
def c3_schema(c2_database_url) -> str:
    """Isolated predecessor head plus the C3 delta (revision or candidate)."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = c2_database_url
    command.upgrade(config, "head")
    from backend.app.term1_c3_doctor_workflow.migration_candidate import (
        ACCEPTED_PREDECESSORS,
        upgrade_sqlite,
    )

    # Name the actual predecessor head. On the unified integration branch the
    # C3 delta IS an Alembic revision (20261202_10), so ``head`` already carries
    # the C3 schema and no out-of-tree candidate step is needed - applying it
    # twice would be a (correctly) refused double migration.
    head = _migration_head(c2_database_url)
    if head == C3_REVISION:
        return c2_database_url
    assert head in ACCEPTED_PREDECESSORS, head
    upgrade_sqlite(c2_database_url, predecessor=head)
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
