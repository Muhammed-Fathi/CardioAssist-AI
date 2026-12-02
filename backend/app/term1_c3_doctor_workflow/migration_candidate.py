"""Unassigned C3 SQLite migration candidate for isolated predecessor tests only.

This module is intentionally outside ``backend/migrations/versions``. It is not
an Alembic revision, has no reserved revision ID or accepted A1 parent, and must
never be run on an owner, staging, production, or other non-disposable database.
It accepts exactly one explicitly named accepted predecessor — the local
revision ``20261128_08`` by default, or A1's linear ``20261201_09`` successor
when the caller names it — and refuses every other revision. The unconditional result-insert denial is checked before and after
upgrade and is never dropped or replaced.

The operation rebuilds only ``assessment`` to add the reciprocal deferred
review pointer and replace its two frozen review checks. All other existing
rows, table DDL, explicit indexes, triggers and digests are compared before
commit. Review/message/notification/acknowledgement triggers are additive.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url

from ..term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql

EXPECTED_PREDECESSOR = "20261128_08"
# The accepted local chain today ends at ``20261128_08``. A1 contributes a
# linear successor ``20261201_09`` (dormant activation scaffold). The candidate
# can be applied over either predecessor *only* when the caller names it
# explicitly; the default stays at the locally accepted predecessor, and the
# final parent/revision identity remains Central Engineering's decision.
ACCEPTED_PREDECESSORS = ("20261128_08", "20261201_09")
_RESULT_DENIAL_TRIGGER = "tr_result_insert_forbidden"

# The reviewed C3 DDL lives in exactly one module and is imported here, so the
# disposable-database candidate evidence and the operative Alembic revision
# (``20261202_10``) can never drift apart.
from .schema_ddl import (  # noqa: F401  (re-exported for existing callers)
    _ACK_TABLE,
    _C3_TRIGGERS,
    _FOLLOW_UP_TABLE,
    _NOTIFICATION_TABLE,
    _REVIEW_TABLE,
    C3_INDEX_DDL,
    C3_TABLE_DDL,
    C3_TABLES,
    C3_TRIGGER_DEFINITIONS,
    C3_TRIGGER_NAMES,
    _assessment_rebuild_sql,
    _replace_pointer_update,
    _row_digest,
    _schema_rows,
    c3_pointer_update_trigger,
    c3_trigger_definitions,
    c3_trigger_names,
)


def _database_path(database: str | Path) -> str:
    value = str(database)
    if value.startswith("sqlite:"):
        url = make_url(value)
        if url.get_backend_name() != "sqlite" or url.database in (None, ":memory:"):
            raise ValueError(
                "The isolated C3 candidate accepts only a file-backed SQLite URL."
            )
        return str(Path(url.database).expanduser().resolve())
    return str(Path(value).expanduser().resolve())


def _normal_trigger(connection: sqlite3.Connection, name: str) -> str | None:
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)
    ).fetchone()
    return normalize_trigger_sql(row[0]) if row and row[0] else None


def _table_columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def _assert_result_barrier(connection: sqlite3.Connection) -> None:
    expected = normalize_trigger_sql(C2_TRIGGER_DEFINITIONS[_RESULT_DENIAL_TRIGGER])
    found = _normal_trigger(connection, _RESULT_DENIAL_TRIGGER)
    if found != expected:
        raise RuntimeError(
            "The unconditional SAFE_SCOPE result-insert barrier is missing or changed."
        )


def _create_c3_tables(connection: sqlite3.Connection) -> None:
    for ddl in C3_TABLE_DDL:
        connection.execute(ddl)
    for ddl in C3_INDEX_DDL:
        connection.execute(ddl)


def upgrade_sqlite(
    database: str | Path, *, predecessor: str = EXPECTED_PREDECESSOR
) -> dict[str, Any]:
    """Apply the unassigned C3 candidate to a disposable SQLite database.

    ``predecessor`` must be one of :data:`ACCEPTED_PREDECESSORS`; the database
    must be at exactly that Alembic revision. The return value is test evidence
    only. It is not an Alembic version change and must not be used to authorize
    or migrate a deployed database.
    """
    if predecessor not in ACCEPTED_PREDECESSORS:
        raise RuntimeError(
            f"Unsupported C3 candidate predecessor {predecessor!r}; expected one "
            f"of {', '.join(ACCEPTED_PREDECESSORS)}."
        )
    path = _database_path(database)
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError(
                "Could not enable foreign-key enforcement before preflight."
            )
        version_rows = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall()
        if [row[0] for row in version_rows] != [predecessor]:
            found = ", ".join(str(row[0]) for row in version_rows) or "<none>"
            raise RuntimeError(
                "C3 migration candidate refuses a database that is not at exactly "
                f"{predecessor} (found: {found})."
            )
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(
                "SQLite integrity_check failed before C3 candidate upgrade."
            )
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(
                "SQLite foreign_key_check failed before C3 candidate upgrade."
            )
        _assert_result_barrier(connection)
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assessment_review'"
        ).fetchone():
            raise RuntimeError(
                "A C3 review table already exists; refusing to continue."
            )
        if "current_review_id" in _table_columns(connection, "assessment"):
            raise RuntimeError(
                "Assessment already has a C3 pointer; refusing to continue."
            )

        existing_tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        before_columns = {
            table: _table_columns(connection, table) for table in existing_tables
        }
        before_rows = {
            table: _row_digest(connection, table, before_columns[table])
            for table in existing_tables
        }
        before_triggers = _schema_rows(connection, kind="trigger")
        before_indexes = _schema_rows(connection, kind="index")
        assessment_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
        ).fetchone()[0]
        if not assessment_sql:
            raise RuntimeError("Assessment table DDL is missing.")
        index_sql = [
            row[0]
            for row in connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='assessment' "
                "AND sql IS NOT NULL ORDER BY name"
            ).fetchall()
        ]
        assessment_triggers = {
            name: sql
            for name, sql in before_triggers.items()
            if connection.execute(
                "SELECT tbl_name FROM sqlite_master WHERE type='trigger' AND name=?",
                (name,),
            ).fetchone()[0]
            == "assessment"
        }
        old_pointer = assessment_triggers.get("tr_assessment_pointer_update")
        if old_pointer is None:
            raise RuntimeError("Revision-08 assessment pointer trigger is missing.")

        # SQLite only changes foreign_keys outside a transaction. All table DDL,
        # row copying, trigger replacement and integrity checks below are inside
        # one explicit write transaction; any mismatch restores the predecessor.
        connection.execute("PRAGMA foreign_keys=OFF")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 0:
            raise RuntimeError(
                "Could not disable SQLite FK checks before candidate rebuild."
            )
        connection.execute("BEGIN IMMEDIATE")
        try:
            # SQLite reparses all schema triggers on RENAME, including triggers
            # attached to inference_attempt/document tables that reference
            # assessment. Drop-and-restore the exact inventory transactionally
            # so no trigger observes the short-lived absent table name.
            for trigger_name in before_triggers:
                quoted_name = '"' + trigger_name.replace('"', '""') + '"'
                connection.execute(f"DROP TRIGGER {quoted_name}")
            connection.execute(_assessment_rebuild_sql(assessment_sql))
            names = ", ".join(
                '"' + name.replace('"', '""') + '"'
                for name in before_columns["assessment"]
            )
            connection.execute(
                f"INSERT INTO assessment__c3 ({names}) SELECT {names} FROM assessment"
            )
            connection.execute("DROP TABLE assessment")
            connection.execute("ALTER TABLE assessment__c3 RENAME TO assessment")
            _create_c3_tables(connection)

            pointer_sql = _replace_pointer_update(old_pointer)
            for name, sql in before_triggers.items():
                connection.execute(
                    pointer_sql if name == "tr_assessment_pointer_update" else sql
                )
            for sql in index_sql:
                connection.execute(sql)
            for sql in _C3_TRIGGERS:
                connection.execute(sql)

            # The result denial is not an optional C3 concern: it must remain
            # identical even in this schema candidate.
            _assert_result_barrier(connection)
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError(
                    "SQLite integrity_check failed during C3 candidate upgrade."
                )
            fk_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if fk_errors:
                raise RuntimeError(
                    f"SQLite foreign_key_check found {len(fk_errors)} violations."
                )

            after_tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            if not set(existing_tables).issubset(after_tables):
                raise RuntimeError("An existing predecessor table was lost.")
            preservation: dict[str, dict[str, Any]] = {}
            for table in existing_tables:
                columns = before_columns[table]
                after = _row_digest(connection, table, columns)
                if after != before_rows[table]:
                    raise RuntimeError(f"Predecessor rows changed in table {table}.")
                preservation[table] = {
                    "rows": after[0],
                    "sha256_before": before_rows[table][1],
                    "sha256_after": after[1],
                }
            after_triggers = _schema_rows(connection, kind="trigger")
            for name, sql in before_triggers.items():
                expected_sql = (
                    pointer_sql if name == "tr_assessment_pointer_update" else sql
                )
                if after_triggers.get(name) != expected_sql:
                    raise RuntimeError(
                        f"Predecessor trigger changed unexpectedly: {name}."
                    )
            after_indexes = _schema_rows(connection, kind="index")
            for name, sql in before_indexes.items():
                # Internal sqlite_autoindex entries have no SQL and were not
                # included. All named indexes, including assessment indexes,
                # must be byte-for-byte preserved.
                if after_indexes.get(name) != sql:
                    raise RuntimeError(
                        f"Predecessor index changed unexpectedly: {name}."
                    )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("SQLite foreign-key enforcement was not restored.")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("SQLite foreign_key_check failed after upgrade commit.")
        _assert_result_barrier(connection)
        version_after = [
            row[0]
            for row in connection.execute("SELECT version_num FROM alembic_version")
        ]
        if version_after != [predecessor]:
            raise RuntimeError(
                "Candidate changed the Alembic version table unexpectedly."
            )
        return {
            "candidate": f"C3-unassigned-{predecessor}-predecessor",
            "alembic_revision": version_after[0],
            "preserved_tables": preservation,
            "preexisting_trigger_count": len(before_triggers),
            "preexisting_index_count": len(before_indexes),
            "c3_tables": [
                "assessment_review",
                "follow_up_message",
                "notification_record",
                "document_acknowledgement",
            ],
            "result_barrier": "tr_result_insert_forbidden preserved byte-for-byte",
            "foreign_key_check": "ok",
            "integrity_check": "ok",
        }
    finally:
        connection.close()


def downgrade_sqlite(_database: str | Path) -> None:
    """No downgrade is offered until Central Engineering ratifies the schema."""
    raise RuntimeError(
        "The unassigned C3 migration candidate has no supported downgrade; "
        "restore a verified disposable predecessor snapshot instead."
    )


__all__ = [
    "ACCEPTED_PREDECESSORS",
    "C3_TRIGGER_NAMES",
    "EXPECTED_PREDECESSOR",
    "c3_pointer_update_trigger",
    "c3_trigger_definitions",
    "c3_trigger_names",
    "downgrade_sqlite",
    "upgrade_sqlite",
]
