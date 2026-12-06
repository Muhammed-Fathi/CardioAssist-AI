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

import shutil
import subprocess as _sp

import deployment_contract as contract
import ntfs_effective_access as acl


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
    # [A-Za-z0-9]*, not [A-Za-z]+: `ExpectedDatabaseSha256` truncates to "Sha" and is
    # dropped from the set, so this assertion passed while the parameter -- the one whose
    # absence was the defect -- was not in the table at all.
    supplied = set(
        re.findall(r"^\s{4,}([A-Za-z][A-Za-z0-9]*)\s*=", block, re.MULTILINE)
    )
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
        # Phase C reads the owner back off the environment file it just created. The
        # read-back is what makes an ownership claim checkable instead of assumed.
        "Get-Acl",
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


# --------------------------------------------------------------------------- #
# F01: assignment BEFORE use, across section boundaries
# --------------------------------------------------------------------------- #
#
# R4-R2 moved the probe section after provisioning -- correctly, because the probe
# resource must exist before it is probed. But the move also carried the three layout
# assignments ($OpsRoot, $Canonical, $ProbeRoot) downstream of the sections that read
# them, at lines 764/874-894, while the assignments landed at 929-936. Under
# ``Set-StrictMode -Version Latest`` that is not a scheduling preference: reading an
# unassigned variable TERMINATES the phase, deterministically, on every Windows run.
#
# The lesson is about the shape of the test, not the fix. A "resource before probe"
# assertion passed happily while the phase could not start, because the property that
# broke is not an ordering of RESOURCES -- it is an ordering of ASSIGNMENTS. So the test
# below is an assignment-before-use analysis, and its falsifying control is a synthetic
# script with exactly the defect shape, so the test can be seen to fail on the defect it
# claims to catch.

_PS_ASSIGN = re.compile(r"(?:^|[\s;(])\$([A-Za-z_][A-Za-z0-9_]*)\s*(?:,|\+=|-=|=)")
_PS_TYPED = re.compile(r"\[[A-Za-z.\[\]]+\]\s*\$([A-Za-z_][A-Za-z0-9_]*)\s*=")
_PS_FOREACH = re.compile(r"foreach\s*\(\s*\$([A-Za-z_][A-Za-z0-9_]*)\s+in\b")
_PS_TEEVAR = re.compile(r"-Variable\s+([A-Za-z_][A-Za-z0-9_]*)")
_PS_PARAMNAME = re.compile(r"\]\s*\$([A-Za-z_][A-Za-z0-9_]*)")
_PS_READ = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_PS_PARAM_OPEN = re.compile(r"^\s*param\s*\(")

# Variables PowerShell assigns itself. A false positive here would make the test lie.
_PS_BUILTIN = frozenset(
    {
        "true",
        "false",
        "null",
        "_",
        "env",
        "error",
        "lastexitcode",
        "psitem",
        "args",
        "input",
        "pwd",
        "home",
        "host",
        "psboundparameters",
        "mypinvocation",
        "psscriptroot",
        "pscommandpath",
        "script",
        "this",
        "ofs",
        "psculture",
        "psuiculture",
        "psversiontable",
        "executioncontext",
        "sender",
        "eventargs",
        "event",
        # Set by the -match / -replace operators themselves, not by the script.
        "matches",
    }
)


def _ps_strip_block_comments(text: str) -> str:
    """Blank out ``<# ... #>`` comments, preserving line numbers.

    Documentation in this package is prose about variables -- "the ``$expectedLeaf``
    check was wrong" -- and prose is not a read.
    """
    out: list[str] = []
    in_block = False
    for line in text.splitlines():
        if in_block:
            if "#>" in line:
                in_block = False
            out.append("")
            continue
        if line.lstrip().startswith("<#"):
            if "#>" not in line:
                in_block = True
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def _ps_use_before_assignment(text: str) -> list[tuple[int, str]]:
    """Every variable READ while no assignment to it has been seen yet.

    A line-oriented analysis, not a parser: there is no PowerShell here. It is used as a
    check, and it is calibrated by the falsifying control below rather than by assertion.
    """
    lines = _ps_strip_block_comments(text).splitlines()
    assigned: set[str] = set(_PS_BUILTIN)
    findings: list[tuple[int, str]] = []
    in_param = False
    depth = 0

    for number, line in enumerate(lines, start=1):
        if in_param:
            assigned.update(n.lower() for n in _PS_PARAMNAME.findall(line))
            depth += line.count("(") - line.count(")")
            if depth <= 0:
                in_param = False
            continue
        if _PS_PARAM_OPEN.match(line):
            in_param = True
            depth = line.count("(") - line.count(")")
            assigned.update(n.lower() for n in _PS_PARAMNAME.findall(line))
            if depth <= 0:
                in_param = False
            continue

        assigned.update(n.lower() for n in _PS_ASSIGN.findall(line))
        assigned.update(n.lower() for n in _PS_TYPED.findall(line))
        assigned.update(n.lower() for n in _PS_FOREACH.findall(line))
        assigned.update(n.lower() for n in _PS_TEEVAR.findall(line))

        if line.strip().startswith("#"):
            continue
        for name in _PS_READ.findall(line):
            low = name.lower()
            if low in assigned:
                continue
            findings.append((number, name))
            assigned.add(low)
    return findings


def test_the_assignment_analyser_reports_a_deferred_assignment() -> None:
    """FALSIFYING CONTROL for the test below.

    This is the exact shape of the defect: a read in an early section, the assignment in a
    later one, and a *correct-looking* dependency order between the resources. If the
    analyser below cannot see this, the test that uses it proves nothing.
    """
    defective = """
param([string]$WorkRoot, [string]$Python, [string]$Contract)

# --- section 1: create the probe resource (reads $ProbeRoot) ---
New-Item -ItemType Directory -Path $ProbeRoot -Force | Out-Null
Write-Host "PROBE_ROOT=$ProbeRoot"

# --- section 2: describe the layout (reads $Canonical) ---
$payload = @{ staging_root = $Canonical.staging_root }

# --- section 3: resolve everything, AFTER section 1 already needed it ---
$OpsRoot = "$WorkRoot-Ops"
$Canonical = & $Python -I $Contract --print-layout
$ProbeRoot = $Canonical.probe_root
"""
    found = _ps_use_before_assignment(defective)
    names = {name for _, name in found}

    assert "ProbeRoot" in names, "the analyser missed a read before its assignment"
    assert "Canonical" in names, "the analyser missed a read before its assignment"
    assert [n for n, name in found if name == "ProbeRoot"] == [5], (
        "the first read of $ProbeRoot must be reported at its own line"
    )


def test_the_assignment_analyser_accepts_a_correctly_ordered_script() -> None:
    """The other half of the control: the analyser must not simply flag everything."""
    correct = """
param([string]$WorkRoot, [string]$Python, [string]$Contract)

# layout resolved FIRST, before any section reads it
$OpsRoot = "$WorkRoot-Ops"
$Canonical = & $Python -I $Contract --print-layout
$ProbeRoot = $Canonical.probe_root

New-Item -ItemType Directory -Path $ProbeRoot -Force | Out-Null
$payload = @{ staging_root = $Canonical.staging_root }
Write-Host "PROBE_ROOT=$ProbeRoot OPS_ROOT=$OpsRoot"
"""
    assert _ps_use_before_assignment(correct) == []


@pytest.mark.parametrize(
    "script",
    sorted(p.name for p in PACKAGE.glob("*.ps1")),
)
def test_no_deployment_script_reads_a_variable_before_assigning_it(script: str) -> None:
    """Every variable in every shipped script is assigned before its first read.

    ``Set-StrictMode -Version Latest`` turns such a read into a terminating error, so this
    property is not style: it is whether the script runs at all on the owner's machine.
    """
    found = _ps_use_before_assignment(_read(script))
    detail = ", ".join(f"line {n}: ${name}" for n, name in found)
    assert not found, f"{script} reads variables before assigning them: {detail}"


def test_phase_a_resolves_the_layout_before_it_creates_protected_resources() -> None:
    """F01's requirement, stated as the ORDER the phase actually executes.

    resolve layout -> create protected resources -> apply permissions -> construct the
    manifest -> run probes -> verdict.

    Asserted on the FIRST read of each layout variable and the FIRST creation, so that a
    later refactor cannot satisfy it by moving a duplicate call.
    """
    script = _read("phase-a-prepare.ps1")
    lines = script.splitlines()

    def first_index(predicate, description: str) -> int:
        for index, line in enumerate(lines):
            if predicate(line):
                return index
        raise AssertionError(f"phase A never does: {description}")

    layout_resolved = first_index(
        lambda line: "--print-layout" in line and not line.strip().startswith("#"),
        "resolve the layout via the contract (--print-layout)",
    )
    probe_created = first_index(
        lambda line: "New-Item" in line and "$ProbeRoot" in line,
        "create the probe resource",
    )
    # An INVOCATION, not the `function Grant-RoleAccess {` definition: the definition sits
    # above the whole section and would satisfy the ordering by accident.
    permissions = first_index(
        lambda line: re.match(r"^\s*Grant-RoleAccess\s+-Path\b", line) is not None,
        "apply role permissions (a Grant-RoleAccess call)",
    )
    # The manifest is the ordered hashtable that is actually serialised, not the prose
    # that mentions it.
    manifest = first_index(
        lambda line: (
            re.match(r"^\s*\$LayoutManifest\s*=\s*\[ordered\]@\{", line) is not None
        ),
        "construct the layout manifest",
    )
    probes = first_index(
        lambda line: (
            line.lstrip().startswith("& $BackendPython") and "$LayoutProbe" in line
        ),
        "run the layout probe",
    )
    verdict = first_index(
        lambda line: (
            re.match(
                r"^\s*\$ReportPath\s*=\s*Join-Path.*preparation-verdict\.json", line
            )
            is not None
        ),
        "write the verdict",
    )

    order = {
        "resolve layout": layout_resolved,
        "create probe resource": probe_created,
        "apply permissions": permissions,
        "construct manifest": manifest,
        "run probes": probes,
        "verdict": verdict,
    }
    positions = list(order.values())
    assert positions == sorted(positions), f"Phase A executes out of order: {order}"


# --------------------------------------------------------------------------- #
# F02: actual protected provisioning
# --------------------------------------------------------------------------- #
#
# The defect was not "an ACE was missing". It was that three separate things were treated
# as equivalent when they are not:
#
#   1. DENYING READ  !=  denying mutation. A row provisioned as `/deny <sid>:(RX)` leaves
#      every write right in place, and an evaluator that asks only "can it read?" reports
#      the row as denied while the role can replace the artifact it verifies.
#   2. ADDING an ACE  !=  REMOVING an inherited one. A role ACE on a directory under a
#      parent that grants BUILTIN\\Users Modify does not make the directory role-restricted.
#   3. "Its own runtime" != "a protected runtime", if TEMP still points at a shared dir.
#
# The tests below are about those three distinctions, plus the preservation rule: none of
# this may be achieved by rewriting a historical ACL.


def _mt_ace(ace_type: int, mask: int, sid: str, flags: int = 1):
    """An ACE for the mutation/broad-group tests.

    Named distinctly because an earlier ``_ace(mask, sid)`` already exists in this file and
    a second definition of the same name would silently win for both callers -- which is
    what happened first, and what the two TypeErrors above were.
    """
    return acl.Ace(ace_type=ace_type, flags=flags, mask=mask, sid=sid)


_ALLOW = acl.ACE_TYPE_ACCESS_ALLOWED
_DENY = acl.ACE_TYPE_ACCESS_DENIED
_WORKER = "S-1-5-21-1-2-3-1001"


def _worker_token():
    return acl.TokenView(user_sid=_WORKER, group_sids=("S-1-5-11", "S-1-1-0"))


def test_a_read_only_denial_does_not_deny_mutation() -> None:
    """FALSIFYING CONTROL: the exact defect, reproduced.

    The role is denied read and execute -- the old ``(RX)`` mask -- while an inherited
    Modify ACE still applies. The resource is unreadable to the role and completely
    rewritable by it. Any check that asks only about read calls this "denied".
    """
    aces = [
        _mt_ace(_DENY, acl.FILE_READ_DATA | acl.FILE_EXECUTE, _WORKER),
        _mt_ace(_ALLOW, acl.GENERIC_WRITE, _WORKER),
    ]
    verdict = acl.evaluate_access(aces, _worker_token())
    assert verdict.can_read is False, "the fixture must deny read, or it tests nothing"
    outcome = acl.evaluate_access_mode(verdict, contract.NO_ACCESS)
    assert not outcome.ok
    assert any("mutation" in failure for failure in outcome.failures), outcome.failures


def test_the_full_deny_mask_denies_read_and_mutation_and_permission_change() -> None:
    """The correction: one DENY carrying the whole protected-rights set."""
    aces = [_mt_ace(_DENY, 0x001F01FF, _WORKER)]
    outcome = acl.evaluate_access_mode(
        acl.evaluate_access(aces, _worker_token()), contract.NO_ACCESS
    )
    assert outcome.ok, outcome.failures

    mutation = acl.evaluate_mutation(aces, _worker_token())
    assert mutation.can_mutate is False
    assert mutation.describe() == "MUTATION_DENIED"


def test_write_dac_alone_still_permits_escaping_the_denial() -> None:
    """A denial that leaves WRITE_DAC is a denial the holder can remove.

    This is why PERMISSION_MASK is checked separately: the rights that re-establish access
    are not all "write" rights, and a mask that omits them passes a mutation-only test.
    """
    aces = [
        _mt_ace(_DENY, acl.MUTATION_MASK & ~acl.WRITE_DAC, _WORKER),
        _mt_ace(_ALLOW, acl.WRITE_DAC, _WORKER),
    ]
    outcome = acl.evaluate_access_mode(
        acl.evaluate_access(aces, _worker_token()), contract.NO_ACCESS
    )
    assert not outcome.ok
    assert any("permission_change" in failure for failure in outcome.failures)


def test_the_provisioned_deny_mask_is_the_one_the_evaluator_requires() -> None:
    """Provisioning and verification must agree on the SAME mask.

    The constant is derived in the contract and consumed by the phase script; asserting
    that the script's literal equals the contract's constant is what stops the two
    drifting apart again.
    """
    script = _read("phase-a-prepare.ps1")
    assert f"${{inherit}}({contract.DENY_ICACLS_RIGHTS})" in script, (
        "the NO_ACCESS branch must write the contract's deny mask, not a mnemonic"
    )
    # And the mnemonic that caused the defect must be gone from the denial branch.
    denial_branch = script[
        script.index('"NO_ACCESS" {') : script.index('"READ_ONLY" {')
    ]
    assert ":(RX)" not in denial_branch


def test_a_broad_group_write_allowance_invalidates_a_protected_copy() -> None:
    """FALSIFYING CONTROL for the inherited-allowance rule.

    The restricted role's own row can be perfect while an inherited ACE grants
    BUILTIN\\Users Modify. Adding the role ACE does not remove that, so the object is not
    protected -- and a check that only evaluates the role's token cannot see it.
    """
    aces = [
        _mt_ace(_DENY, 0x001F01FF, _WORKER),
        _mt_ace(_ALLOW, acl.GENERIC_WRITE, "S-1-5-32-545"),  # BUILTIN\Users
    ]
    # Note what happens for free, and why the finding is worth reporting separately: every
    # token carries EVERYONE (S-1-1-0), so an inherited BUILTIN\Users grant is visible to
    # the role's OWN evaluation as well. The role's row therefore fails too -- but a
    # verifier that only reported "role token has write" would say "$role is over-granted"
    # when the truth is "the object is world-writable", which is a different repair.
    outcome = acl.evaluate_access_mode(
        acl.evaluate_access(aces, _worker_token()), contract.NO_ACCESS
    )
    assert not outcome.ok

    findings = acl.evaluate_broad_groups(aces)
    assert [f.sid for f in findings] == ["S-1-5-32-545"], (
        "the finding must name the BROAD GROUP, which is the principal that has to be fixed"
    )
    assert findings[0].grants_mutation
    assert findings[0].describe().startswith("BROAD_GROUP_WRITE:")


def test_a_broad_group_grant_reaches_the_role_through_everyone() -> None:
    """Why an inherited allowance cannot be dismissed as "not the role's ACE".

    ``S-1-1-0`` (Everyone) is in every token by construction, so it is not possible to
    argue that a world-writable object is harmless to a restricted role. The evaluator
    models this because ``access_check`` on Windows does.
    """
    token = _worker_token()
    assert "S-1-1-0" in token.effective_sids()
    aces = [_mt_ace(_ALLOW, acl.GENERIC_WRITE, "S-1-1-0")]
    assert acl.evaluate_mutation(aces, token).can_mutate is True


def test_a_broad_group_deny_is_the_remedy_and_is_not_a_finding() -> None:
    """A DENY for a broad group is what makes the object protected; it is not a leak."""
    aces = [
        _mt_ace(_DENY, acl.GENERIC_WRITE, "S-1-5-32-545"),
        _mt_ace(_ALLOW, acl.FILE_READ_DATA, "S-1-5-32-545"),
    ]
    findings = acl.evaluate_broad_groups(aces)
    assert [f.grants_mutation for f in findings] == [False]


def test_the_verifier_reports_broad_group_writes_on_protected_copies() -> None:
    """The broad-group check must run in the verifier, on the copies, not in a comment."""
    source = (PROBES / "verify_role_layout.py").read_text(encoding="utf-8")
    assert "evaluate_broad_groups" in source
    # It must cover the objects F02 names: runtime, temp, code, staging, probe, database.
    for name in (
        "runtime_dirs",
        "role_temp_dirs",
        "code_root",
        "staging_root",
        "probe_root",
    ):
        assert f'"{name}"' in source, f"the broad-group check does not cover {name}"


def test_the_protected_copies_are_new_objects_inside_the_ops_root() -> None:
    """F02's central requirement: protect a COPY, never edit a historical ACL.

    Each of these must be beneath the ops root -- which this deployment creates and
    therefore owns -- and must not be the owner's clone or the owner's database.
    """
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/owner-clone"))
    copies = layout.all_protected_copies()
    assert copies, "the contract must name the objects it provisions as copies"

    for path in copies:
        assert path.is_relative_to(layout.ops_root), (
            f"{path} is not inside the ops root, so it cannot be a NEW protected copy"
        )
        assert path != layout.repo_root
        assert path.name != "urc.sqlite3" or path.parent == layout.deployment_db_dir

    # and the live objects are still addressable, untouched, where the owner left them
    assert layout.repo_root == Path("E:/owner-clone")
    assert layout.deployment_database != layout.repo_root


def test_the_manifest_names_the_copies_and_records_the_untouched_originals() -> None:
    """The manifest is what the verifier evaluates, so it must name the copies.

    And it must ALSO record the originals, so "we did not modify it" is evidence rather
    than an omission a reader has to infer.
    """
    script = _read("phase-a-prepare.ps1")
    manifest = script[script.index("$LayoutManifest = [ordered]@{") :]
    manifest = manifest[: manifest.index("\n$ManifestPath")]

    assert "code_root           = $SourceCheckout" in manifest
    assert "database_path       = $DeploymentDb" in manifest
    assert "sqlite_dir          = $DeploymentDbDir" in manifest
    assert "role_temp_dirs      = $RoleTempDirs" in manifest
    # The originals, recorded as inputs rather than as ACL targets.
    assert "owner_repo_root" in manifest
    assert "owner_prepared_database" in manifest


def test_no_phase_script_acl_edits_the_owner_database_or_clone() -> None:
    """The preservation rule, enforced against the code rather than promised.

    The owner's database and clone may be READ (hashed, archived) but must never be the
    target of an icacls call or a Grant-RoleAccess call.
    """
    for script_name in (
        "phase-a-prepare.ps1",
        "phase-b-authorize.ps1",
        "phase-c-launch.ps1",
        "phase-d-accept.ps1",
    ):
        for line in _read(script_name).splitlines():
            if line.strip().startswith("#"):
                continue
            acl_call = "icacls " in line or "Grant-RoleAccess -Path" in line
            if not acl_call:
                continue
            assert "$PreparedDatabase" not in line, (
                f"{script_name}: ACL applied to the owner's database: {line.strip()}"
            )
            assert "$RepoRoot" not in line, (
                f"{script_name}: ACL applied to the owner's clone: {line.strip()}"
            )


def test_the_owner_database_is_copied_before_it_is_used() -> None:
    """The deployment works on a copy, and the copy is hashed against the original."""
    script = _read("phase-a-prepare.ps1")
    assert (
        "Copy-Item -LiteralPath $PreparedDatabase -Destination $DeploymentDb" in script
    )
    assert "ORIGINAL_PREPARED_DATABASE" in script
    # The copy must never overwrite an existing deployment database: after the deployment
    # has legitimately written to it, copying over it would destroy that state.
    assert "already present; not overwritten" in script


def test_the_live_database_is_verified_pristine_at_the_approved_hash() -> None:
    """F03: pristine checks are MANDATORY, not a convenience flag."""
    contract_a = contract.PHASE_A_CONTRACT
    mandatory = dict(contract_a.mandatory)
    assert "ExpectedDatabaseSha256" in mandatory

    script = _read("phase-a-prepare.ps1")
    # It is mandatory in the real param block, not merely in the Python declaration.
    assert (
        "Mandatory = $true"
        in script[
            script.index("[string]$ExpectedDatabaseSha256") - 200 : script.index(
                "[string]$ExpectedDatabaseSha256"
            )
        ]
    )
    # And a mismatch STOPS the phase rather than warning.
    assert 'Stop-Phase "prepared_database_not_pristine"' in script


def test_the_approved_database_hash_is_the_preserved_artifact() -> None:
    """The pin in the script must be the accepted artifact's hash, not a placeholder."""
    script = _read("owner-entry.ps1")
    assert "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" in script
    assert r"E:\CAI-URC-Final-01\urc.sqlite3" in script


# --------------------------------------------------------------------------- #
# F03: owner entry — no `-c`, usable -WhatIfOnly, both SHAs, real stage switch
# --------------------------------------------------------------------------- #
#
# Four separate defects, all in the same script and all invisible to a test that greps
# for a parameter name:
#
#   (a) a multi-line Python program passed via ``-c``. Windows PowerShell 5.1 does not
#       deliver a here-string to a native executable as one argument, so the probe fails
#       for a reason unrelated to the runtime it is probing;
#   (b) ``-WhatIfOnly`` required a checkout it had deliberately not created, so "discovery
#       without a checkout" stopped on the absence of the checkout;
#   (c) the tree was read from the same ``rev-parse`` as the commit, so "both SHAs agree"
#       was one command agreeing with itself;
#   (d) ``-PreparedStageApplied`` was declared and printed in prose but never passed.

_OWNER_ENTRY = _read("owner-entry.ps1")


def _uncommented(script: str) -> str:
    return "\n".join(
        line for line in script.splitlines() if not line.strip().startswith("#")
    )


def test_owner_entry_never_passes_a_multiline_program_via_dash_c() -> None:
    """(a) The F03 defect itself: ``python -c <here-string>`` is not 5.1-compatible."""
    live = _uncommented(_OWNER_ENTRY)
    # No `-c @"` style invocation may remain.
    assert not re.search(r"-c\s+@[\"']", live), (
        "a here-string is still passed to a native executable via -c"
    )
    # Every python invocation that runs a PROGRAM must run a file.
    for match in re.finditer(r"python\.exe\"\)\s*(.*)", live):
        tail = match.group(1).strip()
        assert not tail.startswith("-c"), f"python -c still used: {tail[:60]}"


def test_the_closure_probe_writes_a_bom_free_file_and_removes_it() -> None:
    """(a) The replacement must be correct for the reason it exists.

    PowerShell 5.1's ``Set-Content -Encoding utf8`` writes a BOM, and python rejects a BOM
    at the start of a script body. So the file is written with ``UTF8Encoding($false)``.
    """
    assert "[System.IO.File]::WriteAllText(" in _OWNER_ENTRY
    assert "New-Object System.Text.UTF8Encoding($false)" in _OWNER_ENTRY
    assert "Remove-Item -LiteralPath $closureScript" in _OWNER_ENTRY


def test_what_if_only_does_not_require_a_checkout() -> None:
    """(b) Discovery must work BEFORE the checkout it declines to create.

    The contract is resolved from the script's own package first, because that is the
    only copy that is certain to exist during a dry run.
    """
    assert 'Join-Path $PSScriptRoot "deployment_contract.py"' in _OWNER_ENTRY
    # The fresh-checkout copy is preferred WHEN IT EXISTS, and only then.
    assert "if (Test-Path -LiteralPath $freshContractPath)" in _OWNER_ENTRY
    # The old unconditional stop must be gone.
    assert 'Stop-Here "deployment_contract_missing"' in _OWNER_ENTRY
    assert (
        "The reviewed checkout does not contain deployment_contract.py"
        not in _OWNER_ENTRY
    )


def test_what_if_only_still_prints_a_command_when_the_tree_is_unknown() -> None:
    """(b) Printing no command is worse than printing one that names what to confirm."""
    assert 'Fact "REVIEWED_TREE" "UNDETERMINED' in _OWNER_ENTRY
    assert '"<REVIEWED_TREE>"' in _OWNER_ENTRY
    # And it says so rather than silently emitting an empty -ApprovedTree.
    assert "will not run until you" in _OWNER_ENTRY


def test_the_two_shas_come_from_independent_sources() -> None:
    """(c) A commit compared to itself is not a revision check.

    The failure mode: read HEAD and HEAD^{tree} from one command and present the pair as
    confirmation. They must be separate reads, and the pair must be compared against
    values the script did not derive.
    """
    committed = _OWNER_ENTRY.count('"rev-parse"')
    tree = _OWNER_ENTRY.count('"rev-parse", "HEAD^{tree}"') + _OWNER_ENTRY.count(
        "HEAD^{tree}"
    )
    assert tree >= 2, "the tree must be read at least twice (create + reuse paths)"
    assert committed >= 1

    # The comparison itself: the checkout's pair against the independently supplied pair.
    assert 'Stop-Here "fresh_checkout_head_mismatch"' in _OWNER_ENTRY
    # and the tree from the checkout is reported next to the reviewed value
    assert "FRESH_CHECKOUT_TREE" in _OWNER_ENTRY
    assert "REVIEWED_TREE" in _OWNER_ENTRY


def test_prepared_stage_applied_is_actually_passed_when_established() -> None:
    """(d) Declared in the contract, printed in prose, and absent from the command.

    The switch must be supplied to Phase A only when the discovery observed a handoff --
    so it asserts a fact rather than a default.
    """
    assert 'Fact "HANDOFF_PRESENT" "FALSE"' in _OWNER_ENTRY
    assert '$phaseAOptional["PreparedStageApplied"] = $true' in _OWNER_ENTRY

    # And the switch renders as a switch. `-PreparedStageApplied "True"` binds as a
    # positional string; the switch stays false and the phase is told the opposite.
    assert "if ($allArgs[$key] -is [bool]) {" in _OWNER_ENTRY
    assert '-PreparedStageApplied \\"True\\"' not in _OWNER_ENTRY


def test_the_printed_phase_a_command_is_complete_against_the_contract() -> None:
    """The command owner-entry builds must satisfy `command_gaps` in both directions.

    This is the test that would have caught the printed `-OpsRoot`: it derives the supplied
    names from the script's own argument table and asks the contract about them.
    """
    table = _OWNER_ENTRY[
        _OWNER_ENTRY.index("$phaseAArgs = [ordered]@{") : _OWNER_ENTRY.index(
            "$phaseAOptional = [ordered]@{}"
        )
    ]
    # Four spaces of indentation, then the name. Two traps, both hit while writing this:
    #   * a long name ABUTS the '=' (no space before it), and
    #   * a name may contain DIGITS -- `ExpectedDatabaseSha256` stops a [A-Za-z]+ match
    #     at "Sha", so the very parameter whose absence is the defect was silently
    #     skipped and the test passed on a table that did not contain it.
    supplied = re.findall(r"^\s{4,}([A-Za-z][A-Za-z0-9]*)\s*=", table, re.MULTILINE)
    optional = re.findall(r'@\("([A-Za-z]+)",', _OWNER_ENTRY)
    all_supplied = supplied + optional + ["PreparedStageApplied"]

    missing, unknown = contract.command_gaps(contract.PHASE_A_CONTRACT, all_supplied)
    assert not missing, f"the printed command omits mandatory parameters: {missing}"
    assert not unknown, f"the printed command invents parameters: {unknown}"

    # The hash gate is mandatory, so it must be in the table, not merely declarable.
    assert "ExpectedDatabaseSha256" in supplied


def test_a_command_without_the_database_hash_is_refused() -> None:
    """FALSIFYING CONTROL for the gate above: the check must be able to fail."""
    supplied = [
        "RepoRoot",
        "WorkRoot",
        "PreparedDatabase",
        "ApprovedCommit",
        "ApprovedTree",
        "BackendPython",
        "OcrPython",
        "WorkerPython",
        "BundleRoot",
        "HmacKeyDir",
        "Tesseract",
    ]
    missing, _ = contract.command_gaps(contract.PHASE_A_CONTRACT, supplied)
    assert missing == ["ExpectedDatabaseSha256"]


def test_the_printed_command_lists_parameters_in_the_contract_order() -> None:
    """Positional habits aside, the ORDER is a usability guarantee.

    The owner reads this command and compares it to the record by eye. If the script
    reorders the parameters, a reader comparing two lists sees a difference that is not
    one -- and the more likely error is that a reader stops comparing.
    """
    table = _OWNER_ENTRY[
        _OWNER_ENTRY.index("$phaseAArgs = [ordered]@{") : _OWNER_ENTRY.index(
            "$phaseAOptional = [ordered]@{}"
        )
    ]
    emitted = re.findall(r"^\s{4,}([A-Za-z][A-Za-z0-9]*)\s*=", table, re.MULTILINE)
    expected = [name for name, _ in contract.PHASE_A_CONTRACT.mandatory]
    assert emitted == expected


# --------------------------------------------------------------------------- #
# R2B: protected resource CONSUMPTION closure
# --------------------------------------------------------------------------- #
#
# Four defects, all of the same kind: a resource was DESCRIBED as protected while the
# thing that consumed it was still the historical original.
#
#   1. The protected source was `git archive` output. The application and worker resolve
#      their running revision with `git rev-parse` / `git status` inside the source root,
#      so an archive makes every authorized command refuse with `revision_unavailable`.
#   2. Protected runtime DIRECTORIES were created and then the manifest named the
#      HISTORICAL interpreters, so no role ran inside the protected tree.
#   3. Phase B and Phase C each reconstructed the paths they used instead of consuming
#      the record Phase A produced.
#   4. The pristine-database hash was applied to a database that authorized activation is
#      supposed to change.
#
# The tests below are producer/consumer compatibility checks: they take what the producer
# writes and ask the consumer's own code what it would do with it.

_R2B_ENTRY = _read("owner-entry.ps1")


def test_the_protected_source_is_a_git_checkout_not_an_archive() -> None:
    """(1) `git archive` cannot be verified, and the defect is that it looks fine.

    An archive is a directory of files that LOOKS like a checkout. Nothing in a layout
    check distinguishes it; only the revision reader does, and it does so by failing.
    """
    script = _read("phase-a-prepare.ps1")
    live = _uncommented(script)
    assert "git clone" in live
    assert "--no-hardlinks" in live, (
        "a hard-linked clone shares objects with the owner's clone, so the copy's DACL "
        "does not confine the bytes it appears to confine"
    )
    assert "git archive" not in live, "git archive produces a tree with no .git"
    # Avoid the text pipeline for anything binary; the clone path uses none.
    assert "tar -x" not in live


def test_the_protected_source_identity_is_verified_with_the_consumers_commands() -> (
    None
):
    """(1) The verification must run the SAME commands the later phases run.

    `phase-a` proves the copy by invoking `git rev-parse HEAD` / `HEAD^{tree}` /
    `status --porcelain` -- the exact three calls `resolve_running_revision` and
    `_git_identity` make. Any other proof (a stored hash, a file count) would not
    establish that those readers succeed.
    """
    script = _read("phase-a-prepare.ps1")
    # R2C item 4: the three calls are now made through ``Invoke-ScopedGit``, which passes
    # ``-c safe.directory=<this repository>`` and ``GIT_OPTIONAL_LOCKS=0``. The COMMAND
    # still has to be the consumers' command -- the wrapper changes how Git is trusted,
    # not what is asked -- so the probes are asserted against the argument lists.
    for probe in ('"rev-parse", "HEAD"', '"rev-parse", "HEAD^{tree}"', '"status", "--porcelain"'):
        assert probe in script, f"the protected source is not verified with {probe}"
    assert "PROTECTED_SOURCE_HAS_GIT" in script
    # And the trust must be scoped, never global.
    assert '("safe.directory=" + $Repository)' in script
    assert "safe.directory=*" not in script.replace("``safe.directory=*``", "")
    assert "protected_source_head_mismatch" in script
    assert "protected_source_tree_mismatch" in script


def test_the_revision_readers_really_need_a_git_directory() -> None:
    """(1) FALSIFYING CONTROL: the readers must fail on an archive.

    Read the consumer's own source rather than asserting a belief about it: both readers
    shell out to `git`, and a directory without `.git` is not a repository.
    """
    activation = (
        ROOT / "term1_ai_worker" / "d4r1_educational_activation.py"
    ).read_text(encoding="utf-8")
    keys = (ROOT / "term1_ai_worker" / "d4r1_deployment_keys_cli.py").read_text(
        encoding="utf-8"
    )
    for source in (activation, keys):
        assert '"rev-parse"' in source
        assert ('"HEAD^{tree}"' in source) or ("HEAD^{tree}" in source)

    # And executed, not merely grepped: a directory with no repository refuses.
    import subprocess as sp
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        archive_like = Path(directory) / "archive"
        archive_like.mkdir()
        (archive_like / "README.md").write_text("files, but no repository")
        result = sp.run(
            [sys.executable, "-c", "import sys"],
            cwd=archive_like,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0  # the directory exists and is usable
        git_result = sp.run(
            ["git", "rev-parse", "HEAD"],
            cwd=archive_like,
            capture_output=True,
            check=False,
        )
        assert git_result.returncode != 0, (
            "an archive-like directory must not satisfy git rev-parse; if this passes the "
            "control is not testing what it claims"
        )


def test_the_protected_runtime_is_built_by_running_it() -> None:
    """(2) A created directory is not a runtime; the builder must execute the copy."""
    builder = (PROBES / "build_protected_runtime.py").read_text(encoding="utf-8")
    # The confinement decision: BOTH prefix and base_prefix are examined, because prefix
    # alone is computed from the launcher's location and passes on a broken copy.
    assert "destination_prefix_escapes" in builder
    assert "protected_runtime_executes_the_historical_base" in builder
    assert "sys.base_prefix" in builder
    # The version pin is enforced, not reported.
    assert "protected_runtime_version_mismatch" in builder
    # pyvenv.cfg's absolute home must be REWRITTEN, or the copy runs the historical base.
    assert "include-system-site-packages = false" in builder
    assert "protected_base" in builder
    # Imports are verified by importing, in the destination interpreter.
    assert "protected_runtime_missing_imports" in builder
    assert "protected_runtime_forbidden_imports" in builder
    # Both runtime shapes are handled, because the owner has both.
    assert '"standalone"' in builder and '"venv"' in builder


def test_the_manifest_names_the_protected_interpreters_not_the_historical_ones() -> (
    None
):
    """(2) THE defect: the manifest was arranged around runtimes the deployment did not own."""
    script = _read("phase-a-prepare.ps1")
    manifest = script[script.index("$LayoutManifest = [ordered]@{") :]
    manifest = manifest[: manifest.index("\n$ManifestPath")]

    assert 'backend_python      = $ProtectedPython["backend"]' in manifest
    assert 'ocr_python          = $ProtectedPython["ocr"]' in manifest
    assert 'worker_python       = $ProtectedPython["worker"]' in manifest
    # The historical paths may appear as recorded INPUTS, never as the role's interpreter.
    assert "backend_python      = $BackendPython" not in manifest
    assert "ocr_python          = $OcrPython" not in manifest
    assert "worker_python       = $WorkerPython" not in manifest
    assert "historical_backend_python" in manifest


def test_phase_a_builds_one_protected_runtime_per_role_with_the_discovered_versions() -> (
    None
):
    """(2) The pins are the ones the owner's discovery established, not re-derived."""
    script = _read("phase-a-prepare.ps1")
    assert "build_protected_runtime.py" in script
    # The owner's discovery: backend 3.11.9, OCR 3.11.9, worker 3.12.9.
    assert 'Expect = "3.11.9"' in script
    assert 'Expect = "3.12.9"' in script
    # And the copies are verified for the imports each role actually needs.
    for module in ("fastapi", "sqlalchemy", "uvicorn", "cryptography", "sklearn"):
        assert f'"{module}"' in script, (
            f"the {module} closure is not verified in the copy"
        )


def test_phase_b_consumes_the_resource_record_and_rejects_a_non_checkout() -> None:
    """(3) Phase B must adopt Phase A's record, not reconstruct from its own inputs."""
    text = _read("phase-b-authorize.ps1")
    assert "--preparation" in text
    assert "$PhaseA.protected_source" in text
    assert "protected_source_is_not_a_checkout" in text
    assert "$BackendPython = $PhaseA.backend_python" in text
    # It must actually switch to the protected source rather than keep its own root.
    assert "$RepoRoot = $ProtectedSource" in text


def test_phase_c_launches_the_recorded_resources() -> None:
    """(3) Phase C's launch values come from the record, and the parameters are checked."""
    text = _read("phase-c-launch.ps1")
    assert "$script:ProtectedSource = $readiness.protected_source" in text
    # R2C item 3: these four were assigned WITHOUT ``$script:``. PowerShell creates a
    # function-local on assignment, so the launch code kept reading the param() defaults
    # while the function printed the resolved values -- correct-looking evidence over the
    # wrong execution. The scope prefix is what makes the record authoritative.
    for name in ("BackendPython", "OcrPython", "WorkerPython"):
        assert re.search(r"\$script:" + name + r"\s*=\s*\$readiness\.", text), name
    # RepoRoot and DatabaseUrl are DERIVED from record fields rather than copied, and must
    # still be script-scoped: the derivations are what the launch code reads.
    assert "$script:RepoRoot      = $script:ProtectedSource" in text
    assert "$script:DatabaseUrl   = \"sqlite:///\" + ($script:OperationalDatabase" in text
    # A param() default must never remain the effective value.
    for name in ("RepoRoot", "BackendPython", "OcrPython", "WorkerPython", "DatabaseUrl"):
        assert re.search(r"^\s*\$" + name + r"\s*=", text, re.MULTILINE) is None, name
    assert "launch_database_is_not_the_operational_copy" in text
    assert "operational_database_is_the_preserved_source" in text
    assert "protected_source_drifted" in text


def test_the_preparation_verdict_carries_every_resource_a_later_phase_needs() -> None:
    """(3) The record is the single authority, so the contract enumerates its keys."""
    script = _read("phase-a-prepare.ps1")
    report = script[script.index("$Report = [ordered]@{") :]
    report = report[: report.index("\n$ReportPath")]
    for key in contract.PREPARATION_RESOURCE_KEYS:
        assert key in report, f"the preparation verdict does not carry {key}"


def test_a_record_missing_a_resource_is_refused() -> None:
    """(3) FALSIFYING CONTROL for the enumeration above."""
    complete = {key: "x" for key in contract.PREPARATION_RESOURCE_KEYS}
    assert contract.preparation_resource_gaps(complete) == []
    for key in contract.PREPARATION_RESOURCE_KEYS:
        partial = dict(complete)
        del partial[key]
        assert contract.preparation_resource_gaps(partial) == [key]


def test_the_readiness_record_carries_the_resources_phase_c_launches() -> None:
    """(3) Phase B -> Phase C: a key Phase C reads must be a key Phase B writes."""
    b = _read("phase-b-authorize.ps1")
    readiness = b[b.index("$readiness = [ordered]@{") :]
    readiness = readiness[: readiness.index("\n        }")]

    c = _read("phase-c-launch.ps1")
    rewritten = c[c.index("$script:ProtectedSource") :]
    rewritten = rewritten[: rewritten.index('Write-Host "LAUNCH_BACKEND_PYTHON')]

    consumed = set(re.findall(r"\$readiness\.([a-z_]+)", rewritten))
    for name in consumed:
        assert name in readiness, (
            f"Phase C reads readiness.{name}, which Phase B does not write"
        )

    # The record must also satisfy the contract's own required set.
    document = {
        "record_kind": contract.READINESS_KIND,
        "asserts_authorization": True,
    }
    for name in contract.READINESS_REQUIRED_KEYS:
        document.setdefault(name, "x")
    assert contract.readiness_gaps(document) == []


def test_the_pristine_hash_is_not_reapplied_to_an_activated_database() -> None:
    """(4) The preserved source and the operational copy are asked different questions."""
    contract_source = (PACKAGE / "deployment_contract.py").read_text(encoding="utf-8")
    assert "def _database_mode_check" in contract_source
    for mode in ("preserved", "pristine", "operational"):
        assert f'if mode == "{mode}"' in contract_source

    b = _read("phase-b-authorize.ps1")
    # The old gate compared the operational file against its pre-activation hash.
    assert "phase_a_database_drifted" not in b
    assert "--database-mode" in b and "preserved" in b

    # And the preserved-mode check is exercised, not merely present.
    import hashlib
    import tempfile as tf

    with tf.TemporaryDirectory() as directory:
        path = Path(directory) / "urc.sqlite3"
        path.write_bytes(b"the preserved database")
        approved = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        arguments = type(
            "A",
            (),
            {
                "database_mode": "preserved",
                "database_path": str(path),
                "database_sha256": approved,
            },
        )
        assert contract._database_mode_check(arguments) == 0

        arguments.database_sha256 = "0" * 64
        assert contract._database_mode_check(arguments) == 4

        # The operational question tolerates divergence, and refuses absence.
        arguments.database_mode = "operational"
        arguments.database_path = str(Path(directory) / "absent.sqlite3")
        assert contract._database_mode_check(arguments) == 4
        arguments.database_path = str(path)
        assert contract._database_mode_check(arguments) == 0


def test_the_operational_database_cannot_be_the_preserved_source() -> None:
    """(4) Resolving both to one file is the failure that would write the owner's artifact."""
    for script in ("phase-b-authorize.ps1", "phase-c-launch.ps1"):
        text = _read(script)
        assert "database_is_the_preserved_source" in text or (
            "operational_database_is_the_preserved_source" in text
        ), (
            f"{script} does not refuse an operational database that IS the preserved source"
        )


# --------------------------------------------------------------------------- #
# R2B item 2: the confinement DECISION, and the platform boundary
# --------------------------------------------------------------------------- #
#
# The security decision of this item is "does the protected interpreter execute its own
# base, or the historical one?". That is a pure function of two values the destination
# interpreter reports, so it is tested EXHAUSTIVELY here rather than by grepping for it.
#
# The copying is NOT tested here, and deliberately so. On Windows a venv's `home` names a
# self-contained installation directory, which can be copied. On a POSIX system `home` is
# `/usr/bin` and the base prefix is `/usr` -- the whole system -- so a copy cannot be made
# faithfully. The builder refuses that case instead of approximating it, and the refusal is
# itself tested below. Native execution of the copy is OWNER_LOCAL_REQUIRED.


def _make_source_venv(directory: Path) -> Path | None:
    """A throwaway venv, or None if the venv module is unavailable."""
    try:
        _sp.run(
            [sys.executable, "-m", "venv", "--without-pip", str(directory)],
            capture_output=True,
            check=True,
        )
    except (OSError, _sp.CalledProcessError):
        return None
    for name in ("Scripts/python.exe", "bin/python", "bin/python3"):
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def _builder_module():
    """The runtime builder, imported as a module so its decision can be exercised."""
    from importlib import util

    path = PROBES / "build_protected_runtime.py"
    spec = util.spec_from_file_location("build_protected_runtime", path)
    module = util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_a_correctly_built_copy_is_confined(tmp_path) -> None:
    """Both values inside the protected tree: no problem is reported."""
    destination = tmp_path / "protected"
    protected_base = destination / "_base"
    protected_base.mkdir(parents=True)
    builder = _builder_module()
    problems = builder.confinement_problems(
        prefix=str(destination),
        base_prefix=str(protected_base),
        destination=destination,
        protected_base=protected_base,
    )
    assert problems == []


def test_a_copy_that_keeps_the_historical_home_is_refused(tmp_path) -> None:
    """THE defect F02/this item names, as an executed assertion.

    The launcher was copied, so ``sys.prefix`` reports the copy and the naive check passes.
    ``pyvenv.cfg`` still names the historical installation, so ``sys.base_prefix`` is the
    historical base and every DLL, stdlib module and extension module comes from outside
    the protected tree.
    """
    destination = tmp_path / "protected"
    protected_base = destination / "_base"
    protected_base.mkdir(parents=True)
    builder = _builder_module()

    problems = builder.confinement_problems(
        prefix=str(destination),  # the launcher makes this look correct
        base_prefix="C:/Python311",  # what is actually executing
        destination=destination,
        protected_base=protected_base,
    )
    assert len(problems) == 1
    assert problems[0].startswith("protected_runtime_executes_the_historical_base")


def test_a_prefix_outside_the_destination_is_refused(tmp_path) -> None:
    """A launcher that resolves to a tree the deployment does not own."""
    destination = tmp_path / "protected"
    protected_base = destination / "_base"
    protected_base.mkdir(parents=True)
    builder = _builder_module()
    problems = builder.confinement_problems(
        prefix="C:/CardioAssist-Term1-Shell/.venv",
        base_prefix=str(protected_base),
        destination=destination,
        protected_base=protected_base,
    )
    assert any(p.startswith("destination_prefix_escapes") for p in problems)


def test_both_escapes_are_reported_together(tmp_path) -> None:
    """A wholly relocated historical environment fails both, and both are named."""
    destination = tmp_path / "protected"
    protected_base = destination / "_base"
    protected_base.mkdir(parents=True)
    builder = _builder_module()
    problems = builder.confinement_problems(
        prefix="C:/other/.venv",
        base_prefix="C:/Python311",
        destination=destination,
        protected_base=protected_base,
    )
    assert len(problems) == 2


def test_the_confinement_decision_is_not_vacuous() -> None:
    """FALSIFYING CONTROL: a check that always passes would pass all of the above.

    At least one input must produce a refusal, and the refusal count must vary with the
    input rather than being constant.
    """
    import itertools

    builder = _builder_module()
    destination = Path("/tmp/protected-example")
    protected_base = destination / "_base"

    prefixes = [str(destination), "C:/Python311", "/usr"]
    bases = [str(protected_base), "C:/Python311", "/usr"]
    counts = set()
    for prefix, base in itertools.product(prefixes, bases):
        problems = builder.confinement_problems(
            prefix=prefix,
            base_prefix=base,
            destination=destination,
            protected_base=protected_base,
        )
        counts.add(len(problems))
    assert counts == {0, 1, 2}, f"the decision is not sensitive to its inputs: {counts}"


def test_the_builder_refuses_a_base_that_cannot_be_copied(tmp_path) -> None:
    """EXECUTED: on this platform the copy is refused rather than faked.

    The refusal names the reason and does not produce a tree that merely looks confined.
    On Windows this branch is not taken, which is the point: it is a statement about the
    test environment, and the test says so rather than pretending to cover the copy.
    """
    source_python = _make_source_venv(tmp_path / "source")
    if source_python is None:
        pytest.skip("python -m venv is unavailable in this environment")

    completed = _sp.run(
        [
            sys.executable,
            "-I",
            str(PROBES / "build_protected_runtime.py"),
            "--role",
            "backend",
            "--source",
            str(source_python),
            "--destination",
            str(tmp_path / "protected"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if sys.platform == "win32":
        pytest.skip(
            "on Windows the copy is the supported path; covered by native acceptance"
        )

    assert completed.returncode != 0
    assert "posix_base_is_the_system_root" in completed.stderr
    # And nothing was left behind that could be mistaken for a protected runtime.
    assert not (tmp_path / "protected" / "protected-runtime.json").exists()


def test_the_builder_refuses_a_source_that_is_not_a_virtual_environment(
    tmp_path,
) -> None:
    """EXECUTED: a bare interpreter path is not a venv and is refused as such."""
    completed = _sp.run(
        [
            sys.executable,
            "-I",
            str(PROBES / "build_protected_runtime.py"),
            "--role",
            "backend",
            "--source",
            sys.executable,
            "--destination",
            str(tmp_path / "protected"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    # The environment running these tests IS a venv, so this may legitimately succeed up
    # to the platform boundary. What must never happen is a silent success with no record.
    if completed.returncode == 0:
        assert "PROTECTED_RUNTIME=VERIFIED" in completed.stdout
    else:
        assert "PROTECTED_RUNTIME_REFUSED=" in completed.stderr


def _make_standalone_distribution(directory: Path) -> Path | None:
    r"""A self-contained interpreter tree whose python resolves everything from itself.

    This is the shape the owner's scientific worker uses
    (``E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`` with no ``pyvenv.cfg``): the
    interpreter finds its stdlib and its base relative to its own location.

    It is assembled explicitly rather than copied from the running environment. The
    running environment is a VENV, whose ``sys.prefix`` is the venv root -- and copying
    that produces a tree whose base is still the system install, which is the defect the
    probe exists to detect, not a fixture for testing it.
    """
    import sysconfig

    stdlib = Path(sysconfig.get_paths()["stdlib"])
    if not stdlib.is_dir():
        return None

    target = directory / "dist"
    target.mkdir(parents=True, exist_ok=True)
    bin_dir = target / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    # The interpreter binary, and the shared library it loads. A standalone distribution
    # carries both; without the library the copy silently uses the system one.
    shutil.copy2(sys.executable, bin_dir / Path(sys.executable).name)
    library_dir = target / "lib"
    library_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("libpython3*.so*",):
        for candidate in (stdlib.parent).glob(f"**/{pattern}"):
            if candidate.is_file():
                shutil.copy2(candidate, library_dir / candidate.name)
                break

    # The stdlib, which is what makes the tree self-contained.
    try:
        shutil.copytree(
            stdlib,
            library_dir / stdlib.name,
            symlinks=False,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("test", "idlelib", "tkinter", "config-*"),
        )
    except (OSError, shutil.Error):
        return None

    python = bin_dir / Path(sys.executable).name
    return python if python.is_file() else None


def test_a_standalone_distribution_is_copied_and_runs_from_the_copy(tmp_path) -> None:
    """EXECUTED, faithful to the owner's worker runtime shape.

    A standalone distribution has no ``pyvenv.cfg`` and no external base, so copying it is
    the whole operation -- but "the copy runs" still has to be measured, because an
    interpreter with no local stdlib falls back to the system one and would look fine.
    """
    source_python = _make_standalone_distribution(tmp_path)
    if source_python is None:
        pytest.skip("a copyable standalone prefix is not available in this environment")

    destination = tmp_path / "protected"
    completed = _sp.run(
        [
            sys.executable,
            "-I",
            str(PROBES / "build_protected_runtime.py"),
            "--role",
            "worker",
            "--source",
            str(source_python),
            "--destination",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "PROTECTED_RUNTIME=VERIFIED" in completed.stdout

    record = json.loads(
        (destination / "protected-runtime.json").read_text(encoding="utf-8")
    )
    # BOTH values must be inside the copy. prefix alone is not evidence: it is computed
    # from the launcher's location. base_prefix is what the interpreter actually loads.
    assert Path(record["prefix"]).resolve() == destination.resolve()
    assert Path(record["base_prefix"]).resolve() == destination.resolve()
    assert record["method"].startswith("standalone distribution copied wholesale")


def test_a_standalone_copy_that_resolves_its_base_outside_is_refused(tmp_path) -> None:
    """EXECUTED FALSIFYING CONTROL for the check above.

    A copy whose stdlib is missing falls back to the system installation: prefix is the
    copy, base_prefix is elsewhere. That is exactly the state the check must reject, and
    this test builds it deliberately.
    """
    builder = _builder_module()
    destination = tmp_path / "hollow"
    (destination / "bin").mkdir(parents=True)
    shutil.copy2(sys.executable, destination / "bin" / Path(sys.executable).name)

    probe = builder._run(
        destination / "bin" / Path(sys.executable).name,
        "import sys; print(sys.prefix, sys.base_prefix)",
    )
    if probe.returncode != 0:
        pytest.skip("the copied interpreter does not run here")
    prefix, base_prefix = probe.stdout.split()
    problems = builder.confinement_problems(
        prefix=prefix,
        base_prefix=base_prefix,
        destination=destination,
        protected_base=destination,
    )
    # If the hollow copy happens to resolve everything locally the control cannot be
    # constructed on this platform; say so rather than passing vacuously.
    if Path(base_prefix).resolve() == destination.resolve():
        pytest.skip(
            "this platform's interpreter resolves its base locally even when hollow"
        )
    assert problems, "a copy resolving its base outside itself must be refused"


def test_the_builder_detects_the_two_runtime_shapes(tmp_path) -> None:
    """A venv and a standalone distribution are different things and are not conflated."""
    builder = _builder_module()

    venv_like = tmp_path / "venv"
    (venv_like / "Scripts").mkdir(parents=True)
    (venv_like / "Scripts" / "python.exe").write_text("")
    (venv_like / "pyvenv.cfg").write_text("home = C:/Python311\n")
    assert builder._source_shape(venv_like / "Scripts" / "python.exe") == "venv"

    standalone = tmp_path / "standalone"
    standalone.mkdir()
    (standalone / "python.exe").write_text("")
    assert builder._source_shape(standalone / "python.exe") == "standalone"
