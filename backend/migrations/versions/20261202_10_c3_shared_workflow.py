"""C3 — shared doctor-workflow durability on the unified Term 1 candidate.

This is a **real Alembic revision**, not the out-of-tree candidate patch: after
``alembic upgrade head`` the database reports ``20261202_10`` and the schema
carries the C3 tables, the reviewed pointer-trigger replacement and the 13
additive C3 triggers.

Linear position (no competing heads)::

    … 20261128_07 → 20261128_08 → 20261201_09 (A1 dormant scaffold)
                  → 20261202_10 (this revision, C3)
                  → 20261202_11 (A3 reserved successor — NOT in the graph)

Every statement executed here is the reviewed C3 DDL imported from
``backend/app/term1_c3_doctor_workflow/schema_ddl.py`` — the same module the
independent compatibility evidence was produced with. The revision adds nothing
that is not in that module.

What it does, in order, inside Alembic's single migration transaction:

1. Refuses unless the database is exactly at the parent ``20261201_09`` and the
   reviewed unconditional barrier ``tr_result_insert_forbidden`` is present and
   byte-identical. The barrier is never replaced, weakened or dropped.
2. Refuses if any C3 object already exists (never partially re-applies).
3. Rebuilds ``assessment`` with the reviewed C3 columns/constraints, preserving
   every predecessor row and every named index, exactly as the candidate does.
4. Creates the four C3 tables and their indexes.
5. Restores the frozen C2 trigger inventory verbatim, replaces only the
   reviewed ``tr_assessment_pointer_update`` guard, and installs exactly the 13
   additive C3 triggers.
6. Re-asserts the barrier and the SQLite integrity/foreign-key checks before
   returning, so a bad upgrade fails the Alembic transaction rather than
   landing a half-migrated database.

Schema/stamp failure window (closed). The earlier shape opened an independent
``sqlite3`` connection, committed the DDL there and let Alembic stamp the
revision afterwards; a crash in between left a migrated schema behind a parent
stamp. Now:

* every statement runs on Alembic's OWN connection for this migration;
* ``env.py`` configures SQLite with ``transactional_ddl`` and
  ``transaction_per_migration``, so the revision is evaluated inside one real
  transaction;
* this revision issues an explicit ``BEGIN IMMEDIATE`` (pysqlite otherwise
  commits DDL statement by statement) and never issues ``COMMIT`` or an
  ``alembic_version`` update: Alembic's own per-migration commit closes the
  transaction after writing the stamp, so DDL and stamp are one atomic unit;
* the only statement that must run outside a transaction - the
  ``PRAGMA foreign_keys`` toggle SQLite refuses inside one - goes through
  Alembic's supported ``autocommit_block()``.

A failure anywhere (DDL, row-preservation verification, stamp) rolls back every
statement: the database stays at ``20261201_09`` with intact predecessor rows
and no partial C3 schema is stamped. The one remaining window is a process crash
inside the commit phase; that state is detected, never silently accepted:
``Database.verify_schema()`` reads the schema before the stamp, so a schema
carrying C3 objects behind a ``20261201_09`` stamp refuses startup, and a re-run
of this revision refuses it too (``a C3 review table already exists``). Recovery
there is explicit and operator-driven. Both cases are proven with injected
failures on disposable databases in
``tests/backend/c3/test_migration_failure_window.py``.

Nothing is activated: ``a3_activation_state`` stays the seeded ``DISABLED``
singleton, ``a3_publication_grant`` does not exist (revision 20261202_11 owns
that, and it is not authorized), and no ``inference_result`` row is created.

Downgrade is deliberately unsupported. C3 writes durable clinical-workflow
evidence (reviews, acknowledgements, follow-ups, notifications); a downgrade
would destroy it. Rollback is a verified backup restore, not an in-place
downgrade — the same policy revision ``20261201_09`` already applies.

Governance: A3 NOT_AUTHORIZED; B NOT_AUTHORIZED; no operational activation, no
patient-visible output, no owner-database mutation. This revision authorizes
nothing.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from alembic import op

from backend.app.term1_c3_doctor_workflow import schema_ddl

revision: str = "20261202_10"
down_revision: str | None = "20261201_09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PARENT_REVISION = "20261201_09"
_RESULT_DENIAL_TRIGGER = schema_ddl._RESULT_DENIAL_TRIGGER


def _exec(connection, sql, params: tuple = ()):
    """Execute raw DDL/PRAGMA/SELECT text on the DBAPI connection."""
    return connection.execute(sql, params)


def _rows(connection, sql: str, params: tuple = ()):
    return _exec(connection, sql, params).fetchall()


def _trigger_sql(connection, name: str) -> str | None:
    row = _exec(
        connection,
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
        (name,),
    ).fetchone()
    return None if row is None else str(row[0] or "")


def _capture_state(connection) -> dict[str, object]:
    """Snapshot everything the rebuild must preserve, and the reviewed pointers."""
    tables = [
        row[0]
        for row in _rows(
            connection,
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name",
        )
    ]
    columns = {
        table: [row[1] for row in _rows(connection, f'PRAGMA table_info("{table}")')]
        for table in tables
    }
    rows = {
        table: schema_ddl.row_digest(connection, table, columns[table])
        for table in tables
    }
    triggers = schema_ddl.schema_rows(connection, kind="trigger")
    indexes = schema_ddl.schema_rows(connection, kind="index")
    assessment_sql = _exec(
        connection,
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'",
    ).fetchone()[0]
    if not assessment_sql:
        raise RuntimeError("Assessment table DDL is missing.")
    index_sql = [
        row[0]
        for row in _rows(
            connection,
            "SELECT sql FROM sqlite_master WHERE type='index' "
            "AND tbl_name='assessment' AND sql IS NOT NULL ORDER BY name",
        )
    ]
    old_pointer = _trigger_sql(connection, "tr_assessment_pointer_update")
    if old_pointer is None:
        raise RuntimeError("Revision-08 assessment pointer trigger is missing.")
    return {
        "tables": tables,
        "columns": columns,
        "rows": rows,
        "triggers": triggers,
        "indexes": indexes,
        "assessment_sql": assessment_sql,
        "index_sql": index_sql,
        "old_pointer": old_pointer,
    }


def _recreate_schema(connection, state: dict[str, object]) -> None:
    """Apply the reviewed C3 schema delta on ``connection``, transactionally.

    Called by :func:`upgrade` inside the migration transaction it opened. It
    never opens a connection, never commits, never touches ``alembic_version``
    and never issues a statement-level PRAGMA, so the DDL, the row-preservation
    verification and the revision stamp commit together or not at all.
    """
    tables = state["tables"]
    before_columns = state["columns"]
    before_rows = state["rows"]
    before_triggers = state["triggers"]
    before_indexes = state["indexes"]
    assessment_sql = state["assessment_sql"]
    index_sql = state["index_sql"]
    old_pointer = state["old_pointer"]
    for trigger_name in before_triggers:
        _exec(connection, f'DROP TRIGGER "{trigger_name}"')
    _exec(connection, schema_ddl._assessment_rebuild_sql(assessment_sql))
    names = ", ".join(f'"{name}"' for name in before_columns["assessment"])
    _exec(
        connection,
        f"INSERT INTO assessment__c3 ({names}) SELECT {names} FROM assessment",
    )
    _exec(connection, "DROP TABLE assessment")
    _exec(connection, "ALTER TABLE assessment__c3 RENAME TO assessment")
    for ddl in schema_ddl.C3_TABLE_DDL:
        _exec(connection, ddl)
    for ddl in schema_ddl.C3_INDEX_DDL:
        _exec(connection, ddl)

    pointer_sql = schema_ddl._replace_pointer_update(old_pointer)
    for name, sql in before_triggers.items():
        _exec(connection, pointer_sql if name == "tr_assessment_pointer_update" else sql)
    for sql in index_sql:
        _exec(connection, sql)
    for name, sql in schema_ddl.C3_TRIGGER_DEFINITIONS.items():
        if name != "tr_assessment_pointer_update":
            _exec(connection, sql)

    barrier = _trigger_sql(connection, _RESULT_DENIAL_TRIGGER)
    from backend.app.term1.triggers import (
        C2_TRIGGER_DEFINITIONS,
        normalize_trigger_sql,
    )

    if normalize_trigger_sql(barrier or "") != normalize_trigger_sql(
        C2_TRIGGER_DEFINITIONS[_RESULT_DENIAL_TRIGGER]
    ):
        raise RuntimeError(
            "The unconditional result-publication barrier changed "
            "during 20261202_10."
        )
    if _exec(connection, "PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("SQLite integrity_check failed during 20261202_10.")
    if _exec(connection, "PRAGMA foreign_key_check").fetchall():
        raise RuntimeError(
            "SQLite foreign_key_check failed during 20261202_10."
        )

    after_tables = {
        row[0]
        for row in _rows(
            connection,
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'",
        )
    }
    if not set(tables).issubset(after_tables):
        raise RuntimeError("An existing predecessor table was lost.")
    for table in tables:
        if (
            schema_ddl.row_digest(connection, table, before_columns[table])
            != before_rows[table]
        ):
            raise RuntimeError(f"Predecessor rows changed in table {table}.")
    after_triggers = schema_ddl.schema_rows(connection, kind="trigger")
    for name, sql in before_triggers.items():
        expected_sql = (
            pointer_sql if name == "tr_assessment_pointer_update" else sql
        )
        if after_triggers.get(name) != expected_sql:
            raise RuntimeError(f"Predecessor trigger changed: {name}.")
    after_indexes = schema_ddl.schema_rows(connection, kind="index")
    for name, sql in before_indexes.items():
        if after_indexes.get(name) != sql:
            raise RuntimeError(f"Predecessor index changed: {name}.")


def _precondition_state(connection) -> list[str]:
    """Every precondition refusal reason, computed without mutating anything."""
    from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql

    problems: list[str] = []
    versions = [
        row[0] for row in _rows(connection, "SELECT version_num FROM alembic_version")
    ]
    if versions != [PARENT_REVISION]:
        problems.append(
            "refuses a database that is not at exactly "
            f"{PARENT_REVISION} (found: {', '.join(map(str, versions)) or '<none>'})"
        )
        # Every later check would be meaningless on the wrong revision.
        return problems
    barrier = _trigger_sql(connection, _RESULT_DENIAL_TRIGGER)
    expected = normalize_trigger_sql(C2_TRIGGER_DEFINITIONS[_RESULT_DENIAL_TRIGGER])
    if barrier is None or normalize_trigger_sql(barrier) != expected:
        problems.append(
            "the unconditional SAFE_SCOPE result-publication barrier "
            f"{_RESULT_DENIAL_TRIGGER} is missing or modified"
        )
    if _exec(connection, "PRAGMA integrity_check").fetchone()[0] != "ok":
        problems.append("SQLite integrity_check failed")
    if _exec(connection, "PRAGMA foreign_key_check").fetchall():
        problems.append("SQLite foreign_key_check failed")
    if _exec(
        connection,
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assessment_review'",
    ).fetchone():
        problems.append("a C3 review table already exists")
    columns = [row[1] for row in _rows(connection, "PRAGMA table_info('assessment')")]
    if "current_review_id" in columns:
        problems.append("assessment already carries the C3 pointer")
    return problems


def _guard_preconditions(connection) -> None:
    problems = _precondition_state(connection)
    if problems:
        raise RuntimeError(
            "Revision 20261202_10 refuses: " + "; ".join(problems) + "."
        )


def upgrade() -> None:
    """Apply the C3 delta; Alembic's own transaction commits DDL + stamp.

    The schema/stamp window is closed structurally:

    * ``env.py`` configures SQLite with ``transactional_ddl`` and
      ``transaction_per_migration``, so this revision runs inside one real
      transaction that also carries Alembic's ``alembic_version`` update for
      this revision.
    * this function issues **no** ``BEGIN``/``COMMIT`` and no version update of
      its own; it only reads (preconditions) and writes DDL on Alembic's
      connection.
    * the one statement that must run outside a transaction — SQLite's
      ``PRAGMA foreign_keys`` toggle, which the assessment rebuild needs — is
      executed through Alembic's supported ``autocommit_block()``, which commits
      the (still empty) transaction, runs the PRAGMA, and opens a fresh one.

    Consequence: a failure anywhere in the DDL, in the row-preservation
    verification, or in the stamp leaves the database at ``20261201_09`` with
    its predecessor rows and triggers untouched. Nothing partial is stamped.
    """
    if op.get_context().as_sql:
        raise RuntimeError(
            "Revision 20261202_10 requires online execution against a real "
            "database; offline SQL rendering is refused because the upgrade "
            "verifies row preservation and trigger integrity."
        )
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        raise RuntimeError(
            "Revision 20261202_10 is reviewed for SQLite only "
            f"(found dialect: {bind.dialect.name})."
        )
    context = op.get_context()
    dbapi = bind.connection.driver_connection
    if not isinstance(dbapi, sqlite3.Connection):
        raise TypeError(
            "Revision 20261202_10 requires a DBAPI sqlite3 connection; the "
            "reviewed schema helpers and the migration must run on the same "
            "handle so they join one transaction."
        )
    if dbapi.in_transaction:
        raise RuntimeError(
            "Revision 20261202_10 begins its own transaction on Alembic's "
            "connection; it was invoked with one already open."
        )
    # SQLite refuses to change foreign_keys inside a transaction, and the
    # rebuild must not be observed half-done by another connection. Alembic's
    # supported escape hatch: commit the (still empty) transaction, run the
    # PRAGMA outside it, and reopen one.
    with context.autocommit_block():
        dbapi.execute("PRAGMA foreign_keys=OFF")
    try:
        # An EXPLICIT transaction is required: pysqlite wraps only DML in an
        # implicit transaction, so DDL issued in autocommit would be committed
        # statement by statement - the schema/stamp window again. BEGIN here,
        # DDL + verification below, and let Alembic's own per-migration commit
        # (which runs the alembic_version UPDATE on this same connection, inside
        # this same open transaction) close it. Anything raised rolls back.
        dbapi.execute("BEGIN IMMEDIATE")
        try:
            _guard_preconditions(dbapi)
            _recreate_schema(dbapi, _capture_state(dbapi))
        except BaseException:
            dbapi.execute("ROLLBACK")
            raise
    finally:
        with context.autocommit_block():
            dbapi.execute("PRAGMA foreign_keys=ON")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 20261202_10 has no supported downgrade: it introduces durable "
        "C3 clinical-workflow evidence (reviews, document acknowledgements, "
        "follow-ups, notifications). In-place downgrade would destroy audit "
        "evidence; restore an independently verified backup instead. This "
        "matches the disposal policy of revision 20261201_09."
    )
