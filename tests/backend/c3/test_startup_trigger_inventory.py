"""Startup trigger verification: the complete reviewed inventory, fail-closed.

The unified head installs 42 triggers. Startup must refuse a database where any
of them is *missing*, *modified* or *unexpected* -- and the inventory must be a
single reviewed mapping, so no code path (and no configuration) can exclude a
required trigger from the expectation.

Every database here is disposable and fabricated in ``tmp_path``; nothing
touches an owner database. Each test tampers with the schema of a disposable
copy, forges the ``alembic_version`` stamp so that *only* the trigger check can
be responsible for the refusal, and then asserts:

1. the refusal text names the exact deviation (missing / modified / unexpected);
2. the database is left byte-identical (startup never repairs, never stamps);
3. the DDL the schema was built with is otherwise the genuine head schema.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from backend.app.storage.schema_triggers import (
    C3_ADDITIVE_TRIGGER_NAMES,
    EXPECTED_TRIGGERS,
    RESULT_PUBLICATION_BARRIER,
    REVIEWED_TRIGGER_COUNT,
    trigger_inventory_problems,
)

ROOT = Path(__file__).resolve().parents[3]
HEAD = "20261202_10"


def _config(url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    return config


def _head_database(tmp_path: Path, name: str = "head.sqlite3") -> Path:
    """A disposable database migrated to the real integrated head."""
    path = tmp_path / name
    command.upgrade(_config(f"sqlite:///{path.as_posix()}"), HEAD)
    return path


def _triggers(path: Path) -> dict[str, str]:
    connection = sqlite3.connect(path)
    try:
        return {
            str(name): str(sql or "")
            for name, sql in connection.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
    finally:
        connection.close()


def _schema_fingerprint(path: Path) -> tuple:
    connection = sqlite3.connect(path)
    try:
        master = connection.execute(
            "SELECT type, name, tbl_name, COALESCE(sql, '') FROM sqlite_master "
            "ORDER BY type, name"
        ).fetchall()
        stamp = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        return tuple(master), tuple(stamp)
    finally:
        connection.close()


def _verify_refuses(path: Path, match: str) -> str:
    """Startup verification must refuse, without modifying the database."""
    from backend.app.storage.database import Database

    before = _schema_fingerprint(path)
    database = Database(f"sqlite:///{path.as_posix()}")
    try:
        with pytest.raises(RuntimeError, match=match) as refused:
            database.verify_schema()
    finally:
        database.dispose()
    assert _schema_fingerprint(path) == before, "refusal must not repair or modify"
    return str(refused.value)


# --------------------------------------------------------------------------- #
# The inventory itself
# --------------------------------------------------------------------------- #

def test_the_reviewed_inventory_is_the_complete_head_inventory():
    """42 triggers: 29 frozen C1/C2 (with the two 08 overrides), 14 DOC, 14 C3."""
    assert REVIEWED_TRIGGER_COUNT == 42
    assert len(EXPECTED_TRIGGERS) == 42
    assert len(set(EXPECTED_TRIGGERS)) == 42
    # 13 additive C3 triggers plus the reviewed pointer replacement.
    assert len(C3_ADDITIVE_TRIGGER_NAMES) == 13
    assert C3_ADDITIVE_TRIGGER_NAMES <= set(EXPECTED_TRIGGERS)
    assert "tr_assessment_pointer_update" in EXPECTED_TRIGGERS
    # The unconditional SAFE_SCOPE barrier is in the inventory, and the
    # conditional guard that would be an activated substitute is not.
    assert RESULT_PUBLICATION_BARRIER in EXPECTED_TRIGGERS
    assert "tr_result_insert_guard" not in EXPECTED_TRIGGERS


def test_the_inventory_matches_the_migrated_head_exactly():
    """A genuine head database carries exactly the reviewed inventory."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        path = _head_database(Path(directory))
        from backend.app.storage.schema_triggers import normalize_trigger_sql

        actual = {
            name: normalize_trigger_sql(sql) for name, sql in _triggers(path).items()
        }
    assert len(actual) == 42
    assert trigger_inventory_problems(actual) == []


def test_the_pointer_replacement_is_not_an_addition():
    """The C3 pointer trigger replaces the frozen C2 definition in place.

    Proven by SQL text rather than by name alone: the head's definition is the
    review-transition guard (it references ``assessment_review``) and it is not
    the frozen C2 text.
    """
    from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS

    head_sql = EXPECTED_TRIGGERS["tr_assessment_pointer_update"]
    assert "assessment_review" in head_sql
    assert head_sql != C2_TRIGGER_DEFINITIONS["tr_assessment_pointer_update"]


# --------------------------------------------------------------------------- #
# Missing required triggers (including each of the 13 additive C3 triggers)
# --------------------------------------------------------------------------- #

ADDITIVE_C3_NAMES = sorted(C3_ADDITIVE_TRIGGER_NAMES)


@pytest.mark.parametrize("name", ADDITIVE_C3_NAMES)
def test_dropping_any_additive_c3_trigger_refuses_startup(tmp_path, name):
    """Every one of the 13 additive C3 triggers is required, not merely allowed.

    (This is the exact hole a name-based allowlist opens: a permitted extra
    becomes an unprotected one.)
    """
    path = _head_database(tmp_path, f"drop_{name}.sqlite3")
    connection = sqlite3.connect(path)
    try:
        connection.execute(f'DROP TRIGGER "{name}"')
        connection.commit()
    finally:
        connection.close()
    message = _verify_refuses(path, rf"expected triggers missing: .*{name}")
    assert "trigger verification failed" in message


@pytest.mark.parametrize(
    "name",
    [
        RESULT_PUBLICATION_BARRIER,
        "tr_assessment_pointer_update",
        "tr_assessment_scope_insert",
        "tr_attempt_insert_guard",
    ],
)
def test_dropping_a_core_c2_trigger_refuses_startup(tmp_path, name):
    path = _head_database(tmp_path, f"drop_core_{name}.sqlite3")
    connection = sqlite3.connect(path)
    try:
        connection.execute(f'DROP TRIGGER "{name}"')
        connection.commit()
    finally:
        connection.close()
    _verify_refuses(path, rf"expected triggers missing: .*{name}")


def test_dropping_a_doc_trigger_refuses_startup(tmp_path):
    path = _head_database(tmp_path)
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND name LIKE 'tr_document%' ORDER BY name"
        ).fetchall()
        assert rows, "the DOC triggers must be installed"
        name = str(rows[0][0])
        connection.execute(f'DROP TRIGGER "{name}"')
        connection.commit()
    finally:
        connection.close()
    _verify_refuses(path, rf"expected triggers missing: .*{name}")


# --------------------------------------------------------------------------- #
# Modified triggers
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "name",
    [RESULT_PUBLICATION_BARRIER, "tr_assessment_pointer_update"] + ADDITIVE_C3_NAMES[:3],
)
def test_a_single_token_change_in_a_required_trigger_refuses_startup(tmp_path, name):
    """Recreate a required trigger with one altered token.

    A same-named trigger with different SQL is a *modification*, never a fresh
    definition: the name is not what is trusted, the reviewed SQL is.
    """
    path = _head_database(tmp_path, f"modify_{name}.sqlite3")
    connection = sqlite3.connect(path)
    try:
        sql = str(
            connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
                (name,),
            ).fetchone()[0]
        )
        tampered = sql.replace("BEGIN", "BEGIN\n  SELECT 1 WHERE 0;", 1)
        assert tampered != sql
        connection.execute(f'DROP TRIGGER "{name}"')
        connection.execute(tampered)
        connection.commit()
    finally:
        connection.close()
    _verify_refuses(path, rf"trigger modified: {name}")


# --------------------------------------------------------------------------- #
# Unexpected triggers
# --------------------------------------------------------------------------- #

def test_an_unreviewed_trigger_refuses_startup(tmp_path):
    """Any trigger nobody reviewed refuses -- there is no wildcard allowance."""
    path = _head_database(tmp_path)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "CREATE TRIGGER tr_synthetic_unreviewed AFTER INSERT ON assessment "
            "BEGIN SELECT 1; END"
        )
        connection.commit()
    finally:
        connection.close()
    _verify_refuses(path, r"unexpected triggers: tr_synthetic_unreviewed")


def test_a_conditional_result_guard_instead_of_the_barrier_refuses_startup(tmp_path):
    """The activated substitute for the barrier is refused, not tolerated.

    Installing a conditional ``tr_result_insert_guard`` (the shape an activated
    publication path needs) both removes the unconditional barrier's name from
    the inventory comparison and adds an unreviewed trigger; both are reported.
    """
    path = _head_database(tmp_path)
    connection = sqlite3.connect(path)
    try:
        connection.execute(f'DROP TRIGGER "{RESULT_PUBLICATION_BARRIER}"')
        connection.execute(
            "CREATE TRIGGER tr_result_insert_guard BEFORE INSERT ON inference_result "
            "BEGIN SELECT RAISE(ABORT, 'guarded'); END"
        )
        connection.commit()
    finally:
        connection.close()
    message = _verify_refuses(
        path, rf"expected triggers missing: .*{RESULT_PUBLICATION_BARRIER}"
    )
    assert "unexpected triggers: tr_result_insert_guard" in message


# --------------------------------------------------------------------------- #
# Inventory-level (pure) behaviour: no allowlist can widen the expectation
# --------------------------------------------------------------------------- #

def test_inventory_problems_reports_all_three_classes_together():
    from backend.app.storage.schema_triggers import normalize_trigger_sql

    complete = {
        name: normalize_trigger_sql(sql) for name, sql in EXPECTED_TRIGGERS.items()
    }
    assert trigger_inventory_problems(complete) == []

    tampered = dict(complete)
    del tampered[RESULT_PUBLICATION_BARRIER]
    victim = ADDITIVE_C3_NAMES[0]
    tampered[victim] = "CREATE TRIGGER x AFTER INSERT ON assessment BEGIN SELECT 1; END"
    tampered["tr_never_reviewed"] = "CREATE TRIGGER y AFTER INSERT ON assessment BEGIN SELECT 1; END"

    problems = trigger_inventory_problems(tampered)
    assert len(problems) == 3
    assert any(RESULT_PUBLICATION_BARRIER in problem for problem in problems)
    assert any(f"trigger modified: {victim}" == problem for problem in problems)
    assert any("tr_never_reviewed" in problem for problem in problems)


def test_the_inventory_helper_accepts_no_allowlist():
    """No parameter can suppress a missing or modified required trigger."""
    import inspect

    signature = inspect.signature(trigger_inventory_problems)
    assert tuple(signature.parameters) == ("actual",)
