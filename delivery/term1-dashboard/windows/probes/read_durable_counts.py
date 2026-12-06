#!/usr/bin/env python3
"""Durable counts for Phase D, from the real schema, read-only.

Kept deliberately close to the tables it names: ``evidence_classes`` is read from the
``evidence_class`` column that actually exists, so Phase D never has to invent a
"GENUINE" column that is not there.

Exit 0 on success, 2 when the database cannot be read.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys


def _sqlite_path(url: str) -> str:
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise ValueError("not_a_sqlite_url")
    return url[len(prefix) :]


def main() -> int:
    try:
        path = _sqlite_path(os.environ.get("CARDIOASSIST_DATABASE_URL", ""))
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except (ValueError, sqlite3.Error) as error:
        print(f"DURABLE_COUNTS_ERROR={type(error).__name__}", file=sys.stderr)
        return 2

    def one(sql: str):
        try:
            return connection.execute(sql).fetchone()
        except sqlite3.Error as error:
            return ("error", str(error))

    try:
        counts = {
            "inference_result": one("SELECT COUNT(*) FROM inference_result")[0],
            "assessments": one("SELECT COUNT(*) FROM assessment")[0],
            "evidence_rows": one("SELECT COUNT(*) FROM a3_execution_evidence")[0],
            "workflow_audit": one("SELECT COUNT(*) FROM workflow_audit_event")[0],
        }
        rows = connection.execute(
            "SELECT evidence_class FROM a3_execution_evidence"
        ).fetchall()
        counts["evidence_classes"] = sorted({row[0] for row in rows})
    except sqlite3.Error as error:
        print(f"DURABLE_COUNTS_ERROR={type(error).__name__}", file=sys.stderr)
        return 2
    finally:
        connection.close()

    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
