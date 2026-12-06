#!/usr/bin/env python3
"""Verify the per-role protected layout, with an explicit access MODE per object.

R4-R1 F03. The earlier version asked ``expectation="read"`` for runtime directories
that the procedure itself intends each role to *write*, and "read" was implemented as
``can_read and not can_write``. No writable directory can satisfy that, so those rules
could never prove what they claimed to prove. The vocabulary is now four explicit modes
(``NO_ACCESS`` / ``READ_ONLY`` / ``READ_WRITE`` / ``PROTECTED_EXECUTABLE``), each a
conjunction of required *and* forbidden rights -- see ``ntfs_effective_access``.

Two levels of answer, and they are not interchangeable
------------------------------------------------------
1. **Supplemental (this process, pure Python).** ``evaluate_access`` classifies the ACEs
   the native reader produced, against each role's resolved SIDs. It is deny-first and
   conservative, and it is what runs on any platform, including the POSIX CI this file
   is tested on.
2. **Decisive (the kernel).** ``probe_role_matrix.py`` spawns one child per role, each
   running under that role's *real* logon token, and calls Win32 ``AccessCheck`` against
   the object's real security descriptor. That is the mandatory native acceptance, and
   ``phase-a-prepare.ps1`` runs it. Where the two disagree the kernel wins.

This file never claims to be (2). It prints ``KERNEL_EQUIVALENT=NO`` so that no reader
can mistake one for the other.

The matrix
----------
Every restricted role against every object, with the mode that object requires of that
role. There is no object outside the matrix "because it is obvious". An object that does
not exist yet in this phase is reported ``DEFERRED`` with the phase that establishes it;
deferral is allowed only because the manifest names the owning phase (F02's acyclic
sequencing, enforced here rather than described).

Output is one ``VERDICT=<label>:<MODE>=<result>`` line per cell, then ``LAYOUT=``.
Exit 0 when every non-deferred cell holds, 4 when one does not, 2 on a usage error.

Usage
-----
    verify_role_layout.py --manifest role-layout.json [--json-out FILE]

The manifest is written by Phase A from the owner's own inputs; it names every path and
every account. Nothing is guessed and no drive-wide enumeration is performed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# The probes live in ``probes/``; ``ntfs_effective_access.py`` lives one level up, in the
# package root, because the phase scripts invoke it directly too. Both are added so the
# probe runs with ``-I`` from ANY working directory -- the previous version added only
# ``probes/`` and worked solely by accident when cwd happened to be the package root.
_PROBE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_PROBE_DIR))
sys.path.insert(0, str(_PROBE_DIR.parent))
# The probes are run with ``-I``, which ignores PYTHONPATH AND the current directory. That
# isolation is deliberate -- a package that happens to be installed should not be able to
# change a verdict -- but it also means the repository must be added EXPLICITLY, because
# ``ai.filesystem_security`` lives there. Without this the probe died with
# ``ModuleNotFoundError: No module named 'ai'``, and because the phase script only looked
# at the exit code the failure was indistinguishable from a layout violation.
#
# The root comes from ``--repo-root`` rather than from a hard-coded ``parents[N]``: a probe
# that computes the repository from its own location breaks the moment the package is
# copied, and a fixed depth is a fact about this checkout rather than about the probe.
def _add_repo_root(explicit: str) -> None:
    candidate = Path(explicit) if explicit else _PROBE_DIR.parents[3]
    for required in ("ai", "term1_ai_worker"):
        if not (candidate / required).is_dir():
            raise SystemExit(f"LAYOUT_ERROR=repo_root_invalid:{candidate}")
    sys.path.insert(0, str(candidate))

#: Every role a layout must name. ``owner`` is not a restricted role; it is named because
#: a layout that cannot say who the owner is cannot say what "private" means.
ROLES: tuple[str, ...] = ("owner", "backend", "ocr", "worker", "dashboard")

#: The identities a process actually RUNS as -- the only ones whose effective access is a
#: security claim rather than a statement about the owner's own token.
RESTRICTED_ROLES: tuple[str, ...] = ("backend", "ocr", "worker", "dashboard")

PHASE_A = "A"
PHASE_B = "B"

#: Which phase establishes each object. Anything a later phase creates is DEFERRED here
#: rather than required to exist early (F02), and nothing may stand in for it.
OBJECT_PHASES: dict[str, str] = {
    "ops_root": PHASE_A,
    "staging_root": PHASE_A,
    "code_root": PHASE_A,
    "database_path": PHASE_A,
    "document_root": PHASE_A,
    "runtime_dirs": PHASE_A,
    "launcher_root": PHASE_A,
    "worker_python": PHASE_A,
    "backend_python": PHASE_A,
    "ocr_python": PHASE_A,
    "dashboard_python": PHASE_A,
    "hmac_key_dir": PHASE_A,
    "hmac_key_file": PHASE_A,
    "original_bundle_root": PHASE_A,
    "deployment_key_dir": PHASE_B,
    "anchor_path": PHASE_B,
    "staged_root": PHASE_B,
}

_REQUIRED = (
    "accounts",
    "ops_root",
    "staging_root",
    "code_root",
    "database_path",
    "document_root",
    "runtime_dirs",
    "launcher_root",
    "hmac_key_dir",
    "original_bundle_root",
)


def _load_manifest(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    missing = [name for name in _REQUIRED if name not in document]
    if missing:
        raise SystemExit(f"LAYOUT_ERROR=manifest_missing:{sorted(missing)}")
    accounts = document.get("accounts") or {}
    absent = [role for role in ROLES if not accounts.get(role)]
    if absent:
        raise SystemExit(f"LAYOUT_ERROR=account_missing:{absent}")
    return document


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument(
        "--repo-root",
        default="",
        help="the checkout holding ai/ and term1_ai_worker/; required under -I, where "
        "PYTHONPATH is ignored",
    )
    parser.add_argument(
        "--json-out",
        default="",
        help="write the machine-readable cell matrix here as well as printing it",
    )
    arguments = parser.parse_args(argv)

    try:
        manifest = _load_manifest(Path(arguments.manifest))
    except SystemExit:
        raise
    except (OSError, ValueError, KeyError) as error:
        print(
            f"LAYOUT_ERROR=manifest_unreadable:{type(error).__name__}", file=sys.stderr
        )
        return 2

    _add_repo_root(arguments.repo_root)

    accounts = manifest["accounts"]
    # R4-R1 F02/F06: a role the manifest records as unprovisioned is not evaluated -- and
    # it is not silently treated as passing either. Every cell that would have been
    # checked for it is reported DEFERRED with the reason, so the matrix shows the gap.
    unprovisioned = set(manifest.get("optional_unprovisioned_roles") or ())

    import ntfs_effective_access as acl
    import windows_account

    from ai.filesystem_security import verify_access_control

    print("KERNEL_EQUIVALENT=NO")
    print("SUPPLEMENTAL=ACL_CLASSIFIER (decisive check is probe_role_matrix.py)")
    print("ACCESS_MODES=" + ",".join(sorted(acl.ACCESS_MODES)))

    tokens: dict[str, object] = {}
    for role in RESTRICTED_ROLES:
        if role in unprovisioned:
            print(f"VERDICT={role}:DEFERRED_TO_PROVISIONING (no such account on this machine)")
            continue
        try:
            user_sid, group_sids = windows_account.resolve_account_token(accounts[role])
        except Exception as error:  # noqa: BLE001
            print(
                f"LAYOUT_ERROR=account_unresolvable:{role}:{type(error).__name__}",
                file=sys.stderr,
            )
            return 2
        tokens[role] = acl.TokenView(user_sid=user_sid, group_sids=tuple(group_sids))

    cells: list[dict[str, object]] = []
    failures: list[str] = []

    def check(object_name: str, role: str, raw: str, mode: str) -> None:
        label = f"{object_name}:{role}"
        if role in unprovisioned:
            # Not evaluated and not counted as a pass. The record says which role and
            # why, so the missing identity is visible in the verdict rather than in the
            # reader's assumptions.
            print(f"VERDICT={label}:{mode}=DEFERRED_TO_PROVISIONING")
            cells.append(
                {
                    "object": object_name,
                    "role": role,
                    "mode": mode,
                    "result": "DEFERRED",
                    "reason": "role_not_provisioned",
                }
            )
            return
        path = Path(raw)
        if not path.exists():
            # A missing object is never a pass, even at NO_ACCESS: "cannot reach what is
            # not there" is not a security property, it is a sequencing bug or an
            # unproven claim.
            print(f"VERDICT={label}:{mode}=MISSING")
            failures.append(f"{label}:{mode}=missing")
            cells.append(
                {
                    "object": object_name,
                    "role": role,
                    "mode": mode,
                    "result": "MISSING",
                    "reason": "path_absent",
                }
            )
            return
        try:
            aces = windows_account.read_path_aces(path)
            verdict = acl.evaluate_access(aces, tokens[role])
            outcome = acl.evaluate_access_mode(verdict, mode)
        except Exception as error:  # noqa: BLE001 - unanswerable fails closed
            print(f"VERDICT={label}:{mode}=UNKNOWN({type(error).__name__})")
            failures.append(f"{label}:{mode}=unknown")
            cells.append(
                {
                    "object": object_name,
                    "role": role,
                    "mode": mode,
                    "result": "UNKNOWN",
                    "reason": type(error).__name__,
                }
            )
            return
        print(f"VERDICT={label}:{mode}={outcome.describe()}")
        cells.append(
            {
                "object": object_name,
                "role": role,
                "mode": mode,
                "result": "PASS" if outcome.ok else "FAIL",
                "reason": "" if outcome.ok else ";".join(outcome.failures),
                "granted_mask": verdict.granted_mask,
            }
        )
        if not outcome.ok:
            failures.append(f"{label}:{mode}:{';'.join(outcome.failures)}")

    def check_private(object_name: str, raw: str) -> None:
        """The strict-private question, unchanged: owner/SYSTEM/Administrators only."""
        path = Path(raw)
        label = f"{object_name}:owner"
        if not path.exists():
            print(f"VERDICT={label}:PROTECTED=MISSING")
            failures.append(f"{label}:missing")
            return
        result = verify_access_control(
            path, expect_directory=path.is_dir(), strict_private=True
        )
        outcome = "PROTECTED" if result.ok else f"NOT_PRIVATE({result.reason_category})"
        print(f"VERDICT={label}:PROTECTED={outcome}")
        cells.append(
            {
                "object": object_name,
                "role": "owner",
                "mode": "PROTECTED",
                "result": "PASS" if result.ok else "FAIL",
                "reason": "" if result.ok else result.reason_category,
            }
        )
        if not result.ok:
            failures.append(f"{label}:{result.reason_category}")

    def defer(object_name: str, phase: str, why: str) -> None:
        print(f"VERDICT={object_name}:DEFERRED_TO_PHASE_{phase} ({why})")
        cells.append(
            {
                "object": object_name,
                "role": "*",
                "mode": "DEFERRED",
                "result": "DEFERRED",
                "reason": f"phase_{phase}: {why}",
            }
        )

    # ------------------------------------------------------------------ #
    # A. objects that must be private to the owner alone
    # ------------------------------------------------------------------ #
    # The ORIGINAL artifact and the ORIGINAL key are owner custody. Nothing here grants
    # the worker anything on them: the worker consumes the attested STAGED copy, so its
    # read access belongs to staged_root below, not to the original bundle. That
    # asymmetry is the point of the R4 staging step, and its absence was F02's defect.
    check_private("ops_root", manifest["ops_root"])
    check_private("launcher_root", manifest["launcher_root"])
    check_private("original_bundle_root", manifest["original_bundle_root"])

    # ------------------------------------------------------------------ #
    # B. original private materials: NO restricted role may reach them
    # ------------------------------------------------------------------ #
    for object_name in ("original_bundle_root", "hmac_key_dir", "hmac_key_file"):
        raw = manifest.get(object_name)
        if not raw:
            if object_name == "hmac_key_file":
                print("VERDICT=hmac_key_file:DEFERRED (no key file named)")
                continue
            raise SystemExit(f"LAYOUT_ERROR=manifest_value_missing:{object_name}")
        for role in RESTRICTED_ROLES:
            check(object_name, role, str(raw), acl.NO_ACCESS)

    deployment_key_dir = manifest.get("deployment_key_dir")
    if deployment_key_dir and Path(str(deployment_key_dir)).exists():
        for role in RESTRICTED_ROLES:
            check("deployment_key_dir", role, str(deployment_key_dir), acl.NO_ACCESS)
    else:
        defer(
            "deployment_key_dir",
            PHASE_B,
            "created by key init, which has not been authorized",
        )

    # ------------------------------------------------------------------ #
    # C. the staged artifact and its public anchor
    # ------------------------------------------------------------------ #
    staged_root = manifest.get("staged_root")
    if staged_root and Path(str(staged_root)).exists():
        check("staged_root", "worker", str(staged_root), acl.READ_ONLY)
        for role in ("backend", "ocr", "dashboard"):
            check("staged_root", role, str(staged_root), acl.NO_ACCESS)
    else:
        defer("staged_root", PHASE_B, "populated by stage, after attestation")

    # The anchor is a PUBLIC key file the worker MUST read: a worker that cannot read its
    # own authority cannot verify anything. It is not private; it is read-only, and the
    # worker is the only restricted role that reads it.
    anchor_path = manifest.get("anchor_path")
    if anchor_path and Path(str(anchor_path)).exists():
        check("anchor_path", "worker", str(anchor_path), acl.READ_ONLY)
        for role in ("backend", "ocr", "dashboard"):
            check("anchor_path", role, str(anchor_path), acl.NO_ACCESS)
    else:
        defer("anchor_path", PHASE_B, "rendered by key anchor, which is not authorized")

    # ------------------------------------------------------------------ #
    # D. code and launchers: executable, never mutable by a restricted role
    # ------------------------------------------------------------------ #
    for role in RESTRICTED_ROLES:
        check("code_root", role, manifest["code_root"], acl.PROTECTED_EXECUTABLE)
    for role in ("backend", "ocr", "worker"):
        check(
            "launcher_root", role, manifest["launcher_root"], acl.PROTECTED_EXECUTABLE
        )

    # ------------------------------------------------------------------ #
    # E. interpreters: each role executes its OWN python
    # ------------------------------------------------------------------ #
    python_by_role = {
        "backend": manifest.get("backend_python"),
        "ocr": manifest.get("ocr_python"),
        "worker": manifest.get("worker_python"),
        "dashboard": manifest.get("dashboard_python"),
    }
    for role, raw in python_by_role.items():
        if not raw:
            print(f"VERDICT={target(role)}:PROTECTED_EXECUTABLE=NOT_NAMED")
            failures.append(f"{role}_python:not_named")
            continue
        check(f"{role}_python", role, str(raw), acl.PROTECTED_EXECUTABLE)

    # ------------------------------------------------------------------ #
    # F. runtime directories: each role WRITES its own, is denied the others
    # ------------------------------------------------------------------ #
    runtime_dirs = manifest["runtime_dirs"]
    for role in RESTRICTED_ROLES:
        raw = runtime_dirs.get(role)
        if not raw:
            print(f"VERDICT=runtime_dirs.{role}:READ_WRITE=NOT_NAMED")
            failures.append(f"runtime_dirs.{role}:not_named")
            continue
        check(f"runtime_dirs.{role}", role, str(raw), acl.READ_WRITE)
        for other in RESTRICTED_ROLES:
            if other == role:
                continue
            check(
                f"runtime_dirs.{other}", role, str(runtime_dirs[other]), acl.NO_ACCESS
            )

    # ------------------------------------------------------------------ #
    # G. the database and its SQLite sidecars
    # ------------------------------------------------------------------ #
    # The backend owns the database. The educational worker is an EXISTING, ACCEPTED
    # TRUSTED COMPLETION WRITER: it writes completion evidence and durable results, and
    # this tool RECORDS that grant rather than claiming it away. The database is not
    # protected against arbitrary behaviour by that trusted writer. OCR and the dashboard
    # reach it only through the API, so they hold nothing here.
    check("database_path", "backend", manifest["database_path"], acl.READ_WRITE)
    check("database_path", "worker", manifest["database_path"], acl.READ_WRITE)
    for role in ("ocr", "dashboard"):
        check("database_path", role, manifest["database_path"], acl.NO_ACCESS)

    # Sidecars (-wal/-shm/-journal) are created beside the database, in the DIRECTORY,
    # with names not knowable in advance. So the directory carries the requirement.
    sqlite_dir = manifest.get("sqlite_dir") or str(
        Path(manifest["database_path"]).parent
    )
    check("sqlite_dir", "backend", str(sqlite_dir), acl.READ_WRITE)
    check("sqlite_dir", "worker", str(sqlite_dir), acl.READ_WRITE)
    for role in ("ocr", "dashboard"):
        check("sqlite_dir", role, str(sqlite_dir), acl.NO_ACCESS)
    print(
        "NOTE=sqlite_sidecars: -wal/-shm/-journal are created in the directory above; the "
        "directory mode governs them, which is why it is checked separately."
    )

    # ------------------------------------------------------------------ #
    # H. private documents: backend and OCR write, the worker does not read
    # ------------------------------------------------------------------ #
    check("document_root", "backend", manifest["document_root"], acl.READ_WRITE)
    check("document_root", "ocr", manifest["document_root"], acl.READ_WRITE)
    check("document_root", "worker", manifest["document_root"], acl.NO_ACCESS)
    check("document_root", "dashboard", manifest["document_root"], acl.NO_ACCESS)

    # ------------------------------------------------------------------ #
    if arguments.json_out:
        Path(arguments.json_out).write_text(
            json.dumps(
                {
                    "kernel_equivalent": False,
                    "supplemental": "acl_classifier",
                    "cells": cells,
                    "failures": failures,
                },
                indent=2,
                sort_keys=True,
            ),
            encoding="utf-8",
        )

    deferred = [cell for cell in cells if cell["result"] == "DEFERRED"]
    if failures:
        print("LAYOUT=FAIL")
        for failure in failures:
            print(f"LAYOUT_FAILURE={failure}")
        return 4
    print(f"LAYOUT=PASS cells={len(cells)} deferred={len(deferred)}")
    return 0


def target(role: str) -> str:
    return f"{role}_python"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
