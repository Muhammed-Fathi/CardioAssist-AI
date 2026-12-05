"""D4-F — focused verification runner for the D4 educational chain.

Runs the D4/D3 focused suites only (no full-repository regression) and prints
the results grouped by **evidence class**. The three classes are never mixed:
that distinction is what keeps this work honest.

  ARENA-FIXTURE   executed here: fabricated synthetic artifact, synthetic
                  inputs, disposable databases. Nothing about the owner's
                  machine, bundle, or keys.
  ARENA-CONTRACT  executed here: the served contract and the default app
                  (fail-closed boundaries), on a disposable database.
  OWNER-LOCAL     NOT executed here and NOT claimed. The genuine run against
                  the owner's original bundle, producer key and Windows shell
                  must be performed by the owner with D4_G_POWERSHELL_RUNBOOK.md.

Usage (from the repository root)::

    .venv/bin/python delivery/term1-shell/scripts/run_d4_focused_suite.py
    .venv/bin/python delivery/term1-shell/scripts/run_d4_focused_suite.py --list
    .venv/bin/python delivery/term1-shell/scripts/run_d4_focused_suite.py --junit d4.xml

Exit code 0 only when every Arena-side class passes. An OWNER-LOCAL line is
printed as ``NOT RUN`` — never as a pass.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Suite:
    """One focused suite and the acceptance criteria it evidences."""

    path: str
    evidence_class: str
    covers: tuple[str, ...]


SUITES: tuple[Suite, ...] = (
    Suite(
        path="tests/experiments/test_term1_d4r1_real_artifact_admission.py",
        evidence_class="FABRICATED-REAL-SHAPED",
        covers=("approved identity pins cannot drift",
                "the SYNTHETIC-only loader still refuses a real-shaped artifact",
                "educational real-artifact admission refuses a non-approved artifact",
                "no deserialization before every gate passes",
                "activation checked BEFORE the bundle is opened",
                "admission document refuses widened scope/tampering/wrong key",
                "no producer key is created",
                "expected pin never derived from the artifact being verified",
                "F01: activation is MANDATORY and revision-bound (no None path)",
                "F02: only the AUTHENTICATED captured bytes are deserialized",
                "F02: substituted model/manifest/sibling bytes are refused"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4r1_educational_activation.py",
        evidence_class="ARENA-FIXTURE",
        covers=("default publication barrier preserved (no grant table -> refuse)",
                "decision binds the ACTUAL HEAD commit/tree and local deployment",
                "dirty tree / moved revision / wrong deployment refused",
                "genuine activation writes both rows via epoch/revocation mechanism",
                "gate re-reads durably: unbound/revoked/wrong-epoch refused",
                "revocation restores the default refusal",
                "result-insert guard still aborts unauthorized inserts",
                "the application never activates itself",
                "F01: bound gate refuses another commit/tree, unbound/incomplete",
                "F01: a hand-edited grant identity does not recompute"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4r1_application_workflow.py",
        evidence_class="GENUINE-APPLICATION + FABRICATED-REAL-SHAPED",
        covers=("default deployment unchanged (no dispatch, zero result rows)",
                "authorized POST /v1/assessments -> persisted snapshot -> dispatch",
                "real isolated worker executes the admitted artifact",
                "scientific validation -> existing atomic completion -> PENDING_REVIEW",
                "authorized doctor projection (RESEARCH_ONLY)",
                "freshly computed score equal to a historical one is admitted",
                "revoked activation / double completion / forged identity refused",
                "ML dependencies never imported by the application process",
                "F03: prepared stage SELECTED explicitly, refused by default",
                "F03: selection is not a bypass (guard/table tampering refused)"),
    ),
    Suite(
        path="tests/experiments/test_term1_d3_scientific_adapter.py",
        evidence_class="ARENA-FIXTURE",
        covers=("D3 compatibility (adapter)", "stored 37-key contract",
                "SHAP scale/tolerance", "LIME quality/suppression"),
    ),
    Suite(
        path="tests/experiments/test_term1_d3_actual_observation_compatibility.py",
        evidence_class="ARENA-FIXTURE",
        covers=("D3-R1 historical-observation compatibility (sanitized fixture)",
                "explicit missing-input handling", "research-only limitations"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4_educational_executor.py",
        evidence_class="ARENA-FIXTURE",
        covers=("fresh request-bound execution", "different-input refusal",
                "cross-assessment replay refusal",
                "historical-observation reuse refusal",
                "calibration/artifact metadata binding",
                "SHAP/LIME validation", "synthetic-only scope",
                "receipt produced inside the execution context"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4_atomic_persistence.py",
        evidence_class="ARENA-FIXTURE",
        covers=("atomic completion to PENDING_REVIEW",
                "existing doctor-review lifecycle entry state",
                "rollback on failure leaves no result row",
                "activation/grant refusal (double gate)",
                "default schema barrier refuses everything",
                "exactly-once completion"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4_contract_boundary.py",
        evidence_class="ARENA-CONTRACT",
        covers=("45 operations / 43 paths preserved",
                "no D4 HTTP surface", "default app fails closed",
                "no auto patient-visible publication"),
    ),
    Suite(
        path="tests/experiments/test_term1_d4_shell_document_setup.py",
        evidence_class="ARENA-FIXTURE",
        covers=("shell/document setup: private root created and verified",
                "unverified root -> 503 not 500", "Linux behaviour intact"),
    ),
    Suite(
        path="tests/experiments/test_term1_actual_application_integration.py",
        evidence_class="ARENA-CONTRACT",
        covers=("pre-existing activation/grant/publication barrier unchanged",
                "migration graph head unchanged", "completion contract frozen"),
    ),
)

OWNER_LOCAL_STEPS: tuple[tuple[str, str], ...] = (
    ("owner-local bundle + producer key",
     "genuine D4-B execution against the ORIGINAL artifact (not executable here)"),
    ("owner-local disposable DB",
     "candidate migration applied, activation/grant authorized by the owner"),
    ("owner-local Windows shell",
     "33 PASS / 0 BLOCKED smoke run incl. GET /v1/me/documents = 200"),
)


@dataclass
class Outcome:
    suite: Suite
    returncode: int
    tail: str = field(default="")


def run_suite(suite: Suite, *, junit_dir: Path | None) -> Outcome:
    command = [sys.executable, "-m", "pytest", suite.path, "-q", "--no-header"]
    if junit_dir is not None:
        junit_dir.mkdir(parents=True, exist_ok=True)
        name = Path(suite.path).stem + ".xml"
        command += ["--junitxml", str(junit_dir / name)]
    completed = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, check=False,
    )
    tail = (completed.stdout or "").strip().splitlines()
    summary = tail[-1] if tail else "(no output)"
    return Outcome(suite=suite, returncode=completed.returncode, tail=summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="list the suites and exit")
    parser.add_argument("--junit", type=Path, default=None,
                        help="write one JUnit XML per suite into this directory")
    args = parser.parse_args(argv)

    if args.list:
        for suite in SUITES:
            print(f"[{suite.evidence_class}] {suite.path}")
            for item in suite.covers:
                print(f"    - {item}")
        return 0

    print("D4 focused verification — evidence classes are kept separate.")
    print(f"repository root: {ROOT}")
    print()

    outcomes = [run_suite(suite, junit_dir=args.junit) for suite in SUITES]

    # Print EVERY evidence class that actually ran, in declaration order. The
    # D4-R1 suites carry their own classes ("FABRICATED-REAL-SHAPED" and the
    # combined "GENUINE-APPLICATION + FABRICATED-REAL-SHAPED"); a hardcoded pair
    # silently hid their result lines while still counting them in the summary.
    evidence_classes: list[str] = []
    for outcome in outcomes:
        if outcome.suite.evidence_class not in evidence_classes:
            evidence_classes.append(outcome.suite.evidence_class)
    for evidence_class in evidence_classes:
        print(f"== {evidence_class} ==")
        for outcome in outcomes:
            if outcome.suite.evidence_class != evidence_class:
                continue
            status = "PASS" if outcome.returncode == 0 else "FAIL"
            print(f"  [{status}] {outcome.suite.path}")
            print(f"         {outcome.tail}")
            for item in outcome.suite.covers:
                print(f"         · {item}")
        print()

    print("== OWNER-LOCAL ==")
    for step, detail in OWNER_LOCAL_STEPS:
        print(f"  [NOT RUN] {step}: {detail}")
    print("  The owner runs these; this script never reports them as passing.")
    print()

    failed = [o for o in outcomes if o.returncode != 0]
    total = len(outcomes)
    print(f"summary: {total - len(failed)}/{total} Arena-side suites passed")
    if failed:
        print("failed suites:")
        for outcome in failed:
            print(f"  - {outcome.suite.path}")
        return 1
    print("OWNER-LOCAL evidence: NOT RUN (see D4_G_POWERSHELL_RUNBOOK.md)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
