"""EXPLICIT TEST-ONLY WORKER ENTRY — F05's isolated subprocess, without the production gate.

Why a second entry exists
-------------------------
The production native entry (:func:`a2_seam_native_runner.worker_entry`) must never run a
fabricated trust domain: it is the program the owner launches, and V12's F04 clause --
"no fabricated test may create genuine evidence" -- applies to the program as much as to
the evidence. Its worker gate refuses a test boundary unless the process environment sets
``CARDIOASSIST_A2_ENGINEERING_HARNESS=1``. That variable is exactly what a portable
connected test would have to switch on, and Central's instruction was to stop weakening
the genuine entry and add a TEST-ONLY entry instead.

What this program can and cannot do
-----------------------------------
It shares the *entire* production path with ``worker_entry`` -- the same
``deserialize_spec``, the same staged-source authentication and installation, the same
anchor-manifest digest check, the same ``run_worker``, the same containment self-report,
the same report shape and the same fail-closed exit codes. The difference is two lines:

* the anchors are forced to the test domain (``test_only=True``), and
* the ``EMPIRICAL_ENGINEERING_HARNESS`` flag is set in this process's environment BEFORE
  the accepted worker gate reads it, because that flag is how the accepted gate decides a
  fabricated boundary may run at all.

The forcing is one-way. A spec whose anchors claim an OPERATIONAL domain is REFUSED here
(``test_only_entry_refuses_operational_domain``) rather than downgraded, so this program
cannot be used to run an operational leg even on a host where a real boundary exists. It
also refuses an operational manifest, so the pair of documents must agree.

Every report this program writes carries ``test_only_entry: True`` and
``fabricated_domain: True``, and the custodian-side consumer checks it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

#: Set before the accepted worker gate is imported so a fabricated boundary can run.
#: Named identically to the accepted switch so there is no second vocabulary for it.
HARNESS_ENV = "CARDIOASSIST_A2_ENGINEERING_HARNESS"

TEST_ONLY_ENTRY_NAME = "a2_test_only_entry.py"
TEST_ONLY_SPEC_DIR = "candidate_source_test_only"


def main(argv: list[str] | None = None) -> int:
    import sys

    # Under ``-I -P`` nothing is importable, so the staged tree this file lives in is put
    # on the path explicitly. This adds NOTHING from the repository or from the parent's
    # environment: ``Path(__file__).parent`` is the custodian-staged source directory.
    staged_root = str(Path(__file__).resolve().parent)
    if sys.path[:1] != [staged_root]:
        sys.path.insert(0, staged_root)
    from term1_ai_worker import a2_seam_native_runner as native

    args = list(sys.argv[1:] if argv is None else argv)
    if "--worker" in args:
        args.remove("--worker")
    if "--test-only" not in args:
        # an unrecognised invocation must not fall through to "yes"
        print(json.dumps({"status": "REFUSED",
                          "code": "test_only_entry_not_invoked"}))
        return 2
    args.remove("--test-only")
    if "--spec-file" not in args or "--report-file" not in args:
        print(json.dumps({"status": "REFUSED", "code": "test_only_entry_usage"}))
        return 2
    spec_path = Path(args[args.index("--spec-file") + 1])
    report_path = Path(args[args.index("--report-file") + 1])

    # 1. the two documents must BOTH be in the fabricated domain
    manifest_path = spec_path.parent / native.ANCHOR_MANIFEST_FILENAME
    if not manifest_path.is_file():
        _write(report_path, {"status": "REFUSED",
                             "code": "anchor_manifest_not_staged"})
        return 3
    manifest = native.deserialize_anchor_manifest(manifest_path.read_bytes())
    if manifest["mode"] != native.ANCHOR_MANIFEST_MODE_TEST:
        _write(report_path, {"status": "REFUSED",
                             "code": "test_only_entry_refuses_operational_domain"})
        return 3

    # 2. force the domain in this process, before the gate reads it
    os.environ[HARNESS_ENV] = "1"

    # 3. run the ONE production entry, then label what actually happened
    code = native.worker_entry(spec_path, report_path,
                               running_program=Path(__file__))
    try:
        document = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return code
    if isinstance(document, dict):
        document["test_only_entry"] = True
        document["fabricated_domain"] = True
        document["entry_program"] = TEST_ONLY_ENTRY_NAME
        _write(report_path, document)
    return code


def _write(path: Path, document: dict) -> None:
    Path(path).write_text(json.dumps(document, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
