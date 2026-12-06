"""R2C-5 controls: native icacls SID syntax, ownership and argument shape.

Phase A failed on the owner's machine at its very first ACL change:

    OPS_ROOT E:\\CAI-URC-Final-02-Private-Ops
    No mapping between account names and security IDs was done.
    BLOCKER ops_root_acl

because a numeric SID was handed to ``icacls`` without the leading ``*`` that tells it the
token is a SID rather than an account NAME to look up. Central's correction list is wider
than that one call, and this file is the set of controls for it. Five properties:

1. numeric SID formatting  -- ``*`` on SID principals, and on nothing else;
2. file versus directory   -- ``(OI)(CI)`` is a directory argument, never a file's;
3. explicit ownership      -- the owner is set and READ BACK, never assumed;
4. fully qualified names   -- account principals arrive as ``COMPUTER\\name``, verbatim;
5. non-zero native exit    -- every native call's exit code is checked.

Everything here is a source-level assertion: this sandbox has no PowerShell, so nothing
below claims that a script ran. ``WINDOWS_NATIVE_ACL_PROVISIONING=OWNER_LOCAL_REQUIRED``
is unchanged by any of it; the native half is ``acl-preflight.ps1``, run by the owner.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"

NUMERIC_SID = re.compile(r"S-1-\d+-\d+")
ICACLS_CALL = re.compile(r"\bicacls\s+\$")
PRODUCTION_SCRIPTS = (
    "phase-a-prepare.ps1",
    "phase-b-authorize.ps1",
    "phase-c-launch.ps1",
    "phase-d-accept.ps1",
    "acl-provisioning.ps1",
)


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _code_only(text: str) -> str:
    """Strip PowerShell comment lines and blocks, so a comment cannot satisfy an assert."""
    text = re.sub(r"<#.*?#>", "", text, flags=re.DOTALL)
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def _lines(name: str) -> list[str]:
    return _code_only(_read(name)).splitlines()


def _icacls_calls(name: str) -> list[tuple[int, str]]:
    """Every icacls INVOCATION as (line number, whole logical command).

    A backtick continuation joins the argument lines, because that is where the principals
    actually are: ``/grant:r ` `` on one line and ``"${OwnerPrincipal}${Inherit}F"`` on the
    next. Matching only the line with the word "icacls" would check nothing.
    """
    lines = _lines(name)
    calls: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        if not ICACLS_CALL.search(line):
            continue
        block = [line]
        cursor = index + 1
        while block[-1].rstrip().endswith("`") and cursor < len(lines):
            block.append(lines[cursor])
            cursor += 1
        calls.append((index, " ".join(block)))
    return calls


def _assignments(name: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in re.finditer(r"^\s*\$(\w+)\s*=\s*(.+?)\s*$", _code_only(_read(name)), re.M):
        found.setdefault(match.group(1), match.group(2))
    return found


# --------------------------------------------------------------------------- #
# Argument expansion
#
# Every control below checks the COMPLETE argument a native call would receive,
# not a fragment of the source that builds it. A fragment assertion is what let
# "*S-1-5-18(OI)(CI)F" through: the template "${OwnerPrincipal}${Inherit}F" was
# present and correct-looking, and the colon that separates principal from
# permission was simply not in it.
# --------------------------------------------------------------------------- #

SAMPLE_PRINCIPALS = {
    "${OwnerPrincipal}": "*S-1-5-21-1111111111-2222222222-3333333333-1001",
    "${SystemPrincipal}": "*S-1-5-18",
    "${AdminsPrincipal}": "*S-1-5-32-544",
}

# principal ':' optional-inheritance-flags permission
ACL_ARGUMENT = re.compile(
    r"^(?P<principal>\*?[^:]+):(?P<flags>\(OI\)\(CI\))?(?P<permission>0x[0-9A-Fa-f]{8}|RX|M|F)$"
)


def _expand_grant(template: str, inherit: str, account: str = "SAMPLEHOST\\cai-role") -> str:
    """Expand an icacls argument template the way PowerShell would."""
    expanded = template.replace("${Inherit}", inherit).replace("${inherit}", inherit)
    expanded = expanded.replace("${Account}", account)
    for token, value in SAMPLE_PRINCIPALS.items():
        expanded = expanded.replace(token, value)
    assert "${" not in expanded, f"placeholder left unexpanded in {template!r}"
    return expanded


def _grant_templates(name: str) -> list[str]:
    """The quoted arguments following /grant:r in every icacls call in the script."""
    templates: list[str] = []
    for _line_number, command in _icacls_calls(name):
        if "/grant:r" not in command:
            continue
        templates.extend(re.findall(r'"([^"]*)"', command.split("/grant:r", 1)[1]))
    return templates


# --------------------------------------------------------------------------- #
# 1. Numeric SID formatting
# --------------------------------------------------------------------------- #


def test_every_icacls_principal_that_is_a_sid_is_starred_and_no_name_is():
    """``*S-1-5-18`` is a SID; ``S-1-5-18`` is a name lookup that cannot succeed.

    The rule is not "star everything": ``*COMPUTER\\cai-worker`` asserts that an account
    name is a security identifier, which fails differently and just as hard.
    """
    checked = 0
    for name in PRODUCTION_SCRIPTS:
        assignments = _assignments(name)
        for line_number, command in _icacls_calls(name):
            for principal in sorted(set(re.findall(r"\$\{?(\w+)", command))):
                value = assignments.get(principal)
                if value is None or not NUMERIC_SID.search(value):
                    assert f"*${principal}" not in command, (
                        f"{name}:{line_number + 1}: ${principal} is not assigned a numeric "
                        f"SID here, so a '*' prefix would assert that a NAME is a SID: "
                        f"{command.strip()}"
                    )
                    continue
                checked += 1
                assert value.lstrip().startswith('"*'), (
                    f"{name}: ${principal} is a numeric SID assigned without the leading "
                    f"'*'; icacls will look it up as an account name: {value}"
                )
    assert checked >= 3, f"only {checked} SID principals were reached; the control is vacuous"


def test_the_custodian_principal_is_built_from_the_callers_own_sid():
    """The one principal that is not a literal: '*' is concatenated onto a real SID."""
    assert '$OwnerPrincipal = "*" + $CustodianSid' in _code_only(_read("acl-provisioning.ps1"))
    identity = "$OwnerSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value"
    assert identity in _code_only(_read("phase-a-prepare.ps1"))
    # Phase C used $OwnerSid without ever assigning it; under Set-StrictMode that is a
    # terminating error at the first environment file, not a wrong owner.
    assert identity in _code_only(_read("phase-c-launch.ps1"))


def test_no_script_stars_a_principal_that_is_not_a_sid():
    """A starred principal must be a SID variable or a SID literal, nothing else."""
    for name in PRODUCTION_SCRIPTS:
        code = _code_only(_read(name))
        for match in re.finditer(r'"\*"\s*\+\s*\$(\w+)', code):
            assert "sid" in match.group(1).lower(), (
                f"{name}: '*' is concatenated onto ${match.group(1)}, which is not a SID "
                "variable; account names must reach icacls unprefixed"
            )
        # Literal principals are checked only where they can reach icacls: a wildcard
        # pattern such as "*run_backend.py*" is a -like match, not an ACE principal.
        for line_number, command in _icacls_calls(name):
            for match in re.finditer(r'"\*([^"]*)"', command):
                literal = match.group(1)
                if not literal:
                    # The bare "*" is the prefix itself, concatenated in the check above.
                    continue
                assert literal.startswith("S-1-"), (
                    f"{name}:{line_number + 1}: a literal principal '*' + {literal!r} is "
                    f"not a SID: {command.strip()}"
                )


def test_the_preflight_reproduces_the_defect_so_the_prefix_is_proven_load_bearing():
    """A positive control that would pass anyway proves nothing.

    The preflight must issue the bare form, require it to FAIL, then issue the starred form
    and require it to succeed. If the bare form started working, this whole correction
    would rest on an assumption about how icacls parses principals.
    """
    text = _code_only(_read("acl-preflight.ps1"))
    bare = [
        line
        for line in text.splitlines()
        if "icacls" in line and "/grant:r" in line and '"S-1-' in line
    ]
    assert len(bare) == 1, f"expected exactly one deliberate bare-SID control, found {bare}"
    assert "if ($BareExit -eq 0)" in text, (
        "the negative control must FAIL the preflight when icacls accepts a bare numeric SID"
    )
    assert "bare_numeric_sid_rejected" in text
    assert "/grant:r \"*S-1-5-18" in text, "the starred form is never exercised"


# --------------------------------------------------------------------------- #
# 2. File versus directory arguments
# --------------------------------------------------------------------------- #


def test_the_library_expands_to_exactly_three_valid_grant_arguments():
    """The complete argument, both ways: directory form and file form.

    This replaces a control that asserted the presence of
    ``"${OwnerPrincipal}${Inherit}F"`` in the source. That template is missing the colon
    between principal and permission, so the control certified the defect it existed to
    prevent. The assertion is now on the expanded value icacls would receive.
    """
    templates = _grant_templates("acl-provisioning.ps1")
    assert len(templates) == 3, f"expected three grant arguments, found {templates}"

    expected_owner = SAMPLE_PRINCIPALS["${OwnerPrincipal}"]
    assert [_expand_grant(t, "(OI)(CI)") for t in templates] == [
        f"{expected_owner}:(OI)(CI)F",
        "*S-1-5-18:(OI)(CI)F",
        "*S-1-5-32-544:(OI)(CI)F",
    ]
    assert [_expand_grant(t, "") for t in templates] == [
        f"{expected_owner}:F",
        "*S-1-5-18:F",
        "*S-1-5-32-544:F",
    ]


def test_inheritance_flags_are_selected_by_the_container_switch_alone():
    """``(OI)(CI)`` is a directory argument; on a file icacls rejects it."""
    library = _code_only(_read("acl-provisioning.ps1"))
    assert '$Inherit = ""' in library, "the default must be the file form"
    assert library.count('"(OI)(CI)"') == 1, "the flags must be decided in exactly one place"
    inherit_block = library.split('$Inherit = ""', 1)[1].split("}", 1)[0]
    assert "$Container" in inherit_block
    # No call site may pass the flags itself: the switch is the only input.
    for line_number, command in _icacls_calls("acl-provisioning.ps1"):
        assert "(OI)(CI)" not in command, (
            f"acl-provisioning.ps1:{line_number + 1}: the inheritance flags are written "
            f"directly into a call instead of coming from -Container: {command.strip()}"
        )


def test_every_grant_argument_in_every_production_script_splits_into_principal_and_permission():
    """A sweep, so a new call site cannot reintroduce the missing colon quietly."""
    checked = 0
    for name in ("acl-provisioning.ps1", "phase-a-prepare.ps1", "phase-c-launch.ps1"):
        for template in _grant_templates(name):
            for inherit in ("(OI)(CI)", ""):
                expanded = _expand_grant(template, inherit)
                match = ACL_ARGUMENT.match(expanded)
                assert match, (
                    f"{name}: the argument {expanded!r} does not split into a principal and "
                    f"a permission at a colon; icacls would treat the whole token as a name"
                )
                principal = match.group("principal")
                if principal.startswith("*"):
                    assert principal.startswith("*S-1-"), (
                        f"{name}: {principal!r} is starred but is not a SID"
                    )
                checked += 1
    assert checked >= 8, f"only {checked} arguments were expanded; the sweep is vacuous"


def test_the_argument_check_rejects_the_missing_colon_revision():
    """The published 1a5d6e6 templates, fed to the check that now guards them.

    Without this, "the arguments expand correctly" would be an assertion about code that
    happens to be correct rather than a check that can fail.
    """
    published = [
        "${OwnerPrincipal}${Inherit}F",
        "${SystemPrincipal}${Inherit}F",
        "${AdminsPrincipal}${Inherit}F",
    ]
    for template in published:
        for inherit in ("(OI)(CI)", ""):
            expanded = _expand_grant(template, inherit)
            assert not ACL_ARGUMENT.match(expanded), (
                f"the check accepts {expanded!r}, which icacls cannot parse as a principal "
                "and a permission"
            )
    # The two concrete strings that revision emitted, as reported by Central.
    assert _expand_grant(published[1], "(OI)(CI)") == "*S-1-5-18(OI)(CI)F"
    assert _expand_grant(published[1], "") == "*S-1-5-18F"


def test_the_two_file_targets_are_not_provisioned_as_directories():
    """The worker token and the role environment file are FILES."""
    phase_a = _code_only(_read("phase-a-prepare.ps1"))
    token_calls = [
        line.strip()
        for line in phase_a.splitlines()
        if "WORKER_TOKEN" in line and "Set-PrivateResourceAcl" in line
    ]
    assert len(token_calls) == 1, token_calls
    assert "-Container" not in token_calls[0], "the worker token is a file, not a container"

    phase_c = _code_only(_read("phase-c-launch.ps1"))
    assert '"${OwnerPrincipal}:F"' in phase_c, "the environment file grant must be the file form"
    assert "(OI)(CI)" not in phase_c, (
        "phase C provisions one file; inheritance flags cannot appear in it"
    )


def test_the_directory_targets_all_pass_the_container_switch():
    """Positive control for the other half: every directory site selects the switch."""
    phase_a = _code_only(_read("phase-a-prepare.ps1"))
    calls = [line.strip() for line in phase_a.splitlines() if "Set-PrivateResourceAcl " in line]
    assert len(calls) == 7, f"expected seven provisioned resources, found {len(calls)}: {calls}"
    file_sites = [call for call in calls if "WORKER_TOKEN" in call]
    assert len(file_sites) == 1
    for call in calls:
        if call in file_sites:
            continue
        assert "-Container" in call, f"directory site without -Container: {call}"


# --------------------------------------------------------------------------- #
# 3. Explicit ownership
# --------------------------------------------------------------------------- #


OWNER_SID_READBACK = re.compile(
    r"\.GetOwner\(\s*\[System\.Security\.Principal\.SecurityIdentifier\]\s*\)\.Value"
)
OWNER_NAME_COMPARISON = re.compile(r"\)\.Owner\s*(?:-ne|-eq)\s*\$")


def test_ownership_is_read_back_as_a_numeric_sid_not_a_display_name():
    """``.GetOwner([SecurityIdentifier]).Value``, never the ``.Owner`` property.

    ``.Owner`` may hand back a RESOLVED ACCOUNT NAME. A name compared against a SID is
    false on every machine, including a correct one -- so the read-back would refuse a
    resource that is exactly right, and the refusal would look like a custody failure.
    """
    for name in ("acl-provisioning.ps1", "acl-preflight.ps1", "phase-c-launch.ps1"):
        code = _code_only(_read(name))
        assert OWNER_SID_READBACK.search(code), (
            f"{name} reads the owner back as a SID through GetOwner([SecurityIdentifier])"
        )
        assert not OWNER_NAME_COMPARISON.search(code), (
            f"{name} compares the resolved .Owner property to a SID; the comparison must "
            "be between two SIDs"
        )


def test_ownership_is_set_before_the_dacl_is_written_and_then_read_back():
    """/setowner, then the grants, then a read-back that can fail.

    Creation does not make the caller the owner when the shell is elevated: the object is
    owned by BUILTIN\\Administrators, the DACL is right, and a strict-private assertion
    fails for a reason that reads like a permissions problem.
    """
    library = _code_only(_read("acl-provisioning.ps1"))
    setowner = library.index("/setowner")
    grants = library.index("/inheritance:r")
    readback = OWNER_SID_READBACK.search(library).start()
    assert setowner < grants < readback, "owner, then DACL, then verification"
    assert 'throw "acl_owner_not_custodian' in library
    assert "$ActualOwner -ne $CustodianSid" in library


def test_the_owner_readback_check_rejects_a_name_comparison():
    """The published 1a5d6e6 read-back, fed to the check that now guards it."""
    published = """
        $ActualOwner = (Get-Acl -LiteralPath $Path).Owner
        if ($ActualOwner -ne $CustodianSid) { throw "acl_owner_not_custodian" }
        if ((Get-Acl -LiteralPath $path).Owner -ne $OwnerSid) { Fail "x" }
    """
    assert not OWNER_SID_READBACK.search(published), (
        "the check accepts a .Owner read-back, which may be an account name"
    )
    assert OWNER_NAME_COMPARISON.search(published), (
        "the check does not recognise the defective direct comparison it exists to catch"
    )


def test_a_failed_provisioning_step_names_the_resource_it_failed_on():
    """A failure that says only 'ownership' cannot be acted on."""
    library = _code_only(_read("acl-provisioning.ps1"))
    for code in (
        "acl_custodian_sid_invalid",
        "acl_target_missing",
        "acl_setowner_failed",
        "acl_grant_failed",
        "acl_owner_not_custodian",
    ):
        assert code in library, f"missing refusal code {code}"
    throw_lines = [line.strip() for line in library.splitlines() if line.strip().startswith("throw ")]
    assert throw_lines, "the library never refuses anything"
    for line in throw_lines:
        assert "${Label}" in line, f"refusal without the resource label: {line}"


def test_the_phase_c_environment_file_validates_ownership_without_taking_it():
    """Phase C runs at STANDARD privilege: it checks the owner, it does not seize it.

    The narrative for the previous revision said exactly this and the code did the
    opposite -- it called ``/setowner``, which needs SeRestorePrivilege for an object owned
    by anyone else. Requiring elevation to protect a file this process just created would
    turn a routine privilege level into a launch failure.
    """
    phase_c = _code_only(_read("phase-c-launch.ps1"))
    assert "/setowner" not in phase_c, (
        "phase C runs at standard privilege; taking ownership is an escalation it neither "
        "has nor needs"
    )
    assert OWNER_SID_READBACK.search(phase_c), "the owner must still be read back as a SID"
    assert "$EnvFileOwner -ne $OwnerSid" in phase_c, (
        "an unexpected owner must be refused, not recorded"
    )
    for code in (
        "${RoleName}_env_file_acl_failed",
        "${RoleName}_env_file_owner_failed",
        "${RoleName}_env_file_owner_not_custodian",
    ):
        assert code in phase_c, f"missing refusal code {code}"


def test_the_negative_control_softens_the_error_preference_only_around_itself():
    """Windows PowerShell 5.1 can terminate on the stderr of the call meant to fail.

    icacls writes its refusal to stderr; merged with 2>&1 under
    ErrorActionPreference="Stop" that record can end the run, so the probe would die
    instead of reporting the exit code and the diagnostic the owner needs. The softening is
    therefore one statement around one call, restored before anything else runs -- real
    provisioning keeps its Stop semantics.
    """
    text = _code_only(_read("acl-preflight.ps1"))
    saved = text.index("$PreferenceBeforeControl = $ErrorActionPreference")
    softened = text.index('$ErrorActionPreference = "Continue"')
    restored = text.index("$ErrorActionPreference = $PreferenceBeforeControl")
    assert saved < softened < restored
    assert text.count('$ErrorActionPreference = "Continue"') == 1, (
        "the preference is softened in more than one place"
    )
    block = text[softened:restored]
    assert '"S-1-5-18:(OI)(CI)R"' in block, (
        "the softened scope does not contain the deliberately failing control"
    )
    assert "$BareExit = $LASTEXITCODE" in block, (
        "the native exit code must still be captured inside the softened scope"
    )
    assert "finally" in block, "the previous preference must be restored even on an error"
    # Restored before anything real happens.
    assert restored < text.index("Set-PrivateResourceAcl -Path $ProbeDir")
    # And the strict preference is what the script starts with.
    assert text.index('$ErrorActionPreference = "Stop"') < softened
    assert "bare_numeric_sid_not_executed" in text, (
        "the control must distinguish 'icacls refused' from 'icacls never ran'"
    )


def test_no_protected_resource_in_phase_a_is_provisioned_by_a_raw_icacls_call():
    """The provisioning lives in one file, so the preflight can run the same commands."""
    raw = _icacls_calls("phase-a-prepare.ps1")
    assert raw, "phase A no longer runs icacls at all; this control would be vacuous"
    for line_number, command in raw:
        assert "${Account}" in command, (
            "phase A has a raw icacls call that is not one of the role grants; every "
            f"protected resource must go through Set-PrivateResourceAcl "
            f"(line {line_number + 1}): {command.strip()}"
        )


def test_phase_a_refuses_to_run_when_the_provisioning_library_is_missing():
    """A dot-source of a missing file is a warning, not an error, in PowerShell.

    Left unguarded, every Set-PrivateResourceAcl call would then fail as an unknown
    command -- after the ops root had already been created.
    """
    phase_a = _code_only(_read("phase-a-prepare.ps1"))
    guard = phase_a.index("Test-Path -LiteralPath $AclLibrary")
    load = phase_a.index(". $AclLibrary")
    assert guard < load
    block = phase_a[guard:load]
    assert "acl_library_missing" in block
    assert "Stop-Phase" in block


# --------------------------------------------------------------------------- #
# 4. Fully qualified account names
# --------------------------------------------------------------------------- #


def test_role_grants_carry_account_names_verbatim_and_never_starred():
    """An account that arrives as ``COMPUTER\\name`` must reach icacls as that string."""
    phase_a = _code_only(_read("phase-a-prepare.ps1"))
    for line_number, command in _icacls_calls("phase-a-prepare.ps1"):
        assert '"${Account}:' in command, (
            f"phase A line {line_number + 1} does not pass the account name verbatim: "
            f"{command.strip()}"
        )
    for rewrite in (
        '"*" + $Account',
        "*${Account}",
        '"$env:COMPUTERNAME\\" + $Account',
        '$Account -replace',
        '$Account.Split',
        '"\\" + $Account',
    ):
        assert rewrite not in phase_a, (
            f"phase A rewrites the account name ({rewrite}); a fully qualified name must be "
            "passed through untouched"
        )
    # The operator is told which computer to qualify with, so the handoff is unambiguous.
    assert "$env:COMPUTERNAME" in _code_only(_read("owner-entry.ps1"))


def test_the_deny_mask_and_rights_strings_are_unchanged_by_this_correction():
    """The defect was one argument's prefix; the mask and the rights were never wrong."""
    phase_a = _code_only(_read("phase-a-prepare.ps1"))
    assert '/deny "${Account}:${inherit}(0x001F01FF)"' in phase_a
    for rights in ("RX", "M"):
        assert f'/grant:r "${{Account}}:${{inherit}}{rights}"' in phase_a


# --------------------------------------------------------------------------- #
# 5. Non-zero native exit handling
# --------------------------------------------------------------------------- #


def test_every_icacls_call_in_the_library_checks_its_exit_code_immediately():
    """A native command that fails and is not checked leaves a half-applied DACL."""
    lines = _lines("acl-provisioning.ps1")
    calls = _icacls_calls("acl-provisioning.ps1")
    assert len(calls) == 2, f"expected the two provisioning calls, found {len(calls)}"
    for line_number, command in calls:
        window = "\n".join(lines[line_number : line_number + 6])
        assert "$LASTEXITCODE -ne 0" in window, (
            f"icacls at line {line_number + 1} is not followed by an exit-code check: "
            f"{command.strip()}"
        )


def test_the_preflight_fails_the_run_when_a_native_command_fails():
    """Exit 0 must mean every probe passed, not that the script reached the end."""
    text = _code_only(_read("acl-preflight.ps1"))
    assert "$LASTEXITCODE" in text
    assert "ACL_PREFLIGHT_RESULT=PASS" in text and "ACL_PREFLIGHT_RESULT=FAIL" in text
    assert "ACL_PREFLIGHT_EXIT=0" in text and "ACL_PREFLIGHT_EXIT=1" in text
    assert "$script:Failures.Count -eq 0" in text, (
        "the verdict must be computed from recorded failures, not from control flow"
    )
    for probe in (
        "bare_numeric_sid_rejected",
        "asterisk_numeric_sid_accepted",
        "provision_directory",
        "provision_file",
        "directory_owner_is_custodian",
        "file_owner_is_custodian",
        "non_sid_custodian_refused",
        "missing_target_refused",
    ):
        assert probe in text, f"the preflight no longer probes {probe}"


# --------------------------------------------------------------------------- #
# 6. The preflight's blast radius
# --------------------------------------------------------------------------- #


def test_the_preflight_touches_only_resources_it_creates_under_temp():
    """It runs on a machine that is mid-deployment. It must not consume the next run."""
    text = _code_only(_read("acl-preflight.ps1"))
    assert "$env:TEMP" in text
    assert "[guid]::NewGuid()" in text, "the probe root must be unique per run"
    assert "probe_root_exists" in text, "an existing root must be refused, never reused"
    assert "Remove-Item -LiteralPath $ProbeRoot -Recurse -Force" in text
    for forbidden in (
        "CAI-URC",
        "CAI-A2-D4R4",
        "urc.sqlite3",
        "local_bundle_hmac",
        "cai-backend",
        "cai-ocr",
        "cai-a1-stage-worker",
        "E:\\",
    ):
        assert forbidden not in text, (
            f"the preflight references {forbidden!r}; it must not read or touch a real "
            "deployment resource"
        )


def test_the_preflight_runs_the_same_commands_phase_a_runs():
    """The whole value of the preflight is sameness; a copy would drift."""
    for name in ("acl-preflight.ps1", "phase-a-prepare.ps1"):
        code = _code_only(_read(name))
        assert 'Join-Path $PSScriptRoot "acl-provisioning.ps1"' in code, name
        assert ". $AclLibrary" in code, name
    # The preflight carries no mitigation of its own beyond the two parse-level controls.
    preflight = _code_only(_read("acl-preflight.ps1"))
    raw = [line for line in preflight.splitlines() if ICACLS_CALL.search(line)]
    assert len(raw) == 2, raw
    assert all("$ProbeDir" in line for line in raw), raw


def test_the_preflight_judges_the_result_with_the_accepted_verifier():
    """Not this package's own opinion: the verifier Central accepted for the ops root."""
    text = _code_only(_read("acl-preflight.ps1"))
    assert "probes\\check_ops_root_policy.py" in text
    assert "directory_dacl_accepted_verifier" in text
    assert "describe_acl.py" in text and "classify_acl.py" in text
    assert '"PROTECTED"' in text


def test_phase_a_never_depends_on_the_preflight():
    """The preflight is a diagnostic the owner runs; it is not a step of the deployment."""
    for name in PRODUCTION_SCRIPTS:
        code = _code_only(_read(name))
        assert "acl-preflight" not in code, f"{name} depends on the preflight"
