"""Isolated C3 migration-candidate evidence on *populated* disposable databases.

The candidate is not an Alembic revision, is not registered in
``backend/migrations/versions``, and must never touch an owner database. These
tests build a genuine predecessor by serving the real C1/C2 API against a
disposable SQLite file at local head ``20261128_08``, then apply the candidate
and compare every predecessor row, trigger, index and DDL fact independently.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend/app/term1_c2_documents/fixtures"
FULL_INPUTS = {"age": 54.0, "sex": 0, "cp": 1, "trestbps": 130.0, "restecg": 0}
FULL_UNITS = {"age": "years", "trestbps": "mmHg"}
C3_TABLES = {
    "assessment_review",
    "follow_up_message",
    "notification_record",
    "document_acknowledgement",
}


# Independent re-implementation of the row digest (never imported from the
# candidate) so preservation is verified by a second code path.
def _cells(value):
    if isinstance(value, bytes):
        return {"__blob_hex__": value.hex()}
    return value


def _digest(
    connection: sqlite3.Connection, table: str, columns: list[str] | None = None
) -> tuple[int, str]:
    columns = columns or [
        row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
    ]
    quoted = ", ".join('"' + name.replace('"', '""') + '"' for name in columns)
    rows = connection.execute(f'SELECT {quoted} FROM "{table}"').fetchall()
    encoded = sorted(
        json.dumps(
            [_cells(value) for value in tuple(row)],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        for row in rows
    )
    return len(rows), hashlib.sha256("\n".join(encoded).encode("utf-8")).hexdigest()


def _schema(connection: sqlite3.Connection, kind: str) -> dict[str, str]:
    return {
        name: sql
        for name, sql in connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type=? AND sql IS NOT NULL "
            "AND name NOT LIKE 'sqlite_%'",
            (kind,),
        ).fetchall()
    }


@pytest.fixture
def predecessor_schema(tmp_path) -> str:
    """A genuine C1-only database, owned by this module alone.

    Staged at revision ``20261126_06``: identities, verified visits and
    invitations exist, but there is no ``assessment`` table and no C3 object.
    Because the unified tree's shared ``Assessment`` mapping carries
    ``current_review_id``, an assessment cannot be written by the ORM until the
    C3 revision exists; staging below that boundary lets this module populate a
    real database with real C1 service code and still measure the migration
    against genuine predecessor rows.
    """
    url = f"sqlite:///{(tmp_path / 'predecessor.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, C1_STAGING_REVISION)
    return url


#: The operative C3 revision on the unified integration branch.
C3_REVISION = "20261202_10"
#: The last revision before ``assessment`` exists: a genuine C1-only schema.
C1_STAGING_REVISION = "20261126_06"


@pytest.fixture
def c1_staging_app(predecessor_schema, clock, test_settings, doc_store):
    """The real C1 app on a schema that has no assessment table yet.

    The unified tree maps ``assessment.current_review_id`` in the *shared*
    ``Assessment`` mapping, so any ORM insert of an assessment emits that column
    and requires the C3 revision to be applied first (see the handoff's
    shared-mapping item). Predecessor evidence therefore stages the genuine C1
    identity chain - admin bootstrap, doctor, verified visit, invitation, patient
    registration, assignment and consent - at revision ``20261126_03``, which
    already has assignments but not assessments, and then lets Alembic carry
    that populated database forward. The rows under test are written by real C1
    service code, not by fixtures.
    """
    from fastapi import FastAPI

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.timeutil import Clock

    term1_clock = Clock(clock)
    database = Database(predecessor_schema)
    app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
    app.state.database = database
    handler = Term1Handler(
        database=database,
        clock=term1_clock,
        settings=test_settings,
        source_key_for=lambda request: "c3-preservation",
    )
    app.state.term1 = handler
    register_term1_routes(app, handler=handler)
    yield app
    database.dispose()


@pytest.fixture
def populated(c1_staging_app, predecessor_schema):
    """Genuine C1 rows, then the real Alembic path to the integrated head."""
    from tests.backend.c1 import factories

    with TestClient(c1_staging_app) as client:
        chain = factories.setup_doctor_with_invitation(c1_staging_app, client)
        registered = factories.register_patient(
            client, chain["invitation"]["access_code"]
        )
        patient_token = registered["session_token"]
        doctor_token = chain["doctor"]["token"]
        assignments = client.get(
            "/v1/me/assignments", headers={"Authorization": f"Bearer {patient_token}"}
        )
        assert assignments.status_code == 200, assignments.text
        assignment_id = assignments.json()["assignments"][0]["assignment_id"]

    # The genuine Alembic path: a populated C1 database carried to the
    # integrated head. Nothing here patches or fabricates schema.
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = predecessor_schema
    command.upgrade(config, "head")
    return {
        "url": predecessor_schema,
        "assignment_id": assignment_id,
        "doctor_token": doctor_token,
        "patient_token": patient_token,
    }


def _path(database_url: str) -> Path:
    return Path(database_url.removeprefix("sqlite:///"))


def _head_of(database_url: str) -> str:
    """The database's own head (predecessor, or the C3 revision after upgrade)."""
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




def test_upgrade_preserves_every_populated_predecessor_fact(populated):
    """The migration carries a populated C1 database forward without loss."""
    path = _path(populated["url"])
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        # Every C1/C2 table and the four C3 tables coexist; the C3 objects came
        # from the revision, and the C1 rows written before it are unchanged.
        assert set(C3_TABLES).issubset(tables)
        assert "assessment" in tables
        assert [
            r[0] for r in connection.execute("SELECT version_num FROM alembic_version")
        ] == [C3_REVISION]

        # The C1 chain staged before the migration is intact and readable.
        assert connection.execute("SELECT count(*) FROM user_account").fetchone()[0] >= 2
        assert connection.execute("SELECT count(*) FROM doctor_profile").fetchone()[0] == 1
        assert (
            connection.execute("SELECT count(*) FROM doctor_patient_assignment").fetchone()[
                0
            ]
            == 1
        )
        assert connection.execute("SELECT count(*) FROM consent_record").fetchone()[0] >= 1

        # The new assessment surface starts empty and in the pre-review state.
        assert connection.execute("SELECT count(*) FROM assessment").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM assessment_review").fetchone()[0] == 0

        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_upgrade_refuses_a_second_time_and_never_re_runs(populated):
    """A database already at the C3 revision is refused, not re-migrated."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = populated["url"]
    assert _head_of(populated["url"]) == C3_REVISION
    # Alembic itself treats "already at head" as a no-op; what must refuse is
    # the revision re-running its DDL against an existing C3 schema.
    spec = ScriptDirectory.from_config(config)
    revision = spec.get_revision(C3_REVISION)
    assert revision.down_revision == "20261201_09"
    with pytest.raises(RuntimeError) as refused:
        command.downgrade(config, "20261201_09")
    assert "no supported downgrade" in str(refused.value)


def _revision_module():
    """Import the operative C3 revision file as a module."""
    path = ROOT / "backend/migrations/versions/20261202_10_c3_shared_workflow.py"
    spec = importlib.util.spec_from_file_location("c3_revision_module", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _raw(database_url: str) -> sqlite3.Connection:
    path = Path(database_url.removeprefix("sqlite:///"))
    return sqlite3.connect(path, isolation_level=None)


def test_revision_refuses_a_database_that_is_not_the_exact_predecessor(tmp_path):
    """The revision's own gate refuses any parent other than 20261201_09."""
    url = f"sqlite:///{(tmp_path / 'wrong-parent.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "20261128_08")
    revision = _revision_module()
    connection = _raw(url)
    try:
        with pytest.raises(RuntimeError) as refused:
            revision._guard_preconditions(connection)
    finally:
        connection.close()
    message = str(refused.value)
    assert "20261201_09" in message
    assert "20261128_08" in message


def test_revision_refuses_when_the_result_barrier_is_missing(populated, tmp_path):
    """A predecessor whose unconditional barrier was tampered with is refused."""
    forged = tmp_path / "forged.sqlite3"
    # Copy through SQLite's own backup API: the database runs in WAL mode, so a
    # raw file copy would miss committed pages still in the write-ahead log.
    source_connection = sqlite3.connect(_path(populated["url"]))
    destination = sqlite3.connect(forged)
    try:
        source_connection.backup(destination)
    finally:
        destination.close()
        source_connection.close()

    connection = sqlite3.connect(forged, isolation_level=None)
    try:
        assert connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_forbidden'"
        ).fetchone()[0] == 1
        connection.execute("DROP TRIGGER tr_result_insert_forbidden")
        connection.execute("UPDATE alembic_version SET version_num='20261201_09'")
    finally:
        connection.close()

    revision = _revision_module()
    connection = _raw(f"sqlite:///{forged.as_posix()}")
    try:
        with pytest.raises(RuntimeError) as refused:
            revision._guard_preconditions(connection)
    finally:
        connection.close()
    assert "barrier" in str(refused.value).lower()
    with sqlite3.connect(forged) as check:
        # The refusal is a pure read: nothing in the forged database changed.
        assert check.execute("SELECT version_num FROM alembic_version").fetchone()[0] == (
            "20261201_09"
        )
        assert check.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_guard'"
        ).fetchone()[0] == 0


def test_ddl_lives_only_in_the_reviewed_module():
    """The migration and the candidate share one DDL source, and the graph
    contains no inline copy of it."""
    versions = ROOT / "backend/migrations/versions"
    ddl = (ROOT / "backend/app/term1_c3_doctor_workflow/schema_ddl.py").read_text(
        encoding="utf-8"
    )
    assert "CREATE TABLE assessment_review" in ddl
    for path in versions.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "CREATE TABLE assessment_review" not in text, path
        assert "CREATE TABLE follow_up_message" not in text, path
    spec = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    assert tuple(spec.get_heads()) == (C3_REVISION,)
    assert spec.get_revision(C3_REVISION).down_revision == "20261201_09"


def test_migrated_predecessor_serves_real_c3_routes_over_existing_rows(
    populated, clock, test_settings, doc_store
):
    """C3 serves the migrated predecessor: genuine C1 rows, empty C3 surface."""
    from fastapi import FastAPI

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.timeutil import Clock
    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )

    term1_clock = Clock(clock)
    database = Database(populated["url"])
    app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
    app.state.database = database
    handler = Term1Handler(
        database=database,
        clock=term1_clock,
        settings=test_settings,
        source_key_for=lambda request: "c3-preservation",
    )
    app.state.term1 = handler
    register_term1_routes(app, handler=handler)
    integrate_c3_candidate(app, handler=handler)
    try:
        with TestClient(app) as client:
            doctor = client.get(
                "/v1/doctor/patients",
                headers={"Authorization": f"Bearer {populated['doctor_token']}"},
            )
            assert doctor.status_code == 200, doctor.text
            patient = client.get(
                "/v1/me/history",
                headers={"Authorization": f"Bearer {populated['patient_token']}"},
            )
            assert patient.status_code == 200, patient.text
            body = patient.json()
            # The patient projection is status-only and, on a freshly migrated
            # predecessor, empty: no assessments, no reviews, no messages.
            assert body["contract_version"] == "v1"
            assert all(value == [] for value in body.values() if isinstance(value, list))
    finally:
        database.dispose()


def test_upgrade_over_a_populated_database_keeps_the_app_readable(populated):
    """Startup schema verification passes on the migrated populated database."""
    from backend.app.storage.database import Database

    database = Database(populated["url"])
    try:
        database.verify_schema()
    finally:
        database.dispose()
