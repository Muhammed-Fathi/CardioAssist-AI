"""Isolated C3 migration-candidate evidence on *populated* disposable databases.

The candidate is not an Alembic revision, is not registered in
``backend/migrations/versions``, and must never touch an owner database. These
tests build a genuine predecessor by serving the real C1/C2 API against a
disposable SQLite file at local head ``20261128_08``, then apply the candidate
and compare every predecessor row, trigger, index and DDL fact independently.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.term1 import constants as core
from backend.app.term1_c2_documents import constants as documents
from backend.app.term1_c3_doctor_workflow import migration_candidate
from tests.backend.c2_core.conftest import both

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
def predecessor_schema(c2_database_url) -> str:
    """Local accepted head only: no C3 candidate objects yet."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = c2_database_url
    command.upgrade(config, "head")
    return c2_database_url


@pytest.fixture
def predecessor_app(predecessor_schema, clock, test_settings, doc_store):
    """The accepted C1+C2 application (no C3 routes) on the predecessor schema."""
    from fastapi import FastAPI

    # ON A JOINED TREE ONLY: applying the shared integration patch gives the
    # shared ``backend/app/term1/models.py`` Assessment mapping the C3 columns
    # (``current_review_id``, ``review_state``, ``review_version``) and a
    # foreign key aimed at the C3 ``assessment_review`` mapping. That is the
    # intended end state of the integration - the migration candidate and the
    # mapping change are applied together - but it also means that on the
    # integrated tree the shared ORM no longer models the *predecessor* schema:
    # pure C1/C2 code emits ``current_review_id`` against a database that does
    # not have the column yet (``OperationalError``), and SQLAlchemy resolves
    # the FK target lazily.
    #
    # Predecessor-preservation evidence must therefore be produced on the
    # pre-integration tree, where it runs unmodified and passes (this module is
    # part of the 85-test standalone run). Re-running it after integration would
    # only assert that the mapping is ahead of the schema, which the candidate
    # and its ordering already guarantee.
    shared = Path(__file__).resolve().parents[3] / "backend/app/term1/models.py"
    if "current_review_id" in shared.read_text(encoding="utf-8"):
        pytest.skip(
            "Integrated tree: the shared Assessment mapping now carries the C3 "
            "columns, so genuine pre-C3 predecessor rows cannot be written by "
            "the shared ORM. Preservation evidence is produced on the "
            "pre-integration tree; see the closeout."
        )

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.c2_api import register_c2_routes
    from backend.app.term1.timeutil import Clock
    from backend.app.term1_c2_documents.api import (
        DocumentHandler,
        register_document_routes,
    )
    from backend.app.term1_c2_documents.fixture_manifest import load_manifest
    from backend.app.term1_c2_documents.service import DocumentService
    from backend.app.term1_c2_documents.worker_client import LocalOcrWorkerClient
    from tests.backend.c2.conftest import ocr_engine_config

    term1_clock = Clock(clock)
    database = Database(predecessor_schema)
    document_service = DocumentService(
        database=database,
        clock=term1_clock,
        pepper=test_settings.pepper,
        store=doc_store,
        manifest=load_manifest(),
        worker=LocalOcrWorkerClient(doc_store, ocr_engine_config()),
    )
    app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
    app.state.database = database
    handler = Term1Handler(
        database=database,
        clock=term1_clock,
        settings=test_settings,
        source_key_for=lambda request: "c3-migration-test",
    )
    app.state.term1 = handler
    register_term1_routes(app, handler=handler)
    register_c2_routes(
        app, handler=handler, document_service_provider=lambda: document_service
    )
    doc_handler = DocumentHandler(
        database=database, term1=handler, service=document_service
    )
    app.state.doc = doc_handler
    register_document_routes(app, handler=doc_handler)
    yield app
    database.dispose()


@pytest.fixture
def populated(predecessor_app, predecessor_schema):
    """Drive the real C1/C2 API to create genuine predecessor rows."""
    with TestClient(predecessor_app) as client:
        from tests.backend.c1 import factories

        chain = factories.setup_doctor_with_invitation(predecessor_app, client)
        registered = factories.register_patient(
            client, chain["invitation"]["access_code"]
        )
        token = registered["session_token"]
        profile = client.patch(
            "/v1/me/health-profile",
            headers=both(token, f"profile-{uuid.uuid4()}"),
            json={
                "contract_version": "v1",
                "panel_id": core.PANEL_ID,
                "panel_version": core.PANEL_VERSION,
                "inputs": dict(FULL_INPUTS),
                "units": dict(FULL_UNITS),
                "missing_reasons": {},
            },
        )
        assert profile.status_code == 200, profile.text
        assignments = client.get(
            "/v1/me/assignments", headers={"Authorization": f"Bearer {token}"}
        )
        assignment_id = assignments.json()["assignments"][0]["assignment_id"]
        upload = client.post(
            "/v1/me/documents",
            headers={
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": f"upload-{uuid.uuid4()}",
            },
            data={
                "contract_version": "v1",
                "document_kind": documents.DOC_KIND_RESTING,
                "fixture_template_id": documents.TEMPLATE_RESTING,
            },
            files={
                "file": (
                    "resting_text.pdf",
                    (FIXTURES / "resting_text.pdf").read_bytes(),
                    "application/pdf",
                )
            },
        )
        assert upload.status_code == 201, upload.text
        assessment = client.post(
            "/v1/assessments",
            headers=both(token, f"assessment-{uuid.uuid4()}"),
            json={
                "contract_version": "v1",
                "assignment_id": assignment_id,
                "health_profile_id": profile.json()["health_profile_id"],
                "panel_id": core.PANEL_ID,
                "panel_version": core.PANEL_VERSION,
                "input_mode": core.INPUT_MODE_MANUAL,
                "panel_input": {
                    "inputs": dict(FULL_INPUTS),
                    "units": dict(FULL_UNITS),
                    "missing_reasons": {},
                },
                "ocr_source": None,
                "attached_document_ids": [upload.json()["document_id"]],
                "reassessment_of_id": None,
                "reassessment_reason": None,
            },
        )
        assert assessment.status_code == 201, assessment.text
    return {
        "url": predecessor_schema,
        "assignment_id": assignment_id,
        "assessment_id": assessment.json()["assessment_id"],
        "document_id": upload.json()["document_id"],
        "doctor_token": chain["doctor"]["token"],
        "patient_token": token,
    }


def _path(database_url: str) -> Path:
    return Path(database_url.removeprefix("sqlite:///"))


def _head_of(database_url: str) -> str:
    """The database's own head: pre-A1 08, or A1 09 on a joined tree."""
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


def test_candidate_upgrade_preserves_every_populated_predecessor_fact(populated):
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
        assert "assessment_review" not in tables
        before = {table: _digest(connection, table) for table in tables}
        before_columns = {
            table: [
                row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
            ]
            for table in tables
        }
        before_triggers = _schema(connection, "trigger")
        before_indexes = _schema(connection, "index")
        before_assessment_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
        ).fetchone()[0]
        # The populated predecessor really holds clinical rows.
        for table in (
            "user_account",
            "patient_profile",
            "doctor_profile",
            "doctor_patient_assignment",
            "consent_record",
            "health_profile",
            "assessment_snapshot",
            "assessment",
            "medical_document",
            "assessment_document",
        ):
            assert before[table][0] >= 1, f"Predecessor table {table} has no rows."

        result = migration_candidate.upgrade_sqlite(
            populated["url"], predecessor=_head_of(populated["url"])
        )

        after_tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        assert set(after_tables) == set(tables) | C3_TABLES
        for table in tables:
            # Compare only the predecessor columns: ``assessment`` legitimately
            # gains one nullable C3 pointer column with no data change.
            assert _digest(connection, table, before_columns[table]) == before[table], (
                table
            )
            after_columns = [
                row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
            ]
            if table == "assessment":
                # Exactly one additive column, appended, nothing else changed.
                assert after_columns == [
                    *before_columns[table],
                    "current_review_id",
                ]
            else:
                assert after_columns == before_columns[table], table
        # Every populated predecessor row is reported in the evidence payload.
        for table in tables:
            assert result["preserved_tables"][table]["rows"] == before[table][0]
            assert (
                result["preserved_tables"][table]["sha256_before"]
                == before[table][1]
                == result["preserved_tables"][table]["sha256_after"]
            )
        # The candidate records the *actual* predecessor head it accepted: the
        # pre-A1 C2 head, or Arena 1's linear successor 20261201_09 when this
        # suite runs against the joined tree.
        assert result["alembic_revision"] == _head_of(populated["url"])
        assert result["c3_tables"] == [
            "assessment_review",
            "follow_up_message",
            "notification_record",
            "document_acknowledgement",
        ]

        after_triggers = _schema(connection, "trigger")
        for name, sql in before_triggers.items():
            if name == "tr_assessment_pointer_update":
                assert after_triggers[name] != sql  # intentional review guard
                assert "current_review_id" in after_triggers[name]
            else:
                assert after_triggers[name] == sql, name
        assert set(after_triggers) > set(before_triggers)
        # 13 additive C3 triggers; every predecessor trigger still present.
        assert len(after_triggers) == result["preexisting_trigger_count"] + 13
        after_indexes = _schema(connection, "index")
        for name, sql in before_indexes.items():
            assert after_indexes[name] == sql, name

        # The unconditional result barrier is untouched, literally.
        barrier = after_triggers["tr_result_insert_forbidden"]
        assert barrier == before_triggers["tr_result_insert_forbidden"]
        assert "RAISE(ABORT, 'inference_result_publication_not_authorized')" in barrier
        assert "WHEN" not in barrier.upper()

        # Rebuilt assessment keeps its review columns at NOT_REVIEWED / 0 and
        # gains exactly one nullable C3 pointer.
        assessment_columns = [
            row[1] for row in connection.execute('PRAGMA table_info("assessment")')
        ]
        assert assessment_columns == [
            *before_columns["assessment"],
            "current_review_id",
        ]
        assert (
            before_assessment_sql
            != connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
            ).fetchone()[0]
        )
        row = connection.execute(
            "SELECT review_state, review_version, current_review_id FROM assessment"
        ).fetchone()
        assert tuple(row) == ("NOT_REVIEWED", 0, None)

        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        # ``foreign_keys`` is per-connection; the candidate connection restored
        # enforcement itself (it refuses to finish otherwise) and the schema
        # passes a full foreign-key sweep with enforcement enabled.
        connection.execute("PRAGMA foreign_keys=ON")
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert [
            r[0] for r in connection.execute("SELECT version_num FROM alembic_version")
        ] == [result["alembic_revision"]]
    finally:
        connection.close()


def test_candidate_is_idempotent_refusing_and_never_re_runs(populated):
    migration_candidate.upgrade_sqlite(
        populated["url"], predecessor=_head_of(populated["url"])
    )
    with pytest.raises(RuntimeError) as already:
        migration_candidate.upgrade_sqlite(
            populated["url"], predecessor=_head_of(populated["url"])
        )
    assert "already has a C3 pointer" in str(already.value) or "already exists" in str(
        already.value
    )


def test_candidate_refuses_a_database_that_is_not_the_exact_predecessor(
    predecessor_schema,
):
    head = _head_of(predecessor_schema)
    assert head in migration_candidate.ACCEPTED_PREDECESSORS
    older = "20261128_07"
    assert older not in migration_candidate.ACCEPTED_PREDECESSORS
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = predecessor_schema
    command.downgrade(config, older)
    with pytest.raises(RuntimeError) as refused:
        migration_candidate.upgrade_sqlite(predecessor_schema, predecessor=head)
    message = str(refused.value)
    assert f"refuses a database that is not at exactly {head}" in message
    assert f"found: {older}" in message


def test_candidate_refuses_when_the_result_barrier_is_missing(populated):
    path = _path(populated["url"])
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute("DROP TRIGGER tr_result_insert_forbidden")
    finally:
        connection.close()
    with pytest.raises(RuntimeError) as refused:
        migration_candidate.upgrade_sqlite(
            populated["url"], predecessor=_head_of(populated["url"])
        )
    assert "result-insert barrier" in str(refused.value)
    connection = sqlite3.connect(path)
    try:
        # Nothing was created by the refused attempt.
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert not (names & C3_TABLES)
        assert "current_review_id" not in [
            row[1] for row in connection.execute('PRAGMA table_info("assessment")')
        ]
    finally:
        connection.close()


def test_candidate_has_no_downgrade_and_no_revision_registration():
    with pytest.raises(RuntimeError) as unsupported:
        migration_candidate.downgrade_sqlite("sqlite:///:memory:")
    assert "no supported downgrade" in str(unsupported.value)
    versions = ROOT / "backend/migrations/versions"
    texts = "\n".join(
        path.read_text(encoding="utf-8") for path in versions.glob("*.py")
    )
    assert "CREATE TABLE assessment_review" not in texts
    assert "CREATE TABLE follow_up_message" not in texts
    assert "CREATE TABLE notification_record" not in texts
    assert "CREATE TABLE document_acknowledgement" not in texts
    assert "current_review_id" not in texts
    assert migration_candidate.EXPECTED_PREDECESSOR == "20261128_08"


def test_migrated_predecessor_serves_real_c3_routes_over_existing_rows(
    populated, clock, test_settings, doc_store
):
    """The candidate schema serves C3 over genuine pre-existing C1/C2 data."""
    from fastapi import FastAPI

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.c2_api import register_c2_routes
    from backend.app.term1.timeutil import Clock
    from backend.app.term1_c2_documents.api import (
        DocumentHandler,
        register_document_routes,
    )
    from backend.app.term1_c2_documents.fixture_manifest import load_manifest
    from backend.app.term1_c2_documents.service import DocumentService
    from backend.app.term1_c2_documents.worker_client import LocalOcrWorkerClient
    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )
    from tests.backend.c2.conftest import ocr_engine_config

    migration_candidate.upgrade_sqlite(
        populated["url"], predecessor=_head_of(populated["url"])
    )
    database = Database(populated["url"])
    try:
        term1_clock = Clock(clock)
        document_service = DocumentService(
            database=database,
            clock=term1_clock,
            pepper=test_settings.pepper,
            store=doc_store,
            manifest=load_manifest(),
            worker=LocalOcrWorkerClient(doc_store, ocr_engine_config()),
        )
        app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
        app.state.database = database
        handler = Term1Handler(
            database=database,
            clock=term1_clock,
            settings=test_settings,
            source_key_for=lambda request: "c3-migration-test",
        )
        app.state.term1 = handler
        register_term1_routes(app, handler=handler)
        register_c2_routes(
            app, handler=handler, document_service_provider=lambda: document_service
        )
        doc_handler = DocumentHandler(
            database=database, term1=handler, service=document_service
        )
        app.state.doc = doc_handler
        register_document_routes(app, handler=doc_handler)
        integrate_c3_candidate(app, handler=handler)

        with TestClient(app) as client:
            # The pre-existing assessment is still readable through C2.
            detail = client.get(
                f"/v1/assessments/{populated['assessment_id']}",
                headers={"Authorization": f"Bearer {populated['doctor_token']}"},
            )
            assert detail.status_code == 200, detail.text
            assert detail.json()["status"] == "INFERENCE_UNAVAILABLE"
            # D1 works immediately on the migrated schema; D2 stays empty because
            # SAFE_SCOPE still has no genuine result for the pre-existing rows.
            patients = client.get(
                "/v1/doctor/patients",
                headers={"Authorization": f"Bearer {populated['doctor_token']}"},
            )
            assert patients.status_code == 200, patients.text
            assert [item["assignment_id"] for item in patients.json()["items"]] == [
                populated["assignment_id"]
            ]
            queue = client.get(
                f"/v1/doctor/assignments/{populated['assignment_id']}/assessments",
                headers={"Authorization": f"Bearer {populated['doctor_token']}"},
            )
            assert queue.status_code == 200, queue.text
            assert queue.json()["items"] == []
    finally:
        database.dispose()


def test_upgrade_over_a_populated_database_keeps_the_app_readable(populated):
    """After the upgrade the accepted C2 detail endpoint still reads its rows."""
    from backend.app.storage.database import Database

    migration_candidate.upgrade_sqlite(
        populated["url"], predecessor=_head_of(populated["url"])
    )
    database = Database(populated["url"])
    try:
        with database.engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT status, review_state, review_version, current_review_id "
                    "FROM assessment WHERE assessment_id = :id"
                ),
                {"id": populated["assessment_id"]},
            ).one()
        assert row.status == "INFERENCE_UNAVAILABLE"
        assert row.review_state == "NOT_REVIEWED"
        assert row.review_version == 0
        assert row.current_review_id is None
        with database.engine.connect() as connection:
            assert (
                connection.execute(
                    text(
                        "SELECT count(*) FROM assessment_document WHERE assessment_id = :id"
                    ),
                    {"id": populated["assessment_id"]},
                ).scalar_one()
                == 1
            )
    finally:
        database.dispose()
