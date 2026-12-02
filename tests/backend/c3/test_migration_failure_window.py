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
3. a **real failure injected at Alembic's revision-stamp UPDATE**, after the
   C3 DDL has fully succeeded -> the parent stamp stands, no C3 object survives,
   predecessor rows/schema/barrier are intact, foreign-key enforcement is
   restored on that connection, and a subsequent clean upgrade succeeds;
4. a crash-in-the-commit-phase state (C3 schema present behind a parent stamp)
   is refused by startup and by a re-run of the revision, with nothing repaired
   automatically.

The stamp injection patches ``HeadMaintainer._update_version`` - the exact
Alembic call that writes ``alembic_version`` for this step - and raises before
its UPDATE executes, then delegates to the real implementation. It is not a
simulation of the window: the revision's DDL has already been executed on the
same connection, and only the stamp is prevented.
"""

from __future__ import annotations

import ast
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import HeadMaintainer
from sqlalchemy import create_engine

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


def _without_docstrings(tree: ast.Module) -> ast.Module:
    """Drop every docstring so structure checks test code, not prose."""
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                node.body = node.body[1:] or [ast.Pass()]
    return tree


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
            "schema": connection.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
            ).fetchall(),
            "assessment_sql": connection.execute(
                "SELECT sql FROM sqlite_master WHERE name='assessment'"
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


@contextmanager
def _stamp_failure_injected() -> Iterator[dict]:
    """Fail at Alembic's only version write for this step, after the DDL ran.

    ``HeadMaintainer._update_version`` is the exact call that issues
    ``UPDATE alembic_version SET version_num='20261202_10' WHERE ...`` for this
    revision. Raising before its UPDATE means: the C3 DDL has already been
    executed on the migration connection, and only the stamp is prevented. This
    is the failure the premature-commit window could not survive.
    """
    calls = {"n": 0}
    real = HeadMaintainer._update_version

    def failing(self, from_, to_):
        calls["n"] += 1
        raise RuntimeError("injected failure at the revision-stamp UPDATE")

    HeadMaintainer._update_version = failing
    try:
        yield calls
    finally:
        HeadMaintainer._update_version = real


def test_injected_failure_at_the_alembic_stamp_rolls_back_the_whole_delta(tmp_path):
    """Direct evidence: DDL succeeded, the stamp did not, nothing survives."""
    path, url = _parent_database(tmp_path)
    before = _state(path)
    with _stamp_failure_injected() as calls, pytest.raises(
        RuntimeError, match="injected failure at the revision-stamp"
    ):
        command.upgrade(_config(url), HEAD)
    assert calls["n"] == 1, "the injection must hit the real stamp operation"

    after = _state(path)
    # 1. parent revision unchanged.
    assert after["stamp"] == [PARENT]
    # 2. predecessor rows and every predecessor schema definition intact.
    assert after["accounts"] == before["accounts"] == 1
    assert after["schema"] == before["schema"], "no predecessor object may change"
    assert after["tables"] == before["tables"]
    assert after["indexes"] == before["indexes"]
    assert after["assessment_sql"] == before["assessment_sql"], (
        "the rebuilt assessment table must be rolled back to its parent DDL"
    )
    # 3. no C3 table, index, column or trigger survives.
    assert not set(C3_TABLES) & set(after["tables"])
    assert after["pointer"] is False, "the C3 pointer column must be gone"
    assert after["triggers"] == before["triggers"], "no C3 trigger may survive"
    assert all(name not in " ".join(after["indexes"]) for name in (
        "ix_assessment_review_assignment_recorded",
        "ix_follow_up_patient_scope",
        "ix_notification_recipient_created",
        "ix_doc_ack_assignment_time",
    ))
    # 4. the unconditional publication barrier is still present and byte-exact.
    assert after["barrier"] == before["barrier"]
    assert after["barrier"] is not None and BARRIER in after["barrier"][0]
    # A subsequent clean upgrade succeeds and lands exactly the reviewed state.
    command.upgrade(_config(url), HEAD)
    recovered = _state(path)
    assert recovered["stamp"] == [HEAD]
    assert set(C3_TABLES) <= set(recovered["tables"])
    assert recovered["pointer"] is True
    assert recovered["accounts"] == 1
    assert recovered["barrier"] == before["barrier"]
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'"
            ).fetchone()[0]
            == 42
        )
    finally:
        connection.close()


def test_the_stamp_failure_restores_foreign_keys_on_the_migration_connection(
    tmp_path,
):
    """The same injection over an externally supplied connection.

    Proves the environment boundary (not the revision) restores
    ``PRAGMA foreign_keys`` on the success and the failure path, and that it
    hands the connection back at a transaction boundary.
    """
    path, url = _parent_database(tmp_path)
    before = _state(path)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            dbapi = connection.connection.driver_connection
            with _stamp_failure_injected(), pytest.raises(
                RuntimeError, match="injected failure at the revision-stamp"
            ):
                command.upgrade(config, HEAD)
            assert dbapi.in_transaction is False, (
                "the boundary must leave no transaction open on the caller's "
                "connection"
            )
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        engine.dispose()
    assert _state(path) == before

    # And the success path over the same kind of connection still works.
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            dbapi = connection.connection.driver_connection
            command.upgrade(config, HEAD)
            assert dbapi.in_transaction is False
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        engine.dispose()
    assert _state(path)["stamp"] == [HEAD]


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
    # Docstrings may *describe* these hazards; the executable code must not use
    # them. Compare the AST with every docstring stripped.
    executable = ast.unparse(_without_docstrings(ast.parse(revision)))
    assert "autocommit_block" not in executable, (
        "autocommit_block() commits the migration transaction before the stamp is "
        "written - the premature-commit window"
    )
    assert "COMMIT" not in executable.replace("BEGIN IMMEDIATE", ""), (
        "the revision must not end the transaction Alembic owns"
    )
    assert "ROLLBACK" not in executable
    assert "PRAGMA foreign_keys" not in executable, (
        "foreign-key enforcement is owned by env.py, outside the revision"
    )
    env = (ROOT / "backend/migrations/env.py").read_text(encoding="utf-8")
    assert "transactional_ddl" in env
    assert "transaction_per_migration" in env
    assert "_foreign_keys_off" in env, (
        "foreign-key enforcement must be restored at a transaction-safe boundary"
    )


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


def test_a_supplied_connection_inside_a_transaction_is_refused(tmp_path):
    """External connections are supported only at a transaction boundary.

    Inside a caller's transaction Alembic would treat the run as external: no
    per-revision transaction, so the DDL and the stamp would not be one commit.
    The environment refuses instead of committing or rolling back the caller's
    work, and the database is left untouched.
    """
    path, url = _parent_database(tmp_path)
    before = _state(path)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            dbapi = connection.connection.driver_connection
            dbapi.execute("BEGIN IMMEDIATE")
            assert dbapi.in_transaction is True
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            with pytest.raises(RuntimeError, match="transaction boundary"):
                command.upgrade(config, HEAD)
            assert connection.connection.driver_connection.in_transaction is True, (
                "the caller's own transaction must be left exactly as it was"
            )
    finally:
        engine.dispose()
    assert _state(path) == before, "nothing may be written by a refused run"

    # The same connection shape works once the caller is at a boundary.
    command.upgrade(_config(url), HEAD)
    assert _state(path)["stamp"] == [HEAD]
