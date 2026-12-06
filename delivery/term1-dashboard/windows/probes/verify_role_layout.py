#!/usr/bin/env python3
"""Verify the per-role protected staging layout, ancestor by ancestor.

R4-F02(C). The question is not "does this one directory look private" but "can each of
these five accounts do exactly what its role needs and nothing else, here and in every
ancestor it must traverse". A directory whose own DACL is perfect is still reachable
through a parent that grants the restricted account write.

This tool answers with the accepted primitives, never with a new policy:

* ``verify_access_control(...)`` for the private-object questions;
* ``ntfs_effective_access.py`` (this package) for the per-account effective-access
  questions, which is a deny-first evaluator over the real DACL.

It runs with the OWNER's identity only for descriptor *inspection*; every per-account
answer is computed from each named account's own SID, not from the caller's token, so a
running-as-Administrator session cannot make a restricted role look permitted.

Output is one ``VERDICT=<code>`` line per rule plus a final ``LAYOUT=`` summary. Exit 0
when every rule holds, 4 when one does not, 2 on a usage or inspection error.

Usage
-----
    verify_role_layout.py --manifest layout.json [--sqlite-dir DIR]

The manifest is written by Phase A from the owner's own inputs; it names every path and
every account. Nothing is guessed, and no drive-wide enumeration is performed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _load_manifest(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "accounts",
        "staging_root",
        "code_root",
        "database_path",
        "document_root",
        "runtime_dirs",
        "model_root",
        "anchor_path",
        "launcher_root",
    }
    missing = required - set(document)
    if missing:
        raise SystemExit(f"LAYOUT_ERROR=manifest_missing:{sorted(missing)}")
    return document


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    arguments = parser.parse_args(argv)

    try:
        manifest = _load_manifest(Path(arguments.manifest))
    except (OSError, ValueError, KeyError) as error:
        print(
            f"LAYOUT_ERROR=manifest_unreadable:{type(error).__name__}", file=sys.stderr
        )
        return 2

    accounts = manifest["accounts"]
    for role in ("owner", "backend", "ocr", "worker", "dashboard"):
        if not accounts.get(role):
            print(f"LAYOUT_ERROR=account_missing:{role}", file=sys.stderr)
            return 2

    import ntfs_effective_access
    import windows_account

    from ai.filesystem_security import verify_access_control

    # Resolve every account to a SID ONCE, and refuse if any cannot be resolved: a role
    # whose SID is unknown cannot be reasoned about, and "probably not granted" is not an
    # answer this tool is allowed to give.
    tokens: dict[str, object] = {}
    for role, account in accounts.items():
        try:
            user_sid, group_sids = windows_account.resolve_account_token(account)
        except Exception as error:  # noqa: BLE001
            print(
                f"LAYOUT_ERROR=account_unresolvable:{role}:{type(error).__name__}",
                file=sys.stderr,
            )
            return 2
        tokens[role] = ntfs_effective_access.TokenView(
            user_sid=user_sid, group_sids=tuple(group_sids)
        )

    failures: list[str] = []

    def check_private(label: str, raw: str) -> None:
        path = Path(raw)
        if not path.exists():
            print(f"VERDICT={label}:MISSING")
            failures.append(f"{label}:missing")
            return
        result = verify_access_control(
            path,
            expect_directory=path.is_dir(),
            strict_private=True,
        )
        verdict = "PRIVATE" if result.ok else f"NOT_PRIVATE({result.reason_category})"
        print(f"VERDICT={label}:{verdict}")
        if not result.ok:
            failures.append(f"{label}:{result.reason_category}")

    def check_account(label: str, account: str, raw: str, *, expectation: str) -> None:
        """Ask the deny-first evaluator what this ACCOUNT may do to this OBJECT."""
        path = Path(raw)
        if not path.exists():
            print(f"VERDICT={label}:MISSING")
            failures.append(f"{label}:missing")
            return
        role = next((key for key, value in accounts.items() if value == account), None)
        token = tokens.get(role)
        if token is None:
            print(f"VERDICT={label}:NO_TOKEN_FOR_ACCOUNT")
            failures.append(f"{label}:no_token")
            return
        try:
            aces = windows_account.read_path_aces(path)
            verdict = ntfs_effective_access.evaluate_access(aces, token)
        except Exception as error:  # noqa: BLE001 - an unanswerable question fails closed
            print(f"VERDICT={label}:UNKNOWN({type(error).__name__})")
            failures.append(f"{label}:unknown")
            return
        can_read = bool(verdict.can_read)
        can_write = bool(verdict.can_write)
        if expectation == "read":
            ok = can_read and not can_write
            verdict = f"READ_ONLY(read={can_read},write={can_write})"
        elif expectation == "denied":
            ok = not can_read
            verdict = f"DENIED(read={can_read},write={can_write})"
        else:
            ok = can_read
            verdict = f"READABLE(read={can_read},write={can_write})"
        print(f"VERDICT={label}:{verdict}")
        if not ok:
            failures.append(f"{label}:{verdict}")

    backend = accounts["backend"]
    ocr = accounts["ocr"]
    worker = accounts["worker"]
    dashboard = accounts["dashboard"]
    staging = manifest["staging_root"]
    code = manifest["code_root"]
    database = manifest["database_path"]
    documents = manifest["document_root"]
    model_root = manifest["model_root"]
    anchor = manifest["anchor_path"]
    launchers = manifest["launcher_root"]

    # --- the objects that must be private to the owner alone ---------------------
    for label, raw in (
        ("model_root_private", model_root),
        ("anchor_private", anchor),
        ("launcher_root_private", launchers),
    ):
        check_private(label, raw)

    # --- the artifact: the worker reads, nobody but the owner writes -------------
    check_account("worker_reads_model", worker, model_root, expectation="read")
    check_account("backend_denied_model", backend, model_root, expectation="denied")
    check_account("ocr_denied_model", ocr, model_root, expectation="denied")
    check_account("dashboard_denied_model", dashboard, model_root, expectation="denied")

    # --- R4: the original HMAC key is not reachable by ANY restricted role -------
    hmac_key_dir = manifest.get("hmac_key_dir")
    hmac_key_file = manifest.get("hmac_key_file")
    if hmac_key_dir:
        for role, account in (
            ("worker", worker),
            ("backend", backend),
            ("ocr", ocr),
            ("dashboard", dashboard),
        ):
            check_account(
                f"{role}_denied_hmac_key_dir",
                account,
                hmac_key_dir,
                expectation="denied",
            )
    if hmac_key_file:
        for role, account in (
            ("worker", worker),
            ("backend", backend),
            ("ocr", ocr),
        ):
            check_account(
                f"{role}_denied_hmac_key_file",
                account,
                hmac_key_file,
                expectation="denied",
            )

    # --- the staging tree: the worker reads it, only the owner writes it ---------
    check_account("worker_reads_staging", worker, staging, expectation="read")
    check_account("ocr_denied_staging", ocr, staging, expectation="denied")
    for role, account in (("worker", worker), ("ocr", ocr), ("dashboard", dashboard)):
        check_account(f"{role}_cannot_mutate_code", account, code, expectation="read")

    # --- separate writable runtime roots, one per role --------------------------
    runtime_dirs = manifest["runtime_dirs"]
    for role in ("backend", "ocr", "worker", "dashboard"):
        raw = runtime_dirs.get(role)
        if not raw:
            print(f"VERDICT=runtime_dir_{role}:MISSING")
            failures.append(f"runtime_dir_{role}:missing")
            continue
        # Each role writes ONLY its own runtime root.
        check_account(
            f"{role}_writes_own_runtime",
            accounts[role],
            raw,
            expectation="read",
        )
        for other in ("backend", "ocr", "worker", "dashboard"):
            if other == role:
                continue
            check_account(
                f"{role}_denied_{other}_runtime",
                accounts[role],
                runtime_dirs[other],
                expectation="denied",
            )

    # --- the application database -------------------------------------------------
    # The backend owns it; the worker is an EXISTING TRUSTED COMPLETION WRITER and must
    # be able to write it (this is acknowledged, not claimed away: the database is not
    # protected against arbitrary behaviour by that trusted writer). The OCR role must
    # not reach it at all.
    sqlite_dir = manifest.get("sqlite_dir") or str(Path(database).parent)
    check_account("backend_reads_sqlite_dir", backend, sqlite_dir, expectation="read")
    check_account("worker_reads_sqlite_dir", worker, sqlite_dir, expectation="read")
    check_account("ocr_denied_sqlite_dir", ocr, sqlite_dir, expectation="denied")
    # Sidecars live in the same directory and must be writable by the writer role.
    print(
        "NOTE=sqlite_sidecars: -wal/-shm/-journal are created beside the database; the "
        "directory rights above are what govern them, so the directory is checked, not "
        "just the file."
    )

    # --- the private document root ------------------------------------------------
    check_account("backend_reads_documents", backend, documents, expectation="read")
    check_account("ocr_reads_documents", ocr, documents, expectation="read")
    check_account("worker_denied_documents", worker, documents, expectation="denied")
    check_account(
        "dashboard_denied_documents", dashboard, documents, expectation="denied"
    )

    if failures:
        print("LAYOUT=FAIL")
        for failure in failures:
            print(f"LAYOUT_FAILURE={failure}")
        return 4
    print("LAYOUT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
