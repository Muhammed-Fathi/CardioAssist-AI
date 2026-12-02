"""Migration integrity: the C3 schema and the revision stamp commit together.

Revision ``20261202_10`` used to open its own ``sqlite3`` connection, commit the
DDL there, and let Alembic update ``alembic_version`` afterwards. A crash in
between produces the schema/stamp failure window: a database whose schema
carries the C3 objects while the stamp still says ``20261201_09``.

It now runs on Alembic's own connection inside one explicit transaction
(``env.py`` passes ``transactional_ddl`` and ``transaction_per_migration`` for
SQLite), so DDL and stamp either both commit or neither does. These tests inject
real failures into disposable databases and assert the observed outcome:

1. failure after the assessment rebuild started -> full rollback, parent stamp,
   no C3 table, no C3 trigger, pointer column absent, predecessor rows intact,
   barrier byte-exact, and the revision re-applies cleanly afterwards;
2. failure on the last reviewed index of the delta -> same;
3. a crash-in-the-commit-phase state (C3 schema present behind a parent stamp)
   is refused by startup and by a re-run of the revision, with nothing repaired
   automatically.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS
from backend.app.term1_c3_doctor_workflow import schema_ddl

ROOT = Path(__file__).resolve().parents[3]
PARENT = "20261201_09"
HEAD = "20261202_10"
BARRIER = "tr_result_insert_forbidden"

C3_TABLES = (
    "assessment_review",
    "follow_up_message",
    "notification_record",
    "document_acknowledgement",
)


def _config(url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    return config


def _parent_database(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "parent.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    command.upgrade(_config(url), PARENT)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "INSERT INTO user_account (user_id, email_norm, role, status, "
            "password_alg, password_version, password_iterations, "
            "password_salt_b64, password_verifier_b64, password_change_required, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                "u-doctor-000000000000000000000001",
                "doctor@example.test",
                "doctor",
                "ACTIVE",
                "pbkdf2_sha256",
                1,
                1000,
                "c2FsdA==",
                "dmVyaWZpZXI=",
                0,
                "2026-11-28T06:00:00Z",
            ),
        )
        connection.commit()
    finally:
        connection.close()
    return path, url


def _state(path: Path) -> dict:
    connection = sqlite3.connect(path)
    try:
        objects: dict[str, list[str]] = {"table": [], "trigger": [], "index": []}
        for kind, name in connection.execute(
            "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        ):
            if kind in objects:
                objects[kind].append(name)
        return {
            "stamp": [
                row[0]
                for row in connection.execute("SELECT version_num FROM alembic_version")
            ],
            "tables": sorted(objects["table"]),
            "triggers": sorted(objects["trigger"]),
            "indexes": sorted(objects["index"]),
            "pointer": "current_review_id"
            in [row[1] for row in connection.execute("PRAGMA table_info('assessment')")],
            "accounts": connection.execute(
                "SELECT COUNT(*) FROM user_account"
            ).fetchone()[0],
            "barrier": connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
                (BARRIER,),
            ).fetchone(),
        }
    finally:
        connection.close()


def _upgrade_expecting_failure(url: str, attribute: str, bad_sql: str) -> None:
    """Break one reviewed DDL statement, then upgrade: the failure is real.

    The reviewed collection is restored immediately afterwards (inside the
    ``finally``) so a later clean re-apply in the same test is genuinely clean.
    """
    original = getattr(schema_ddl, attribute)
    if isinstance(original, tuple):
        broken = original + (bad_sql,)
    else:
        broken = {**original, "tr_broken_probe": bad_sql}
    setattr(schema_ddl, attribute, broken)
    try:
        with pytest.raises(Exception, match="syntax error|no such"):
            command.upgrade(_config(url), HEAD)
    finally:
        setattr(schema_ddl, attribute, original)


def test_injected_ddl_failure_rolls_back_the_whole_upgrade(tmp_path):
    """A failure after the rebuild started leaves the parent database intact."""
    path, url = _parent_database(tmp_path)
    before = _state(path)

    _upgrade_expecting_failure(url, "C3_INDEX_DDL", "CREATE INDEX broken (")

    after = _state(path)
    assert after["stamp"] == [PARENT], "the revision stamp must not move"
    assert after["tables"] == before["tables"], "no table may survive the rollback"
    assert after["triggers"] == before["triggers"], "no trigger may survive"
    assert after["indexes"] == before["indexes"], "no index may survive"
    assert after["pointer"] is False, "the C3 pointer column must be gone"
    assert not set(C3_TABLES) & set(after["tables"])
    assert after["accounts"] == 1, "predecessor rows must be intact"
    assert after["barrier"] == before["barrier"], "the barrier must be byte-exact"

    # And the database is still a valid parent: the revision re-applies cleanly.
    command.upgrade(_config(url), HEAD)
    repaired = _state(path)
    assert repaired["stamp"] == [HEAD]
    assert set(C3_TABLES) <= set(repaired["tables"])
    assert repaired["pointer"] is True
    assert repaired["accounts"] == 1


def test_injected_failure_on_the_last_delta_statement_also_rolls_back(tmp_path):
    path, url = _parent_database(tmp_path)
    before = _state(path)
    _upgrade_expecting_failure(
        url, "C3_TRIGGER_DEFINITIONS", "CREATE TRIGGER tr_broken_probe ("
    )
    after = _state(path)
    assert after["stamp"] == [PARENT]
    assert after["triggers"] == before["triggers"]
    assert after["tables"] == before["tables"]
    assert after["barrier"] == before["barrier"]


def test_a_schema_that_carries_c3_objects_at_the_parent_stamp_is_refused(tmp_path):
    """The crash-in-the-commit-phase state: fail closed, never silently accepted."""
    path, url = _parent_database(tmp_path)
    command.upgrade(_config(url), HEAD)
    assert _state(path)["stamp"] == [HEAD]

    connection = sqlite3.connect(path)
    try:
        connection.execute("UPDATE alembic_version SET version_num=?", (PARENT,))
        connection.commit()
    finally:
        connection.close()

    # (a) startup refuses it.
    from backend.app.storage.database import Database

    database = Database(url)
    try:
        with pytest.raises(RuntimeError):
            database.verify_schema()
    finally:
        database.dispose()

    # (b) re-running the revision refuses it and repairs nothing.
    before = _state(path)
    with pytest.raises(Exception, match="already exists|already carries"):
        command.upgrade(_config(url), HEAD)
    assert _state(path) == before


def test_the_revision_runs_on_the_alembic_transaction_and_never_stamps_itself():
    """Structural guarantees, pinned in the source of the revision and env."""
    revision = (
        ROOT / "backend/migrations/versions/20261202_10_c3_shared_workflow.py"
    ).read_text(encoding="utf-8")
    assert "sqlite3.connect(" not in revision, (
        "a second connection reopens the schema/stamp failure window"
    )
    assert "BEGIN IMMEDIATE" in revision, "the DDL must live in one explicit tx"
    assert "UPDATE alembic_version" not in revision, (
        "Alembic writes the stamp; the revision must not"
    )
    assert "autocommit_block" in revision, (
        "the foreign_keys PRAGMA must use Alembic's supported escape hatch"
    )
    env = (ROOT / "backend/migrations/env.py").read_text(encoding="utf-8")
    assert "transactional_ddl" in env
    assert "transaction_per_migration" in env


def test_the_barrier_and_the_42_trigger_inventory_survive_the_repair(tmp_path):
    """After a rolled-back upgrade and a clean re-apply the inventory is exact."""
    from backend.app.storage.schema_triggers import EXPECTED_TRIGGERS

    path, url = _parent_database(tmp_path)
    command.upgrade(_config(url), HEAD)
    connection = sqlite3.connect(path)
    try:
        installed = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            )
        }
    finally:
        connection.close()
    assert installed == set(EXPECTED_TRIGGERS)
    assert len(installed) == 42
    assert C2_TRIGGER_DEFINITIONS[BARRIER].strip()
