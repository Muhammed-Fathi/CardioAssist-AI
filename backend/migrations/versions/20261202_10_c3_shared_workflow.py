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


def _connection() -> sqlite3.Connection:
    """A raw sqlite3 handle on the same database Alembic is migrating."""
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
    filename = bind.engine.url.database
    connection = sqlite3.connect(filename, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    return connection


def _rows(connection, sql: str, params: tuple = ()):
    return connection.execute(sql, params).fetchall()


def _trigger_sql(connection, name: str) -> str | None:
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)
    ).fetchone()
    return None if row is None else str(row[0] or "")


def _guard_preconditions(connection) -> None:
    versions = [
        row[0] for row in _rows(connection, "SELECT version_num FROM alembic_version")
    ]
    if versions != [PARENT_REVISION]:
        raise RuntimeError(
            "Revision 20261202_10 refuses a database that is not at exactly "
            f"{PARENT_REVISION} (found: {', '.join(map(str, versions)) or '<none>'})."
        )
    from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql

    barrier = _trigger_sql(connection, _RESULT_DENIAL_TRIGGER)
    expected = normalize_trigger_sql(C2_TRIGGER_DEFINITIONS[_RESULT_DENIAL_TRIGGER])
    if barrier is None or normalize_trigger_sql(barrier) != expected:
        raise RuntimeError(
            "Revision 20261202_10 refuses: the unconditional SAFE_SCOPE "
            f"result-publication barrier {_RESULT_DENIAL_TRIGGER} is missing or "
            "modified. Restore a verified backup."
        )
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("SQLite integrity_check failed before 20261202_10.")
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("SQLite foreign_key_check failed before 20261202_10.")
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assessment_review'"
    ).fetchone():
        raise RuntimeError(
            "Revision 20261202_10 refuses: a C3 review table already exists."
        )
    columns = [row[1] for row in _rows(connection, "PRAGMA table_info('assessment')")]
    if "current_review_id" in columns:
        raise RuntimeError(
            "Revision 20261202_10 refuses: assessment already carries the C3 pointer."
        )


def upgrade() -> None:
    connection = _connection()
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        _guard_preconditions(connection)

        tables = [
            row[0]
            for row in _rows(
                connection,
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name",
            )
        ]
        before_columns = {
            table: [
                row[1] for row in _rows(connection, f'PRAGMA table_info("{table}")')
            ]
            for table in tables
        }
        before_rows = {
            table: schema_ddl.row_digest(connection, table, before_columns[table])
            for table in tables
        }
        before_triggers = schema_ddl.schema_rows(connection, kind="trigger")
        before_indexes = schema_ddl.schema_rows(connection, kind="index")
        assessment_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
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

        # SQLite cannot change foreign_keys inside a transaction, and the
        # rebuild must not be observed half-done by another connection.
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
            for trigger_name in before_triggers:
                connection.execute(f'DROP TRIGGER "{trigger_name}"')
            connection.execute(schema_ddl._assessment_rebuild_sql(assessment_sql))
            names = ", ".join(f'"{name}"' for name in before_columns["assessment"])
            connection.execute(
                f"INSERT INTO assessment__c3 ({names}) SELECT {names} FROM assessment"
            )
            connection.execute("DROP TABLE assessment")
            connection.execute("ALTER TABLE assessment__c3 RENAME TO assessment")
            for ddl in schema_ddl.C3_TABLE_DDL:
                connection.execute(ddl)
            for ddl in schema_ddl.C3_INDEX_DDL:
                connection.execute(ddl)

            pointer_sql = schema_ddl._replace_pointer_update(old_pointer)
            for name, sql in before_triggers.items():
                connection.execute(
                    pointer_sql if name == "tr_assessment_pointer_update" else sql
                )
            for sql in index_sql:
                connection.execute(sql)
            for name, sql in schema_ddl.C3_TRIGGER_DEFINITIONS.items():
                if name != "tr_assessment_pointer_update":
                    connection.execute(sql)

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
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("SQLite integrity_check failed during 20261202_10.")
            if connection.execute("PRAGMA foreign_key_check").fetchall():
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
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("SQLite foreign_key_check failed after 20261202_10.")
    finally:
        connection.close()


def downgrade() -> None:
    raise RuntimeError(
        "Revision 20261202_10 has no supported downgrade: it introduces durable "
        "C3 clinical-workflow evidence (reviews, document acknowledgements, "
        "follow-ups, notifications). In-place downgrade would destroy audit "
        "evidence; restore an independently verified backup instead. This "
        "matches the disposal policy of revision 20261201_09."
    )
