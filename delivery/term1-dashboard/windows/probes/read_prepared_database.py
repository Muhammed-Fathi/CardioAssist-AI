#!/usr/bin/env python3
"""Read-only census of the prepared database. Phase A only; mutates nothing.

Opens with ``mode=ro&immutable=1`` so SQLite cannot create a -wal/-shm beside the file or
take a write lock. Emits one JSON object on stdout.

Exit 0 on success, 2 if the file cannot be opened. A census that cannot be taken must
block, so this never reports a partial result as if it were complete.
"""

from __future__ import annotations

import json
import sqlite3
import sys

STAGE_TABLES = (
    "a3_publication_grant",
    "a3_execution_evidence",
    "a3_ocr_scope_grant",
    "a3_patient_b_grant",
)


def main() -> int:
    if len(sys.argv) != 2:
        print("DB_CENSUS_ERROR=path_required", file=sys.stderr)
        return 2
    path = sys.argv[1]
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error as error:
        print(f"DB_CENSUS_ERROR={type(error).__name__}", file=sys.stderr)
        return 2

    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        counts = {}
        for name in STAGE_TABLES:
            counts[name] = (
                connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                if name in tables
                else None
            )
        activation = None
        if "a3_activation_state" in tables:
            row = connection.execute(
                "SELECT state FROM a3_activation_state WHERE singleton=1"
            ).fetchone()
            activation = row[0] if row else "ABSENT_ROW"
        head = None
        if "alembic_version" in tables:
            row = connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()
            head = row[0] if row else None
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
    except sqlite3.Error as error:
        print(f"DB_CENSUS_ERROR={type(error).__name__}", file=sys.stderr)
        return 2
    finally:
        connection.close()

    print(
        json.dumps(
            {
                "table_count": len(tables),
                "stage_tables": counts,
                "activation_state": activation,
                "alembic_head": head,
                "integrity": integrity,
                "foreign_key_violations": len(foreign_keys),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
