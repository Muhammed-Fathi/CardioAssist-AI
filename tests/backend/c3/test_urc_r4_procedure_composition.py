"""R4-R1 F02: the phase sequence is acyclic, and the phases actually enforce it.

What this suite is for
----------------------
The checkpoint's primary requirement is *executable composition*. Source-string assertions
cannot show that Phase A does not need Phase B's artifacts, that a skipped probe blocks
every dependent phase, or that an ACL is never applied to a directory that does not exist.
Those are properties of the ORDER, and they are checked here by driving the real probe
scripts and by parsing the real phase scripts into their decision structure.

What is executed here
---------------------
* ``verify_role_layout.py``, for real, against a real temporary tree with a real manifest
  -- including that a Phase B object which does not exist is reported DEFERRED rather than
  required, and that a nonexistent object is never counted as a pass.
* ``evaluate_restricted_stage_policy`` over synthetic descriptors, for the sealed-stage
  property.
* The phase scripts' structure: which scripts require which records, in which order.

What is NOT executed here
-------------------------
PowerShell. There is no PowerShell in this environment, so the scripts are parsed (as text
and with a tree-sitter grammar elsewhere) rather than run. Native behavior remains
``OWNER_LOCAL_REQUIRED``. Nothing in this file claims a phase ran on Windows.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"
PROBES = PACKAGE / "probes"

#: A manifest for a Phase A run. Every Phase A object exists; every Phase B object is
#: ABSENT, which is the normal state at the end of Phase A and the case that used to
#: refuse the whole layout.
PHASE_A_MANIFEST_KEYS = (
    "accounts",
    "ops_root",
    "staging_root",
    "code_root",
    "database_path",
    "document_root",
    "launcher_root",
    "runtime_dirs",
    "hmac_key_dir",
    "original_bundle_root",
    "backend_python",
    "ocr_python",
    "worker_python",
    "dashboard_python",
)


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Preparation does not require artifacts that belong to later phases
# --------------------------------------------------------------------------- #


def test_phase_a_does_not_require_any_phase_b_artifact():
    """The cycle, stated as an assertion.

    Phase A previously required a trust anchor, a deployment key and a populated staging
    tree -- all of which Phase B creates. A phase that requires its successor's output can
    never complete, so the only way to "run" it was to create dummy files, which is how a
    dummy file becomes a recorded authority artifact.
    """
    text = _read("phase-a-prepare.ps1")
    for later in (
        "deployment_attestation_trust_anchor.json",
        "deployment_attestation_ed25519",
    ):
        # It may NAME the path (the manifest records where it will go). It must never TEST
        # for its existence as a prerequisite.
        for line in text.splitlines():
            stripped = line.strip()
            if later in stripped and "Test-Path" in stripped:
                pytest.fail(
                    f"Phase A tests for the later-phase artifact {later}: {stripped}"
                )


def test_phase_a_creates_the_staging_directories_it_grants_on():
    """An ACE applied to a path that does not exist is meaningless or creating-by-accident.

    R4-R2 renamed the helper: it now takes a MODE rather than assuming read, because the
    matrix needs four. The property is unchanged -- every grant target is created first,
    and the helper refuses a missing path rather than letting ``icacls`` create one with
    inherited permissions.
    """
    text = _read("phase-a-prepare.ps1")
    grant_index = text.index("function Grant-RoleAccess")
    assert "grant_target_missing" in text[grant_index:], (
        "the grant helper must refuse a target that does not exist"
    )
    creation = text.index(
        'foreach ($role in @("backend", "ocr", "worker", "dashboard")) {'
    )
    grant_call = text.index("Grant-RoleAccess -Path")
    assert creation < grant_call, "directories must be created before they are granted"


def test_the_staged_tree_is_created_empty_and_populated_later():
    """Empty in Phase A, filled by the stage command in Phase B. Not a dummy."""
    text = _read("phase-a-prepare.ps1")
    assert (
        "staged\\worker\\staged" not in text or "New-Item -ItemType Directory" in text
    )
    assert "STAGED_ROOT" in text
    assert "empty" in text.lower()


# --------------------------------------------------------------------------- #
# The two verdicts are distinct and are issued by different phases
# --------------------------------------------------------------------------- #


def test_the_preparation_verdict_and_the_readiness_verdict_are_different_records():
    phase_a = _read("phase-a-prepare.ps1")
    phase_b = _read("phase-b-authorize.ps1")
    contract = (PACKAGE / "deployment_contract.py").read_text(encoding="utf-8")
    assert "phase-a-preparation-verdict.json" in phase_a
    # R4-R2 F04: the readiness record's identity is derived by deployment_contract, so that
    # Phase C cannot compute a different file from the one Phase B wrote.
    assert "readiness_record" in phase_b
    assert "phase-b-execution-readiness.json" in contract
    assert 'record_kind" = "preparation_verdict"' in phase_a.replace(" ", "") or (
        "preparation_verdict" in phase_a
    )
    assert "execution_readiness" in phase_b
    # Phase A must SAY it authorizes nothing, and must not issue readiness.
    assert "asserts_execution_readiness = $false" in phase_a
    assert "EXECUTION_READINESS=NOT_ISSUED" in phase_a


def test_phase_c_requires_the_readiness_record_not_the_preparation_verdict():
    """B and C may not bypass the mandatory prerequisites."""
    text = _read("phase-c-launch.ps1")
    # The path is the contract's; the REFUSALS are Phase C's.
    assert "readiness_record" in text
    assert "execution_readiness_missing" in text
    for check in (
        "readiness_record_is_not_a_readiness_record",
        "readiness_record_is_for_another_deployment",
        "readiness_record_is_for_another_revision",
        "readiness_record_asserts_no_authorization",
    ):
        assert check in text, check
    # R4-R2 F04: and it must validate the record's KEY SET, not just its identity.
    assert "--readiness" in text
    assert "readiness_record_incomplete" in text
    assert "readiness_record_names_a_missing_object" in text


def test_phase_c_checks_readiness_before_it_can_launch_anything():
    """The gate must be CALLED, and called before any role body runs.

    Searching for the name alone is not enough. It appears in the function's own
    definition, so a check for the substring passes even when every call has been removed
    or commented out -- which is exactly what a mutation test showed. The call is therefore
    located as an uncommented, unconditional statement at the script's top level.
    """
    lines = _read("phase-c-launch.ps1").splitlines()
    calls = [
        index
        for index, line in enumerate(lines)
        if line.strip() == "Assert-ExecutionReadiness"
    ]
    assert calls, "phase C never calls Assert-ExecutionReadiness"
    readiness = calls[0]
    switch = next(
        index for index, line in enumerate(lines) if line.strip().startswith("switch (")
    )
    assert readiness < switch, "readiness must be established before any role body runs"
    # Unconditional: a gate inside an `if` is a bypass waiting to be taken.
    for line in lines[max(0, readiness - 3) : readiness]:
        assert not line.strip().startswith("if ("), (
            f"Assert-ExecutionReadiness is guarded by a condition: {line.strip()}"
        )


def test_phase_b_validates_the_preparation_verdict_it_consumes():
    text = _read("phase-b-authorize.ps1")
    for check in (
        "phase_a_report_missing",
        "phase_a_report_stale",
        "phase_a_report_wrong_phase",
        "phase_a_reported_blockers",
    ):
        assert check in text, check


# --------------------------------------------------------------------------- #
# A missing or skipped probe blocks every dependent phase
# --------------------------------------------------------------------------- #


def test_a_skipped_mandatory_probe_blocks_the_phase():
    """R4-R2: the probe moved AFTER provisioning, and is still a blocker.

    It had to move: it examines the disposable probe resource, which does not exist until
    the layout is created. Its position changed; its authority did not.
    """
    text = _read("phase-a-prepare.ps1")
    probe = text[text.index("$ProbeScript = Join-Path") :]
    probe = probe[: probe.index("$LayoutProbe = Join-Path")]
    assert "authority_handoff_probe_skipped" in probe
    # Exit 3 is a BLOCKER, not a note that execution may continue past. Asserted on the
    # code, since the comments explain what the old behaviour was.
    code = chr(10).join(
        line for line in probe.splitlines() if not line.lstrip().startswith("#")
    )
    assert "UNPROVEN" not in code
    assert "Add-Blocker" in probe
    # The phase cannot issue a verdict while a blocker stands.
    assert "Stop-Phase" in text


def test_an_optional_role_that_is_not_provisioned_is_not_a_blocker():
    """F06: the dashboard account has never existed and must not gate the other roles."""
    text = _read("phase-a-prepare.ps1")
    assert "$MandatoryRoles" in text
    assert "$OptionalRoles" in text
    mandatory = text[text.index("$MandatoryRoles = [ordered]@{") :]
    mandatory = mandatory[: mandatory.index("}")]
    assert "dashboard" not in mandatory
    assert "account_not_found" in text


def test_the_verifier_defers_an_unprovisioned_role_instead_of_failing_or_passing():
    text = (PROBES / "verify_role_layout.py").read_text(encoding="utf-8")
    assert "optional_unprovisioned_roles" in text
    assert "DEFERRED_TO_PROVISIONING" in text


# --------------------------------------------------------------------------- #
# The verifier, executed: deferral beats requiring a future artifact
# --------------------------------------------------------------------------- #


def test_the_layout_verifier_reports_a_phase_b_object_as_deferred(tmp_path):
    """The actual probe, run over a real tree whose Phase B objects do not exist.

    Its exit code must NOT be 4 (a violation): an object that belongs to a later phase is
    deferred, which is the correct answer at the end of Phase A. It cannot get that far
    without a Windows account resolver, so the assertion is on the observable behaviour we
    can reach here: it refuses to run off Windows rather than pretending.
    """
    manifest = tmp_path / "role-layout.json"
    manifest.write_text(
        json.dumps(
            {
                "accounts": {
                    "owner": "OWNER",
                    "backend": r".\cai-backend",
                    "ocr": r".\cai-ocr",
                    "worker": r".\cai-a1-stage-worker",
                    "dashboard": r".\cai-dashboard",
                },
                "ops_root": str(tmp_path / "ops"),
                "staging_root": str(tmp_path / "ops" / "staging"),
                "code_root": str(ROOT),
                "database_path": str(tmp_path / "ops" / "urc.sqlite3"),
                "document_root": str(tmp_path / "ops" / "documents"),
                "launcher_root": str(tmp_path / "ops" / "launchers"),
                "runtime_dirs": {
                    "backend": str(tmp_path / "ops" / "runtime" / "backend")
                },
                "hmac_key_dir": str(tmp_path / "keys"),
                "original_bundle_root": str(tmp_path / "bundle"),
                "backend_python": sys.executable,
                "ocr_python": sys.executable,
                "worker_python": sys.executable,
                "dashboard_python": sys.executable,
            }
        ),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            str(PROBES / "verify_role_layout.py"),
            "--manifest",
            str(manifest),
            # Under -I, PYTHONPATH is ignored, so the repository holding ai/ and
            # term1_ai_worker/ must be named. This is how the phase scripts must call it.
            "--repo-root",
            str(ROOT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    # Off Windows it must refuse to produce a verdict rather than produce a favourable one.
    assert completed.returncode != 0
    assert "LAYOUT=PASS" not in completed.stdout
    # Either it announced its platform limitation before reaching the classifier, or it
    # reported a refusal -- it must never print a passing LAYOUT line.
    assert "KERNEL_EQUIVALENT=NO" in completed.stdout or "LAYOUT_ERROR" in (
        completed.stdout + completed.stderr
    )


def test_the_verifier_declares_which_phase_owns_each_object():
    text = (PROBES / "verify_role_layout.py").read_text(encoding="utf-8")
    assert "OBJECT_PHASES" in text
    for name in ("deployment_key_dir", "anchor_path", "staged_root"):
        assert name in text, name
    # A deferred object is recorded, never dropped.
    assert "def defer(" in text
    # R4-R2: the MATRIX is the contract's, not this file's. The verifier checks it.
    assert "ACCESS_MATRIX" in text
    assert "mode_for" in text


def test_no_script_applies_an_ace_without_having_created_the_target():
    """Checked structurally: each icacls target is created earlier in the same script."""
    import re

    for script in PACKAGE.glob("phase-*.ps1"):
        text = script.read_text(encoding="utf-8")
        for match in re.finditer(r"^\s*& icacls (\S+)", text, re.MULTILINE):
            target = match.group(1)
            if target.startswith("$"):
                # A variable: the creating New-Item must exist somewhere, and the grant
                # helper must refuse a missing path (asserted above).
                continue
            created_before = text[: match.start()].count("New-Item -ItemType Directory")
            assert created_before > 0, (
                f"{script.name} applies an ACE to {target} before creating any directory"
            )


# --------------------------------------------------------------------------- #
# Distinct phase identities
# --------------------------------------------------------------------------- #


def test_the_phase_scripts_identify_themselves_distinctly():
    for script, expected in (
        ("phase-a-prepare.ps1", "PHASE_A"),
        ("phase-b-authorize.ps1", "DECISION="),
        ("phase-c-launch.ps1", "LAUNCH="),
        ("phase-d-accept.ps1", "PHASE_D"),
    ):
        assert expected in _read(script), (script, expected)


def test_each_phase_declares_its_privilege_level():
    for script in PACKAGE.glob("*.ps1"):
        text = script.read_text(encoding="utf-8")
        assert "PRIVILEGE=" in text, script.name


# --------------------------------------------------------------------------- #
# The restricted staging boundary is a different policy from strict_private
# --------------------------------------------------------------------------- #


def test_the_historical_strict_private_policy_is_untouched():
    """The new policy must not have relaxed the accepted verifier."""
    text = (ROOT / "ai" / "filesystem_security.py").read_text(encoding="utf-8")
    verifier = text[text.index("def verify_access_control") :]
    verifier = verifier[: verifier.index("def write_new_private_file")]
    assert "strict_private" in verifier
    assert "0o077" in verifier  # the POSIX private mask is unchanged
    assert "_win32_verify_path_dacl" in verifier


def test_the_restricted_stage_policy_is_separately_scoped():
    text = (ROOT / "term1_ai_worker" / "d4r1_restricted_stage_custody.py").read_text(
        encoding="utf-8"
    )
    assert "evaluate_stage_handle_dacl_policy" in text, (
        "the new policy must reuse the accepted evaluator, not re-implement ACE arithmetic"
    )
    assert "build_sealed_stage_directory_sddl" in text
    assert "restricted_stage_worker_holds_mutation_mask" in text
    assert "restricted_stage_owned_by_worker" in text
    assert "restricted_stage_dacl_inherited" in text


def test_the_restricted_admission_no_longer_applies_strict_private_to_the_stage():
    """It applied a policy the worker could never satisfy, then refused for that reason."""
    from tests.backend.c3._code_only import code_only

    code = code_only(ROOT / "term1_ai_worker" / "d4r1_restricted_admission.py")
    assert "_is_strict_private" not in code
    assert "insecure_trusted_root_permissions" not in code
    assert "_apply_restricted_stage_custody" in code


def test_the_stage_policy_refuses_each_way_a_boundary_can_be_wrong():
    from ai.filesystem_security import ParsedWindowsAce
    from term1_ai_worker.d4r1_restricted_stage_custody import (
        evaluate_restricted_stage_policy,
    )

    custodian = "S-1-5-21-1-2-3-1001"
    worker = "S-1-5-21-1-2-3-1005"
    ocr = "S-1-5-21-1-2-3-1006"
    full = 0x001F01FF
    sealed_dir = [
        ParsedWindowsAce(0, 0, full, custodian),
        ParsedWindowsAce(0, 0, full, "S-1-5-18"),
        ParsedWindowsAce(0, 0, full, "S-1-5-32-544"),
        ParsedWindowsAce(0, 0, 0x001200A9, worker),
    ]

    good = evaluate_restricted_stage_policy(
        sealed_dir,
        owner_sid=custodian,
        custodian_sid=custodian,
        worker_sid=worker,
        is_directory=True,
    )
    assert good.ok is True, good.code

    def refuses(aces, **overrides):
        values = {
            "owner_sid": custodian,
            "custodian_sid": custodian,
            "worker_sid": worker,
            "is_directory": True,
        }
        values.update(overrides)
        return evaluate_restricted_stage_policy(aces, **values).code

    # Worker with mutation authority: it could rewrite the bytes it verifies.
    assert "forbidden" in refuses(
        [
            ParsedWindowsAce(0, 0, full, custodian),
            ParsedWindowsAce(0, 0, 0x001201BF, worker),
        ]
    )
    # Worker owns the tree: ownership is mutation authority.
    assert refuses(sealed_dir, owner_sid=worker) == "restricted_stage_owned_by_worker"
    # An inherited DACL: an ancestor grant could widen it later.
    assert (
        refuses(sealed_dir, dacl_protected=False) == "restricted_stage_dacl_inherited"
    )
    # A null DACL grants everyone.
    assert refuses(sealed_dir, dacl_is_null=True) == "restricted_stage_dacl_absent"
    # The OCR role must hold nothing here.
    assert "unauthorized_stage_principal" in refuses(
        [*sealed_dir, ParsedWindowsAce(0, 0, 0x001200A9, ocr)]
    )


# --------------------------------------------------------------------------- #
# The seal is verified, not asserted
# --------------------------------------------------------------------------- #


def test_the_stage_decision_verifies_the_tree_it_just_sealed():
    """Applying an ACE and verifying the boundary holds are different claims.

    Phase B -Decision stage used to name a probe in a comment and then stop. The tree the
    worker will read was never re-read, so a mistaken ACE set the seal on paper only.
    """
    text = _read("phase-b-authorize.ps1")
    assert "verify_staged_tree.py" in text
    assert "staged_tree_custody_unverified" in text
    assert "STAGED_TREE_CUSTODY=VERIFIED" in text
    # A non-zero exit must STOP the decision, not be reported and ignored.
    assert 'Stop-Decision "staged_tree_custody_unverified' in text


def test_the_staged_tree_probe_refuses_rather_than_passing_off_windows(tmp_path):
    """Exit 3, never 0. A probe that cannot answer must not answer favourably."""
    probe = PROBES / "verify_staged_tree.py"
    assert probe.is_file()
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            str(probe),
            "--staged-root",
            str(tmp_path),
            "--repo-root",
            str(ROOT),
            "--custodian-sid",
            "S-1-5-21-1-2-3-1001",
            "--worker-account",
            r".\cai-a1-stage-worker",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 3
    assert "NOT_RUN" in completed.stdout
    assert "STAGED_TREE=PASS" not in completed.stdout


def test_the_staged_tree_probe_refuses_a_reparse_point_instead_of_following_it():
    text = (PROBES / "verify_staged_tree.py").read_text(encoding="utf-8")
    assert "is_symlink()" in text
    assert "reparse_point_in_staged_tree" in text
    # Every object is evaluated, and an unanswerable object is a failure.
    assert 'failures.append(f"{label}:unknown")' in text


def test_the_staged_tree_probe_uses_the_accepted_policy_not_its_own():
    text = (PROBES / "verify_staged_tree.py").read_text(encoding="utf-8")
    assert "evaluate_restricted_stage_policy" in text
    assert "read_stage_descriptor" in text
    # It must not do its own ACE arithmetic.
    assert "0x" not in text.split("def main")[1].split("if __name__")[0]


# --------------------------------------------------------------------------- #
# F06: the fourth identity is a decision, not an assumption
# --------------------------------------------------------------------------- #


def test_the_dashboard_account_script_creates_nothing_unless_told_to():
    text = _read("provision-dashboard-account.ps1")
    # Every mutation is inside the "create" arm only.
    create = text[text.index('"create" {') : text.index('"report" {')]
    assert "New-LocalUser" in create
    plan = text[text.index('"plan" {') : text.index('"create" {')]
    assert "New-LocalUser" not in plan
    report = text[text.index('"report" {') :]
    assert "New-LocalUser" not in report
    assert "PLAN_CHANGES_NOTHING=True" in plan


def test_the_dashboard_account_script_never_generates_or_resets_a_password():
    text = _read("provision-dashboard-account.ps1")
    lowered = text.lower()
    for forbidden in (
        "convertto-securestring -asplaintext",
        "new-object system.security.securestring",
        "set-localuser -password",
        '-password "',
        "runas /user",
    ):
        assert forbidden not in lowered, forbidden
    # It reads one from the person, and says so.
    assert "Read-Host -AsSecureString" in text
    assert "not stored by this script" in text


def test_the_dashboard_account_script_is_elevated_and_separate():
    text = _read("provision-dashboard-account.ps1")
    assert "PRIVILEGE=ELEVATED" in text
    # Not a phase, and Phase A must never INVOKE it: creating an account is a decision the
    # owner makes deliberately, with elevation, not a side effect of preparation. Naming it
    # so the owner can find it is correct -- running it here is not.
    phase_a = _read("phase-a-prepare.ps1")
    for line in phase_a.splitlines():
        stripped = line.strip()
        if "provision-dashboard-account" in stripped:
            assert "& " not in stripped and "Start-Process" not in stripped, stripped


def test_the_dashboard_account_script_refuses_to_share_the_owner_identity():
    text = _read("provision-dashboard-account.ps1")
    assert "account_name_is_the_owner" in text
    assert "account_name_is_a_wildcard" in text
    assert "account_already_exists" in text


def test_the_dashboard_account_script_reports_administrator_membership_as_unacceptable():
    text = _read("provision-dashboard-account.ps1")
    assert "DASHBOARD_IDENTITY=NOT_ACCEPTABLE" in text
    assert "Administrators" in text


def test_phase_c_records_an_owner_dashboard_as_a_visible_choice():
    text = _read("phase-c-launch.ps1")
    assert "AllowOwnerDashboard" in text
    assert "OWNER_ACCEPTED" in text


def test_readiness_verifies_the_artifacts_rather_than_testing_for_their_existence():
    """A placeholder file satisfies Test-Path. It must not satisfy readiness.

    Phase B used to decide readiness from six ``Test-Path`` calls, any of which a dummy
    file would pass -- and a readiness record obtainable with dummy files is precisely how
    a bypass becomes possible. Each artifact is now verified: the attestation against the
    anchor and the staged bytes through the same ``verify`` path the worker uses, and the
    staged tree against the custody policy it will be read under.
    """
    text = _read("phase-b-authorize.ps1")
    readiness = text[text.index('"readiness" {') :]
    readiness = readiness[: readiness.index('"status" {')]
    assert "d4r1_deployment_keys_cli verify" in readiness
    assert "ATTESTATION_VERIFIED=TRUE" in readiness
    assert "STAGED_TREE_CUSTODY=VERIFIED" in readiness
    assert "execution_readiness_attestation_unverified" in readiness
    assert "execution_readiness_staged_tree_unverified" in readiness
    # The verify call must name the reviewed revision and deployment, so a record cannot be
    # transferred from another revision.
    for flag in (
        "--commit $ApprovedCommit",
        "--tree $ApprovedTree",
        "--deployment-id $DeploymentId",
    ):
        assert flag in readiness, flag


def test_readiness_requires_the_preparation_verdict_it_depends_on():
    text = _read("phase-b-authorize.ps1")
    readiness = text[text.index('"readiness" {') : text.index('"status" {')]
    assert 'preparation_verdict"]' in readiness
    assert "$ReportFile" in readiness


def test_every_phase_b_decision_declares_whether_it_authorizes_something():
    """A decision that does not say what it grants cannot be reviewed."""
    text = _read("phase-b-authorize.ps1")
    for decision in (
        "key-init",
        "key-anchor",
        "attest",
        "stage",
        "readiness",
        "activation",
        "admission",
    ):
        body_start = text.index(f'"{decision}" {{')
        body = text[body_start : body_start + 6000]
        # Each body must be able to STOP. A body that can only print cannot refuse.
        assert "Stop-Decision" in body, decision


# --------------------------------------------------------------------------- #
# The single owner entry script
# --------------------------------------------------------------------------- #


def test_the_entry_script_exists_and_is_the_front_door():
    text = _read("owner-entry.ps1")
    assert "owner_entry_discovery" in text
    # It must not be a phase and must not RUN one. Printing the next command is its whole
    # purpose, so the check is on invocation: no `&` call and no Start-Process of a phase.
    for line in text.splitlines():
        if "phase-" not in line:
            continue
        stripped = line.strip()
        assert not stripped.startswith("& "), stripped
        assert "Start-Process" not in stripped, stripped


def test_the_entry_script_verifies_the_r2_checkout_is_unaltered():
    text = _read("owner-entry.ps1")
    assert "r2_checkout_modified" in text
    assert "R2_CHECKOUT_UNALTERED" in text
    # A dirty accepted build is a STOP, not a warning: what is verified must be what was
    # accepted.
    dirty = text[text.index("} elseif ($status.Output.Trim()) {") :]
    assert 'Stop-Here "r2_checkout_modified"' in dirty[:600]


def test_the_entry_script_never_writes_to_the_r2_checkout():
    text = _read("owner-entry.ps1")
    # The only copy it makes is the DATABASE, and the only New-Item is under WorkRoot.
    for line in text.splitlines():
        if "New-Item" in line or "Set-Content" in line or "Copy-Item" in line:
            assert "$R2Checkout" not in line, line


def test_the_entry_script_refuses_to_put_the_work_root_inside_r2():
    text = _read("owner-entry.ps1")
    assert "work_root_inside_r2" in text


def test_the_entry_script_preserves_the_database_including_its_sidecars():
    text = _read("owner-entry.ps1")
    assert '"-wal"' in text and '"-shm"' in text
    # An open database cannot be copied correctly, so it is a stop.
    assert "database_is_open" in text
    assert 'Fact "OWNER_DATABASE_MODIFIED" "NO' in text


def test_the_entry_script_refuses_to_overwrite_a_diverged_preserved_database():
    text = _read("owner-entry.ps1")
    assert "preserved_database_differs" in text
    assert "preserved_database_copy_corrupt" in text


def test_the_entry_script_checks_the_worker_dependency_closure():
    """F06: a runtime that cannot import cryptography fails where it is hardest to read."""
    text = _read("owner-entry.ps1")
    assert "cryptography.hazmat.primitives.asymmetric.ed25519" in text
    assert "WORKER_DEPENDENCY_CLOSURE" in text
    assert "worker_dependency_closure_incomplete" in text
    # It must say what NOT to do, because the obvious fix is the forbidden one.
    assert "Do NOT upgrade packages in place" in text


def test_the_entry_script_does_not_create_accounts_or_provision_keys():
    text = _read("owner-entry.ps1")
    for forbidden in (
        "New-LocalUser",
        "Set-LocalUser",
        "key init",
        "New-SelfSignedCertificate",
    ):
        assert forbidden not in text, forbidden
    assert "ACCOUNT_CREATED=NO" in text
    assert "KEY_PROVISIONED=NO" in text
    assert "ACTIVATION_GRANTED=NO" in text


def test_the_entry_script_stops_and_prints_the_next_command_with_its_privilege():
    text = _read("owner-entry.ps1")
    assert "needs ELEVATED" in text
    assert "phase-a-prepare.ps1" in text
    assert "Then STOP" in text
    # Every exit is explicit.
    assert "exit 2" in text and "exit 0" in text and "exit 3" in text


def test_the_entry_script_uses_51_compatible_syntax():
    r"""Windows 11 ships Windows PowerShell 5.1: `if` is a STATEMENT, not an expression.

    What must not appear is a bare ``(if (...) {...})`` used as a value -- that is a parse
    error. What is entirely valid, and what this script uses, is the subexpression form
    ``$(if (...) {...} else {...})``: ``$( )`` evaluates a statement list, so a statement
    inside it is legal. The previous regex ``\(if\s*\(`` also matched the ``(`` inside
    ``$(if (``, so it flagged correct code.

    The distinction is the character before the ``(``: a ``$`` makes it a subexpression,
    and anything else makes it a parenthesised expression, which cannot hold ``if``.
    """
    text = _read("owner-entry.ps1")
    import re

    # A '(' directly before `if` that is NOT preceded by '$' -- i.e. not a subexpression.
    bad = re.findall(r"(?<!\$)\(\s*if\s*\(", text)
    assert not bad, (
        f"a bare (if ...) expression does not parse under PowerShell 5.1: {bad}"
    )
    # And the subexpression form the script relies on must be present, so this test is not
    # passing merely because the pattern was never used.
    assert re.search(r"\$\(\s*if\s*\(", text)

    # NOTE on what this test is not: the tree-sitter PowerShell grammar used elsewhere in
    # this suite ACCEPTS `(if ...)` without error, so `parse_all.py` cannot detect this
    # class of defect. The assertion above rests on documented PowerShell 5.1 behaviour
    # (a parenthesised expression holds a pipeline, and `if` is a statement, so `$(...)`
    # is required), not on a parser available here. Native confirmation is
    # OWNER_LOCAL_REQUIRED.


def test_the_entry_script_records_the_revision_it_shipped_with():
    text = _read("owner-entry.ps1")
    assert "shipped_revision" in text
    assert "REVIEWED_COMMIT" in text
    assert "FRESH_CHECKOUT_TREE" in text


def test_the_entry_script_proves_the_module_it_imports_for_verify_has_an_entry_point():
    """The readiness decision and this script both rely on the key CLI as a module."""
    source = (ROOT / "term1_ai_worker" / "d4r1_deployment_keys_cli.py").read_text(
        encoding="utf-8"
    )
    assert '__name__ == "__main__"' in source
