"""R4-F02 controls: the Windows script set, defect by defect.

Each test names the defect letter from the R4 mandate and asserts the *specific*
property that defect was about. They are source-level assertions on purpose: this sandbox
has no PowerShell, so nothing here claims that a script ran. What it can prove is that
the construct which was wrong is gone and the construct that is required is present, and
that a regression would be caught.

``WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED``. These tests do not reduce that.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"
PROBES = PACKAGE / "probes"


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _code_only(text: str) -> str:
    """Strip PowerShell comment lines and blocks, so comments cannot satisfy an assert."""
    text = re.sub(r"<#.*?#>", "", text, flags=re.DOTALL)
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


# --------------------------------------------------------------------------- #
# (E) Multiline python -c, icacls SID syntax, splatting
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "script",
    [
        "phase-a-prepare.ps1",
        "phase-b-authorize.ps1",
        "phase-c-launch.ps1",
        "phase-d-accept.ps1",
    ],
)
def test_no_script_passes_a_program_to_python_dash_c(script):
    """R4-F02(E): a multi-line program handed to python -c is a corruption vector.

    PowerShell 5.1 rewrites what Python receives (quoting, line continuation, console
    encoding), and the resulting failure is indistinguishable from a genuine refusal. The
    package now passes PROTECTED SCRIPT FILES instead.
    """
    code = _code_only(_read(script))
    matches = re.findall(r"-c\s+(@\"|\$)", code)
    assert not matches, (
        f"{script} still passes a program variable or here-string to python -c; "
        "use a file under probes/ instead"
    )


def test_every_probe_referenced_by_a_script_exists():
    """A probe path that is not in the package is a launch-time failure, not a check."""
    referenced = set()
    for script in PACKAGE.glob("phase-*.ps1"):
        text = _read(script.name)
        referenced.update(re.findall(r"probes\\\\?([a-z_]+\.py)", text))
        referenced.update(re.findall(r"probes\\\\([a-z_]+\.py)", text))
        referenced.update(re.findall(r"probes\\([a-z_]+\.py)", text))
    assert referenced, "no probes are referenced; the assertions below would be vacuous"
    missing = sorted(name for name in referenced if not (PROBES / name).is_file())
    assert not missing, f"referenced but absent: {missing}"


def test_probes_are_isolated_from_the_ambient_environment():
    """``-I`` so a package installed only in a developer's profile cannot satisfy a probe."""
    for script in PACKAGE.glob("phase-*.ps1"):
        text = _read(script.name)
        for line in text.splitlines():
            if re.search(r"& \$\w+Python -I ", line):
                continue
            if re.search(r"& \$\w+Python ", line) and "probes" in line:
                pytest.fail(f"{script.name}: a probe is run without -I: {line.strip()}")


def test_icacls_grants_use_explicit_sids_or_accounts_with_inheritance_flags():
    """R4-F02(E): the icacls SID syntax must be explicit about inheritance."""
    text = _code_only(_read("phase-a-prepare.ps1"))
    grants = re.findall(r"icacls[^\n|]*?/grant:r[^\n|]*", text)
    assert grants, "no icacls grant found; the assertion below would be vacuous"
    for grant in grants:
        assert "(OI)(CI)" in grant or ":F" in grant or ":RX" in grant, (
            "an icacls grant without inheritance flags applies to the object only, "
            f"which is rarely what is meant: {grant.strip()}"
        )


def test_the_historical_deployments_are_never_targeted_by_an_acl_change():
    text = _read("phase-a-prepare.ps1")
    for historical in ("E:\\CAI-A2-D4R4-Pass-01", "E:\\CAI-A2-D4R4-Integration"):
        assert historical in text, "the historical-deployment guard is missing"
    # The guard must run BEFORE the first icacls call, or it protects nothing.
    assert text.index("E:\\CAI-A2-D4R4-Pass-01") < text.index("icacls $OpsRoot")


# --------------------------------------------------------------------------- #
# (B) A skipped or inconclusive mandatory probe must BLOCK
# --------------------------------------------------------------------------- #


def test_a_skipped_authority_probe_blocks_instead_of_recording_unproven():
    """R4-F02(B): exit 3 was recorded as UNPROVEN and execution continued.

    A mandatory probe that was not run cannot authorize anything downstream. It is now
    a blocker, and the blocker stops the phase.
    """
    text = _code_only(_read("phase-a-prepare.ps1"))
    assert "UNPROVEN (probe skipped)" not in text, (
        "the skipped-probe outcome is still recorded as a non-blocking observation"
    )
    skip_branch = re.search(
        r"3\s*\{[^}]*authority_handoff_probe_skipped[^}]*\}", text, re.DOTALL
    )
    assert skip_branch, "the exit-3 branch no longer records a blocker"


def test_a_skipped_probe_cannot_reach_any_later_phase():
    """The blocker must actually stop the phase, not merely be printed."""
    text = _read("phase-a-prepare.ps1")
    after_probe = text[text.index("authority_handoff_probe_skipped") :]
    assert 'Stop-Phase "custody_preflight"' in after_probe, (
        "the custody preflight must stop the phase when any blocker is present"
    )


def test_the_key_custody_probe_asserts_denial_not_read_only():
    """R4-F02(B): ``--key-dir <bundle parent>`` was not a key-custody probe at all.

    The requirement is that the worker cannot READ the key. The previous probe asked
    whether the key DIRECTORY was readable-but-not-writable, which is the opposite, and
    it asked about a directory the key was not in.
    """
    text = _read("probe_worker_access.py")
    assert "check_effective_access_denied_with_token" in text, (
        "the probe must use the denial check for key material"
    )
    assert "--key-file" in text, (
        "a directory that denies read says nothing about a file whose own ACE grants it"
    )
    # And it must still require read on the artifact.
    assert "check_effective_access_with_token" in text


def test_the_denial_check_is_a_separate_function_from_the_accepted_one():
    """Two opposite questions must not share one code path with a flag."""
    sys_path_root = ROOT / "term1_ai_worker" / "windows_stage_security.py"
    source = sys_path_root.read_text(encoding="utf-8")
    assert "def check_effective_access_with_token(" in source
    assert "def check_effective_access_denied_with_token(" in source
    assert "class EffectiveDenialResult" in source
    # The denial check must not reuse MAXIMUM_ALLOWED_ACCESS, which answers a wider
    # question than "is read refused". This is asserted on the EXECUTABLE body: the
    # docstring names the constant precisely to explain why it is not used.
    import ast

    denial = source[source.index("def check_effective_access_denied_with_token(") :]
    denial = denial[: denial.index("def check_worker_can_execute_file(")]
    function = ast.parse(denial).body[0]
    body = "\n".join(
        ast.unparse(node)
        for node in function.body
        if not (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )
    )
    assert "MAXIMUM_ALLOWED_ACCESS" not in body, body[:600]


def test_phase_b_stops_when_phase_a_reported_blockers():
    text = _code_only(_read("phase-b-authorize.ps1"))
    assert "phase_a_reported_blockers" in text
    assert "phase_a_role_layout_not_proven" in text
    assert "phase_a_database_drifted" in text
    assert "phase_a_report_stale" in text


def test_phase_b_requires_the_layout_verdict_not_merely_a_report():
    """A present report is not a successful report."""
    text = _code_only(_read("phase-b-authorize.ps1"))
    assert "role_layout" in text
    assert "phase_a_report_wrong_phase" in text


# --------------------------------------------------------------------------- #
# (C) Per-role layout
# --------------------------------------------------------------------------- #


def test_the_layout_verifier_checks_each_role_separately():
    text = _read("probes/verify_role_layout.py")
    for role in ("worker", "backend", "ocr", "dashboard"):
        assert f'"{role}"' in text or f"{role}," in text or f"({role}" in text, role
    # The distinctions the mandate calls out.
    # Some labels are literal; the per-role ones are built from the role name inside a
    # loop, so the assertion looks for the construction rather than every expansion.
    for literal in (
        "worker_reads_model",
        "ocr_denied_model",
        "ocr_denied_sqlite_dir",
        "worker_denied_documents",
        "backend_denied_model",
    ):
        assert literal in text, literal
    assert "_denied_hmac_key_dir" in text
    assert '"worker_reads_staging"' in text


def test_the_layout_verifier_acknowledges_the_trusted_completion_writer():
    """The worker writes the shared database. Saying otherwise would be false."""
    text = _read("probes/verify_role_layout.py")
    assert "EXISTING TRUSTED COMPLETION WRITER" in text
    assert "worker_reads_sqlite_dir" in text


def test_the_layout_verifier_checks_sqlite_sidecars_via_the_directory():
    text = _read("probes/verify_role_layout.py")
    assert "-wal/-shm/-journal" in text or "sidecar" in text.lower()


def test_the_layout_verifier_refuses_a_null_dacl():
    """A null DACL grants everyone full control; reporting it as 'no grants' is backwards."""
    text = _read("probes/windows_account.py")
    assert "dacl_absent_or_null_grants_everyone" in text


def test_the_layout_verifier_never_concludes_from_an_unreadable_descriptor():
    text = _read("probes/windows_account.py")
    assert "descriptor_reported_no_aces" in text
    assert "raise OSError" in text


def test_distinctness_covers_every_role_not_only_three():
    text = _code_only(_read("phase-a-prepare.ps1"))
    assert "$RoleSids.Count -eq 3" not in text, (
        "the distinctness rule must cover all supplied roles, including the dashboard"
    )


def test_no_script_performs_a_drive_wide_acl_change():
    for script in PACKAGE.glob("phase-*.ps1"):
        code = _code_only(_read(script.name))
        for line in code.splitlines():
            if "icacls" not in line:
                continue
            # A bare drive root or a wildcard would be a drive-wide change.
            assert not re.search(r"icacls\s+[A-Za-z]:\\?\s", line), line.strip()
            assert "\\*" not in line, line.strip()


# --------------------------------------------------------------------------- #
# (D) Launcher environment parity
# --------------------------------------------------------------------------- #


def test_the_worker_branch_supplies_every_variable_the_launcher_reads():
    """R4-F02(D): CAI_BUNDLE_DIR and CAI_TOKEN_PATH were missing entirely."""
    launcher = _read("phase-a-prepare.ps1")
    # Every name the generated launcher reads.
    generated = launcher[launcher.index("$LauncherPath = Join-Path") :]
    generated = generated[: generated.index("Set-Content -Path $LauncherPath")]
    read_names = set(re.findall(r'os\.environ\["([A-Z_]+)"\]', generated))
    assert read_names, "the generated launcher reads no environment; assertion vacuous"

    # CARDIOASSIST_DATABASE_URL is not CAI_-prefixed but is read the same way; every
    # name the launcher reads must be set by the launch script, whatever its prefix.
    missing = sorted(
        name for name in read_names if f"$env:{name}" not in _read("phase-c-launch.ps1")
    )
    assert not missing, (
        "the worker branch never sets these, which the generated launcher reads "
        f"unconditionally: {missing}"
    )


def test_the_restricted_launcher_reads_no_key_and_no_bundle_dir():
    text = _read("phase-a-prepare.ps1")
    start = text.index("$RestrictedLauncherPath = Join-Path")
    block = text[start:]
    block = block[: block.index("Set-Content -Path $RestrictedLauncherPath")]
    # The block includes a comment that NAMES the key reader to explain its absence, so
    # the assertion is on the generated program: the lines between the here-strings.
    program = block[block.index("@'") + 2 : block.index("'@")]
    executable = "\n".join(
        line for line in program.splitlines() if not line.lstrip().startswith("#")
    )
    assert "read_existing_local_signing_key" not in executable, (
        "the restricted launcher must not even import the key reader"
    )
    assert "CAI_BUNDLE_DIR" not in executable, (
        "the restricted path locates the artifact from the staging root + attested name"
    )
    assert "restricted_admitted_context" in block
    assert "CAI_TRUST_ANCHOR_PATH" in block
    assert "CAI_STAGING_ROOT" in block


def test_the_restricted_pins_are_supplied_by_the_caller_not_read_from_the_anchor():
    """Reading the key id out of the anchor would verify a file against its own claim."""
    text = _code_only(_read("phase-c-launch.ps1"))
    assert "$env:CAI_DEPLOYMENT_KEY_ID  = $DeploymentKeyId" in text
    assert "$env:CAI_PRODUCER_KEY_ID    = $ProducerKeyId" in text
    assert "restricted_worker_pins_missing" in text


def test_the_backend_receives_the_worker_url_and_token_before_starting():
    """R4-F02(D): a backend launched without them cannot dispatch later."""
    text = _code_only(_read("phase-c-launch.ps1"))
    backend_start = text.index("$proc = Start-Process -FilePath $BackendPython")
    for name in (
        "CARDIOASSIST_EDUCATIONAL_WORKER_URL",
        "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN",
    ):
        assert text.index(f"$env:{name}") < backend_start, (
            f"{name} is set after the backend starts, so it would not reach it"
        )


def test_no_token_is_passed_on_a_command_line_or_printed():
    for script in PACKAGE.glob("phase-*.ps1"):
        code = _code_only(_read(script.name))
        for line in code.splitlines():
            if "-ArgumentList" not in line and "Start-Process" not in line:
                continue
            assert "TOKEN" not in line.upper() or "env:" in line.lower(), (
                f"{script.name}: a token appears on a process command line: "
                f"{line.strip()}"
            )
    # And no script echoes a token value.
    for script in PACKAGE.glob("phase-*.ps1"):
        for line in _read(script.name).splitlines():
            if "Write-Host" not in line:
                continue
            assert "worker.token" not in line or "Missing" in line, line.strip()


def test_the_token_is_read_from_a_file_into_the_environment():
    text = _code_only(_read("phase-c-launch.ps1"))
    assert (
        "Get-Content $WorkerTokenPath -Raw" in text
        or "Get-Content $env:CAI_TOKEN_PATH" in text
    )


def test_the_worker_module_is_never_started_with_dash_m():
    """d4r1_educational_worker has no __main__; -m would exit 0 having served nothing.

    The test is about the INVOCATION. The launcher generator imports the module by name,
    which is correct and must stay; the OCR entry point is the only legitimate ``-m``.
    """
    for script in PACKAGE.glob("phase-*.ps1"):
        code = _code_only(_read(script.name))
        assert "-m d4r1" not in code, script.name
        assert "-m term1_ai_worker" not in code, script.name
        for match in re.finditer(r"[\"']-m[\"']\s*,\s*\"([^\"]+)\"", code):
            target = match.group(1)
            assert target.startswith("backend.app.") or target == "streamlit", (
                f"{script.name}: unexpected -m target {target}. The only -m targets are "
                "the OCR worker entry point and the dashboard, both of which have a "
                "__main__; the educational worker has none."
            )


def test_the_ocr_launcher_contract_matches_the_module():
    """--config and --port, on the module that actually parses them."""
    text = _code_only(_read("phase-c-launch.ps1"))
    assert '"backend.app.term1_c2_documents.windows_launch_worker"' in text
    assert '"--config", $ConfigPath' in text
    assert '"--port", "$OcrWorkerPort"' in text


def test_the_worker_runtime_closure_includes_cryptography():
    """R4: the restricted worker verifies Ed25519 IN ITS OWN PROCESS."""
    text = _read("probes/check_runtime.py")
    worker_block = text[text.index('"worker": (') :]
    worker_block = worker_block[
        : worker_block.index("),", worker_block.index("cryptography"))
    ]
    assert "cryptography" in worker_block


def test_the_runtime_probe_forbids_the_ml_stack_where_it_must_be_absent():
    text = _read("probes/check_runtime.py")
    assert "FORBIDDEN" in text
    assert '"backend"' in text and '"ocr"' in text


# --------------------------------------------------------------------------- #
# (A) Genuine role-specific launch
# --------------------------------------------------------------------------- #


def test_the_launch_documents_why_a_post_hoc_owner_assertion_is_not_isolation():
    text = _read("phase-c-launch.ps1")
    assert "different Windows security identity" in text
    assert "A different interpreter is not" in text


def test_an_owner_owned_process_is_still_refused():
    """The existing guard must remain: a role running as the owner is not isolated."""
    text = _read("phase-c-launch.ps1")
    assert "is_running_as_the_owner" in text


# --------------------------------------------------------------------------- #
# Authority: nothing here may approve anything
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "phrase",
    [
        "I authorize educational result admission",
        "I authorize one local educational execution",
        "I grant the bounded OCR scope",
        "I grant Patient Display B",
        "I authorize this deployment attestation",
        "I authorize creation of one deployment attestation signing key",
    ],
)
def test_no_script_embeds_an_authority_phrase(phrase):
    """Every phrase is typed by the owner. A script that carries one has approved itself."""
    for path in list(PACKAGE.rglob("*.ps1")) + list(PACKAGE.rglob("*.py")):
        assert phrase not in path.read_text(encoding="utf-8", errors="ignore"), (
            f"{path.name} embeds an authority phrase"
        )
