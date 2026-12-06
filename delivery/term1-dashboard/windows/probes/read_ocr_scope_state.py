#!/usr/bin/env python3
"""Durable read-back of the OCR scope grant, read-only, straight from the schema.

Run from ``phase-b-authorize.ps1`` after a grant or a revocation. The writer reports what
it wrote; this reports what is in the row.

Exit 0 when the row exists and matches ``--expect-state`` (default: print and succeed),
4 when the grant is not in the expected state, 2 when the database cannot be read.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys


def _sqlite_path(url: str) -> str:
    """Resolve the sqlite file from a SQLAlchemy URL, refusing anything else."""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise SystemExit("SCOPE_READBACK_ERROR=not_a_sqlite_url")
    return url[len(prefix) :]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expect-state", default=None)
    arguments = parser.parse_args()

    try:
        path = _sqlite_path(os.environ.get("CARDIOASSIST_DATABASE_URL", ""))
        # mode=ro: this probe can never write, whatever it is asked to do.
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = connection.execute(
                "SELECT state, scope_id, reviewed_commit FROM a3_ocr_scope_grant "
                "WHERE singleton=1"
            ).fetchone()
        finally:
            connection.close()
    except sqlite3.Error as error:
        print(f"SCOPE_READBACK_ERROR={type(error).__name__}", file=sys.stderr)
        return 2

    print(f"DURABLE_SCOPE={row!r}")
    if row is None:
        print("SCOPE_READBACK=ABSENT")
        return 4 if arguments.expect_state else 0
    print(f"SCOPE_STATE={row[0]}")
    if arguments.expect_state is not None and row[0] != arguments.expect_state:
        print(
            f"SCOPE_READBACK=MISMATCH expected={arguments.expect_state} actual={row[0]}",
            file=sys.stderr,
        )
        return 4
    print("SCOPE_READBACK=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
