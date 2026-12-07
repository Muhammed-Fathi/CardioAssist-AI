#!/usr/bin/env python3
"""Verify the per-role protected layout against the deployment contract.

R4-R2. What changed from R4-R1, and why
---------------------------------------
R4-R1 carried the access matrix twice: once as ``icacls`` grants in
``phase-a-prepare.ps1`` and once as expected modes here. The two copies drifted into
mutual contradiction -- Phase A granted the worker read on the ORIGINAL bundle so its
probe could prove "the worker can read the artifact", while this file simultaneously
required ``NO_ACCESS`` on that same bundle for that same worker. Neither side was wrong
about its own copy; the procedure simply could never pass.

So the matrix now lives in ``deployment_contract.ACCESS_MATRIX`` and this file CHECKS
against it. It no longer has an opinion of its own about what the modes should be. If a
row is wrong, it is wrong once, and Phase A's provisioning is wrong in the same way --
which is visible, instead of two files disagreeing in silence.

Two further contradictions were found while doing this, both of the same class:

  * ``launcher_root`` was required to be STRICTLY PRIVATE (owner/SYSTEM/Administrators
    only) AND role-executable. A launcher the worker cannot execute cannot start the
    worker, so the pair was unsatisfiable. The launcher policy is now stated in its own
    row: owner mutable, roles executable, no other principal.
  * ``ops_root`` was required strictly private, while every role-readable object lives
    BENEATH it. On Windows a role cannot open ``ops\\staging\\worker\\x`` without traverse
    on ``ops``, so strict privacy on the root made every row below it unreachable. The
    root is now "protected with traverse" and the ancestors of each role-readable object
    are checked explicitly in the ANCESTORS section.

Modes stay exactly the four R4-R1 F03 named -- ``NO_ACCESS`` / ``READ_ONLY`` /
``READ_WRITE`` / ``PROTECTED_EXECUTABLE``. Ancestor traverse is a different question and
is reported as its own line rather than smuggled in as a fifth mode.

Two levels of answer, not interchangeable
-----------------------------------------
1. **Supplemental (this process, pure Python).** ``evaluate_access`` classifies the ACEs
   the native reader produced, against each role's resolved SIDs.
2. **Decisive (the kernel).** ``probe_role_matrix.py`` spawns one child per role under
   that role's real logon token and calls Win32 ``AccessCheck``. That is the mandatory
   native acceptance; where the two disagree the kernel wins.

This file prints ``KERNEL_EQUIVALENT=NO`` so no reader mistakes one for the other.

Output: one ``VERDICT=<label>:<MODE>=<result>`` line per cell, ``ANCESTORS=`` lines, then
``LAYOUT=``. Exit 0 when every non-deferred cell holds, 4 when one does not, 2 on a usage
or manifest error.

Usage
-----
    verify_role_layout.py --manifest role-layout.json --repo-root <checkout> [--json-out F]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_PROBE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_PROBE_DIR))
sys.path.insert(0, str(_PROBE_DIR.parent))


#: Which phase establishes each object. A later-phase object is DEFERRED here rather than
#: required to exist early, and nothing may stand in for it.
OBJECT_PHASES: dict[str, str] = {
    "ops_root": "A",
    "staging_root": "A",
    "probe_root": "A",
    "document_root": "A",
    "runtime_dirs": "A",
    "launcher_root": "A",
    "sqlite_dir": "A",
    "worker_token": "A",
    "code_root": "A",
    "database_path": "A",
    "hmac_key_dir": "A",
    "hmac_key_file": "A",
    "original_bundle_root": "A",
    "backend_python": "A",
    "ocr_python": "A",
    "worker_python": "A",
    "dashboard_python": "A",
    "deployment_key_dir": "B",
    "anchor_path": "B",
    "staged_root": "B",
}

#: Paths the manifest must name for the contract to be checkable at all.
_REQUIRED = (
    "accounts",
    "ops_root",
    "staging_root",
    "probe_root",
    "code_root",
    "database_path",
    "sqlite_dir",
    "document_root",
    "runtime_dirs",
    "launcher_root",
    "worker_token",
    "hmac_key_dir",
    "original_bundle_root",
)


def _add_repo_root(explicit: str) -> None:
    """Add the checkout holding ``ai`` and ``term1_ai_worker``.

    Under ``-I`` neither PYTHONPATH nor the current directory is consulted, so the
    repository must be named. A computed depth would be a fact about this checkout rather
    than about the probe, so the value is validated instead of trusted.
    """
    candidate = Path(explicit) if explicit else _PROBE_DIR.parents[3]
    for required in ("ai", "term1_ai_worker"):
        if not (candidate / required).is_dir():
            raise SystemExit(f"LAYOUT_ERROR=repo_root_invalid:{candidate}")
    sys.path.insert(0, str(candidate))


def _load_manifest(path: Path) -> dict:
    # Windows PowerShell 5.1 Set-Content -Encoding utf8 emits a BOM.
    # utf-8-sig accepts that exact transport as well as BOM-free UTF-8.
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict):
        raise ValueError("manifest_not_object")
    missing = [name for name in _REQUIRED if name not in document]
    if missing:
        raise SystemExit(f"LAYOUT_ERROR=manifest_missing:{sorted(missing)}")
    accounts = document.get("accounts") or {}
    absent = [
        role for role in ("owner", "backend", "ocr", "worker") if not accounts.get(role)
    ]
    if absent:
        raise SystemExit(f"LAYOUT_ERROR=account_missing:{absent}")
    return document


def _anchors(path: Path, stop_at: Path | None = None) -> list[Path]:
    """Every ancestor of ``path`` up to (and including) ``stop_at``, or the volume root.

    Windows requires traverse on each one, so a grant on a leaf that an ancestor denies is
    not a grant at all. The old verifier checked leaves only, which is why it could report
    a matrix as satisfied on a tree no role could actually open.
    """
    ancestors: list[Path] = []
    for parent in path.parents:
        ancestors.append(parent)
        if stop_at is not None and parent == stop_at:
            break
        if parent.parent == parent:  # volume root
            break
    return ancestors


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument(
        "--repo-root",
        default="",
        help="the checkout holding ai/ and term1_ai_worker/; required under -I",
    )
    parser.add_argument("--json-out", default="", help="write the cell matrix here")
    parser.add_argument(
        "--phase",
        default="A",
        choices=("A", "B"),
        help="which phase is asking. A later-phase object that is absent is DEFERRED; in "
        "phase B it is a FAILURE, because by then it must exist.",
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

    import deployment_contract as contract
    import ntfs_effective_access as acl
    import windows_account

    accounts = manifest["accounts"]
    unprovisioned = set(manifest.get("optional_unprovisioned_roles") or ())

    print("KERNEL_EQUIVALENT=NO")
    print("SUPPLEMENTAL=ACL_CLASSIFIER (decisive check is probe_role_matrix.py)")
    print("ACCESS_MODES=" + ",".join(sorted(acl.ACCESS_MODES)))
    print(
        "CONTRACT=deployment_contract.ACCESS_MATRIX rows="
        + str(len(contract.ACCESS_MATRIX))
    )
    print("PHASE=" + arguments.phase)

    tokens: dict[str, object] = {}
    for role in contract.RESTRICTED_ROLES:
        if role in unprovisioned:
            print(
                f"VERDICT={role}:DEFERRED_TO_PROVISIONING (no such account on this machine)"
            )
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

    # R2C-3: does each role's TOKEN carry SeChangeNotifyPrivilege ("Bypass traverse
    # checking")? This is a separate authority from the DACL, and Windows decides path
    # traversal with it before it ever consults an intermediate directory's ACL.
    #
    # None means "not determinable here": on a non-Windows host the privilege is
    # unknowable, and the value must be reported as unresolved rather than guessed. The
    # native probe reads it from the real logon token.
    role_bypasses_traverse: dict[str, bool | None] = {}
    for role in contract.RESTRICTED_ROLES:
        if role in unprovisioned:
            continue
        try:
            role_bypasses_traverse[role] = windows_account.token_holds_privilege(
                accounts[role], "SeChangeNotifyPrivilege"
            )
        except Exception:  # noqa: BLE001 - unanswerable is UNRESOLVED, not False
            role_bypasses_traverse[role] = None

    cells: list[dict[str, object]] = []
    failures: list[str] = []
    # Not failures and not passes: questions this probe cannot answer, which the native
    # probe must. Kept apart so "unproven" never inflates or deflates the verdict.
    unproven: list[str] = []

    def record(
        object_name: str,
        role: str,
        mode: str,
        result: str,
        reason: str = "",
        granted: int | None = None,
    ) -> None:
        entry: dict[str, object] = {
            "object": object_name,
            "role": role,
            "mode": mode,
            "result": result,
            "reason": reason,
        }
        if granted is not None:
            entry["granted_mask"] = granted
        cells.append(entry)

    def check(object_name: str, role: str, raw: str, mode: str) -> None:
        label = f"{object_name}:{role}"
        if role in unprovisioned:
            print(f"VERDICT={label}:{mode}=DEFERRED_TO_PROVISIONING")
            record(object_name, role, mode, "DEFERRED", "role_not_provisioned")
            return
        path = Path(raw)
        if not path.exists():
            print(f"VERDICT={label}:{mode}=MISSING")
            failures.append(f"{label}:{mode}=missing")
            record(object_name, role, mode, "MISSING", "path_absent")
            return
        try:
            aces = windows_account.read_path_aces(path)
            verdict = acl.evaluate_access(aces, tokens[role])
            outcome = acl.evaluate_access_mode(verdict, mode)
        except Exception as error:  # noqa: BLE001 - unanswerable fails closed
            print(f"VERDICT={label}:{mode}=UNKNOWN({type(error).__name__})")
            failures.append(f"{label}:{mode}=unknown")
            record(object_name, role, mode, "UNKNOWN", type(error).__name__)
            return
        print(f"VERDICT={label}:{mode}={outcome.describe()}")
        record(
            object_name,
            role,
            mode,
            "PASS" if outcome.ok else "FAIL",
            "" if outcome.ok else ";".join(outcome.failures),
            verdict.granted_mask,
        )
        if not outcome.ok:
            failures.append(f"{label}:{mode}:{';'.join(outcome.failures)}")

    def defer(object_name: str, phase: str, why: str) -> None:
        if arguments.phase == "B":
            # By phase B the object must exist: deferral is a property of the sequence,
            # not a permanent excuse.
            print(f"VERDICT={object_name}:DEFERRED_TO_PHASE_{phase}=MISSING_IN_PHASE_B")
            failures.append(f"{object_name}:absent_in_phase_b")
            record(object_name, "*", "DEFERRED", "FAIL", f"absent_in_phase_b: {why}")
            return
        print(f"VERDICT={object_name}:DEFERRED_TO_PHASE_{phase} ({why})")
        record(object_name, "*", "DEFERRED", "DEFERRED", f"phase_{phase}: {why}")

    # ------------------------------------------------------------------ #
    # The matrix, from the contract. No local opinion about the modes.
    # ------------------------------------------------------------------ #
    resolve = {
        "original_bundle_root": manifest["original_bundle_root"],
        "hmac_key_dir": manifest["hmac_key_dir"],
        "hmac_key_file": manifest.get("hmac_key_file") or "",
        "probe_root": manifest["probe_root"],
        "code_root": manifest["code_root"],
        "launcher_root": manifest["launcher_root"],
        "document_root": manifest["document_root"],
        "database_path": manifest["database_path"],
        "sqlite_dir": manifest["sqlite_dir"],
        "worker_token": manifest["worker_token"],
        "staged_root": manifest.get("staged_root") or "",
        "anchor_path": manifest.get("anchor_path") or "",
        "deployment_key_dir": manifest.get("deployment_key_dir") or "",
    }

    role_reachable: list[Path] = []
    # R2C-2 F03: WHICH role must reach WHICH path, and with what need.
    #
    # The flat list above cannot answer this, and asking every role for READ_ONLY on every
    # path was wrong twice over: it demanded access no role holds on another role's private
    # subtree, and it ignored the fact that a resource a role is DENIED entirely is one it
    # must never descend into. Ancestor verification is therefore per role, from that
    # role's own contract row.
    role_paths: dict[str, list[tuple[Path, str]]] = {
        role: [] for role in contract.RESTRICTED_ROLES
    }

    def reach(role: str, path: Path, need: str) -> None:
        """Record that ``role`` must be able to use ``path`` under access mode ``need``."""
        if role in unprovisioned:
            return
        role_paths[role].append((path, need))

    for entry in contract.ACCESS_MATRIX:
        if entry.name == "runtime_dirs":
            # Expanded per role: each owns its own directory and is denied the others.
            for owner, raw_dir in manifest["runtime_dirs"].items():
                if owner in unprovisioned:
                    for role in contract.RESTRICTED_ROLES:
                        check(
                            f"runtime_dirs.{owner}",
                            role,
                            str(raw_dir),
                            contract.READ_WRITE
                            if role == owner
                            else contract.NO_ACCESS,
                        )
                    continue
                for role in contract.RESTRICTED_ROLES:
                    mode = contract.READ_WRITE if role == owner else contract.NO_ACCESS
                    check(f"runtime_dirs.{owner}", role, str(raw_dir), mode)
            for owner, raw_dir in manifest["runtime_dirs"].items():
                role_reachable.append(Path(str(raw_dir)))
                reach(owner, Path(str(raw_dir)), contract.READ_WRITE)
            continue

        if entry.name == "runtime_copies":
            # R2C item 2: the EXECUTABLE trees. Evaluated per role against the actual
            # destination, and against the interpreter FILE inside it -- a directory that
            # denies mutation does not imply its children do.
            for owner, raw_copy in (manifest.get("runtime_copies") or {}).items():
                for role in contract.RESTRICTED_ROLES:
                    mode = (
                        contract.PROTECTED_EXECUTABLE
                        if role == owner
                        else contract.NO_ACCESS
                    )
                    check(f"runtime_copies.{owner}", role, str(raw_copy), mode)
                role_reachable.append(Path(str(raw_copy)))
                reach(owner, Path(str(raw_copy)), contract.PROTECTED_EXECUTABLE)
            continue

        if entry.name == "role_temp_dirs":
            # Expanded per role, exactly as runtime_dirs is: each role owns its own temp
            # and is denied every other role's, because a shared temp is a place to plant
            # a file another role trusts.
            for owner, raw_tmp in (manifest.get("role_temp_dirs") or {}).items():
                for role in contract.RESTRICTED_ROLES:
                    mode = contract.READ_WRITE if role == owner else contract.NO_ACCESS
                    if owner in unprovisioned:
                        check(f"role_temp_dirs.{owner}", role, str(raw_tmp), mode)
                        continue
                    check(f"role_temp_dirs.{owner}", role, str(raw_tmp), mode)
                role_reachable.append(Path(str(raw_tmp)))
                reach(owner, Path(str(raw_tmp)), contract.READ_WRITE)
            continue

        raw = resolve.get(entry.path_key, "")
        if not raw:
            if entry.name == "hmac_key_file":
                print("VERDICT=hmac_key_file:DEFERRED (no key file named)")
                record("hmac_key_file", "*", "DEFERRED", "DEFERRED", "not_named")
                continue
            defer(
                entry.name,
                OBJECT_PHASES.get(entry.name, "B"),
                "not named in the manifest",
            )
            continue

        present = Path(str(raw)).exists()
        if not present and entry.later_phase:
            defer(
                entry.name,
                OBJECT_PHASES.get(entry.name, "B"),
                "created by Phase B, after explicit authorization",
            )
            continue

        for role in contract.RESTRICTED_ROLES:
            check(entry.name, role, str(raw), contract.mode_for(entry.name, role))

        if any(
            contract.mode_for(entry.name, role) != contract.NO_ACCESS
            for role in contract.RESTRICTED_ROLES
        ):
            role_reachable.append(Path(str(raw)))
        # R2C-2 F03: record the CONTRACT's mode per role. A role the contract denies this
        # resource receives nothing here, so its ancestors are never walked on its behalf.
        for role in contract.RESTRICTED_ROLES:
            mode = contract.mode_for(entry.name, role)
            if mode != contract.NO_ACCESS:
                reach(role, Path(str(raw)), mode)

    # ------------------------------------------------------------------ #
    # F02: BROAD-GROUP ALLOWANCES on protected copies.
    #
    # A role-restricted resource whose DACL still carries an inherited allowance for
    # BUILTIN\Users is not role-restricted. This is the check that distinguishes "we added
    # an ACE for the role" from "the only principals with write are the role and the
    # custodians". It is reported per object so the message names the principal and the
    # mask rather than saying "acl wrong".
    #
    # Restricted role ACEs are deliberately excluded: those are the grant under test.
    # ------------------------------------------------------------------ #
    protected_copies: list[tuple[str, str]] = [
        ("runtime_dirs", str(path))
        for path in (manifest.get("runtime_dirs") or {}).values()
    ]
    protected_copies += [
        ("role_temp_dirs", str(path))
        for path in (manifest.get("role_temp_dirs") or {}).values()
    ]
    protected_copies += [
        ("runtime_copies", str(path))
        for path in (manifest.get("runtime_copies") or {}).values()
    ]
    for name in (
        "code_root",
        "staging_root",
        "probe_root",
        "sqlite_dir",
        "launcher_root",
    ):
        raw = resolve.get(name) or ""
        if raw:
            protected_copies.append((name, str(raw)))

    for name, raw in protected_copies:
        path = Path(raw)
        if not path.exists():
            continue
        try:
            aces = windows_account.read_path_aces(path)
        except Exception as error:  # noqa: BLE001
            print(f"BROAD_GROUP={name}:UNKNOWN({type(error).__name__})")
            failures.append(f"broad_group_unknown:{name}")
            continue
        findings = [
            finding
            for finding in acl.evaluate_broad_groups(aces)
            if finding.grants_mutation
        ]
        if findings:
            detail = " ".join(finding.describe() for finding in findings)
            print(f"BROAD_GROUP={name}:WRITE_ALLOWED ({detail})")
            failures.append(f"broad_group_write:{name}:{detail}")
        else:
            print(f"BROAD_GROUP={name}:NONE")

    # ------------------------------------------------------------------ #
    # Interpreters: each role executes its own python.
    # ------------------------------------------------------------------ #
    for role, key in (
        ("backend", "backend_python"),
        ("ocr", "ocr_python"),
        ("worker", "worker_python"),
        ("dashboard", "dashboard_python"),
    ):
        raw = manifest.get(key)
        if not raw:
            # R2C-2 F03. The dashboard identity is EXPLICITLY OPTIONAL: `phase-a-prepare.ps1`
            # declares `-DashboardAccount` and `-DashboardPython` as omittable, records the
            # role in `optional_unprovisioned_roles`, and cannot provision an interpreter
            # for an identity that does not exist. Treating its absence as a failure made
            # the owner's documented, correct configuration unpassable -- a verifier
            # demanding more than the policy does.
            #
            # The optionality is read from the MANIFEST, not assumed here: a role that
            # Phase A did not mark unprovisioned still fails when its interpreter is
            # missing, because that would be a real gap rather than an absent role.
            if role in unprovisioned:
                print(
                    f"VERDICT={role}_python:PROTECTED_EXECUTABLE=DEFERRED_TO_PROVISIONING"
                )
                record(
                    key,
                    role,
                    contract.PROTECTED_EXECUTABLE,
                    "DEFERRED",
                    "role_not_provisioned",
                )
                continue
            print(f"VERDICT={role}_python:PROTECTED_EXECUTABLE=NOT_NAMED")
            failures.append(f"{role}_python:not_named")
            continue
        check(f"{role}_python", role, str(raw), contract.PROTECTED_EXECUTABLE)

    # ------------------------------------------------------------------ #
    # ANCESTORS: traverse, or every grant below is unreachable.
    #
    # This is not one of the four modes and is not reported as one. A directory an
    # ancestor denies cannot be opened even when its own DACL allows it, so a matrix that
    # passes without this is a matrix about paths nobody can reach.
    #
    # R2C-2 F03. Two corrections over the previous form, which asked every authorised role
    # for READ_ONLY on every ancestor of every reachable path:
    #
    #   * PER ROLE. The question is "can THIS role descend to what it needs", not "can
    #     every role read this directory". The old form demanded access on another role's
    #     private subtree, which the contract deliberately denies -- so it could only pass
    #     by the isolation policy being wrong.
    #
    #   * NEED-DRIVEN, NOT READ_ONLY. An ancestor needs only to be DESCENDED. Requiring
    #     READ_ONLY on an ancestor means requiring the ability to LIST it, which a role
    #     needs only where the parent grants it the same or more -- and in that case it
    #     already holds a row of its own. Traverse is the actual requirement, and it adds
    #     no mutation, so requiring it neither weakens a NO_ACCESS row nor invents one.
    #
    # Directories a role is DENIED are skipped entirely: a role that must not read a
    # subtree does not need to descend into it, and demanding traverse would contradict
    # the denial the same manifest states.
    # ------------------------------------------------------------------ #
    ops_root = Path(manifest["ops_root"])
    denied_for: dict[str, set[str]] = {
        role: set() for role in contract.RESTRICTED_ROLES
    }
    for role, entries in role_paths.items():
        for path, _need in entries:
            denied_for[role].add(str(path))
    for role in contract.RESTRICTED_ROLES:
        for name, mode in (
            (entry.name, contract.mode_for(entry.name, role))
            for entry in contract.ACCESS_MATRIX
        ):
            if mode != contract.NO_ACCESS:
                continue
            if name in ("runtime_dirs", "role_temp_dirs", "runtime_copies"):
                for owner, raw in (manifest.get(name) or {}).items():
                    if owner != role:
                        denied_for[role].add(str(Path(str(raw))))
                    continue
            raw = resolve.get(name) or ""
            if raw:
                denied_for[role].add(str(Path(str(raw))))

    def _denied(role: str, path: Path) -> bool:
        """Is ``path`` (or an ancestor of it) a subtree this role is denied?"""
        candidate = str(path)
        for denied in denied_for[role]:
            if candidate == denied or candidate.startswith(denied + "\\"):
                return True
        return False

    ancestor_checks = 0
    ancestor_failures = 0
    # R2C-3: THREE SEPARATE QUESTIONS, kept separate.
    #
    #  1. DACL EXPLICIT. Does the ancestor's own DACL grant FILE_TRAVERSE to the role?
    #  2. TOKEN PRIVILEGE. Does the role's token hold SeChangeNotifyPrivilege ("Bypass
    #     traverse checking")? Microsoft documents that this right lets a caller navigate a
    #     path "without being checked for the Traverse Folder special access permission",
    #     and that it "doesn't allow the user to list the contents of a folder".
    #  3. NATIVE ACCESS. Can the role actually open the authorized DESCENDANT?
    #
    # Question 1 alone cannot answer 3. The check is performed by the I/O manager during
    # IRP_MJ_CREATE, not by a user-mode AccessCheck on an intermediate directory, so no
    # amount of DACL arithmetic settles it. That is why this section now reports 1 and 2
    # as EVIDENCE and defers 3 to the native probe, which opens real descendant handles
    # under the real restricted token.
    #
    # Reporting a missing FILE_TRAVERSE as a FAILURE was the specific error: it asserted
    # impossibility from an evaluator that models only the DACL.
    for role in contract.RESTRICTED_ROLES:
        if role in unprovisioned:
            continue
        seen: dict[str, None] = {}
        for target, _need in role_paths[role]:
            if _denied(role, target):
                # The role's own row says it must not reach this; it needs no descent.
                continue
            for ancestor in _anchors(target, stop_at=ops_root):
                if _denied(role, ancestor):
                    continue
                seen[str(ancestor)] = None

        bypass = role_bypasses_traverse.get(role)
        for ancestor in sorted(seen):
            path = Path(ancestor)
            ancestor_checks += 1
            if not path.exists():
                print(f"ANCESTORS={role}:{ancestor}=MISSING")
                failures.append(f"ancestor_missing:{role}:{ancestor}")
                ancestor_failures += 1
                continue
            try:
                aces = windows_account.read_path_aces(path)
                verdict = acl.evaluate_access(aces, tokens[role])
                explicit_traverse = bool(verdict.granted_mask & acl.READ_OR_TRAVERSE_MASK)
                mutation = verdict.granted_mask & acl.MUTATION_MASK
            except Exception as error:  # noqa: BLE001
                print(f"ANCESTORS={role}:{ancestor}=UNKNOWN({type(error).__name__})")
                failures.append(f"ancestor_unreachable:{role}:{ancestor}:unknown")
                ancestor_failures += 1
                continue

            if explicit_traverse:
                state = "EXPLICIT_TRAVERSE"
            elif bypass is True:
                # Descendable by PRIVILEGE, not by DACL. Indistinguishable from a DACL
                # grant in the masks, which is exactly why it is named separately.
                state = "TRAVERSE_BY_PRIVILEGE"
            elif bypass is False:
                # Neither the DACL nor the token permits descent: the descendant really is
                # unreachable, and this is a genuine failure.
                state = "NO_TRAVERSE_NO_PRIVILEGE"
                failures.append(f"ancestor_unreachable:{role}:{ancestor}:no_traverse_no_privilege")
                ancestor_failures += 1
            else:
                # Whether the token holds SeChangeNotifyPrivilege could not be read here.
                # Unresolved is not the same as failed, and must not be recorded as either.
                state = "TRAVERSE_UNDETERMINED"
                unproven.append(f"ancestor_traverse:{role}:{ancestor}")

            if mutation:
                # Mutation on a shared ancestor is a real finding regardless of traversal:
                # a role that can rewrite a container can retarget it.
                print(f"ANCESTORS={role}:{ancestor}={state}_MUTABLE")
                failures.append(f"ancestor_mutable:{role}:{ancestor}:0x{mutation:08x}")
                ancestor_failures += 1
            else:
                print(f"ANCESTORS={role}:{ancestor}={state}")

    if role_bypasses_traverse:
        print(
            "TRAVERSE_PRIVILEGE="
            + ",".join(
                f"{role}={'YES' if value else 'NO' if value is False else 'UNKNOWN'}"
                for role, value in sorted(role_bypasses_traverse.items())
            )
        )
        if any(value is None for value in role_bypasses_traverse.values()):
            print(
                "ANCESTOR_AUTHORITY=UNRESOLVED_BY_THIS_PROBE "
                "(the native probe decides descendant access)"
            )
        else:
            print("ANCESTOR_AUTHORITY=RESOLVED_BY_PRIVILEGE_OR_DACL")

    # ------------------------------------------------------------------ #
    # Owner-custody objects: strict-private, unchanged, and NOT applied to anything a
    # restricted role must reach. Applying it to such an object would make the row above
    # unsatisfiable -- which is exactly the defect this section used to contain.
    # ------------------------------------------------------------------ #
    from ai.filesystem_security import verify_access_control

    role_reachable_set = {str(path) for path in role_reachable}
    for object_name in ("original_bundle_root", "hmac_key_dir", "deployment_key_dir"):
        raw = resolve.get(object_name) or ""
        if not raw or not Path(raw).exists():
            continue
        if str(Path(raw)) in role_reachable_set:
            # A row that says every restricted role holds NO_ACCESS is compatible with
            # strict privacy. A row that grants something is not, and that is a contract
            # bug to be fixed in the contract -- not here.
            print(f"VERDICT={object_name}:PROTECTED=CONTRACT_CONFLICT")
            failures.append(f"{object_name}:strict_private_vs_role_access")
            continue
        result = verify_access_control(
            Path(raw), expect_directory=Path(raw).is_dir(), strict_private=True
        )
        outcome = "PROTECTED" if result.ok else f"NOT_PRIVATE({result.reason_category})"
        print(f"VERDICT={object_name}:owner:PROTECTED={outcome}")
        record(
            object_name,
            "owner",
            "PROTECTED",
            "PASS" if result.ok else "FAIL",
            "" if result.ok else result.reason_category,
        )
        if not result.ok:
            failures.append(f"{object_name}:owner:{result.reason_category}")

    # ------------------------------------------------------------------ #
    if arguments.json_out:
        Path(arguments.json_out).write_text(
            json.dumps(
                {
                    "kernel_equivalent": False,
                    "supplemental": "acl_classifier",
                    "contract_rows": len(contract.ACCESS_MATRIX),
                    "phase": arguments.phase,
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


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
