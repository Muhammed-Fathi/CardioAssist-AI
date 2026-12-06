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
    """R4-F02(E): the icacls SID syntax must be explicit about inheritance.

    R4-R2 parameterises the inheritance flags (``${inherit}``): a DIRECTORY takes
    ``(OI)(CI)`` and a FILE must not, because icacls rejects inheritance flags on a file.
    So the check is on what the script actually emits, which means expanding the variable
    the way PowerShell would rather than looking for a literal.
    """
    text = _code_only(_read("phase-a-prepare.ps1"))
    # The helper sets the flags from the object's own kind, and emits them in every arm.
    assert '$inherit = "(OI)(CI)"' in text, "the directory inheritance flags must be explicit"
    assert "PSIsContainer" in text, "the flags must follow the object's kind, not a guess"
    grants = re.findall(r"icacls \$Path /(?:grant:r|deny) \"\$\{Account\}:\$\{inherit\}(\w+)\"", text)
    assert grants, "no parameterised grant found; the assertion below would be vacuous"
    for rights in grants:
        assert rights in ("RX", "M", "F"), (
            f"unexpected rights string in a grant: {rights}. The four modes map to RX "
            "(read / execute / denial), M (modify) and F (owner custody) only."
        )
    # And the expansion is what the four modes mean.
    assert '"(OI)(CI)"' in text


def test_the_historical_deployments_are_never_targeted_by_an_acl_change():
    text = _read("phase-a-prepare.ps1")
    for historical in ("E:\\CAI-A2-D4R4-Pass-01", "E:\\CAI-A2-D4R4-Integration"):
        assert historical in text, "the historical-deployment guard is missing"
    # The guard must run BEFORE the first ACL change, or it protects nothing. The
    # provisioning commands moved into acl-provisioning.ps1 so the preflight can run the
    # same ones; dot-sourcing that library is the point at which an ACL change becomes
    # reachable, so that is what the guard has to precede.
    assert text.index("E:\\CAI-A2-D4R4-Pass-01") < text.index(". $AclLibrary")
    # And nothing before the guard may call the library either.
    assert text.index("E:\\CAI-A2-D4R4-Integration") < text.index(". $AclLibrary")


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
    """The blocker must actually stop the phase, not merely be printed.

    R4-R2 moved the probe after provisioning, so it is no longer adjacent to the
    ``custody_preflight`` stop. What must hold is that a blocker recorded by the probe
    reaches a stop that ends the phase before any verdict is written.
    """
    text = _read("phase-a-prepare.ps1")
    assert "authority_handoff_probe_skipped" in text
    assert "authority_handoff_unproven" in text
    assert 'Stop-Phase "custody_preflight"' in text
    # The verdict is written only after the stop check.
    stop = text.index('Stop-Phase "custody_preflight"')
    verdict = text.index("PREPARATION_VERDICT=PASS")
    assert stop < verdict, "a verdict is issued before the blocker check"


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
    # R2B item 3 replaced the single "database drifted" gate with two distinct questions:
    # the PRESERVED source must still be the approved artifact, and the OPERATIONAL copy
    # must be the file the deployment actually operates on. Comparing the operational
    # database against its pre-activation hash could only hold while nothing had been
    # activated, so it was the wrong question to ask of a database that is working.
    assert "preserved_database_modified" in text
    assert "database_is_not_the_operational_copy" in text
    assert "database_is_the_preserved_source" in text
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
    """Every restricted role against every row, from the shared contract."""
    source = _code_only((PACKAGE / "probes" / "verify_role_layout.py").read_text())
    assert "RESTRICTED_ROLES" in source
    assert "ACCESS_MATRIX" in source
    assert "mode_for" in source
    # Each role is resolved to its own token, and an unresolvable one refuses the run.
    assert "resolve_account_token" in source
    assert "account_unresolvable" in source
    # NO_ACCESS is now the contract's name for it, not a local acl attribute.
    contract_source = (PACKAGE / "deployment_contract.py").read_text()
    assert 'NO_ACCESS = "NO_ACCESS"' in contract_source


def test_the_layout_verifier_does_not_claim_to_be_the_kernel():
    """A classifier is supplemental. Saying so is part of the claim being honest."""
    text = _read("probes/verify_role_layout.py")
    assert "KERNEL_EQUIVALENT=NO" in text
    assert "probe_role_matrix.py" in text


def test_a_writable_runtime_directory_passes_read_write_and_fails_read_only():
    """The exact F03 defect, as a test.

    ``READ_ONLY`` must reject a directory the role can write, and ``READ_WRITE`` must
    accept it. Under the old vocabulary both were spelled "read" and the writable case was
    unrepresentable, so this pair could not have been asserted at all.
    """
    import sys

    sys.path.insert(0, str(PACKAGE))
    import ntfs_effective_access as acl

    worker = "S-1-5-21-1-2-3-1005"
    token = acl.TokenView(user_sid=worker)
    modify = 0x001201BF  # SDDL "M": read, write, create, delete-child
    read_execute = 0x001200A9  # SDDL "FRFX"

    writable = acl.evaluate_access([acl.Ace(0, 0, modify, worker)], token)
    assert acl.evaluate_access_mode(writable, acl.READ_WRITE).ok is True
    assert acl.evaluate_access_mode(writable, acl.READ_ONLY).ok is False

    readonly = acl.evaluate_access([acl.Ace(0, 0, read_execute, worker)], token)
    assert acl.evaluate_access_mode(readonly, acl.READ_ONLY).ok is True
    assert acl.evaluate_access_mode(readonly, acl.READ_WRITE).ok is False


def test_read_write_refuses_the_right_to_re_acl_itself():
    """A role that can WRITE_DAC on its own runtime root can grant itself anything."""
    import sys

    sys.path.insert(0, str(PACKAGE))
    import ntfs_effective_access as acl

    worker = "S-1-5-21-1-2-3-1005"
    owner_only_control = 0x001201BF | 0x00040000  # MODIFY plus WRITE_DAC
    verdict = acl.evaluate_access([acl.Ace(0, 0, owner_only_control, worker)], acl.TokenView(worker))
    outcome = acl.evaluate_access_mode(verdict, acl.READ_WRITE)
    assert outcome.ok is False
    assert "acl_or_delete_granted" in " ".join(outcome.failures)


def test_an_unknown_access_mode_refuses_rather_than_defaulting():
    import sys

    sys.path.insert(0, str(PACKAGE))
    import ntfs_effective_access as acl

    verdict = acl.evaluate_access([], acl.TokenView("S-1-5-21-1-2-3-1005"))
    with pytest.raises(acl.AclPolicyRefused):
        acl.evaluate_access_mode(verdict, "read")


def test_the_layout_verifier_acknowledges_the_trusted_completion_writer():
    """The worker's database grant is RECORDED, not claimed away.

    The educational worker is an existing, accepted trusted completion writer. Its
    READ_WRITE on the database is a fact about the accepted design; the contract must state
    it rather than quietly omitting the row.
    """
    contract_source = (PACKAGE / "deployment_contract.py").read_text()
    assert "TRUSTED completion writer" in contract_source or (
        "trusted completion writer" in contract_source.lower()
    )
    import deployment_contract as contract

    assert contract.mode_for("database_path", "worker") == contract.READ_WRITE
    assert contract.mode_for("database_path", "backend") == contract.READ_WRITE
    assert contract.mode_for("database_path", "ocr") == contract.NO_ACCESS
    assert contract.mode_for("database_path", "dashboard") == contract.NO_ACCESS


def test_the_layout_verifier_checks_sqlite_sidecars_via_the_directory():
    """-wal/-shm/-journal appear beside the database with names unknown in advance.

    So the DIRECTORY carries the requirement: a role with write on the file but not the
    directory cannot commit.
    """
    import deployment_contract as contract

    assert contract.mode_for("sqlite_dir", "backend") == contract.READ_WRITE
    assert contract.mode_for("sqlite_dir", "worker") == contract.READ_WRITE
    assert contract.mode_for("sqlite_dir", "ocr") == contract.NO_ACCESS
    assert contract.mode_for("sqlite_dir", "dashboard") == contract.NO_ACCESS
    note = contract.resource("sqlite_dir").note
    # The note must actually name the three sidecars; a generic "the directory matters"
    # would leave a reader unable to see WHY the directory is the object being checked.
    for suffix in ("-wal", "-shm", "-journal"):
        assert suffix in note, suffix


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
    """R4-F02(D) and R4-R1 F01: every name the generated launcher reads is DECLARED.

    The mapping is now an explicit hashtable handed to the launcher as a protected file,
    rather than a series of ``$env:`` mutations the supervisor may or may not inherit. The
    requirement is unchanged -- every name the launcher reads must be supplied -- but the
    place to look is the mapping, and a missing name is a launch defect rather than an
    ambient-environment coincidence.
    """
    generated = _generated_launcher_block("phase-a-prepare.ps1", "$LauncherPath")
    read_names = set(re.findall(r'os\.environ\["([A-Z_]+)"\]', generated))
    assert read_names, "the generated launcher reads no environment; assertion vacuous"

    launch = _read("phase-c-launch.ps1")
    worker_body = launch[launch.index('"worker" {') :]
    base_mapping = worker_body[worker_body.index("$workerVariables = @{") :]
    base_mapping = base_mapping[: base_mapping.index("}")]

    # The two branches supply different launchers, so they are checked separately: the
    # owner launcher reads CAI_ADMISSION_PATH and CAI_BUNDLE_DIR, and the restricted
    # launcher must NOT receive them at all (a variable that is present but unused is one
    # a later edit can start using).
    owner_branch = worker_body[worker_body.index("} else {") :]
    owner_branch = owner_branch[: owner_branch.index('"dashboard" {')]
    owner_mapping = base_mapping + owner_branch
    restricted_mapping = base_mapping + worker_body[
        worker_body.index("if ($RestrictedWorker) {") : worker_body.index("} else {")
    ]

    restricted_reads = {
        name
        for name in read_names
        if name not in ("CAI_ADMISSION_PATH", "CAI_BUNDLE_DIR")
    }
    missing_owner = sorted(name for name in read_names if name not in owner_mapping)
    assert not missing_owner, (
        "the owner worker mapping omits names the generated launcher reads "
        f"unconditionally: {missing_owner}"
    )
    missing_restricted = sorted(
        name for name in restricted_reads if name not in restricted_mapping
    )
    assert not missing_restricted, (
        "the restricted worker mapping omits names the restricted launcher reads: "
        f"{missing_restricted}"
    )
    # And the restricted branch must not ASSIGN the key-bearing names. The guard above
    # is allowed to NAME them -- that is how they are refused -- so the assertion is on
    # assignment rather than on mention.
    for forbidden in ("CAI_ADMISSION_PATH", "CAI_BUNDLE_DIR", "CAI_HMAC_KEY_PATH"):
        assert f"{forbidden} =" not in restricted_mapping, forbidden


def _generated_launcher_block(script: str, marker: str) -> str:
    text = _read(script)
    block = text[text.index(f"{marker} = Join-Path") :]
    return block[: block.index(f"Set-Content -Path {marker}")]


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
    """A pin read out of the anchor it is meant to constrain is not a pin.

    R4-R2 F04: the values now come from the readiness record, which Phase B wrote from the
    OWNER's supplied identifiers -- still not from the anchor.
    """
    phase_c = _code_only(_read("phase-c-launch.ps1"))
    assert "$ready.deployment_key_id" in phase_c
    assert "$ready.producer_key_id" in phase_c
    # The forbidden coupling: taking the pin from the anchor's own key_id.
    assert "expected_key_id=anchor.key_id" not in phase_c
    assert "anchor.key_id" not in phase_c
    # And Phase B requires the caller to supply them.
    phase_b = _code_only(_read("phase-b-authorize.ps1"))
    assert "deployment_key_id_not_supplied" in phase_b


def test_the_backend_receives_the_worker_url_and_token_before_starting():
    """R4-F02(D): a backend launched without them cannot dispatch later.

    The values are now in the declared environment mapping, which is written to a file
    BEFORE the launcher is invoked -- so "before it starts" is structural rather than a
    matter of line order. The assertion is on that ordering.
    """
    text = _read("phase-c-launch.ps1")
    mapping = text[text.index("$backendVariables = @{") :]
    mapping_end = mapping.index("}")
    declared = mapping[:mapping_end]
    launch_call = text.index(
        "Start-RoleProcess -RoleName \"backend\""
    )
    assert text.index("$backendVariables = @{") < launch_call
    for name in (
        "CARDIOASSIST_EDUCATIONAL_WORKER_URL",
        "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN",
    ):
        assert name in declared, f"{name} is not in the backend's declared environment"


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
    # The prohibition is not "never -m d4r1": it is "never -m a module with no __main__".
    # ``d4r1_deployment_keys_cli`` HAS one and is the correct way to run the key CLI;
    # ``d4r1_educational_worker`` does not, and ``-m`` would exit 0 having served nothing.
    # So each target is resolved and checked for an entry point rather than matched
    # against a name list, which would also forbid the legitimate target.
    for script in PACKAGE.glob("phase-*.ps1"):
        code = _code_only(_read(script.name))
        for module in re.findall(r"-m\s+(term1_ai_worker\.[\w.]+|d4r1[\w.]*)", code):
            relative = module.replace(".", "/")
            source = (ROOT / f"{relative}.py") if (ROOT / f"{relative}.py").is_file() else (
                ROOT / relative / "__main__.py"
            )
            assert source.is_file(), f"{script.name}: -m {module} is not a module in the tree"
            assert '__name__ == "__main__"' in source.read_text(encoding="utf-8"), (
                f"{script.name}: -m {module} has no __main__ block, so -m would exit 0 "
                "having done nothing"
            )
        for match in re.finditer(r"[\"']-m[\"']\s*,\s*\"([^\"]+)\"", code):
            target = match.group(1)
            # Same rule as the bare ``-m <module>`` form above: the target must exist and
            # have an entry point. A name allowlist would have to be edited every time a
            # reviewed CLI is added, and the property it protects is the entry point.
            if target == "streamlit":
                # Third party, and it ships its own entry point. What matters for OUR
                # modules is that -m does not silently no-op, which is a question about
                # d4r1_* modules only.
                continue
            parts = target.split(".")
            candidate = ROOT.joinpath(*parts)
            source = candidate.with_suffix(".py")
            if not source.is_file():
                source = candidate / "__main__.py"
            assert source.is_file(), f"{script.name}: -m {target} is not a module in the tree"
            assert '__name__ == "__main__"' in source.read_text(encoding="utf-8"), (
                f"{script.name}: -m {target} has no __main__, so -m would exit 0 having "
                "done nothing"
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
    """The reasoning must survive the removal of the thing it criticised."""
    text = _read("phase-c-launch.ps1")
    assert "inherits the launching account" in text
    assert "launch_role.py" in text


def test_no_role_launch_asserts_ownership_after_the_fact():
    """``Assert-ProcessOwner`` could never pass, so it is gone, not left in place.

    A post-hoc owner assertion is not isolation: by the time it runs, the child is already
    the launching account. Its replacement verifies the CHILD TOKEN'S SID while the child
    is still suspended, which is a different claim made at a different time.
    """
    text = _read("phase-c-launch.ps1")
    assert "function Assert-ProcessOwner" not in text
    assert "is_running_as_the_owner" not in text
    # The replacement is by SID, and it happens before the process runs.
    assert "--expected-sid" in text
    assert "ROLE_IDENTITY_VERIFIED_BY_SID" in text


def test_identity_is_never_compared_by_account_name():
    """A name is not an identity: ``-like "*cai-worker"`` matches ``cai-worker-2``."""
    text = _read("phase-c-launch.ps1")
    # The old suffix comparison, which matched any account ending the same way. Asserted
    # on CODE ONLY: the docstring explains the removed comparison and must name it.
    assert "expectedLeaf" not in _code_only(text)
    assert "Resolve-AccountSid" in text
    assert "SecurityIdentifier" in text


def test_every_role_has_its_environment_declared_rather_than_inherited():
    """R4-R1 F01: the environment is a complete mapping, not a set of session mutations."""
    text = _read("phase-c-launch.ps1")
    for mapping in ("$backendVariables = @{", "$ocrVariables = @{", "$workerVariables = @{"):
        assert mapping in text, mapping
    # The launcher receives it as a protected FILE, so it can be reviewed after the fact.
    assert "--env-json" in text
    assert "Write-RoleEnvironmentFile" in text


def test_readiness_is_bound_to_the_launched_process():
    """A port that is already open belongs to somebody, usually a leftover."""
    text = _read("phase-c-launch.ps1")
    assert "function Wait-ForOwnedListener" in text
    assert "listener_belongs_to_another_process" in text
    # The unbound probe must not still be used by a role body.
    for role, following in (("backend", '"ocr" {'), ("ocr", '"worker" {')):
        block = text.split(f'"{role}" {{', 1)[1].split(following, 1)[0]
        assert "Wait-ForOwnedListener" in block, role
        assert "Wait-ForListener -Port" not in block, role


def test_stop_is_an_act_not_a_command_line_pattern_match():
    """The old stop killed everything whose command line matched a string."""
    text = _read("phase-c-launch.ps1")
    stop = text[text.index('"stop" {') :]
    assert "Stop-RoleProcess" in stop
    assert "ROLE_CLEANUP=INCOMPLETE" in stop
    # No per-pattern kill loop survives.
    assert "foreach ($pattern in" not in stop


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
