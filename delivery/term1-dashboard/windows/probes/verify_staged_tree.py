#!/usr/bin/env python3
"""Verify the sealed staged tree against the restricted-stage custody policy.

R4-R1 F05, invoked by ``phase-b-authorize.ps1 -Decision stage`` immediately after the
owner applies the DACL. The stage command writes the bytes; this checks that the boundary
around them is real, because "I applied an ACE" and "the boundary holds" are different
claims and only the second one matters.

It evaluates, for the staged root, the staged bundle directory and every staged file:

* the owner is the custodian;
* the DACL is protected (no inherited ACE can widen it later);
* the worker holds read/traverse and NO mutation right;
* no other restricted role holds anything;
* the acceptance marker is present and the inventory is complete.

The policy is ``d4r1_restricted_stage_custody.evaluate_restricted_stage_policy``, which
wraps the accepted ``windows_stage_security`` evaluator. This probe only supplies facts.

Exit codes: ``0`` the tree satisfies the policy   ``2`` it does not (or a usage error)
            ``3`` not Windows.

Run with ``-I``: pass ``--repo-root`` so ``ai`` and ``term1_ai_worker`` are importable.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_PROBE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_PROBE_DIR))
sys.path.insert(0, str(_PROBE_DIR.parent))


def _refuse(code: str) -> int:
    print(f"REFUSED={code}", flush=True)
    return 2


def _add_repo_root(explicit: str) -> None:
    candidate = Path(explicit) if explicit else _PROBE_DIR.parents[3]
    for required in ("ai", "term1_ai_worker"):
        if not (candidate / required).is_dir():
            raise SystemExit(f"REFUSED=repo_root_invalid:{candidate}")
    sys.path.insert(0, str(candidate))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged-root", required=True)
    parser.add_argument("--repo-root", default="")
    parser.add_argument("--custodian-sid", required=True)
    parser.add_argument("--worker-account", required=True)
    arguments = parser.parse_args(argv)

    if sys.platform != "win32":
        # Not a pass and not a failure: the policy is a Windows question and there is no
        # honest answer off Windows. The phase script treats a non-zero exit as a stop.
        print("STAGED_TREE_CHECK=NOT_RUN (windows only)", flush=True)
        return 3

    _add_repo_root(arguments.repo_root)

    from probes import windows_account

    from term1_ai_worker.d4r1_restricted_stage_custody import (
        evaluate_restricted_stage_policy,
        read_stage_descriptor,
    )

    if not arguments.custodian_sid.startswith("S-1-"):
        return _refuse("custodian_sid_not_a_sid")

    worker_sid, _groups = windows_account.resolve_account_token(arguments.worker_account)

    root = Path(arguments.staged_root)
    if not root.is_dir():
        return _refuse(f"staged_root_missing:{root.name}")

    failures: list[str] = []
    objects: list[tuple[Path, bool]] = [(root, True)]
    for child in sorted(root.rglob("*")):
        # A reparse point is refused rather than followed: following it would verify a
        # policy on a different object from the one the worker will open.
        if child.is_symlink():
            failures.append(f"reparse_point_in_staged_tree:{child.name}")
            continue
        objects.append((child, child.is_dir()))

    for path, is_directory in objects:
        label = path.relative_to(root).as_posix() or "."
        try:
            descriptor = read_stage_descriptor(path)
            verdict = evaluate_restricted_stage_policy(
                descriptor["aces"],
                owner_sid=descriptor["owner_sid"],
                custodian_sid=arguments.custodian_sid,
                worker_sid=worker_sid,
                is_directory=is_directory,
                dacl_present=descriptor["dacl_present"],
                dacl_is_null=descriptor["dacl_is_null"],
                dacl_protected=descriptor["dacl_protected"],
            )
        except Exception as error:  # noqa: BLE001 - an unanswerable question fails closed
            print(f"VERDICT={label}=UNKNOWN({type(error).__name__})")
            failures.append(f"{label}:unknown")
            continue
        print(f"VERDICT={label}={verdict.code}")
        if not verdict.ok:
            failures.append(f"{label}:{verdict.code}")

    if failures:
        print("STAGED_TREE=FAIL")
        for failure in failures:
            print(f"STAGED_TREE_FAILURE={failure}")
        return 2
    print(f"STAGED_TREE=PASS objects={len(objects)}")
    print("HISTORICAL_STRICT_PRIVATE=UNCHANGED (this policy is scoped to the staged tree)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
