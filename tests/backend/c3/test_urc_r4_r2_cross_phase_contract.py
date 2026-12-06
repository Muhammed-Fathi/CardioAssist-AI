"""R4-R2: the cross-phase resource contract, checked EXECUTABLY.

Why this suite exists
---------------------
R4-R1's procedure-composition tests did not detect the contradictions Central found, and
the reason is instructive: they asserted on substrings within ONE file. Every defect found
in R4-R2 was a disagreement BETWEEN two files, or between a declaration and its consumer:

  * Phase A granted the worker read on the original bundle; the verifier required
    NO_ACCESS on the same path for the same role.
  * Phase A provisioned six objects; the verifier required fourteen.
  * The generated launcher omitted a required keyword-only argument.
  * Phase B staged into `staging/worker/staged`; Phase C told the worker `staging/worker`.
  * Phase C compared the listener PID to the supervisor's.
  * The printed first command named a parameter the script does not declare.

None of those are visible from inside a single file. So the tests here are about
BOUNDARIES: they derive both sides from `deployment_contract` -- the same module the phase
scripts consume -- and assert the two ends agree.

Three levels of evidence, labelled honestly
-------------------------------------------
``executed``   a real function ran, or a real generated launcher was executed.
``parsed``     a script's ``param()`` block or call site was parsed (AST/tree-sitter or a
               regex over a parsed structure); no PowerShell ran.
``stubbed``    Win32 behaviour was supplied by a fake; the Python control flow is real.

Nothing here runs PowerShell. There is no PowerShell in this environment, so no test in
this file is a claim about native behaviour. Native acceptance is
``OWNER_LOCAL_REQUIRED``.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"
PROBES = PACKAGE / "probes"

sys.path.insert(0, str(PACKAGE))

import deployment_contract as contract


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _generated_launcher_source() -> str:
    """The restricted worker launcher EXACTLY as phase-a-prepare.ps1 emits it.

    Read from the here-string rather than from a checked-in copy, because a checked-in
    copy would be the thing the test passes against while the emitted file differs. This
    is the same text that would be written to the owner's disk.
    """
    text = _read("phase-a-prepare.ps1")
    marker = "$RestrictedLauncherPath = Join-Path $OpsRoot"
    start = text.index(marker)
    open_marker = text.index("@'\n", start)
    close_marker = text.index("\n'@", open_marker)
    return text[open_marker + 3 : close_marker]


def _param_block(script: str) -> list[str]:
    """Parameter names declared in a phase script's ``param()`` block.

    Parsed from the actual source. A missing ``param()`` block is a failure, not an empty
    list: a script with no parameters would satisfy every "nothing missing" check.
    """
    text = _read(script)
    start = text.index("param(")
    depth = 0
    end = start
    for index in range(start, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                end = index
                break
    body = text[start : end + 1]
    # A declaration is [type]$Name or [switch]$Name; attributes on the same line are fine.
    names = re.findall(r"\[[A-Za-z.]+\]\s*\$([A-Za-z_][A-Za-z0-9_]*)", body)
    assert names, f"{script} declares no parameters"
    return names


# --------------------------------------------------------------------------- #
# 1. The phase contracts match the scripts' REAL parameter blocks
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "script_contract",
    [contract.PHASE_A_CONTRACT, contract.PHASE_B_CONTRACT, contract.PHASE_C_CONTRACT],
    ids=lambda entry: entry.script,
)
def test_the_declared_contract_matches_the_real_parameter_block(script_contract):
    """A contract that disagrees with the script is worse than none.

    This is the check that would have caught the printed `-OpsRoot`. It compares the
    DECLARED contract against the PARSED `param()` block in both directions, so neither a
    missing declaration nor an invented parameter can survive.
    """
    declared = set(script_contract.parameter_names())
    actual = set(_param_block(script_contract.script))
    assert declared <= actual, (
        f"{script_contract.script}: the contract declares parameters the script does not "
        f"accept: {sorted(declared - actual)}"
    )
    # The reverse direction matters too: a mandatory script parameter absent from the
    # contract is a parameter the owner-entry script could omit without noticing.
    undeclared = actual - declared
    assert not undeclared, (
        f"{script_contract.script}: the script declares parameters the contract does not "
        f"know about: {sorted(undeclared)}"
    )


def test_every_contract_parameter_is_mandatory_or_explicitly_optional():
    for entry in (
        contract.PHASE_A_CONTRACT,
        contract.PHASE_B_CONTRACT,
        contract.PHASE_C_CONTRACT,
    ):
        mandatory = {name for name, _ in entry.mandatory}
        optional = {name for name, _ in entry.optional}
        assert not (mandatory & optional), f"{entry.script}: {mandatory & optional}"
        for name, why in entry.mandatory + entry.optional:
            assert why, f"{entry.script}:{name} has no stated purpose"


def test_phase_a_has_no_ops_root_parameter():
    """The specific defect, pinned.

    Phase A derives the ops root from -WorkRoot. A command passing -OpsRoot is rejected by
    PowerShell before the body runs, so this is not cosmetic.
    """
    assert "OpsRoot" not in _param_block("phase-a-prepare.ps1")
    missing, unknown = contract.command_gaps(
        contract.PHASE_A_CONTRACT, ["OpsRoot", "BackendAccount"]
    )
    assert "OpsRoot" in unknown
    assert len(missing) == len(contract.PHASE_A_CONTRACT.mandatory)


# --------------------------------------------------------------------------- #
# 2. Phase A's provisioning and the verifier's expectations are ONE matrix
# --------------------------------------------------------------------------- #


def test_the_verifier_has_no_matrix_of_its_own():
    """The verifier must CHECK the contract, not restate it.

    R4-R1's verifier hard-coded `check("document_root", "ocr", ..., acl.READ_WRITE)`. A
    second copy of the matrix is what allowed the OCR row to stay wrong while Phase A
    provisioned the same thing.
    """
    source = (PROBES / "verify_role_layout.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    # It must import the contract and consult it.
    names = {node.name for node in ast.walk(tree) if isinstance(node, ast.alias)}
    modules = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    }
    assert (
        "deployment_contract" in (modules or set()) or "deployment_contract" in source
    )
    assert "ACCESS_MATRIX" in source
    assert "mode_for" in source
    # And it must not carry hand-written per-resource mode literals.
    assert "acl.READ_WRITE)" not in source.replace(" ", "")
    assert "acl.READ_WRITE" not in source, (
        "the verifier still names modes directly instead of asking the contract"
    )
    assert names  # imported something


def test_phase_a_provisions_from_the_contract_not_from_a_second_list():
    source = _read("phase-a-prepare.ps1")
    assert "deployment_contract.py" in source
    assert "--print-layout" in source
    # The grants go through the mode-named helper, so the vocabulary is shared.
    for mode in ("NO_ACCESS", "READ_ONLY", "READ_WRITE", "PROTECTED_EXECUTABLE"):
        assert f'"{mode}"' in source, mode
    assert "function Grant-RoleAccess" in source


def test_phase_a_does_not_grant_read_on_the_original_bundle():
    """F01, as an assertion about provisioning rather than about a probe argument."""
    source = _read("phase-a-prepare.ps1")
    # Every Grant-RoleAccess call whose target is the original bundle must be a denial.
    for match in re.finditer(r"Grant-RoleAccess[^\n]*\$BundleRoot([^\n]*)", source):
        tail = match.group(1)
        assert "NO_ACCESS" in tail or "READ" not in tail, (
            f"Phase A grants something on the original bundle: {match.group(0)}"
        )
    # The probe target is the disposable resource, never $BundleRoot.
    probe_call = source[source.index('"--bundle"') :]
    probe_call = probe_call[: probe_call.index(")")]
    assert "$ProbeRoot" in probe_call, probe_call
    assert "$BundleRoot" not in probe_call, probe_call


def test_the_original_bundle_row_denies_every_restricted_role():
    row = contract.resource("original_bundle_root")
    for role in contract.RESTRICTED_ROLES:
        assert contract.mode_for(row.name, role) == contract.NO_ACCESS, role


def test_the_ocr_document_row_is_read_only():
    """The reviewed OCR worker scans a document and never writes into the store."""
    assert contract.mode_for("document_root", "ocr") == contract.READ_ONLY
    assert contract.mode_for("document_root", "backend") == contract.READ_WRITE


def test_the_launcher_policy_is_not_owner_private_and_role_executable_at_once():
    """The unsatisfiable pair that R4-R1 contained.

    The launcher must be executable by the roles that run it, so it cannot also be
    owner-only. This asserts the ROW says executable, and that the verifier no longer
    applies strict_private to it.
    """
    for role in ("backend", "ocr", "worker"):
        assert contract.mode_for("launcher_root", role) == contract.PROTECTED_EXECUTABLE
    verifier = (PROBES / "verify_role_layout.py").read_text(encoding="utf-8")
    # strict_private is applied only to owner-custody objects, and launcher_root is not one.
    private_section = verifier[verifier.index("role_reachable_set") :]
    assert '"launcher_root"' not in private_section
    assert '"ops_root"' not in private_section


def test_no_row_requires_both_no_access_and_access():
    for entry in contract.ACCESS_MATRIX:
        for role in contract.RESTRICTED_ROLES:
            mode = contract.mode_for(entry.name, role)
            assert mode in contract.MODES, (entry.name, role, mode)


# --------------------------------------------------------------------------- #
# 3. F01: the original bundle denied AND preparation accepted
# --------------------------------------------------------------------------- #


def test_the_verifier_accepts_a_layout_where_the_worker_cannot_read_the_bundle():
    """The contradiction, dissolved.

    The worker is denied the original bundle and read-granted the disposable probe. Both
    are rows of one matrix, so a layout satisfying one satisfies the other. This test
    evaluates the CONTRACT for agreement rather than driving Windows, and says so.
    """
    assert contract.mode_for("original_bundle_root", "worker") == contract.NO_ACCESS
    assert contract.mode_for("probe_root", "worker") == contract.READ_ONLY
    # They are different objects, which is the whole point.
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    assert layout.probe_root != Path(r"E:\Bundle")


def test_the_probe_resource_is_disposable_and_inside_the_deployment():
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    probe = layout.probe_root
    assert layout.staging_root in probe.parents
    assert probe.name == "probe"


def test_phase_a_still_blocks_on_a_skipped_probe():
    source = _read("phase-a-prepare.ps1")
    assert "authority_handoff_probe_skipped" in source
    assert "Add-Blocker" in source
    probe_section = source[source.index("$ProbeScript = Join-Path") :]
    probe_section = probe_section[
        : probe_section.index("if ($script:Blockers.Count -gt 0)")
    ]
    for exit_case in ("0 {", "2 {", "3 {"):
        assert exit_case in probe_section, exit_case


# --------------------------------------------------------------------------- #
# 4. F02: the matrix is complete and the modes are distinct
# --------------------------------------------------------------------------- #


def test_the_matrix_covers_every_object_the_deployment_needs():
    named = {entry.name for entry in contract.ACCESS_MATRIX}
    required = {
        "original_bundle_root",
        "hmac_key_dir",
        "hmac_key_file",
        "probe_root",
        "code_root",
        "launcher_root",
        "runtime_dirs",
        "document_root",
        "database_path",
        "sqlite_dir",
        "staged_root",
        "anchor_path",
        "deployment_key_dir",
        "worker_token",
    }
    assert required <= named, sorted(required - named)


MODIFY_MASK = 0x001201BF
READ_EXECUTE_MASK = 0x001200A9


def _ace(mask: int, sid: str):
    """An allow ACE of the type the classifier actually consumes.

    ``ntfs_effective_access.Ace``, not ``ai.filesystem_security.ParsedWindowsAce``: the
    two are different dataclasses with different field names, and handing the classifier
    the wrong one raises ``AttributeError: 'ParsedWindowsAce' object has no attribute
    'flags'``. That is worth stating because the first version of this helper did exactly
    that, and a duck-typed stand-in would have hidden it entirely.

    ace_type 0 = ACCESS_ALLOWED, flags 0 = not inherited.
    """
    import ntfs_effective_access as acl

    return acl.Ace(ace_type=0, flags=0, mask=mask, sid=sid)


def test_read_only_and_read_write_are_evaluated_distinctly():
    """Executed against the real classifier: two modes, two verdicts.

    A matrix whose two write-shaped modes cannot be told apart is not a matrix. These are
    the accepted masks from R4-R1 F03, exercised here so the contract's vocabulary is
    anchored to the evaluator rather than to a comment.
    """
    sys.path.insert(0, str(PROBES))
    import ntfs_effective_access as acl

    sid = "S-1-5-21-1-2-3-1005"
    token = acl.TokenView(user_sid=sid, group_sids=())

    # Modify: read + write + delete children. Satisfies READ_WRITE, not READ_ONLY.
    modify = acl.evaluate_access([_ace(MODIFY_MASK, sid)], token)
    assert acl.evaluate_access_mode(modify, contract.READ_WRITE).ok
    assert not acl.evaluate_access_mode(modify, contract.READ_ONLY).ok

    # Read+execute: read and traverse, nothing else. The reverse.
    read_exec = acl.evaluate_access([_ace(READ_EXECUTE_MASK, sid)], token)
    assert acl.evaluate_access_mode(read_exec, contract.READ_ONLY).ok
    assert not acl.evaluate_access_mode(read_exec, contract.READ_WRITE).ok


def test_ocr_cannot_write_the_document_root():
    """The reviewed OCR policy, refused when it is violated."""
    sys.path.insert(0, str(PROBES))
    import ntfs_effective_access as acl

    ocr_sid = "S-1-5-21-1-2-3-1006"
    token = acl.TokenView(user_sid=ocr_sid, group_sids=())
    # Modify would let OCR write; the contract says READ_ONLY, so that layout must FAIL.
    as_writer = acl.evaluate_access([_ace(MODIFY_MASK, ocr_sid)], token)
    assert not acl.evaluate_access_mode(as_writer, contract.READ_ONLY).ok
    # The correct grant passes.
    as_reader = acl.evaluate_access([_ace(READ_EXECUTE_MASK, ocr_sid)], token)
    assert acl.evaluate_access_mode(as_reader, contract.READ_ONLY).ok


def test_no_restricted_role_holds_any_right_on_signing_material():
    for name in ("deployment_key_dir", "hmac_key_dir", "hmac_key_file"):
        for role in contract.RESTRICTED_ROLES:
            assert contract.mode_for(name, role) == contract.NO_ACCESS, (name, role)


def test_the_runtime_directories_are_expanded_per_role():
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    cells = contract.runtime_cells(layout)
    for owner in contract.RESTRICTED_ROLES:
        for role in contract.RESTRICTED_ROLES:
            entry = next(
                cell
                for cell in cells
                if cell[0] == f"runtime_dirs.{owner}" and cell[1] == role
            )
            expected = contract.READ_WRITE if role == owner else contract.NO_ACCESS
            assert entry[3] == expected, (owner, role)


# --------------------------------------------------------------------------- #
# 5. F03: the GENERATED launcher is executed, not just inspected
# --------------------------------------------------------------------------- #


def test_the_generated_launcher_supplies_every_required_parameter():
    source = _generated_launcher_source()
    assert contract.unsupplied_parameters(source) == []


def test_the_generated_launcher_calls_the_context_builder_it_claims_to():
    source = _generated_launcher_source()
    tree = ast.parse(source)
    call = contract._launcher_call(tree, "restricted_admitted_context")
    assert call is not None, "the launcher never calls restricted_admitted_context"
    supplied = {keyword.arg for keyword in call.keywords}
    required, _optional = contract.restricted_context_parameters()
    missing = sorted(set(required) - supplied)
    assert not missing, missing


def test_the_generated_launcher_never_references_the_original_key():
    source = _generated_launcher_source()
    assert contract.forbidden_in_restricted_launcher(source) == []


def test_executing_the_generated_launcher_reaches_the_real_context_builder(
    tmp_path, monkeypatch
):
    """The launcher is EXECUTED, not imported and not merely parsed.

    R4-R1's equivalent test called ``restricted_admitted_context`` directly, which cannot
    detect that the generated file fails to pass an argument it requires. Here the
    generated text is written to disk and run as a script, so a missing keyword surfaces
    exactly as it would for the restricted account: as a TypeError at the call site.

    The context builder is replaced by a recorder so the assertion is about the CALL --
    every required keyword, with the value taken from the environment -- rather than about
    attestation cryptography, which other suites already cover.
    """
    source = _generated_launcher_source()

    recorder = tmp_path / "recorded.json"
    stub = tmp_path / "stub_package"
    stub.mkdir()
    # A stand-in module tree so the launcher's imports resolve without the real worker.
    (stub / "term1_ai_worker").mkdir()
    (stub / "term1_ai_worker" / "__init__.py").write_text("")
    (stub / "term1_ai_worker" / "d4r1_educational_worker.py").write_text(
        "import json, os\n"
        "def restricted_admitted_context(**kwargs):\n"
        "    payload = {k: (str(v) if not isinstance(v, dict) else v) for k, v in kwargs.items()}\n"
        "    with open(os.environ['RECORDER'], 'w') as handle:\n"
        "        json.dump(payload, handle)\n"
        "    return {'authentication_path': 'deployment_attestation', 'running_revision': 'x'}\n"
        "class EducationalWorker:\n"
        "    def __init__(self, *a, **k):\n"
        "        self.server_address = ('127.0.0.1', 0)\n"
        "    def serve_forever(self):\n"
        "        pass\n"
    )
    (stub / "backend").mkdir()
    (stub / "backend" / "__init__.py").write_text("")
    (stub / "backend" / "app").mkdir()
    (stub / "backend" / "app" / "__init__.py").write_text("")
    (stub / "backend" / "app" / "storage").mkdir()
    (stub / "backend" / "app" / "storage" / "__init__.py").write_text("")
    (stub / "backend" / "app" / "storage" / "database.py").write_text(
        "class Database:\n    def __init__(self, url):\n        self.url = url\n"
    )
    (stub / "backend" / "app" / "term1").mkdir()
    (stub / "backend" / "app" / "term1" / "__init__.py").write_text("")
    (stub / "backend" / "app" / "term1" / "timeutil.py").write_text(
        "class Clock:\n    pass\n"
    )
    (stub / "launcher.py").write_text(source)

    token = tmp_path / "worker.token"
    token.write_text("a" * 64)
    environment = {
        "CAI_ROOT": str(stub),
        "CARDIOASSIST_DATABASE_URL": "sqlite:///x",
        "CAI_WORKER_PORT": "0",
        "CAI_DEPLOYMENT_ID": "deployment-1",
        "CAI_TOKEN_PATH": str(token),
        "CAI_ATTESTATION_PATH": str(tmp_path / "attestation.json"),
        "CAI_TRUST_ANCHOR_PATH": str(tmp_path / "anchor.json"),
        "CAI_STAGING_ROOT": str(tmp_path / "staging"),
        "CAI_STAGED_ROOT": str(tmp_path / "staging" / "staged"),
        "CAI_BUNDLE_NAME": "bundle-x",
        "CAI_DEPLOYMENT_KEY_ID": "deploy-key",
        "CAI_PRODUCER_KEY_ID": "producer-key",
        "CAI_CUSTODIAN_SID": "S-1-5-21-1-2-3-1001",
        "RECORDER": str(recorder),
        "PYTHONPATH": str(stub),
    }
    completed = subprocess.run(
        [sys.executable, str(stub / "launcher.py")],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    recorded = json.loads(recorder.read_text())
    required, _optional = contract.restricted_context_parameters()
    for name in required:
        assert name in recorded, f"the launcher never supplied {name}"
    # And the custodian SID came from the environment, not from a constant.
    assert recorded["custodian_sid"] == "S-1-5-21-1-2-3-1001"
    assert recorded["staging_root"] == str(tmp_path / "staging")


def test_the_launcher_environment_matches_what_phase_c_supplies():
    """The two ends of the environment boundary, compared."""
    source = _generated_launcher_source()
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    readiness = contract._placeholder_readiness(layout)
    readiness["database_url"] = "sqlite:///x"
    readiness["worker_port"] = "8"
    environment = contract.worker_environment(layout, readiness)
    assert contract.launcher_environment_agreement(source, environment) == []


# --------------------------------------------------------------------------- #
# 6. F04: one canonical staged root, produced once and consumed once
# --------------------------------------------------------------------------- #


def test_the_layout_derives_one_staged_root():
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    assert layout.staged_root == layout.staging_root / "worker" / "staged"
    assert layout.staged_bundle("b") == layout.staged_root / "b"
    # The bundle is NOT the staging root: this equality was the defect.
    assert layout.staged_root != layout.staging_root / "worker"


def test_phase_b_stages_where_the_contract_says():
    source = _read("phase-b-authorize.ps1")
    stage = source[source.index('"stage" {') : source.index('"readiness" {')]
    assert "$Canonical.staged_root" in stage
    # The old literal must be gone.
    assert 'Join-Path $OpsRoot "staging\\worker\\staged"' not in stage
    assert "--staging-root $StagedRoot" in stage


def test_phase_c_imports_the_staged_root_from_the_readiness_record():
    source = _read("phase-c-launch.ps1")
    worker = source[source.index('$WorkerScript = Join-Path $OpsRoot "launchers') :]
    worker = worker[: worker.index("$supervisor = Join-Path")]
    assert "$ready.staging_root" in worker
    assert "$ready.staged_root" in worker
    assert "$ready.bundle_name" in worker
    # The defect: re-deriving the root here.
    assert 'Join-Path $OpsRoot "staging\\worker")' not in worker


def test_the_readiness_record_declares_every_key_phase_c_consumes():
    source = _read("phase-b-authorize.ps1")
    readiness = source[source.index("$readiness = [ordered]@{") :]
    readiness = readiness[: readiness.index("}")]
    written = set(re.findall(r"^\s*([a-z_]+)\s*=", readiness, re.MULTILINE))
    missing = [key for key in contract.READINESS_REQUIRED_KEYS if key not in written]
    assert not missing, f"Phase B does not write: {missing}"
    # Phase C validates against the same declaration before launching.
    phase_c = _read("phase-c-launch.ps1")
    assert "--readiness" in phase_c


def test_a_readiness_record_is_validated_by_the_same_module(tmp_path):
    layout = contract.Layout(ops_root=tmp_path, repo_root=ROOT)
    record = dict(contract._placeholder_readiness(layout))
    complete = {
        **record,
        "record_kind": contract.READINESS_KIND,
        "phase": "B",
        "reviewed_commit_sha": "a" * 40,
        "reviewed_tree_sha": "b" * 40,
        "preparation_verdict": str(tmp_path / "v.json"),
        "worker_account": r".\cai-a1-stage-worker",
        "worker_sid": "S-1-5-21-1",
        "asserts_authorization": True,
        "issued_at_utc": "2026-01-01T00:00:00Z",
    }
    assert contract.readiness_gaps(complete) == []
    del complete["staged_root"]
    assert "staged_root" in contract.readiness_gaps(complete)


def test_the_worker_environment_takes_paths_from_the_record_not_the_layout():
    """The F04 rule, stated as a property: change the record, and the env changes."""
    layout = contract.Layout(ops_root=Path(r"E:\Ops"), repo_root=Path(r"E:\Repo"))
    record = dict(contract._placeholder_readiness(layout))
    record["staging_root"] = r"E:\Somewhere\Else"
    record["staged_root"] = r"E:\Somewhere\Else\staged"
    record["database_url"] = "sqlite:///x"
    record["worker_port"] = "8"
    environment = contract.worker_environment(layout, record)
    assert environment["CAI_STAGING_ROOT"] == r"E:\Somewhere\Else"
    assert environment["CAI_STAGED_ROOT"] == r"E:\Somewhere\Else\staged"


# --------------------------------------------------------------------------- #
# 7. F05: readiness belongs to the listener-owning CHILD
# --------------------------------------------------------------------------- #


SUPERVISOR, CHILD, OTHER, WORKER_SID, OTHER_SID = (
    100,
    200,
    300,
    "S-1-5-21-1",
    "S-1-5-21-9",
)


def test_a_listener_owned_by_the_supervisor_is_not_readiness():
    """The exact R4-R1 comparison, which could never succeed."""
    defects = contract.readiness_defects(
        supervisor_pid=SUPERVISOR,
        listener_pid=SUPERVISOR,
        listener_sid=WORKER_SID,
        supervisor_sid=WORKER_SID,
        worker_sid=WORKER_SID,
        child_pids=(CHILD,),
    )
    assert any("listener_is_the_supervisor" in d for d in defects)


def test_a_listener_owned_by_the_newly_launched_child_is_readiness():
    assert (
        contract.readiness_defects(
            supervisor_pid=SUPERVISOR,
            listener_pid=CHILD,
            listener_sid=WORKER_SID,
            supervisor_sid=WORKER_SID,
            worker_sid=WORKER_SID,
            child_pids=(CHILD,),
        )
        == []
    )


def test_no_listener_is_no_readiness():
    defects = contract.readiness_defects(
        supervisor_pid=SUPERVISOR,
        listener_pid=0,
        listener_sid="",
        supervisor_sid=WORKER_SID,
        worker_sid=WORKER_SID,
        child_pids=(),
    )
    assert any("no_listener" in d for d in defects)


def test_a_preexisting_listener_is_refused():
    """Somebody else's port is not this role."""
    defects = contract.readiness_defects(
        supervisor_pid=SUPERVISOR,
        listener_pid=OTHER,
        listener_sid=OTHER_SID,
        supervisor_sid=WORKER_SID,
        worker_sid=WORKER_SID,
        child_pids=(CHILD,),
    )
    assert any("not_a_child" in d for d in defects)
    assert any("listener_sid_is_not_the_worker" in d for d in defects)


def test_the_listener_sid_must_equal_the_independently_resolved_worker_sid():
    defects = contract.readiness_defects(
        supervisor_pid=SUPERVISOR,
        listener_pid=CHILD,
        listener_sid=OTHER_SID,
        supervisor_sid=WORKER_SID,
        worker_sid=WORKER_SID,
        child_pids=(CHILD,),
    )
    assert any("listener_sid_is_not_the_worker" in d for d in defects)


def test_child_replacement_stays_valid():
    """One-shot execution: the child that owns the port is replaced, repeatedly.

    Readiness is about the CURRENT child, so a later generation must pass exactly as the
    first did. A rule that pinned one PID would forbid the worker's normal operation.
    """
    for generation in (201, 202, 203):
        assert (
            contract.readiness_defects(
                supervisor_pid=SUPERVISOR,
                listener_pid=generation,
                listener_sid=WORKER_SID,
                supervisor_sid=WORKER_SID,
                worker_sid=WORKER_SID,
                child_pids=(generation,),
            )
            == []
        ), generation


def test_phase_c_no_longer_compares_readiness_to_the_supervisor_pid():
    source = _read("phase-c-launch.ps1")
    assert (
        "Wait-ForOwnedListener -Port $EducationalWorkerPort -ExpectedPid $workerRole.Pid"
        not in source
    )
    assert "--readiness-claim" in source
    # Cleanup on a refused claim, and on no listener at all.
    assert "worker_readiness_refused" in source
    assert "worker_never_listened" in source
    claim = source[source.index("--readiness-claim") : source.index("WORKER=READY")]
    assert 'Stop-RoleProcess -RoleName "worker"' in claim


def test_readiness_is_judged_by_the_contract_executable(tmp_path):
    """The CLI the phase calls, executed: wrong identity refuses, right one passes."""
    common = [
        sys.executable,
        str(PACKAGE / "deployment_contract.py"),
        "--readiness-claim",
        "--ops-root",
        str(tmp_path),
        "--repo-root",
        str(ROOT),
    ]
    ok = subprocess.run(
        common
        + [
            "--supervisor-pid",
            "100",
            "--listener-pid",
            "200",
            "--listener-sid",
            WORKER_SID,
            "--supervisor-sid",
            WORKER_SID,
            "--worker-sid",
            WORKER_SID,
            "--child-pids",
            "200",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stdout
    assert "WORKER_READINESS=PASS" in ok.stdout

    bad = subprocess.run(
        common
        + [
            "--supervisor-pid",
            "100",
            "--listener-pid",
            "100",
            "--listener-sid",
            WORKER_SID,
            "--supervisor-sid",
            WORKER_SID,
            "--worker-sid",
            WORKER_SID,
            "--child-pids",
            "200",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 4
    assert "LISTENER_DEFECT=" in bad.stdout


def test_the_credential_never_travels_on_a_command_line_or_in_an_environment():
    """F05's second half: the transport, asserted on both sides."""
    launcher = (PACKAGE / "launch_role.py").read_text(encoding="utf-8")
    # It reads stdin and refuses a terminal.
    assert "sys.stdin.readline()" in launcher
    assert "credential_must_arrive_on_stdin_not_a_terminal" in launcher
    assert "credential_missing_on_stdin" in launcher
    assert "credential_is_empty" in launcher
    # getpass is gone: it cannot prompt in a hidden, redirected process.
    assert "import getpass" not in launcher
    # No password parameter on the launcher's own command line.
    assert '"--password"' not in launcher

    phase_c = _read("phase-c-launch.ps1")
    assert "RedirectStandardInput = $true" in phase_c
    assert "Write-CredentialToProcessStdin" in phase_c
    # The value never enters the environment mapping.
    for name in ("CAI_PASSWORD", "PASSWORD", "CREDENTIAL"):
        assert name not in phase_c


def test_the_credential_helper_refuses_a_line_break_rather_than_truncating():
    helper = _read("role-credentials.ps1")
    assert "credential_contains_a_line_break" in helper
    # And the unmanaged copy is zeroed on the refusal path too.
    finally_block = helper[helper.index("function ConvertTo-OneLineCredential") :]
    finally_block = finally_block[
        : finally_block.index("function Write-CredentialToProcessStdin")
    ]
    assert "finally" in finally_block
    assert "ZeroFreeBSTR" in finally_block


# --------------------------------------------------------------------------- #
# 8. F06: the printed first command is complete and valid
# --------------------------------------------------------------------------- #


def test_owner_entry_builds_the_command_from_the_contract():
    source = _read("owner-entry.ps1")
    assert "deployment_contract.py" in source
    assert "--check-command" in source
    assert "next_command_does_not_satisfy_the_phase_contract" in source
    # The broken literals are gone.
    assert '-OpsRoot `"E:\\CAI-URC-Final-01-Ops`"' not in source


def test_owner_entry_supplies_every_mandatory_phase_a_argument():
    source = _read("owner-entry.ps1")
    block = source[source.index("$phaseAArgs = [ordered]@{") :]
    block = block[: block.index("}\n")]
    supplied = set(re.findall(r"^\s{4}([A-Za-z]+)\s*=", block, re.MULTILINE))
    mandatory = {name for name, _ in contract.PHASE_A_CONTRACT.mandatory}
    assert mandatory <= supplied, sorted(mandatory - supplied)
    missing, unknown = contract.command_gaps(contract.PHASE_A_CONTRACT, supplied)
    assert missing == []
    assert unknown == []


def test_the_check_command_cli_agrees(tmp_path):
    common = [
        sys.executable,
        str(PACKAGE / "deployment_contract.py"),
        "--check-command",
        "phase-a-prepare.ps1",
        "--ops-root",
        str(tmp_path),
        "--repo-root",
        str(ROOT),
    ]
    supplied = ",".join(name for name, _ in contract.PHASE_A_CONTRACT.mandatory)
    ok = subprocess.run(
        common + ["--supplied", supplied], capture_output=True, text=True, check=False
    )
    assert ok.returncode == 0, ok.stdout
    assert "COMMAND_CONTRACT=PASS" in ok.stdout

    partial = ",".join(name for name, _ in contract.PHASE_A_CONTRACT.mandatory[:3])
    bad = subprocess.run(
        common + ["--supplied", partial + ",OpsRoot"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 4
    assert "COMMAND_UNKNOWN_PARAMETER=OpsRoot" in bad.stdout
    assert "COMMAND_MISSING_MANDATORY=" in bad.stdout


def test_owner_entry_names_the_real_owner_paths_from_the_brief():
    """The paths the owner actually has, as defaults rather than as guesses."""
    source = _read("owner-entry.ps1")
    for path in (
        r"E:\CardioAssist-URC-R2-c9ddb3c",
        r"E:\CAI-URC-Final-01\urc.sqlite3",
        r"E:\CAI-A2-Standalone-Runtime-4d8710b54e78",
    ):
        assert path in source, path


def test_the_expected_database_hash_is_checked_not_assumed():
    source = _read("owner-entry.ps1")
    assert "EXPECTED_DATABASE_SHA256" in source
    assert "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" in source
    # A mismatch must STOP, not warn: every later step assumes that exact database.
    assert "database_hash_is_not_the_accepted_hash" in source


# --------------------------------------------------------------------------- #
# 9. Every function a phase calls must be DEFINED in a file the phase loads
# --------------------------------------------------------------------------- #


def test_phase_c_dot_sources_the_credential_library_it_calls():
    """The library was called and never loaded -- found by writing this test.

    ``Start-RoleProcess`` calls ``Read-RoleCredential`` and
    ``Write-CredentialToProcessStdin``, both of which live in ``role-credentials.ps1``. If
    the phase never dot-sources that file, the first launch fails with "not recognized".
    A reviewed function that is never loaded is indistinguishable from one that does not
    exist, and it is the same class of defect as a launcher that omits an argument.
    """
    source = _read("phase-c-launch.ps1")
    assert ". $credentialLibrary" in source
    assert 'Join-Path $PSScriptRoot "role-credentials.ps1"' in source
    # Dot-sourced BEFORE the first call site.
    load = source.index(". $credentialLibrary")
    first_call = source.index("Read-RoleCredential -Account")
    assert load < first_call


def test_every_helper_a_phase_calls_is_defined_somewhere_it_loads():
    """A general form of the check above, over phase C's own local helpers.

    The candidates are only names that look like a SCRIPT helper -- a verb-noun pair whose
    verb is one this package uses. Prose ("Listener-ready") and framework cmdlets
    (``Invoke-RestMethod``) are excluded by construction rather than by an allowlist, so
    the check does not need maintaining every time a comment is written.
    """
    phase_c = _read("phase-c-launch.ps1")
    library = _read("role-credentials.ps1")
    defined = set(re.findall(r"^function ([A-Za-z-]+)", phase_c, re.MULTILINE))
    defined |= set(re.findall(r"^function ([A-Za-z-]+)", library, re.MULTILINE))

    # The verbs this package's helpers actually use. A name outside this set is either a
    # framework cmdlet or prose, and neither is this test's business.
    local_verbs = (
        "Assert",
        "Grant",
        "Write",
        "Read",
        "Stop",
        "Start",
        "Wait",
        "Get",
        "Convert",
        "Resolve",
        "Clear",
        "Add",
        "Set",
        "New",
        "Remove",
        "Test",
        "Invoke",
    )
    candidates = {
        name
        for name in re.findall(r"(?<![\w$-])([A-Z][A-Za-z]+-[A-Z][A-Za-z]+)", phase_c)
        if name.split("-")[0] in local_verbs
    }
    # Local helpers this file defines outrank any name collision with a cmdlet.
    unresolved = sorted(name for name in candidates if name not in defined)
    # A cmdlet with a local verb still exists as a cmdlet; those are named explicitly.
    framework = {
        "Invoke-CimMethod",
        "Invoke-Expression",
        "Invoke-Command",
        "Test-Path",
        "Test-Connection",
        "Set-StrictMode",
        "Set-Content",
        "Get-Content",
        "Add-Type",
        "New-Item",
        "New-Object",
        "Remove-Item",
        "Resolve-Path",
        "Get-Item",
        "Get-ChildItem",
        "Get-FileHash",
        "Get-Random",
        "Get-Date",
        "Get-CimInstance",
        "Get-NetTCPConnection",
        "Get-LocalUser",
        "Get-LocalGroup",
        "Get-LocalGroupMember",
        "Get-Process",
        "Get-Command",
        "Start-Process",
        "Start-Sleep",
        "Stop-Process",
        "Write-Host",
        "ConvertFrom-Json",
        "ConvertTo-Json",
        "Wait-Process",
        "Read-Host",
        "Invoke-RestMethod",
        "Invoke-WebRequest",
        "Get-ItemProperty",
        "Set-ItemProperty",
    }
    unresolved = [name for name in unresolved if name not in framework]
    assert not unresolved, f"phase C calls helpers nothing defines: {unresolved}"


# --------------------------------------------------------------------------- #
# 10. Ordering: the probe runs after the resources it examines exist
# --------------------------------------------------------------------------- #


def test_the_effective_access_probe_runs_after_provisioning():
    """F01's other half: the probe must examine an object that EXISTS by then.

    Moving the probe's target from the owner's artifact to the disposable resource fixed
    the contradiction, but the probe was still positioned before any directory was
    created. It would have refused with "path missing" -- correctly -- and that refusal
    would have been recorded as a probe failure rather than as the ordering bug it was.
    """
    source = _read("phase-a-prepare.ps1")
    grants = source.index("function Grant-RoleAccess")
    probe = source.index(
        '$ProbeScript = Join-Path $PSScriptRoot "probe_worker_access.py"'
    )
    assert grants < probe, "the probe runs before the layout is provisioned"
    # And the directory it reads is created before the probe.
    created = source.index("New-Item -ItemType Directory -Path $ProbeRoot -Force")
    assert created < probe, "the probe resource is created after the probe runs"


def test_the_probe_targets_the_disposable_resource_and_the_original_key():
    """What the probe asks, exactly: read the disposable copy, not the artifact."""
    source = _read("phase-a-prepare.ps1")
    block = source[source.index("$ProbeScript = Join-Path") :]
    block = block[: block.index("if ($script:Blockers.Count -gt 0)")]
    assert '"--bundle", $ProbeRoot' in block
    assert '"--key-dir", $HmacKeyDir' in block
    # Never the owner's artifact.
    assert '"--bundle", $BundleRoot' not in block


def test_a_refused_or_skipped_probe_still_blocks_the_phase():
    """The probe remains mandatory, in its new position."""
    source = _read("phase-a-prepare.ps1")
    block = source[source.index("$ProbeScript = Join-Path") :]
    block = block[: block.index("$LayoutProbe = Join-Path")]
    assert "authority_handoff_probe_skipped" in block
    assert "authority_handoff_unproven" in block
    assert "Stop-Phase" in source
    # And the phase refuses to issue a verdict while a blocker stands.
    assert 'Stop-Phase "custody_preflight"' in source


def test_phase_a_resolves_the_layout_exactly_once():
    """Two derivations of one path is the defect; this pins the single sourcing."""
    source = _read("phase-a-prepare.ps1")
    assert source.count("--print-layout") == 1, (
        "the layout must be derived once, not re-derived later in the same script"
    )
    # The ops root is computed once and reused.
    assert source.count("$OpsRoot = Join-Path") == 1
