#!/usr/bin/env python3
"""Durable read-back of the activation / publication state (READ path only).

Run from ``phase-b-authorize.ps1``. It opens a READ transaction and asks the application's
own gate what it will honour, so the answer is what the app will do rather than what the
writer reported.

Takes no arguments and reads no credential. Exit 0 on success, 2 if the state could not
be read at all. This script asserts nothing and grants nothing.
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    root = os.environ.get("CAI_ROOT", "")
    url = os.environ.get("CARDIOASSIST_DATABASE_URL", "")
    if not root or not url:
        print("READBACK_ERROR=environment_incomplete", file=sys.stderr)
        return 2
    sys.path.insert(0, root)

    try:
        from backend.app.storage.database import Database
        from backend.app.term1 import actual_integration
        from backend.app.term1.tx import read_transaction
    except Exception as error:  # noqa: BLE001 - import failure is a diagnosis
        print(f"READBACK_ERROR=import_failed:{type(error).__name__}", file=sys.stderr)
        return 2

    database = Database(url)
    try:
        with read_transaction(database) as session:
            activation = actual_integration._activation_pinned_row(session)
            if activation is None:
                print("READBACK_STATE=(no activation)")
                return 0
            print(
                "READBACK_STATE="
                + actual_integration._read_publication_status(session, activation)
            )
    except Exception as error:  # noqa: BLE001
        print(f"READBACK_ERROR=read_failed:{type(error).__name__}", file=sys.stderr)
        return 2
    finally:
        database.engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
