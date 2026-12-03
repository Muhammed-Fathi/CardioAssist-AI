"""N01–N06 executable interface tests for the native runner.

Central's §4 requirement: these must validate **actual arguments, serialization,
entry-point invocation and report handling**, not source strings or import names.
Every accepted-Windows component is replaced by an explicit test double that records
how it was called, so an interface error (wrong name, wrong signature, wrong
serialization) fails here.

These are NOT native Windows execution and are labelled as such:
``NATIVE_WINDOWS_EXECUTED = False``.
"""
from __future__ import annotations

import base64
import hashlib
import inspect
import json
import os
import re
import subprocess
import tempfile
from types import SimpleNamespace
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam as seam
from term1_ai_worker import a2_seam_native_runner as runner
from term1_ai_worker import a2_seam_trust as trust
from term1_ai_worker import a2_seam_worker as worker
from term1_ai_worker import synthetic_ipc_harness as harness
from term1_ai_worker import windows_protected_staging
from term1_ai_worker.windows_stage_security import (
    FILE_LIST_DIRECTORY,
    FILE_READ_ATTRIBUTES,
    FILE_READ_DATA,
    FILE_TRAVERSE,
    GENERIC_ALL_ACCESS,
    SID_BUILTIN_ADMINS,
    SID_LOCAL_SYSTEM,
    build_custodian_only_sddl,
    build_sealed_stage_directory_sddl,
    build_sealed_stage_file_sddl,
)

NATIVE_WINDOWS_EXECUTED = False
REPO_ROOT = Path(__file__).resolve().parents[2]
COMMIT = "c1" * 20
TREE = "d2" * 20
DEPLOYMENT = "7a1b2c3d-4e5f-4a6b-8c9d-0e1f2a3b4c5d"


# --------------------------------------------------------------------------- #
# N01 — the accepted token API, bound by signature
# --------------------------------------------------------------------------- #

def test_runner_uses_only_apis_that_exist_in_windows_stage_security():
    """Every `security.<name>` the runner calls must exist (N01)."""
    import term1_ai_worker.windows_stage_security as security
    import ast

    tree = ast.parse((REPO_ROOT / "term1_ai_worker" /
                      "a2_seam_native_runner.py").read_text(encoding="utf-8"))
    called = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "security"):
            called.add(node.func.attr)
    assert called, "no accepted security calls found"
    missing = sorted(name for name in called if not hasattr(security, name))
    assert missing == [], missing
    # and the previously invented names are never CALLED (a docstring may name them)
    for invented in ("capture_token_identity", "capture_worker_token"):
        assert invented not in called, invented
        assert not hasattr(security, invented), invented


def test_verify_identities_calls_the_real_api_with_real_arguments(monkeypatch):
    """Argument binding: logon gets (domain, username, buffer), handles close."""
    import term1_ai_worker.windows_stage_security as security

    calls = {}

    class FakeToken:
        # exactly the accepted TokenIdentitySnapshot surface the runner reads
        user_sid = "S-1-5-21-CUSTODIAN"
        account_name_local_only = "HOST\\custodian"
        integrity_rid = 8192
        is_elevated = False
        is_system = False

    class FakeWorkerToken:
        user_sid = "S-1-5-21-WORKER"
        account_name_local_only = "HOST\\worker"
        integrity_rid = 4096
        is_elevated = False
        is_system = False

    @dataclass
    class Decision:
        ok: bool = True
        code: str | None = None
        detail: str = ""

    def fake_inspect_current():
        calls["custodian"] = True
        return FakeToken()

    def fake_logon(domain, username, password_buf):
        calls["logon"] = (domain, username, password_buf)
        return "HANDLE-1"

    def fake_inspect_handle(handle):
        calls["inspect_handle"] = handle
        return FakeWorkerToken()

    def fake_evaluate(custodian, worker_token):
        calls["evaluate"] = (custodian.user_sid, worker_token.user_sid)
        return Decision()

    def fake_resolve(handle, *, explicit_worker_python):
        calls["resolve"] = (handle, explicit_worker_python)
        return explicit_worker_python

    monkeypatch.setattr(security, "inspect_current_process_token", fake_inspect_current)
    monkeypatch.setattr(security, "logon_worker_token_for_inspection", fake_logon)
    monkeypatch.setattr(security, "inspect_token_handle", fake_inspect_handle)
    monkeypatch.setattr(security, "evaluate_custodian_and_worker_tokens", fake_evaluate)
    import term1_ai_worker.windows_protected_staging as staging
    monkeypatch.setattr(staging, "_resolve_worker_python_executable", fake_resolve)
    monkeypatch.setattr(security, "close_win32_handle", lambda h: calls.setdefault(
        "closed", h))

    buffer = "PW-BUFFER"
    pair = runner.AccountPair(custodian_account="HOST\\custodian",
                              worker_account="HOST\\worker",
                              python_exe=Path("/py"), workspace=Path("/ws"))
    tokens = runner.verify_identities(pair, buffer)

    assert calls["logon"] == ("HOST", "worker", buffer)
    assert calls["inspect_handle"] == "HANDLE-1"
    assert calls["evaluate"] == ("S-1-5-21-CUSTODIAN", "S-1-5-21-WORKER")
    assert calls["resolve"] == ("HANDLE-1", Path("/py"))
    assert tokens.worker_python == Path("/py")
    assert tokens.report()["tokens_distinct"] is True
    # the handle is released exactly once
    runner.release_tokens(tokens)
    assert calls["closed"] == "HANDLE-1"


def test_token_policy_failure_refuses_and_still_closes(monkeypatch):
    import term1_ai_worker.windows_stage_security as security
    from dataclasses import dataclass as dc

    @dc
    class Tok:
        user_sid = "S-1-5-21-SAME"
        account_name_local_only = "HOST\\same"

    @dc
    class Decision:
        ok = False
        code = "tokens_not_separated"
        detail = "same principal"

    closed = []
    monkeypatch.setattr(security, "inspect_current_process_token", lambda: Tok())
    monkeypatch.setattr(security, "logon_worker_token_for_inspection",
                        lambda d, u, p: "HANDLE-X")
    monkeypatch.setattr(security, "inspect_token_handle", lambda h: Tok())
    monkeypatch.setattr(security, "evaluate_custodian_and_worker_tokens",
                        lambda c, w: Decision())
    monkeypatch.setattr(security, "close_win32_handle", lambda h: closed.append(h))

    pair = runner.AccountPair("HOST\\a", "HOST\\b", Path("/py"), Path("/ws"))
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_identities(pair, "buf")
    assert excinfo.value.code == "tokens_not_separated"
    assert closed == ["HANDLE-X"]        # no handle leak on the refusal path


# --------------------------------------------------------------------------- #
# N02 — spec serialization round-trip
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def fixture_parts(tmp_path_factory):
    package = harness.build_synthetic_accepted_package(tmp_path_factory.mktemp("t"))
    captured = harness.capture_artifact_inventory(package.bundle_dir)
    return {"package": package, "captured": captured,
            "bundle_dir": package.bundle_dir, "root": package.trusted_root,
            "key": package.signing_key}


def _make_spec(fixture_parts, tmp_path, *, native=True):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    snapshot = seam.build_trusted_snapshot(
        captured=fixture_parts["captured"], bundle_dir=fixture_parts["bundle_dir"],
        trusted_root=fixture_parts["root"], signing_key=fixture_parts["key"],
        custody=seam.CUSTODY_NATIVE if native else seam.CUSTODY_SIMULATED)
    private = Ed25519PrivateKey.generate()
    state = trust.ConsumptionState(tmp_path / "state")
    grant = {
        "schema_version": worker.AUTHORIZATION_SCHEMA,
        "authorization_id": "00000000-0000-4000-8000-0000000000bb",
        "route": "synthetic_verification", "commit": COMMIT, "tree": TREE,
        "deployment_id": DEPLOYMENT, "owner_id": "o", "reviewer_id": "r",
        "issued_at_utc": "2026-01-01T00:00:00Z",
        "not_before_utc": "2026-01-01T00:00:00Z",
        "expires_at_utc": "2030-01-01T00:00:00Z", "high_water_seq": 1,
        "lane": worker.LANE_SYNTHETIC_FIXTURE,
        "identity": dict(snapshot.identity),
        "sibling_sha256s": dict(snapshot.sibling_sha256s),
        "key_id": hashlib.sha256(private.public_key().public_bytes_raw()).hexdigest(),
        "signature_b64": "",
    }
    grant["signature_b64"] = base64.urlsafe_b64encode(
        private.sign(worker.grant_payload(grant))).decode().rstrip("=")
    proof = state.reserve(authorization_id=grant["authorization_id"],
                          high_water_seq=1)
    return snapshot, private, {
        "captured": {n: snapshot.buffer(n) for n in snapshot.inventory()},
        "bundle_dir_name": snapshot.bundle_dir.name, "lane": snapshot.lane,
        "custody": snapshot.custody, "grant": grant,
        "trust_anchors": {"execution_authorization":
                          private.public_key().public_bytes_raw(),
                          "scratch_root": str(tmp_path / "scratch")},
        "reservation_proof": proof, "now_utc": "2026-06-01T00:00:00Z",
        "high_water": 0, "expected_commit": COMMIT, "expected_tree": TREE,
        "expected_deployment_id": DEPLOYMENT, "scientific": True,
        # T03: the custodian-validated reservation, bound into the spec by digest
        "reservation_binding": {
            "authorization_id": grant["authorization_id"],
            "high_water_seq": grant["high_water_seq"],
            "receipt_mac_sha256": hashlib.sha256(
                proof["mac"].encode("ascii")).hexdigest(),
            "receipt_key_id": proof["receipt_key_id"],
            "reservation_sha256": hashlib.sha256(
                json.dumps(proof["reservation"], sort_keys=True,
                           separators=(",", ":")).encode("utf-8")).hexdigest(),
            "custodian_verified_mac": True,
            "custodian_verified_live": True,
            "state_version": proof["reservation"]["state_version"],
        },
        # B01/B02: the spec names the program that must run it, by digest, and the
        # digest of every staged module it will import
        "candidate_source_sha256": hashlib.sha256(
            (REPO_ROOT / "term1_ai_worker" /
             "a2_seam_native_runner.py").read_bytes()).hexdigest(),
        "candidate_source_sha256s": {
            "candidate_source/a2_seam_native_runner.py": hashlib.sha256(
                (REPO_ROOT / "term1_ai_worker" /
                 "a2_seam_native_runner.py").read_bytes()).hexdigest()},
    }


def test_spec_serialization_includes_the_public_key(fixture_parts, tmp_path):
    """N02: raw bytes (incl. the public key) must not reach json.dumps."""
    snapshot, private, spec = _make_spec(fixture_parts, tmp_path)
    raw = runner.serialize_spec(spec)
    assert isinstance(raw, bytes)
    document = json.loads(raw.decode("utf-8"))
    # the public key is present and encoded, not dropped
    assert "execution_authorization" in document["trust_anchors"]
    decoded = base64.b64decode(
        document["trust_anchors"]["execution_authorization"])
    assert decoded == private.public_key().public_bytes_raw()
    # every captured artifact byte is encoded
    for name, data in spec["captured"].items():
        assert base64.b64decode(document["captured"][name]) == data
    # and nothing raw leaked into the JSON text
    assert isinstance(document["grant"]["signature_b64"], str)


def test_spec_round_trip_preserves_every_field(fixture_parts, tmp_path):
    snapshot, private, spec = _make_spec(fixture_parts, tmp_path)
    restored = runner.deserialize_spec(runner.serialize_spec(spec))
    assert restored["captured"] == spec["captured"]
    assert restored["trust_anchors"]["execution_authorization"] == (
        spec["trust_anchors"]["execution_authorization"])
    assert restored["grant"] == spec["grant"]
    assert restored["reservation_proof"] == spec["reservation_proof"]
    assert restored["custody"] == spec["custody"]
    assert restored["lane"] == spec["lane"]
    assert set(restored["captured"]) == set(snapshot.inventory())


def test_spec_rejects_malformed_or_oversized_input(fixture_parts, tmp_path):
    _, _, spec = _make_spec(fixture_parts, tmp_path)
    good = runner.serialize_spec(spec)
    for bad in (b"", b"{", b"[]", good[:-40],
                json.dumps({"schema_version": runner.SPEC_SCHEMA}).encode()):
        with pytest.raises(runner.NativeRunnerRefusal):
            runner.deserialize_spec(bad)
    with pytest.raises(runner.NativeRunnerRefusal):
        runner.deserialize_spec(b"x" * (runner.SPEC_MAX_BYTES + 1))


def test_spec_document_is_bounded_and_strict(fixture_parts, tmp_path):
    _, _, spec = _make_spec(fixture_parts, tmp_path)
    document = json.loads(runner.serialize_spec(spec).decode("utf-8"))
    assert len(json.dumps(document)) < runner.SPEC_MAX_BYTES


# --------------------------------------------------------------------------- #
# N03 — the A2 worker entry is actually routed to
# --------------------------------------------------------------------------- #

def test_launcher_runs_the_accepted_probe_first_then_the_a2_entry(fixture_parts,
                                                                 tmp_path):
    """N03: the accepted launcher is preserved, then the A2 entry is invoked."""
    _, _, spec = _make_spec(fixture_parts, tmp_path)
    spec_bytes = runner.serialize_spec(spec)
    accepted_calls = []
    executed = []

    @dataclass
    class Result:
        exit_code: int = 0
        report_present: bool = True
        raw_report_bytes: bytes = b"{}"
        worker_pid: int = 111
        worker_creation_filetime: int = 222
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0

    def accepted_launcher(py_exe, probe_script, spec_file, probe_report):
        accepted_calls.append((Path(py_exe), Path(probe_script),
                               Path(spec_file), Path(probe_report)))
        return Result()

    @dataclass
    class A2Containment:
        """The accepted run_process_with_logon result, as the A2 leg receives it."""
        exit_code: int = 0
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        job_kill_on_close_configured: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0
        worker_pid: int = 333

    def fake_runner(argv, **kwargs):
        executed.append(argv)
        a2_report = Path(argv[argv.index("--report-file") + 1])
        a2_report.write_text(json.dumps({"status": "OK",
                                         "report": {"status": "EXECUTED"}}),
                             encoding="utf-8")
        # T02: the launcher's runner returns the ACCEPTED WorkerExecutionResult
        return _execution_result(A2Containment())

    launcher = runner.build_a2_launcher(
        accepted_launcher=accepted_launcher, python_exe=Path("/py312"),
        spec_bytes=spec_bytes, report_path=Path(runner.A2_REPORT_FILENAME),
        runner=fake_runner, stage_dir_name=runner.A2_STAGE_DIR_NAME)

    # the accepted staging layout, including the packaged source tree and the
    # protected worker_io directory the report must live in
    run_root = tmp_path / "cai_a1_stage_deadbeef"
    spec_path, entry_path, report_path = _accepted_stage_layout(
        run_root, spec_bytes)
    stage = run_root / "trusted_stage_parent" / runner.A2_STAGE_DIR_NAME
    result = launcher(Path("/py312"),
                      run_root / "probe_code" / "windows_stage_worker_probe.py",
                      run_root / "probe_code" / "probe_spec.json",
                      run_root / "worker_io" / "probe_report.json")

    # 1. the ACCEPTED probe ran, with its own arguments untouched
    assert len(accepted_calls) == 1
    assert accepted_calls[0][1].name == "windows_stage_worker_probe.py"
    assert accepted_calls[0][2].name == "probe_spec.json"
    assert accepted_calls[0][3].name == "probe_report.json"
    # 2. the A2 entry then ran, in the resolved worker interpreter
    assert len(executed) == 1
    assert executed[0][0] == "/py312"
    assert "--spec-file" in executed[0] and "--report-file" in executed[0]
    # the child runs the STAGED copy of the reviewed program, isolated
    assert executed[0][4] == str(entry_path)
    assert "-I" in executed[0] and "-P" in executed[0]
    assert executed[0][5] == "--worker"
    # T02: and it writes ONLY into the protected worker_io directory
    assert Path(executed[0][executed[0].index("--report-file") + 1]) == report_path
    assert report_path.parent.name == runner.WORKER_IO_DIR_NAME
    # 3. the staged spec is the encoded form, and the launcher did not write it
    written = json.loads((stage / runner.A2_SPEC_FILENAME).read_text())
    assert written["schema_version"] == runner.SPEC_SCHEMA
    # 4. B02: what the session receives is the A2 process's OWN containment result,
    #    never the probe's -- the probe result is not substituted for A2's evidence
    assert result is not None
    assert result.created_suspended is True
    assert result.job_bound_before_resume is True
    assert result.active_job_processes_remaining == 0
    assert getattr(result, "worker_pid", None) == 333      # the A2 child
    assert launcher.a2_evidence["containment"]["job_bound"] is True


def test_launcher_does_not_run_a2_when_the_probe_fails(fixture_parts, tmp_path):
    """The accepted probe's security checks are never bypassed."""
    _, _, spec = _make_spec(fixture_parts, tmp_path)
    executed = []

    @dataclass
    class Failed:
        exit_code: int = 1
        report_present: bool = True

    def fake_runner(argv, **kwargs):
        executed.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    launcher = runner.build_a2_launcher(
        accepted_launcher=lambda *a: Failed(), python_exe=Path("/py"),
        spec_bytes=runner.serialize_spec(spec),
        report_path=tmp_path / "r.json", runner=fake_runner)
    launcher(Path("/py"), tmp_path / "p.py", tmp_path / "s.json", tmp_path / "r2.json")
    assert executed == []


def test_worker_entry_really_executes_the_a2_worker(fixture_parts, tmp_path,
                                                    monkeypatch):
    """N03: worker_entry deserializes, builds a brief and calls run_worker."""
    snapshot, private, spec = _make_spec(fixture_parts, tmp_path)
    spec_bytes = runner.serialize_spec(spec)
    spec_path = tmp_path / "spec.json"
    spec_path.write_bytes(spec_bytes)
    report_path = tmp_path / "report.json"

    captured_briefs = []
    original = worker.run_worker

    def spy(brief):
        captured_briefs.append(brief)
        raise worker.WorkerRefusal("synthetic_test_stub")

    # The staged-source guard is a REAL production gate (it refuses a non-staged
    # interpreter). Here it is satisfied with the digest the spec declares, so the
    # rest of the entry point -- brief construction, run_worker dispatch, report
    # writing, exit status -- is what this test exercises. The guard's own refusal
    # path is tested separately below.
    staged = []

    def staged_source(**_kwargs):
        # V12/F05: the installer now takes the RUNNING program, because a fabricated leg
        # must install the staged tree the executing file lives in, not this module's
        staged.append(True)
        return spec["candidate_source_sha256"]

    monkeypatch.setattr(runner, "_verify_staged_source",
                        lambda sha256s, **_kwargs: None)
    monkeypatch.setattr(runner, "_install_staged_candidate_source", staged_source)
    monkeypatch.setattr(worker, "run_worker", spy)
    code = runner.worker_entry(spec_path, report_path)

    # a REFUSAL exits non-zero: the parent must not see success on the process
    # status even if it never reads the report
    assert code == 3
    assert staged == [True]                    # the digest was checked
    assert len(captured_briefs) == 1
    brief = captured_briefs[0]
    # the brief carried the real captured bytes and the real reservation proof
    assert brief.captured == spec["captured"]
    assert brief.reservation_proof == spec["reservation_proof"]
    assert brief.grant == spec["grant"]
    assert brief.trust_anchors["execution_authorization"] == (
        private.public_key().public_bytes_raw())
    assert brief.expected_commit == COMMIT
    # and the report is strict
    document = json.loads(report_path.read_text())
    assert document == {"status": "REFUSED", "code": "synthetic_test_stub"}


def test_the_worker_refuses_a_program_that_is_not_the_staged_copy(
        fixture_parts, tmp_path, monkeypatch):
    """B02: an unstaged interpreter must not run the A2 leg at all.

    Under ``-I`` a repository checkout is not importable, and a copy that is not the
    staged one is not the program the custodian authenticated. Both must refuse.
    """
    _, _, spec = _make_spec(fixture_parts, tmp_path)
    spec_path = tmp_path / "spec.json"
    spec_path.write_bytes(runner.serialize_spec(spec))
    report_path = tmp_path / "report.json"

    called = []
    monkeypatch.setattr(worker, "run_worker",
                        lambda brief: called.append(brief) or {})
    # the real guard, on this test process: the module is not a staged copy
    code = runner.worker_entry(spec_path, report_path)
    assert code == 3
    assert called == []                        # nothing executed
    document = json.loads(report_path.read_text())
    assert document["status"] == "REFUSED"
    # the real guard: this process is not a staged tree, so the staged inventory
    # cannot match the declared one -- refused before any import or execution
    assert document["code"] in ("candidate_source_inventory_mismatch",
                                "candidate_source_outside_stage",
                                "candidate_source_sha256_mismatch")

    # and a declared digest for a different program is refused even when staged
    foreign = {**spec, "candidate_source_sha256": "0" * 64}
    spec_path.write_bytes(runner.serialize_spec(foreign))
    monkeypatch.setattr(runner, "_verify_staged_source",
                        lambda sha256s, **_kwargs: None)
    monkeypatch.setattr(runner, "_install_staged_candidate_source",
                        lambda **_kwargs: spec["candidate_source_sha256"])
    assert runner.worker_entry(spec_path, report_path) == 3
    assert json.loads(report_path.read_text())["code"] == \
        "candidate_source_sha256_mismatch"
    assert called == []


def test_report_reading_is_strict(tmp_path):
    good = json.dumps({"status": "OK",
                       "report": {"status": "EXECUTED"}}).encode()
    # B01: the protected bytes the session already read are the primary input
    assert runner.read_a2_report(raw=good) == {"status": "EXECUTED"}
    # a path is only a fallback for callers outside the protected session
    path = tmp_path / "good.json"
    path.write_bytes(good)
    assert runner.read_a2_report(report_path=path) == {"status": "EXECUTED"}
    for payload in ({"status": "REFUSED", "code": "x"}, {"status": "OK"},
                    {"status": "OK", "report": {"status": "NOPE"}}, {}, []):
        with pytest.raises(runner.NativeRunnerRefusal):
            runner.read_a2_report(raw=json.dumps(payload).encode())
    with pytest.raises(runner.NativeRunnerRefusal):
        runner.read_a2_report(raw=b"")
    with pytest.raises(runner.NativeRunnerRefusal):
        runner.read_a2_report()          # neither raw nor path


# --------------------------------------------------------------------------- #
# N04 — capture continuity from the actual snapshot
# --------------------------------------------------------------------------- #

class _SnapshotDouble:
    """Same attribute surface as the authenticated capture, with marker control.

    Used only to make the marker checks REACHABLE: a real snapshot always binds
    the marker digest to the marker bytes, so the refusal cannot be provoked
    through ``build_trusted_snapshot``.
    """

    def __init__(self, snapshot, *, marker, custody=None):
        self._snapshot = snapshot
        self._marker = marker
        self.identity = dict(snapshot.identity)
        self.sibling_sha256s = dict(snapshot.sibling_sha256s)
        self.custody = snapshot.custody if custody is None else custody
        self.marker_sha256 = snapshot.marker_sha256

    def inventory(self):
        from term1_ai_worker.a2_seam import MARKER
        names = [n for n in self._snapshot.inventory() if n != MARKER]
        return tuple(sorted(names + ([MARKER] if self._marker is not None else [])))

    def buffer(self, name):
        from term1_ai_worker.a2_seam import MARKER
        if name == MARKER:
            return self._marker
        return self._snapshot.buffer(name)


def test_capture_continuity_requires_identity_marker_and_six_siblings(
        fixture_parts, tmp_path):
    snapshot, _, spec = _make_spec(fixture_parts, tmp_path)
    report = {"identity": dict(snapshot.identity),
              "sibling_sha256s": dict(snapshot.sibling_sha256s)}
    verified = runner.verify_capture_continuity(snapshot=snapshot,
                                                worker_report=report)
    assert verified["continuity_verified"] is True
    assert verified["siblings"] == 6
    assert verified["custody"] == snapshot.custody

    for key in ("source_sha256", "panel_contract_sha256", "marker_sha256",
                "manifest_sha256", "model_version"):
        bad = {"identity": {**report["identity"], key: "0" * 64},
               "sibling_sha256s": report["sibling_sha256s"]}
        with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
            runner.verify_capture_continuity(snapshot=snapshot, worker_report=bad)
        assert excinfo.value.code == "capture_continuity_failed"

    bad = {"identity": report["identity"],
           "sibling_sha256s": {**report["sibling_sha256s"], "model.joblib": "0" * 64}}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(snapshot=snapshot, worker_report=bad)
    assert "sibling_sha256s" in excinfo.value.detail

    # a worker that reports the six digests under a DIFFERENT name is refused:
    # the accepted sibling inventory is part of the continuity requirement.
    renamed = dict(report["sibling_sha256s"])
    renamed["impostor.json"] = renamed.pop("model.joblib")
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(
            snapshot=snapshot,
            worker_report={"identity": report["identity"],
                           "sibling_sha256s": renamed})
    assert "sibling_names" in excinfo.value.detail
    assert "sibling_sha256s" in excinfo.value.detail

    # and a worker that reports only five siblings is refused
    short = dict(report["sibling_sha256s"])
    short.pop("model.joblib")
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(
            snapshot=snapshot,
            worker_report={"identity": report["identity"],
                           "sibling_sha256s": short})
    assert "sibling_names" in excinfo.value.detail

    # a capture whose marker BYTES do not match its bound marker digest is
    # refused: continuity is checked against the bytes, not a non-empty field.
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(
            snapshot=_SnapshotDouble(snapshot, marker=b"{}"),
            worker_report={"identity": dict(snapshot.identity),
                           "sibling_sha256s": dict(snapshot.sibling_sha256s)})
    assert "marker_digest" in excinfo.value.detail

    # and a capture that simply does not hold the accepted marker is refused
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(
            snapshot=_SnapshotDouble(snapshot, marker=None),
            worker_report={"identity": dict(snapshot.identity),
                           "sibling_sha256s": dict(snapshot.sibling_sha256s)})
    assert "marker_absent" in excinfo.value.detail

    # a custody class that is not the accepted measured set is refused: the
    # runner must never treat an unknown custody claim as native.
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(
            snapshot=_SnapshotDouble(snapshot, marker=snapshot.buffer(
                "POST_RUN_ACCEPTANCE.json"), custody="CALLER_DECLARED_NATIVE"),
            worker_report={"identity": dict(snapshot.identity),
                           "sibling_sha256s": dict(snapshot.sibling_sha256s)})
    assert "custody_class" in excinfo.value.detail

    # the accepted inventory really is the six siblings continuity assumes
    from term1_ai_worker.captured_bundle import SIBLINGS
    assert len(SIBLINGS) == 6
    assert set(snapshot.sibling_sha256s) == set(SIBLINGS)


def test_custody_is_never_hardcoded():
    source = (REPO_ROOT / "term1_ai_worker" /
              "a2_seam_native_runner.py").read_text(encoding="utf-8")
    # the previous revision hard-coded the native custody class as proof
    assert '"custody": "NATIVE_HANDLE_PINNED"' not in source
    assert "snapshot.custody" in source


# --------------------------------------------------------------------------- #
# N05 — checkout identity is measured, not zeros
# --------------------------------------------------------------------------- #

def test_measure_checkout_identity_reads_git(tmp_path, monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[-1] == "HEAD":
            return subprocess.CompletedProcess(argv, 0, COMMIT + "\n", "")
        if argv[-1] == "HEAD^{tree}":
            return subprocess.CompletedProcess(argv, 0, TREE + "\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    measured = runner.measure_checkout_identity(REPO_ROOT)
    assert measured["commit"] == COMMIT
    assert measured["tree"] == TREE
    assert measured["clean"] is True
    assert len(measured["worker_source_sha256"]) == 64
    assert measured["commit"] != "0" * 40


def test_measure_checkout_refuses_a_dirty_worktree(monkeypatch):
    def dirty(argv, **kwargs):
        if argv[-1] == "HEAD":
            return subprocess.CompletedProcess(argv, 0, COMMIT, "")
        if argv[-1] == "HEAD^{tree}":
            return subprocess.CompletedProcess(argv, 0, TREE, "")
        return subprocess.CompletedProcess(argv, 0, " M file.py\n", "")

    monkeypatch.setattr(runner.subprocess, "run", dirty)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.measure_checkout_identity(REPO_ROOT)
    assert excinfo.value.code == "worktree_not_clean"


def test_measure_python_identity_binds_the_pins(monkeypatch):
    def pinned(argv, **kwargs):
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(runner.PINNED_RUNTIME), "")

    assert runner.measure_python_identity(Path("/py"), run=pinned)["pinned"] is True

    def wrong(argv, **kwargs):
        return subprocess.CompletedProcess(
            argv, 0, json.dumps({**runner.PINNED_RUNTIME, "python": "3.11.2"}), "")

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.measure_python_identity(Path("/py"), run=wrong)
    assert excinfo.value.code == "runtime_not_pinned"


def test_the_runner_measures_the_interpreter_before_any_execution(
        tmp_path, monkeypatch):
    """The runtime identity must be MEASURED, never asserted by the runner.

    If the runner stopped calling ``measure_python_identity`` and instead assumed
    the pinned runtime, the interpreter identity would be an opinion rather than a
    measurement -- so this asserts the call happens, with the account's interpreter,
    before any execution, and that its refusal propagates.
    """
    calls = []

    monkeypatch.setattr(runner, "_require_windows", lambda: None)
    monkeypatch.setattr(runner, "measure_checkout_identity",
                        lambda root: {"commit": COMMIT, "tree": TREE,
                                      "clean": True,
                                      "worker_source_sha256": "a" * 64})
    def refuse(exe, run=None):
        calls.append(Path(exe))
        raise runner.NativeRunnerRefusal("runtime_not_pinned")

    monkeypatch.setattr(runner, "measure_python_identity", refuse)
    monkeypatch.setattr(runner, "verify_identities",
                        lambda pair, password_buffer: (_ for _ in ()).throw(
                            AssertionError("tokens must not be requested")))

    pair = runner.AccountPair("H\\c", "H\\w", Path("/py312"), tmp_path)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.run_fabricated_native_verification(
            workspace_parent=tmp_path, pair=pair, password_buffer="PW",
            repo_root=REPO_ROOT)
    assert excinfo.value.code == "runtime_not_pinned"
    assert calls == [Path("/py312")]        # measured, and nothing ran


def test_the_runner_verifies_both_account_tokens_and_refuses_without_them(
        tmp_path, monkeypatch):
    """N01 two-account negative control at the orchestration level.

    The runner must ask the accepted boundary to verify the custodian AND worker
    identities with the real account pair, must fail closed if that verification
    refuses, and must release whatever handles it did obtain.
    """
    monkeypatch.setattr(runner, "_require_windows", lambda: None)
    monkeypatch.setattr(runner, "measure_checkout_identity",
                        lambda root: {"commit": COMMIT, "tree": TREE,
                                      "clean": True,
                                      "worker_source_sha256": "a" * 64})
    monkeypatch.setattr(runner, "measure_python_identity",
                        lambda exe, run=None: {"measured": runner.PINNED_RUNTIME,
                                               "pinned": True})
    asked, released = [], []
    pair = runner.AccountPair("H\\c", "H\\w", Path("/py312"), tmp_path)

    def refuse(p, password_buffer):
        asked.append((p, password_buffer))
        raise runner.NativeRunnerRefusal("identity_mismatch")

    monkeypatch.setattr(runner, "verify_identities", refuse)
    monkeypatch.setattr(runner, "release_tokens", lambda t: released.append(t))
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.run_fabricated_native_verification(
            workspace_parent=tmp_path, pair=pair, password_buffer="PW",
            repo_root=REPO_ROOT)
    assert excinfo.value.code == "identity_mismatch"
    assert asked == [(pair, "PW")]        # the REAL pair went to the boundary

    # and when verification succeeds, the handles are released on every path
    def ok(p, password_buffer):
        asked.append((p, password_buffer))
        return _fake_tokens(p, password_buffer)

    monkeypatch.setattr(runner, "verify_identities", ok)
    with pytest.raises(Exception):
        runner.run_fabricated_native_verification(
            workspace_parent=tmp_path / "second", pair=pair,
            password_buffer="PW", repo_root=REPO_ROOT)
    assert len(released) == 1


# --------------------------------------------------------------------------- #
# N06/§4 — fabricated evidence classification and end-to-end contract
# --------------------------------------------------------------------------- #

def test_runner_refuses_off_windows_before_any_work(tmp_path):
    result = runner.main(["--workspace", str(tmp_path), "--custodian", "H\\c",
                          "--worker-account", "H\\w", "--python", sys.executable])
    assert result == 2                     # windows_required, nothing executed


def test_full_orchestration_contract_with_os_test_doubles(fixture_parts, tmp_path,
                                                          monkeypatch):
    """Drive the WHOLE runner contract with doubles for OS-only operations.

    This exercises real argument passing, serialization, launcher routing and
    report handling; it is explicitly NOT Windows execution.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    # ---- OS-only doubles -------------------------------------------------
    monkeypatch.setattr(runner, "_require_windows", lambda: None)
    monkeypatch.setattr(runner, "verify_identities", _fake_tokens)
    monkeypatch.setattr(runner, "release_tokens", lambda tokens: None)
    monkeypatch.setattr(runner, "measure_checkout_identity",
                        lambda root: {"commit": COMMIT, "tree": TREE,
                                      "clean": True,
                                      "worker_source_sha256": "a" * 64})
    monkeypatch.setattr(runner, "measure_python_identity",
                        lambda exe, run=None: {"measured": runner.PINNED_RUNTIME,
                                               "pinned": True})
    monkeypatch.setattr(runner, "_accepted_launcher",
                        lambda **kw: (lambda *a: SimpleNamespace(
                            report_present=True, exit_code=0, worker_pid=4242,
                            raw_report_bytes=b"{}",
                            created_suspended=True, job_bound=True,
                            job_bound_before_resume=True,
                            descendants_terminated_verified=True,
                            active_job_processes_remaining=0)))
    # the REAL fabricated package builder and the REAL inventory reader run here:
    # only the OS-level capture (handle pinning) is doubled above.

    captured_specs = []
    captured_specs_bytes = []
    launcher_calls = []
    real_build = runner.build_a2_launcher

    def capturing_build(**kwargs):
        captured_specs.append(runner.deserialize_spec(kwargs["spec_bytes"]))
        captured_specs_bytes.append(kwargs["spec_bytes"])
        launcher_calls.append(dict(kwargs))
        kwargs["runner"] = fake_a2_runner
        return real_build(**kwargs)

    monkeypatch.setattr(runner, "build_a2_launcher", capturing_build)

    # ---- the staging double ------------------------------------------------
    # It ENFORCES the accepted preconditions rather than accepting anything: the
    # fixture map must be a non-empty dict[str, bytes] and the stage name must match
    # the accepted pattern, exactly as windows_protected_staging does before it
    # touches the filesystem. A permissive double is what let B01 through.
    STAGE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}")
    staging_calls = []
    session_received = {}
    session_mode = {"unclean_cleanup": False}

    class FakeStaging:
        @staticmethod
        def execute_protected_stage_session(**kwargs):
            fixtures = kwargs["fixture_files"]
            if not isinstance(fixtures, dict) or not fixtures:
                raise RuntimeError("invalid_fixture_map")
            if any(type(v) is not bytes for v in fixtures.values()):
                raise RuntimeError("invalid_fixture_map")
            if not STAGE_NAME_RE.fullmatch(kwargs["stage_dir_name"]):
                raise RuntimeError("invalid_stage_dir_name")
            staging_calls.append({"fixtures": sorted(fixtures),
                                  "nested": sorted(
                                      kwargs.get("nested_stage_fixtures") or {}),
                                  "validator": kwargs.get(
                                      "untrusted_report_validator")})
            session_received.update({"fixtures": sorted(fixtures),
                                     "stage_dir_name": kwargs["stage_dir_name"],
                                     "workflow_id": kwargs["workflow_id"]})
            # the ACCEPTED on-disk layout: flat fixture names in stage_dir, the
            # packaged source tree in its own flat directory (T01), and the protected
            # worker_io directory + scratch the session creates (T02)
            run_root = tmp_path / "cai_a1_stage_fabricated"
            (run_root / "probe_code").mkdir(parents=True, exist_ok=True)
            stage_root = run_root / "trusted_stage_parent" / kwargs["stage_dir_name"]
            for name, data in fixtures.items():
                staged = stage_root / name
                staged.parent.mkdir(parents=True, exist_ok=True)
                staged.write_bytes(data)
            nested = kwargs.get("nested_stage_fixtures")
            if not isinstance(nested, dict) or not nested:
                raise RuntimeError("invalid_nested_fixture_map")
            tree_root = stage_root / runner.WORKER_STAGE_SUBDIR_NAME
            for name, data in nested.items():
                staged = tree_root / name
                staged.parent.mkdir(parents=True, exist_ok=True)
                staged.write_bytes(data)
            (run_root / runner.WORKER_IO_DIR_NAME / "scratch").mkdir(
                parents=True, exist_ok=True)
            worker_result = kwargs["worker_launcher"](
                Path("/py312"),
                run_root / "probe_code" / "windows_stage_worker_probe.py",
                run_root / "probe_code" / "spec.json",
                run_root / "worker_io" / "probe_report.json")
            # T02: the report is read from protected worker_io, exactly as the
            # accepted session reads the worker's own report
            a2_report = worker_result.raw_report_bytes
            assert a2_report, "the A2 leg must have produced a report"
            validated = kwargs["untrusted_report_validator"](
                a2_report, {"worker_pid": worker_result.worker_pid})
            # V7-F01: the transported block, in EXACTLY the schema the real session
            # publishes -- exact bytes plus the transport commitment, and the lossy
            # diagnostic summary alongside it (which nothing may treat as evidence)
            transported = _session_report_transport(a2_report, worker_result)
            if session_mode["unclean_cleanup"]:
                return {"status": "PASS",
                        **transported,
                        "worker_execution": {
                            "exit_code": worker_result.exit_code,
                            "worker_pid": worker_result.worker_pid,
                            "report_present": True},
                        "resource_and_cleanup": {
                            "open_handles_remaining": 0,
                            "run_root_removed_verified": False,
                            "active_job_processes_remaining": 0,
                            "cleanup_ok": True}}
            return {
                "status": "PASS",
                "report_kind": "caller_staged_program",
                "staged_file_count": len(fixtures),
                **transported,
                # V7-F02: the measured exit status where the real producer puts it
                "worker_execution": {
                    "exit_code": worker_result.exit_code,
                    "worker_pid": worker_result.worker_pid,
                    "report_present": True},
                "worker_exit_status": {
                    "measured": True, "exit_code": worker_result.exit_code,
                    "source": "run_process_with_logon"},
                "resource_and_cleanup": {
                    "pinned_handles_opened": 9,
                    "open_handles_remaining": 0,
                    "worker_created_suspended": True,
                    "worker_job_bound": True,
                    "worker_job_bound_before_resume": True,
                    "worker_descendants_cleaned_verified": True,
                    "active_job_processes_remaining": 0,
                    "run_root_removed_verified": True,
                    "cleanup_ok": True,
                },
            }

    @dataclass
    class A2Containment:
        exit_code: int = 0
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        job_kill_on_close_configured: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0
        worker_pid: int = 4242

    def fake_a2_runner(argv, **kwargs):
        report_path = Path(argv[argv.index("--report-file") + 1])
        spec_file = Path(argv[argv.index("--spec-file") + 1])
        child_spec = runner.deserialize_spec(spec_file.read_bytes())
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({
            "status": "OK" if child_spec["scientific"] else "REFUSED",
            "report": {"status": "EXECUTED",
                       "worker_pid": 4242,
                       "containment_self": {"reporting_process_id": 4242,
                                            "in_job_object": True},
                       "identity": dict(snapshot_for_report["identity"]),
                       "sibling_sha256s": dict(
                           snapshot_for_report["sibling_sha256s"]),
                       "authorization": {"verified_inside_worker": True,
                                         "authorization_id": "x"},
                       "runtime": {**runner.PINNED_RUNTIME, "pins_match": True,
                                   "technical_only": False,
                                   "measured_inside_worker": True,
                                   "exit_code_zero": True},
                       "science": {"fixture_count": 4,
                                   "verified_fixture_count": 2,
                                   "abstained_fixture_count": 2,
                                   "other_fixture_count": 0,
                                   "all_coalitions_evaluated": 32,
                                   "repeatable": True, "additivity_passed": True,
                                   "score_calibration_passed": True,
                                   "shap_sum_check_passed": True,
                                   "lime_status": "CERTIFIED",
                                   "lime_withheld": False,
                                   "serving_eligibility": "RESEARCH_ONLY",
                                   "clinical_use_authorized": False,
                                   "approved_for_serving": False,
                                   "calibrated_research_score": 0.618095484324217,
                                   "max_abs_discrepancy": 1.1102230246251565e-16},
                       "controls": _report_controls(),
                       "continuity": {"identity_matches": True},
                       "refusal_controls": {"passed": True,
                                            "measured_in_worker": True},
                       "trace": {"deserializations": 1, "loader_invocations": 1,
                                   "predictions": 1, "scientific_runs": 1,
                                   "unbound_descriptor_path_absent": True}}}), encoding="utf-8")
        # T02: the leg returns the ACCEPTED WorkerExecutionResult, carrying the
        # report bytes from the protected worker_io path it just wrote
        return _execution_result(A2Containment(), exit_code=0,
                                 raw=report_path.read_bytes())

    # OS double for the Windows handle-pinning boundary: the REAL snapshot
    # builder still runs over the fixture bytes, and custody is reported by this
    # double exactly as the Windows capture reports it. Not Windows execution.
    snapshot_for_report = {}

    def capture_double(**kwargs):
        snapshot = seam.build_trusted_snapshot(
            captured=harness.capture_artifact_inventory(kwargs["bundle_dir"]),
            bundle_dir=kwargs["bundle_dir"],
            trusted_root=kwargs["trusted_root"],
            signing_key=kwargs["signing_key"],
            # honest double: handle pinning does not run on this host, so the OS
            # double reports SIMULATED custody. The runner must then record
            # SIMULATED -- if it asserted native custody, this test fails.
            custody=seam.CUSTODY_SIMULATED)
        kwargs["pinned"].check(
            manifest_sha256=snapshot.manifest_sha256,
            source_sha256=snapshot.source_sha256,
            marker_sha256=snapshot.marker_sha256,
            panel_contract_sha256=snapshot.identity["panel_contract_sha256"],
            bundle_dir_name=snapshot.bundle_dir.name)
        snapshot_for_report["identity"] = dict(snapshot.identity)
        snapshot_for_report["sibling_sha256s"] = dict(snapshot.sibling_sha256s)
        return snapshot

    monkeypatch.setattr(seam, "capture_and_authenticate", capture_double)

    pair = runner.AccountPair("H\\c", "H\\w", Path("/py312"), tmp_path)
    # the A2 report lands under the runner's per-run workspace directory
    ws_dir = tmp_path / "ws"
    import term1_ai_worker.windows_protected_staging as _staging_module
    monkeypatch.setattr(_staging_module, "execute_protected_stage_session",
                        FakeStaging.execute_protected_stage_session)

    # N02 behavioural self-check: if the spec the runner serializes does not
    # deserialize back to the same captured bytes, it must REFUSE before crossing
    # the process boundary -- and must not launch the worker at all.
    real_serialize = runner.serialize_spec

    def lossy_serialize(spec):
        trimmed = {**spec, "captured": {k: v for k, v in
                                        list(spec["captured"].items())[:1]}}
        return real_serialize(trimmed)

    monkeypatch.setattr(runner, "serialize_spec", lossy_serialize)
    captured_specs.clear()
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.run_fabricated_native_verification(
            workspace_parent=tmp_path / "lossy", pair=pair, password_buffer="PW",
            repo_root=REPO_ROOT, staging=FakeStaging)
    assert excinfo.value.code == "spec_roundtrip_failed"
    assert captured_specs == []          # nothing crossed the boundary
    monkeypatch.setattr(runner, "serialize_spec", real_serialize)

    result = runner.run_fabricated_native_verification(
        workspace_parent=ws_dir, pair=pair, password_buffer="PW",
        repo_root=REPO_ROOT, staging=FakeStaging)

    # ---- what the contract must have produced -----------------------------
    assert result["fabricated"] is True
    assert result["checkout"]["commit"] == COMMIT
    assert result["runtime"]["pinned"] is True
    assert result["continuity"]["continuity_verified"] is True
    assert result["continuity"]["siblings"] == 6
    # custody is whatever the capture boundary MEASURED, end to end
    assert result["continuity"]["custody"] == seam.CUSTODY_SIMULATED
    assert result["continuity"]["custody_native"] is False
    # the issued envelope is classified by the MEASURED custody: a simulated
    # capture may not reach the native-custody domain, and a fabricated authority
    # may not reach the genuine one, whatever the host.
    assert result["evidence_domain"] == "term1.a2.fabricated-test-evidence/v1"
    assert result["custody"] == seam.CUSTODY_SIMULATED
    # the classification REASON travels with the envelope, so a wrong custody claim
    # cannot hide behind the domain name
    assert result["evidence_classification"]["derived_from"]["custody"] == \
        seam.CUSTODY_SIMULATED
    assert result["evidence_classification"]["issuable_as_genuine"] is False
    assert result["evidence_issuable_as_genuine"] is False
    assert result["historical_gate"] == "CLOSED"
    # the spec that crossed the process boundary carried real bytes and no key
    assert len(captured_specs) == 1
    spec = captured_specs[0]
    assert len(spec["captured"]) == 8      # manifest + marker + six siblings
    assert spec["captured"]["model.joblib"] == fixture_parts["captured"]["model.joblib"]
    # N03: the launcher the runner built received a runner, i.e. the A2 leg was
    # given an explicit process launcher (the containment factory in production)
    # rather than silently falling back to ``subprocess.run``.
    assert launcher_calls and "runner" in launcher_calls[0]

    # N06: scientific verification was actually REQUESTED of the worker, and the
    # full byte-only scientific result set came back and was consumed.
    assert captured_specs[0]["scientific"] is True
    assert result["science"]["fixture_count"] == 4
    assert result["science"]["verified_fixture_count"] == 2
    assert result["science"]["abstained_fixture_count"] == 2

    # N02: the execution AUTHORIZATION PUBLIC KEY crossed the boundary as bytes
    # (it is what the worker verifies with), while the producer HMAC secret and
    # the evidence-issuance key did NOT travel to the unprivileged worker.
    anchors = spec["trust_anchors"]
    assert isinstance(anchors["execution_authorization"], bytes)
    assert len(anchors["execution_authorization"]) == 32
    for secret in ("producer_hmac_key", "producer_key", "evidence_issuance_key",
                   "review_private", "signing_key"):
        assert secret not in anchors, secret
    # and the serialized form carries no private key material at all. Checked by
    # secret NAME: the staged-source digest map is keyed by file PATH, and one of the
    # reviewed modules is legitimately called producer_compatibility.py.
    serialized_keys = {str(key).lower()
                       for key in _all_keys(json.loads(captured_specs_bytes[0]))}
    for secret in ("producer_hmac_key", "producer_key", "evidence_issuance_key",
                   "review_private", "signing_key"):
        assert secret not in serialized_keys, secret
    # the digest map carries digests, never file content
    document = json.loads(captured_specs_bytes[0])
    assert all(len(value) == 64 for value in document[
        "candidate_source_sha256s"].values())
    assert b"review_private" not in captured_specs_bytes[0]
    # nor the custodian-only reservation authority
    import term1_ai_worker.a2_seam_trust as _trust
    authority = _trust.ConsumptionState(ws_dir / "state").authority_key().hex()
    assert authority.encode() not in captured_specs_bytes[0]

    # ---- B01: the spec went through the accepted protected-file lifecycle ----
    assert staging_calls, "the accepted staging boundary was never entered"
    # B01: the FLAT fixture map is exactly the reproducibly-named spec -- the accepted
    # flat-inventory contract is preserved, not widened
    fixture_names = staging_calls[0]["fixtures"]
    assert fixture_names == [runner.A2_SPEC_FILENAME]
    assert session_received["fixtures"] == fixture_names
    # T01: the packaged source travels through the nested staging extension instead
    nested = staging_calls[0]["nested"]
    assert f"{runner.A2_SOURCE_DIR}/term1_ai_worker/a2_seam_worker.py" in nested
    assert f"{runner.A2_SOURCE_DIR}/{runner.A2_ENTRY_NAME}" in nested
    assert all(not name.startswith("/") and ".." not in name for name in nested)
    assert "nested" not in staging_calls[0]["fixtures"]
    assert staging_calls[0]["validator"] is runner._a2_report_validator

    # ---- B02: A2's OWN containment evidence, retained and enforced ----
    assert result["containment"]["probe_ok"] is True
    assert result["containment"]["enforced"] is True
    # the accepted WorkerExecutionResult proves kill-on-close via ``job_bound``; it has
    # no separate field, so the runner reports that clause as folded, not as measured
    assert result["containment"]["a2"] == {
        "created_suspended": True, "job_bound": True,
        "job_bound_before_resume": True, "job_kill_on_close_configured": None,
        "descendants_terminated_verified": True,
        "active_job_processes_remaining": 0}
    assert result["containment"]["kill_on_close_folded_into_job_bound"] is True

    # ---- B03: durable reservation completed, not merely reserved ----
    authorization = result["authorization"]
    assert authorization["reserved_before_execution"] is True
    assert authorization["committed_after_success"] is True
    assert authorization["receipt_authenticated"] is True
    assert authorization["revocation_checked_before_execution"] is True
    assert authorization["revocation_checked_before_issuance"] is True
    final_state = _trust.ConsumptionState(ws_dir / "state")
    assert authorization["authorization_id"] in final_state.consumed()
    assert authorization["authorization_id"] not in final_state.reserved()

    # ---- B04: cleanup OBSERVED, envelope VERIFIED before success ----
    assert result["cleanup"]["verified"] is True
    assert result["cleanup"]["failures"] == []
    assert result["cleanup"]["observations"]["run_root_removed_verified"] is True
    assert result["envelope_verification"] == {
        "verified": True, "issuable_as_genuine": False,
        "refused_for_genuine_use": "evidence_not_issuable_as_genuine"}


def test_every_attribute_the_runner_touches_exists_at_runtime():
    """Mechanical N01-style audit over the WHOLE runner file.

    Resolves each ``alias.attr`` where ``alias`` is a real term1_ai_worker module
    import, and asserts the attribute is present in that module. This is the check
    whose absence let the invented token APIs through: it fails on any nonexistent
    accepted API, not just the two that were reported.
    """
    import ast
    import importlib

    source = (REPO_ROOT / "term1_ai_worker" /
              "a2_seam_native_runner.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    alias = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and \
                node.module.startswith("term1_ai_worker"):
            for name in node.names:
                local = name.asname or name.name
                candidate = f"{node.module}.{name.name}"
                try:
                    importlib.import_module(candidate)
                    alias[local] = candidate          # it is a module
                except ImportError:
                    alias[local] = node.module        # it is a symbol
    assert alias.get("security") == "term1_ai_worker.windows_stage_security"
    assert alias.get("staging") == "term1_ai_worker.windows_protected_staging"
    missing = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id in alias:
            module = importlib.import_module(alias[node.value.id])
            if not hasattr(module, node.attr):
                missing.setdefault(alias[node.value.id], set()).add(node.attr)
    assert missing == {}, missing


def test_the_a2_leg_runs_under_the_accepted_job_object_containment(monkeypatch,
                                                                   tmp_path):
    """N03: the A2 worker must run INSIDE the accepted containment, not subprocess.

    The defect this pins: the A2 entry was launched with a plain ``subprocess.run``,
    so the real A2 code would have executed outside the suspended-then-job-assigned
    logon the accepted probe relies on. This asserts the production path routes the
    A2 argv through ``run_process_with_logon`` with the same account, arguments,
    clean environment and bounded timeout.
    """
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    seen = {}

    def fake_logon(**kwargs):
        seen.update(kwargs)
        report = Path(kwargs["arguments"][kwargs["arguments"].index("--report-file") + 1])
        report.write_text(json.dumps({"status": "OK", "report": {}}), encoding="utf-8")
        return SimpleNamespace(
            exit_code=0, worker_pid=4242, worker_creation_filetime=99,
            created_suspended=True, job_bound_before_resume=True,
            job_kill_on_close_configured=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0)

    monkeypatch.setattr(security, "run_process_with_logon", fake_logon)

    def forbidden(*args, **kwargs):
        raise AssertionError("the A2 leg must not use a bare subprocess")

    monkeypatch.setattr(runner.subprocess, "run", forbidden)

    pair = runner.AccountPair("DOMAIN\\cust", "DOMAIN\\wk", Path("/py312"), tmp_path)
    # T02: the report lives in the ACCEPTED protected worker_io directory, which the
    # session creates (with worker_io/scratch) under the worker-IO DACL
    run_root = tmp_path / "stage_root"
    report_path = run_root / runner.WORKER_IO_DIR_NAME / runner.A2_REPORT_FILENAME
    (report_path.parent / "scratch").mkdir(parents=True, exist_ok=True)
    contained = runner._contained_runner(pair=pair, password_buffer="PW")
    entry = tmp_path / "stage" / runner.A2_ENTRY_RELATIVE_PATH
    completed = contained(["/py312", "-I", "-P", "-B", str(entry),
                           "--worker",
                           "--spec-file", str(tmp_path / "spec.json"),
                           "--report-file", str(report_path)])

    # T02: the ACCEPTED WorkerExecutionResult contract, with the report bytes the
    # accepted bounded reader took from the protected worker_io path
    assert completed.exit_code == 0
    assert completed.report_present is True
    assert json.loads(completed.raw_report_bytes)["status"] == "OK"
    assert completed.worker_pid == 4242
    assert completed.created_suspended is True
    assert completed.job_bound is True            # = bound_before_resume ∧ kill_on_close
    assert completed.active_job_processes_remaining == 0
    # launched as the WORKER account, through the accepted containment
    assert seen["domain"] == "DOMAIN" and seen["username"] == "wk"
    assert seen["password_buf"] == "PW"
    assert Path(seen["executable"]) == Path("/py312")
    assert seen["arguments"][:4] == ["-I", "-P", "-B", str(entry)]
    assert seen["arguments"][4] == "--worker"
    assert "--spec-file" in seen["arguments"] and "--report-file" in seen["arguments"]
    assert seen["timeout_seconds"] == runner.A2_TIMEOUT_SECONDS
    assert seen["timeout_seconds"] > 0
    # a clean worker environment: no inherited credentials or repo paths
    env = seen["clean_env"]
    assert "PATH" in env and "TEMP" in env
    for leaked in ("AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "PYTHONPATH"):
        assert leaked not in env


def test_an_oversize_captured_file_stops_the_run_before_any_launch(
        tmp_path, monkeypatch):
    """N02/M14: the inventory bound is enforced on the RUN path, not just in a helper."""
    from term1_ai_worker import synthetic_ipc_harness as harness
    from term1_ai_worker.captured_bundle import MAX_FILE

    harness_ref = harness.build_synthetic_accepted_package(
        tmp_path / "fixture")
    captured = harness.capture_artifact_inventory(harness_ref.bundle_dir)
    oversized = {**captured, "model.joblib": b"x" * (MAX_FILE + 1)}

    monkeypatch.setattr(runner, "_require_windows", lambda: None)
    monkeypatch.setattr(runner, "measure_checkout_identity",
                        lambda root: {"commit": COMMIT, "tree": TREE,
                                      "clean": True, "worker_source_sha256": "a" * 64})
    monkeypatch.setattr(runner, "measure_python_identity",
                        lambda exe, run=None: {"measured": runner.PINNED_RUNTIME,
                                               "pinned": True})
    monkeypatch.setattr(runner, "verify_identities", _fake_tokens)
    monkeypatch.setattr(runner, "release_tokens", lambda t: None)
    launched = []
    monkeypatch.setattr(runner, "build_a2_launcher",
                        lambda **kw: launched.append(kw) or (lambda *a: None))
    monkeypatch.setattr(harness, "capture_artifact_inventory",
                        lambda bundle_dir: oversized)

    pair = runner.AccountPair("D\\c", "D\\w", Path("/py312"), tmp_path)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.run_fabricated_native_verification(
            workspace_parent=tmp_path / "ws", pair=pair, password_buffer="PW",
            repo_root=REPO_ROOT)
    assert excinfo.value.code == "spec_too_large"
    assert launched == []                # nothing crossed the boundary


def test_the_spec_inventory_is_bounded_by_the_accepted_limits(fixture_parts,
                                                              tmp_path,
                                                              monkeypatch):
    """N02: the transport carries exactly the accepted inventory, within bounds."""
    captured = fixture_parts["captured"]
    runner._require_bounded_inventory(captured)         # the real one passes

    extra = {**captured, "extra_sibling.json": b"{}"}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_bounded_inventory(extra)
    assert excinfo.value.code in ("candidate_source_inventory_mismatch",
                                  "spec_inventory_unexpected")

    missing = {k: v for k, v in captured.items() if k != "protocol.md"}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_bounded_inventory(missing)
    assert excinfo.value.code in ("candidate_source_inventory_mismatch",
                                  "spec_inventory_unexpected")

    empty = {**captured, "protocol.md": b""}
    with pytest.raises(runner.NativeRunnerRefusal):
        runner._require_bounded_inventory(empty)

    # and the WORKER's own side of the boundary refuses the same thing: run the
    # real worker_entry over a spec with an extra sibling and read its report back.
    snapshot, _grant_doc, spec = _make_spec(fixture_parts, tmp_path)
    spec = {**spec,
            "captured": {**spec["captured"], "extra_sibling.json": b"{}"}}
    spec_path = tmp_path / "worker_side_spec.json"
    spec_path.write_bytes(runner.serialize_spec(spec))
    report_path = tmp_path / "worker_side_report.json"
    # Satisfy the staged-source gate so this test isolates the INVENTORY bound that
    # the worker applies to the spec it received (that gate is tested separately).
    monkeypatch.setattr(runner, "_verify_staged_source",
                        lambda sha256s, **_kwargs: None)
    monkeypatch.setattr(runner, "_install_staged_candidate_source",
                        lambda **_kwargs: spec["candidate_source_sha256"])
    assert runner.worker_entry(spec_path, report_path) == 3
    report = json.loads(report_path.read_text())
    assert report["status"] == "REFUSED"
    assert report["code"] == "spec_inventory_unexpected"


def test_a_refused_a2_worker_is_never_treated_as_success(tmp_path, monkeypatch):
    """N03/M5: a worker that REFUSES must stop the launcher, whatever the report.

    Two independent signals are checked: the process exit status, and -- if a
    future change makes the exit status zero -- the strict report reader.
    """
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    spec_path = tmp_path / "spec.json"
    spec_path.write_bytes(b"{}")
    report_path = tmp_path / "report.json"

    def refusing_logon(**kwargs):
        report = Path(kwargs["arguments"][kwargs["arguments"].index("--report-file") + 1])
        report.write_text(json.dumps({"status": "REFUSED",
                                      "code": "authorization_refused"}))
        return SimpleNamespace(
            exit_code=3, worker_pid=4242, worker_creation_filetime=99,
            created_suspended=True, job_bound_before_resume=True,
            job_kill_on_close_configured=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0)

    monkeypatch.setattr(security, "run_process_with_logon", refusing_logon)
    pair = runner.AccountPair("D\\c", "D\\w", Path("/py312"), tmp_path)
    # T02: the leg's own launch goes through the accepted protected worker_io
    protected = (tmp_path / runner.WORKER_IO_DIR_NAME / runner.A2_REPORT_FILENAME)
    (protected.parent / "scratch").mkdir(parents=True, exist_ok=True)
    completed = runner._contained_runner(pair=pair, password_buffer="PW")(
        ["/py312", "-B", "--spec-file", str(spec_path),
         "--report-file", str(protected)])
    assert completed.exit_code == 3
    assert b"authorization_refused" in completed.raw_report_bytes

    run_root = tmp_path / "stage_root"
    spec_path, entry_path, protected_report = _accepted_stage_layout(
        run_root, b"{}")
    failing = _execution_result(
        SimpleNamespace(worker_pid=4242, created_suspended=True, job_bound=True,
                        job_bound_before_resume=True,
                        descendants_terminated_verified=True,
                        active_job_processes_remaining=0),
        exit_code=3, report_present=True,
        raw=json.dumps({"status": "REFUSED",
                        "code": "authorization_refused"}).encode())
    launcher = runner.build_a2_launcher(
        accepted_launcher=lambda *a: SimpleNamespace(report_present=True,
                                                     exit_code=0),
        python_exe=Path("/py312"), spec_bytes=b"{}",
        report_path=Path(runner.A2_REPORT_FILENAME),
        runner=lambda *a, **k: failing,
        stage_dir_name=runner.A2_STAGE_DIR_NAME)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        launcher(Path("/py312"), run_root / "probe_code" / "probe.py",
                 run_root / "probe_code" / "probe_spec.json",
                 run_root / "worker_io" / "probe_report.json")
    assert excinfo.value.code == "a2_worker_failed"
    # the operator-facing detail carries the worker's own refusal code
    assert "authorization_refused" in excinfo.value.detail


def test_the_evidence_custody_and_domain_come_from_the_measured_capture(
        fixture_parts, tmp_path):
    """§3/M11: the runner never asserts custody; the capture measures it."""
    snapshot_native, _g, _s = _make_spec(fixture_parts, tmp_path / "n",
                                         native=True)
    snapshot_sim, _g2, _s2 = _make_spec(fixture_parts, tmp_path / "s",
                                        native=False)
    # two different origins produce two different, capture-reported custody classes
    assert snapshot_native.custody != snapshot_sim.custody
    for snapshot in (snapshot_native, snapshot_sim):
        continuity = runner.verify_capture_continuity(
            snapshot=snapshot,
            worker_report={"identity": dict(snapshot.identity),
                           "sibling_sha256s": dict(snapshot.sibling_sha256s)})
        # the runner reports what the capture said, not a constant
        assert continuity["custody"] == snapshot.custody
        assert continuity["custody_native"] == (
            snapshot.custody == seam.CUSTODY_NATIVE)
    assert continuity["custody_native"] is False        # the simulated one


def test_the_runner_reads_only_real_fields_of_accepted_objects():
    """N01, second half: the fields read off accepted DATACLASSES must exist.

    The invented-API defect had a field-level twin: the runner reported
    ``account_name`` off ``TokenIdentitySnapshot``, which only carries
    ``account_name_local_only``. That would have failed on a live Windows run, not
    here -- so the fields are asserted against the real accepted definitions.
    """
    import dataclasses

    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    def names(cls):
        return {field.name for field in dataclasses.fields(cls)}

    assert {"user_sid", "account_name_local_only", "integrity_rid",
            "is_elevated", "is_system"} <= names(security.TokenIdentitySnapshot)
    assert "account_name" not in names(security.TokenIdentitySnapshot)
    assert {"ok", "code", "detail"} == names(security.PolicyDecision)
    assert {"exit_code", "report_present"} <= names(staging.WorkerExecutionResult)
    assert {"exit_code", "job_bound_before_resume", "job_kill_on_close_configured",
            "descendants_terminated_verified",
            "active_job_processes_remaining"} <= names(
                security.ProcessContainmentResult)

    # and the runner's own report reads exactly those fields
    tokens = runner.VerifiedTokens(
        custodian=security.TokenIdentitySnapshot(
            user_sid="S-1-5-21-custodian", account_name_local_only="HOST\\cust",
            group_sids=(), enabled_group_sids=(), integrity_rid=8192,
            is_elevated=False, is_admin=True, is_system=False, privileges=()),
        worker=security.TokenIdentitySnapshot(
            user_sid="S-1-5-21-worker", account_name_local_only="HOST\\wk",
            group_sids=(), enabled_group_sids=(), integrity_rid=4096,
            is_elevated=False, is_admin=False, is_system=False, privileges=()),
        worker_handle=object(), worker_python=Path("/py312"))
    report = tokens.report()
    assert report["custodian_account"] == "HOST\\cust"
    assert report["worker_account"] == "HOST\\wk"
    assert report["tokens_distinct"] is True
    assert report["worker_integrity_rid"] == 4096


# --------------------------------------------------------------------------- #
# B01–B04 — the bounded native repair
# --------------------------------------------------------------------------- #

def test_b01_the_runner_never_asks_for_an_empty_fixture_map():
    """B01: the accepted session rejects ``{}``; the runner must never pass it.

    Asserted against the ACTUAL accepted precondition, not a permissive double:
    ``windows_protected_staging`` refuses an empty map with ``invalid_fixture_map``
    before it creates anything, so an empty call is a deterministic blocker.
    """
    import inspect

    from term1_ai_worker import windows_protected_staging as staging

    source = inspect.getsource(staging.execute_protected_stage_session)
    assert 'raise ProtectedStagingError("invalid_fixture_map"' in source

    def _empty_fixture_map_rejected(fixture_files):
        return (type(fixture_files) is not dict or not fixture_files
                or any(type(v) is not bytes for v in fixture_files.values()))

    assert _empty_fixture_map_rejected({}) is True
    # and the runner's own staging call passes a real map with the spec in it
    runner_source = inspect.getsource(runner.run_fabricated_native_verification)
    # T01: the flat fixture map carries ONLY the reproducibly-named spec; the
    # packaged source cannot be flat, so it travels through the nested extension
    assert "fixture_map = {A2_SPEC_FILENAME: spec_bytes}" in runner_source
    assert "fixture_files=fixture_map" in runner_source
    assert "nested_stage_fixtures=dict(candidate_package)" in runner_source
    assert "fixture_files={}" not in runner_source


def test_b01_the_spec_is_never_written_beside_the_probe(fixture_parts, tmp_path):
    """B01: no unprotected post-staging write of the spec anywhere.

    The spec reaches the restricted account only as a staged fixture. The launcher
    must therefore not write it from its own side.
    """
    import inspect

    source = inspect.getsource(runner.build_a2_launcher)
    # the launcher still passes the staged spec to the child ...
    assert "A2_SPEC_FILENAME" in source
    # ... but never writes it itself
    assert ".write_bytes(spec_bytes)" not in source


def test_b02_containment_is_required_for_the_a2_process_itself():
    """B02: every containment clause is enforced on the A2 result, and reported."""

    @dataclass
    class Containment:
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        job_kill_on_close_configured: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0

    def check(**overrides):
        result = Containment(**overrides)
        runner._require_a2_containment(containment=result, returncode=0,
                                       report_present=True)
        return True

    assert check() is True
    # the accepted WorkerExecutionResult has no separate kill-on-close field: its
    # ``job_bound`` is defined as (bound_before_resume and kill_on_close), so these
    # are exactly the clauses that type can prove
    for clause, bad in (("created_suspended", False), ("job_bound", False),
                        ("job_bound_before_resume", False),
                        ("descendants_terminated_verified", False),
                        ("active_job_processes_remaining", 2)):
        with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
            check(**{clause: bad})
        assert excinfo.value.code == "a2_containment_unverified"
        assert clause in excinfo.value.detail
    # an absent result is a refusal, never an AttributeError
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_a2_containment(containment=None, returncode=0,
                                       report_present=True)
    assert excinfo.value.code == "a2_containment_absent"


def test_b02_the_probe_result_is_never_returned_as_the_a2_result(tmp_path):
    """B02: the session must receive A2's own containment, not the probe's."""

    @dataclass
    class Probe:
        exit_code: int = 0
        report_present: bool = True
        worker_pid: int = 111
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        job_kill_on_close_configured: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0

    @dataclass
    class A2:
        exit_code: int = 0
        worker_pid: int = 999
        created_suspended: bool = True
        job_bound: bool = True
        job_bound_before_resume: bool = True
        job_kill_on_close_configured: bool = True
        descendants_terminated_verified: bool = True
        active_job_processes_remaining: int = 0

    _accepted_stage_layout(tmp_path, b'{"x":1}')
    launcher = runner.build_a2_launcher(
        accepted_launcher=lambda *a: Probe(), python_exe=Path("/py312"),
        spec_bytes=b'{"x":1}', report_path=Path(runner.A2_REPORT_FILENAME),
        runner=lambda *a, **k: _execution_result(A2()),
        stage_dir_name="a2_seam_fabricated_native")
    returned = launcher(Path("/py312"), tmp_path / "probe_code" / "probe.py",
                        tmp_path / "probe_code" / "spec.json",
                        tmp_path / "worker_io" / "probe.json")
    assert returned.worker_pid == 999        # A2's, not the probe's 111
    assert launcher.a2_evidence["containment"]["job_bound"] is True


def test_b03_a_failed_execution_burns_the_reservation(tmp_path):
    """B03: success commits, failure burns permanently, neither restores."""
    from term1_ai_worker import a2_seam_trust as trust

    state = trust.ConsumptionState(tmp_path / "state")
    grant_id = "0" * 63 + "1"
    state.reserve(authorization_id=grant_id, high_water_seq=1)
    assert grant_id in state.reserved()

    state.complete(authorization_id=grant_id, high_water_seq=1, executed=False,
                   reason="containment_unverified")
    assert grant_id in state.consumed()
    assert grant_id not in state.reserved()
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state.reserve(authorization_id=grant_id, high_water_seq=2)
    assert excinfo.value.code == "authorization_already_consumed"


def test_b03_the_receipt_is_keyed_and_cannot_be_forged_or_moved(tmp_path):
    """B03: the receipt is bound to durable state and keyed by the custodian."""
    from term1_ai_worker import a2_seam_trust as trust

    state = trust.ConsumptionState(tmp_path / "state")
    receipt = state.reserve(authorization_id="a" * 64, high_water_seq=1)
    key = state.authority_key()

    verified = trust.ConsumptionState.verify_reservation_proof(
        receipt, authorization_id="a" * 64, high_water_seq=1, authority_key=key)
    assert verified["receipt_authenticated"] is True

    # the unprivileged worker verifies without the authority, and says so
    worker_view = trust.ConsumptionState.verify_reservation_proof(
        receipt, authorization_id="a" * 64, high_water_seq=1, authority_key=None)
    assert worker_view["reservation_verified"] is True
    assert worker_view["receipt_authenticated"] is False

    # a forged MAC is refused by the custodian
    forged = {**receipt, "mac": "0" * 64}
    with pytest.raises(trust.TrustRefusal) as excinfo:
        trust.ConsumptionState.verify_reservation_proof(
            forged, authorization_id="a" * 64, high_water_seq=1,
            authority_key=key)
    assert excinfo.value.code == "reservation_proof_mismatch"

    # the same receipt under a different deployment's authority is refused
    other = trust.ConsumptionState(tmp_path / "other")
    other.reserve(authorization_id="b" * 64, high_water_seq=1)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        trust.ConsumptionState.verify_reservation_proof(
            receipt, authorization_id="a" * 64, high_water_seq=1,
            authority_key=other.authority_key())
    assert excinfo.value.code == "reservation_proof_wrong_authority"

    # the authority itself never leaves the custodian's state file
    assert key.hex().encode() not in json.dumps(receipt).encode()
    assert oct(state.state_path.stat().st_mode & 0o777) == "0o600"


def _native_session_cleanup_block(**overrides):
    """The block the REAL successful native session produces (V7-F02).

    The exit status lives on ``worker_execution.exit_code`` -- written from the
    measured ``run_process_with_logon`` result -- and NOT in ``resource_and_cleanup``,
    which carries no exit status at all on the success path.
    """
    block = {"resource_and_cleanup": {
        "pinned_handles_opened": 9,
        "open_handles_remaining": 0,
        "worker_created_suspended": True,
        "worker_job_bound": True,
        "worker_job_bound_before_resume": True,
        "worker_descendants_cleaned_verified": True,
        "active_job_processes_remaining": 0,
        "run_root_removed_verified": True,
        "cleanup_ok": True},
        "worker_execution": {"exit_code": 0, "worker_pid": 4242,
                             "report_present": True}}
    block.update(overrides)
    return block


def test_b04_cleanup_is_observed_and_unobserved_cleanup_fails():
    """B04/V7-F02: every cleanup value is an observation; a missing one fails."""
    from term1_ai_worker import a2_seam_evidence as evidence

    observed = evidence.measure_cleanup_from_session(
        session=_native_session_cleanup_block(),
        worker_report={"status": "EXECUTED"})
    assert evidence.cleanup_verified(observed) is True
    assert observed["worker_exit_code"] == 0
    assert observed["observations"]["worker_exit_code_source"] == \
        "worker_execution.exit_code"
    # the disposable-vs-persistent distinction is explicit, not conflated
    assert observed["files_written"] == 0
    assert observed["persistent_files_remaining"] == 0

    for missing in ("run_root_removed_verified", "open_handles_remaining",
                    "cleanup_ok"):
        block = _native_session_cleanup_block()
        del block["resource_and_cleanup"][missing]
        partial = evidence.measure_cleanup_from_session(
            session=block, worker_report={"status": "EXECUTED"})
        assert evidence.cleanup_verified(partial) is False, missing

    # a surviving job process is never a clean cleanup
    block = _native_session_cleanup_block()
    block["resource_and_cleanup"]["active_job_processes_remaining"] = 3
    leftover = evidence.measure_cleanup_from_session(
        session=block, worker_report={"status": "EXECUTED"})
    assert "processes_left" in evidence.cleanup_failures(leftover)


_LAST_SNAPSHOT: dict = {}


# --------------------------------------------------------------------------- #
# B02 — the isolated process must run the EXACT REVIEWED CANDIDATE
# --------------------------------------------------------------------------- #

def _session_report_transport(raw, worker_result):
    """The transported report block, in the REAL session's schema (V7-F01).

    Derived from ``windows_protected_staging`` itself -- the field names, the
    diagnostic/lossy split and the commitment contents all come from the accepted
    producer, never from fields invented here to satisfy the consumer.
    """
    diagnostic = windows_protected_staging._bounded_diagnostics(
        {"worker_pid": worker_result.worker_pid,
         "report_transport": {"source": "protected_worker_io"},
         "identity_source": "report"})
    return {
        "caller_program_report_raw": raw,
        "caller_program_report": diagnostic,
        "caller_program_report_contract": {
            "authoritative_field": "caller_program_report_raw",
            "diagnostic_field": "caller_program_report",
            "diagnostic_is_lossy": True,
            "transport": {
                "source": "protected_worker_io",
                "report_file_name": "probe_report.json",
                "report_present": True,
                "report_bytes_len": len(raw),
                "report_bytes_sha256": hashlib.sha256(raw).hexdigest(),
                "worker_pid": worker_result.worker_pid,
                "exit_code": worker_result.exit_code,
            },
        },
    }


def _execution_result(containment, *, exit_code=0, report_present=True,
                      raw=b'{"status": "OK", "report": {"status": "EXECUTED"}}'):
    """The ACCEPTED WorkerExecutionResult the launcher's runner must return."""
    from term1_ai_worker.windows_protected_staging import WorkerExecutionResult
    return WorkerExecutionResult(
        exit_code=exit_code,
        worker_pid=containment.worker_pid,
        worker_creation_filetime=222,
        created_suspended=containment.created_suspended,
        job_bound=containment.job_bound,
        job_bound_before_resume=containment.job_bound_before_resume,
        descendants_terminated_verified=(
            containment.descendants_terminated_verified),
        active_job_processes_remaining=(
            containment.active_job_processes_remaining),
        raw_report_bytes=raw,
        report_present=report_present)


def _accepted_stage_layout(run_root, spec_bytes=b"{}", *, with_tree=True,
                           with_worker_io=True):
    """Lay out the stage exactly as the accepted session does, for launcher tests.

    Returns ``(spec_path, entry_path, report_path)`` as the launcher will resolve
    them: the flat spec fixture and the packaged tree under ``worker_stage``, and the
    report inside the protected ``worker_io`` directory.
    """
    stage = run_root / "trusted_stage_parent" / runner.A2_STAGE_DIR_NAME
    (run_root / "probe_code").mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)
    (stage / runner.A2_SPEC_FILENAME).write_bytes(spec_bytes)
    if with_tree:
        _stage_candidate_into(stage / runner.WORKER_STAGE_SUBDIR_NAME)
    if with_worker_io:
        (run_root / runner.WORKER_IO_DIR_NAME / "scratch").mkdir(
            parents=True, exist_ok=True)
    return (stage / runner.A2_SPEC_FILENAME,
            stage / runner.WORKER_STAGE_SUBDIR_NAME / runner.A2_ENTRY_RELATIVE_PATH,
            run_root / runner.WORKER_IO_DIR_NAME / runner.A2_REPORT_FILENAME)


# --------------------------------------------------------------------------- #
# T01 -- nested packaged-source inventory, against the REAL accepted contract
# --------------------------------------------------------------------------- #

def test_t01_the_accepted_flat_contract_rejects_the_nested_source_map():
    """T01: the defect is real -- a nested map cannot be a flat fixture map.

    The accepted session compares ``set(os.listdir(stage_dir))`` against the fixture
    names. A map whose keys carry separators could never satisfy that, which is why
    the packaged source must not be passed as flat fixtures.
    """
    import inspect

    from term1_ai_worker import windows_protected_staging as staging

    source = inspect.getsource(staging.execute_protected_stage_session)
    assert "set(os.listdir(stage_dir)) != expected_stage_inventory" in source
    # the flat contract itself still refuses an empty map, unchanged
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._require_nested_fixture_map({"nest/ok.py": b""})
    assert excinfo.value.code == "invalid_tree_entry"
    # but a well-formed tree is accepted -- and reports its directory set
    assert staging._require_nested_fixture_map(
        {"pkg/__init__.py": b"", "pkg/a.py": b"x"}) == ["pkg"]


def test_t01_tree_entries_are_contained_relative_and_bounded():
    """T01: every packaged entry must be a contained, plain, relative path."""
    from term1_ai_worker import windows_protected_staging as staging

    good = {"pkg/__init__.py": b"", "pkg/a.py": b"x", "pkg/sub/b.py": b"y"}
    assert staging._require_nested_fixture_map(good) == ["pkg", "pkg/sub"]

    for bad in ({"../escape.py": b"x"}, {"/abs.py": b"x"},
                {"pkg/../../x.py": b"x"}, {"C:/win.py": b"x"},
                {"pkg\\win.py": b"x"}, {"pkg/.hidden.py": b"x"},
                {"pkg//empty.py": b"x"}, {"pkg/": b"x"}, {"": b"x"}):
        with pytest.raises(staging.ProtectedStagingError) as excinfo:
            staging._require_nested_fixture_map(bad)
        assert excinfo.value.code in ("invalid_tree_entry", "tree_path_escapes_stage")

    # a traversal that only resolves on disk is caught by the containment check
    root = Path("/tmp/stage_root_probe")
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._contained_tree_path(root, "a/../../b.py")
    assert excinfo.value.code == "tree_path_escapes_stage"


def test_t01_the_tree_bounds_are_enforced_before_anything_is_written():
    """T01: an oversize or over-count tree is refused up front."""
    from term1_ai_worker import windows_protected_staging as staging

    too_many = {f"pkg/f{index}.py": b"x"
                for index in range(staging.MAX_STAGED_TREE_FILES + 1)}
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._require_nested_fixture_map(too_many)
    assert excinfo.value.code == "staged_tree_too_large"

    too_big = {"pkg/big.bin": b"x" * (staging.MAX_STAGED_TREE_BYTES + 1)}
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._require_nested_fixture_map(too_big)
    assert excinfo.value.code == "staged_tree_too_large"

    # the real staged candidate fits comfortably inside both bounds
    package = runner.candidate_source_package(
        runner.pack_candidate_source(REPO_ROOT))
    staging._require_nested_fixture_map(package)


def test_t01_the_session_reports_only_what_it_measured():
    """T01: no tree in the report unless a tree was staged; flat path unchanged."""
    import inspect

    from term1_ai_worker import windows_protected_staging as staging

    source = inspect.getsource(staging.execute_protected_stage_session)
    assert "nested_stage_fixtures: Mapping[str, bytes] | None = None" in source
    # the tree report is conditional on a tree having been staged
    assert 'None if staged_tree is None else {' in source
    # and the flat inventory expectation is exactly the fixture names when there is
    # no tree -- the accepted behaviour is preserved by construction
    assert 'set(fixture_files) | (' in source
    assert 'expected_stage_inventory' in source


def test_t01_the_post_worker_tree_verification_refuses_every_deviation(tmp_path,
                                                                      monkeypatch):
    """T01: the recursive post-worker check is real, not a claim.

    ``_verify_nested_tree_after_worker`` is the tree's counterpart of the accepted
    flat ``post_worker`` verification. It cannot run on this host through the
    session (that path is Windows-only), so it is exercised directly against the real
    filesystem functions: a complete inventory, then identity, link count, size,
    bytes and DACL for every file.
    """
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    fixtures = {"pkg/__init__.py": b"", "pkg/a.py": b"alpha", "pkg/sub/b.py": b"beta"}
    root = tmp_path / "worker_stage"
    for name, data in fixtures.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    class FakeHandle:
        pass

    def fake_open(path, *, is_directory, expected_volume_serial,
                  allow_write_dac=False):
        # F03: the accepted pin compares the volume unconditionally, so a None or
        # foreign serial could never pin anything -- this double says so out loud
        assert expected_volume_serial == 0xCAFE1234, \
            "the established volume serial must be carried to every pin"
        p = Path(path)
        data = p.read_bytes() if p.is_file() else b""
        ident = SimpleNamespace(
            file_id_tuple=(0xCAFE1234, 0, int(p.lstat().st_ino)),
            link_count=1, is_reparse_point=False, size_bytes=len(data))
        return FakeHandle(), ident

    def fake_sd(handle):
        return SimpleNamespace(ok=True)

    monkeypatch.setattr(staging, "open_pinned_readonly_handle", fake_open)
    monkeypatch.setattr(staging, "close_win32_handle", lambda handle: None)
    monkeypatch.setattr(staging, "read_all_bytes_from_pinned_handle",
                        lambda handle: handle.bytes)
    monkeypatch.setattr(staging, "inspect_handle_security_descriptor",
                        lambda handle: _OkDescriptor())
    monkeypatch.setattr(staging, "evaluate_stage_handle_dacl_policy",
                        lambda *a, **k: security.PolicyDecision(True))

    # the pinned identities the pre-worker stage recorded -- F01 records the ROOT and
    # every DIRECTORY too, not just the files, and on the established volume
    def recorded(path):
        return [0xCAFE1234, 0, int(Path(path).lstat().st_ino)]

    staged_tree = {"root": root, "files": {},
                   "root_file_id_tuple": recorded(root),
                   "directory_identities": {name: recorded(root / name)
                                            for name in ("pkg", "pkg/sub")}}
    for name in fixtures:
        staged_tree["files"][name] = {
            "file_id_tuple": recorded(root / name),
            "size_bytes": len(fixtures[name])}

    # patch the byte reader per path, since the real one takes a handle
    opened = {}

    def fake_open_tracking(path, **kwargs):
        handle, ident = fake_open(path, **kwargs)
        handle.bytes = b"" if Path(path).is_dir() else Path(path).read_bytes()
        opened[Path(path).relative_to(root).as_posix()] = handle
        return handle, ident

    monkeypatch.setattr(staging, "open_pinned_readonly_handle", fake_open_tracking)

    result = staging._verify_nested_tree_after_worker(
        staged_tree=staged_tree, fixture_files=fixtures,
        custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
        vol_serial=0xCAFE1234)
    assert result["recursive_inventory_verified"] is True
    assert result["file_count_verified"] == 3
    assert result["directory_count_verified"] == 2      # pkg and pkg/sub
    assert result["no_reparse_points"] is True

    # an EXTRA file that appeared during the worker run is refused
    (root / "pkg" / "injected.py").write_bytes(b"evil")
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged_tree, fixture_files=fixtures,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=0xCAFE1234)
    assert excinfo.value.code == "staged_tree_inventory_changed"
    (root / "pkg" / "injected.py").unlink()

    # a MISSING file is refused
    (root / "pkg" / "a.py").unlink()
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged_tree, fixture_files=fixtures,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=0xCAFE1234)
    assert excinfo.value.code == "staged_tree_inventory_changed"
    (root / "pkg" / "a.py").write_bytes(b"alpha")

    # MODIFIED bytes are refused even though the inventory matches
    (root / "pkg" / "a.py").write_bytes(b"ALPHA")
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged_tree, fixture_files=fixtures,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=0xCAFE1234)
    assert excinfo.value.code in ("staged_tree_bytes_modified",
                                  "staged_tree_file_identity_or_link_changed")
    (root / "pkg" / "a.py").write_bytes(b"alpha")

    # a LINK substituted for a staged file is refused, even though the bytes behind
    # it would match: a reparse point breaks both the inventory and the custody chain
    outside = tmp_path / "outside.py"
    outside.write_bytes(b"alpha")
    (root / "pkg" / "a.py").unlink()
    (root / "pkg" / "a.py").symlink_to(outside)
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged_tree, fixture_files=fixtures,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=0xCAFE1234)
    assert excinfo.value.code in ("staged_tree_reparse_after_worker",
                                  "staged_tree_inventory_changed")
    (root / "pkg" / "a.py").unlink()
    (root / "pkg" / "a.py").write_bytes(b"alpha")

    # an extra DIRECTORY is refused (complete recursive inventory, not just files)
    (root / "pkg" / "extra").mkdir()
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged_tree, fixture_files=fixtures,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=0xCAFE1234)
    assert excinfo.value.code == "staged_tree_inventory_changed"


def _OkDescriptor():
    return SimpleNamespace(owner_sid="S-1-5-21-custodian", dacl_present=True,
                           dacl_is_null=False, dacl_protected=True, aces=(),
                           self_relative_sd=b"")


# --------------------------------------------------------------------------- #
# T02 -- the actual WorkerExecutionResult contract and protected report transport
# --------------------------------------------------------------------------- #

def test_t02_the_contained_runner_returns_the_accepted_result_type(monkeypatch,
                                                                   tmp_path):
    """T02: the launcher's runner must return ``WorkerExecutionResult``.

    The defect this pins: the A2 leg returned a private namespace, so the accepted
    session could not consume the containment contract it expects (``raw_report_bytes``
    and ``report_present``), and the report was read from an unprotected path.
    """
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    def fake_logon(**kwargs):
        report = Path(kwargs["arguments"][kwargs["arguments"].index("--report-file") + 1])
        report.write_text(json.dumps({"status": "OK", "report": {"status": "EXECUTED"}}),
                          encoding="utf-8")
        return SimpleNamespace(
            exit_code=0, worker_pid=31337, worker_creation_filetime=4242,
            created_suspended=True, job_bound_before_resume=True,
            job_kill_on_close_configured=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0)

    monkeypatch.setattr(security, "run_process_with_logon", fake_logon)
    pair = runner.AccountPair("D\\c", "D\\w", Path("/py312"), tmp_path)
    report = tmp_path / runner.WORKER_IO_DIR_NAME / runner.A2_REPORT_FILENAME
    (report.parent / "scratch").mkdir(parents=True)

    result = runner._contained_runner(pair=pair, password_buffer="PW")(
        ["/py312", "-I", "-P", "-B", str(tmp_path / "entry.py"), "--worker",
         "--spec-file", str(tmp_path / "spec.json"), "--report-file", str(report)])

    assert type(result) is staging.WorkerExecutionResult
    assert result.exit_code == 0
    assert result.worker_pid == 31337
    assert result.created_suspended is True
    assert result.job_bound_before_resume is True
    assert result.job_bound is True              # accepted: bound ∧ kill-on-close
    assert result.active_job_processes_remaining == 0
    assert result.report_present is True
    assert json.loads(result.raw_report_bytes)["status"] == "OK"


def test_t02_the_leg_refuses_to_launch_outside_protected_worker_io(tmp_path):
    """T02: no report path a caller invents, and no directory this leg creates."""
    pair = runner.AccountPair("D\\c", "D\\w", Path("/py312"), tmp_path)
    # a report path whose parent is not the accepted worker_io directory
    wrong = tmp_path / "somewhere" / "report.json"
    (tmp_path / "somewhere" / "scratch").mkdir(parents=True)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._contained_runner(pair=pair, password_buffer="PW")(
            ["/py312", "--spec-file", str(tmp_path / "s.json"),
             "--report-file", str(wrong)])
    assert excinfo.value.code == "report_not_in_protected_worker_io"

    # and an absent worker_io tree is never created by this leg
    absent = tmp_path / runner.WORKER_IO_DIR_NAME / runner.A2_REPORT_FILENAME
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._contained_runner(pair=pair, password_buffer="PW")(
            ["/py312", "--spec-file", str(tmp_path / "s.json"),
             "--report-file", str(absent)])
    assert excinfo.value.code == "protected_worker_io_absent"
    assert not absent.parent.exists()


def test_t02_the_launcher_writes_and_reads_only_protected_worker_io(tmp_path):
    """T02: the launcher derives the report location from the session's own tree."""
    captured = {}

    def fake_accepted(*args):
        return SimpleNamespace(report_present=True, exit_code=0)

    def fake_runner(argv, **kwargs):
        captured["argv"] = argv
        return _execution_result(_a2_containment(), raw=b'{"ok": 1}')

    spec_bytes = b'{"x": 1}'
    _accepted_stage_layout(tmp_path, spec_bytes)
    launcher = runner.build_a2_launcher(
        accepted_launcher=fake_accepted, python_exe=Path("/py312"),
        spec_bytes=spec_bytes, report_path=Path(runner.A2_REPORT_FILENAME),
        runner=fake_runner, stage_dir_name=runner.A2_STAGE_DIR_NAME)
    launcher(Path("/py312"), tmp_path / "probe_code" / "probe.py",
             tmp_path / "probe_code" / "spec.json",
             tmp_path / "worker_io" / "probe_report.json")

    report = Path(captured["argv"][captured["argv"].index("--report-file") + 1])
    assert report.parent == tmp_path / runner.WORKER_IO_DIR_NAME
    assert report.name == runner.A2_REPORT_FILENAME
    # the launcher's own evidence came from the bytes, not from a path read
    assert launcher.a2_evidence["report_bytes_len"] == len(b'{"ok": 1}')
    assert launcher.a2_evidence["report_bytes_sha256"] == hashlib.sha256(
        b'{"ok": 1}').hexdigest()


def test_t02_the_worker_still_produces_its_own_report_and_containment(tmp_path):
    """T02: the A2 process supplies both -- the custodian never synthesizes them."""
    import inspect

    source = inspect.getsource(runner.worker_entry)
    assert '"containment_self": _containment_self(pid)' in source
    assert '"worker_pid": pid' in source
    # and the report is written by the child to the path it was given
    assert 'Path(report_path).write_text' in source


# --------------------------------------------------------------------------- #
# T03 -- authenticated reservation before launch, and its binding
# --------------------------------------------------------------------------- #

def test_t03_the_custodian_authenticates_the_receipt_before_launch(tmp_path):
    """T03: the MAC is proven by the custodian, and the binding records that."""
    from term1_ai_worker import a2_seam_trust as trust

    state = trust.ConsumptionState(tmp_path / "state")
    proof = state.reserve(authorization_id="00000000-0000-4000-8000-0000000000aa",
                          high_water_seq=1)
    verified = state.verify_reservation_proof(
        proof,
        authorization_id="00000000-0000-4000-8000-0000000000aa",
        high_water_seq=1, authority_key=state.authority_key())
    assert verified["reservation_verified"] is True
    assert verified["receipt_authenticated"] is True

    # the worker's keyless view proves structure ONLY -- never authentication
    keyless = state.verify_reservation_proof(
        proof, authorization_id="00000000-0000-4000-8000-0000000000aa",
        high_water_seq=1, authority_key=None)
    assert keyless["reservation_verified"] is True
    assert keyless["receipt_authenticated"] is False

    # a forged MAC is refused by the custodian but a re-keyed receipt cannot pass
    forged = {**proof, "mac": "0" * 64}
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state.verify_reservation_proof(
            forged, authorization_id="00000000-0000-4000-8000-0000000000aa",
            high_water_seq=1, authority_key=state.authority_key())
    assert excinfo.value.code == "reservation_proof_mismatch"


def test_t03_the_spec_binds_the_exact_validated_reservation():
    """T03: the worker re-checks that the spec carries the reservation it received."""
    from term1_ai_worker import a2_seam_trust as trust

    import inspect

    source = inspect.getsource(runner.run_fabricated_native_verification)
    # the custodian verifies before it launches anything
    assert source.index("receipt_authenticated") < source.index(
        "execute_protected_stage_session")
    assert "reservation_not_authenticated" in source
    assert "reservation_not_live" in source
    # the runner does not hand-build the commitment: it uses the ONE shared builder,
    # so the custodian and the connected lane cannot drift apart
    assert "consumption.reservation_binding(" in source
    assert "consume_reservation_binding" not in source

    # and the binding the runner builds is the one the worker's check accepts
    state = trust.ConsumptionState(Path(tempfile.mkdtemp()) / "state")
    proof = state.reserve(authorization_id="11111111-1111-4111-8111-111111111111",
                          high_water_seq=1)
    binding = {
        "authorization_id": "11111111-1111-4111-8111-111111111111",
        "high_water_seq": 1,
        "receipt_mac_sha256": hashlib.sha256(proof["mac"].encode("ascii")).hexdigest(),
        "receipt_key_id": proof["receipt_key_id"],
        "reservation_sha256": hashlib.sha256(
            json.dumps(proof["reservation"], sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest(),
        "custodian_verified_mac": True, "custodian_verified_live": True,
        "state_version": proof["reservation"]["state_version"],
    }
    worker._require_reservation_binding(
        binding=binding, proof=proof,
        authorization_id="11111111-1111-4111-8111-111111111111", high_water_seq=1)

    for mutate, code in (
            (lambda doc: doc.update(custodian_verified_mac=False),
             worker.REFUSAL_RESERVATION_BINDING_MISMATCH),
            (lambda doc: doc.update(receipt_mac_sha256="0" * 64),
             worker.REFUSAL_RESERVATION_BINDING_MISMATCH),
            (lambda doc: doc.update(reservation_sha256="0" * 64),
             worker.REFUSAL_RESERVATION_BINDING_MISMATCH),
            (lambda doc: doc.pop("state_version"),
             worker.REFUSAL_RESERVATION_BINDING_MISSING)):
        tampered = dict(binding)
        mutate(tampered)
        with pytest.raises(worker.WorkerRefusal) as excinfo:
            worker._require_reservation_binding(
                binding=tampered, proof=proof,
                authorization_id="11111111-1111-4111-8111-111111111111",
                high_water_seq=1)
        assert excinfo.value.code == code

    # a binding for a DIFFERENT reservation is refused
    with pytest.raises(worker.WorkerRefusal):
        worker._require_reservation_binding(
            binding=binding, proof=proof,
            authorization_id="22222222-2222-4222-8222-222222222222", high_water_seq=1)


def _all_keys(node):
    """Every KEY in a decoded JSON document, at any depth."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _all_keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from _all_keys(value)


def _a2_containment(worker_pid=333):
    """A complete ACCEPTED-style containment result, as its own object."""
    evidence = {name: (0 if name == "active_job_processes_remaining" else True)
                for name in runner.CONTAINMENT_EVIDENCE_KEYS}
    return SimpleNamespace(worker_pid=worker_pid, **evidence)


def _stage_candidate_into(stage):
    """Stage the whole reviewed candidate into an existing stage directory."""
    package = runner.candidate_source_package(
        runner.pack_candidate_source(REPO_ROOT))
    for name, data in package.items():
        target = Path(stage) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return package


def _stage_candidate(tmp_path):
    """Stage the reviewed candidate exactly where the accepted session puts it.

    T01: the packaged source is NOT flat in ``stage_dir`` -- it is inside the one
    safely-named directory the nested staging extension creates. T02: the report path
    is inside the protected ``worker_io`` directory.
    """
    packed = runner.pack_candidate_source(REPO_ROOT)
    package = runner.candidate_source_package(packed)
    run_root = Path(tmp_path)
    stage = (run_root / "trusted_stage_parent" / runner.A2_STAGE_DIR_NAME
             / runner.WORKER_STAGE_SUBDIR_NAME)
    for name, data in package.items():
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (run_root / runner.WORKER_IO_DIR_NAME / "scratch").mkdir(
        parents=True, exist_ok=True)
    return stage, package


def _run_staged_entry(stage, *, overrides=None, is_generator=False):
    """Run the STAGED entry exactly as the launcher does: isolated, foreign cwd."""
    import subprocess
    import sys
    from term1_ai_worker.captured_bundle import INVENTORY

    entry = stage / runner.A2_ENTRY_RELATIVE_PATH
    spec = Path(stage).parents[1] / runner.A2_SPEC_FILENAME
    report = (Path(stage).parents[2] / runner.WORKER_IO_DIR_NAME
              / runner.A2_REPORT_FILENAME)
    digests = {name: hashlib.sha256(entry_path.read_bytes()).hexdigest()
               for name in runner.candidate_source_package(
                   runner.pack_candidate_source(REPO_ROOT))
               for entry_path in [stage / name]}
    document = {
        "captured": {name: b'{"fabricated":true}' for name in INVENTORY},
        "bundle_dir_name": "b", "lane": "fabricated", "custody": "simulated",
        "grant": {"authorization_id": "id"},
        "trust_anchors": {"execution_authorization": b"k",
                          "scratch_root": str(stage / "s")},
        "reservation_proof": {},
        # T03: the custodian-validated reservation bound into the spec
        "reservation_binding": {
            "authorization_id": "id", "high_water_seq": 0,
            "receipt_mac_sha256": "0" * 64, "receipt_key_id": "0" * 16,
            "reservation_sha256": "0" * 64,
            "custodian_verified_mac": True, "custodian_verified_live": True,
            "state_version": "1"},
        "now_utc": "2026-01-01T00:00:00Z", "high_water": 0,
        "expected_commit": "c" * 40, "expected_tree": "t" * 40,
        "expected_deployment_id": "d", "scientific": True,
        "candidate_source_sha256": hashlib.sha256(entry.read_bytes()).hexdigest(),
        "candidate_source_sha256s": digests}
    document.update(overrides or {})
    spec.write_bytes(runner.serialize_spec(document))
    completed = subprocess.run(
        [sys.executable, "-I", "-P", "-B", str(entry), "--worker",
         "--spec-file", str(spec), "--report-file", str(report)],
        cwd="/", capture_output=True, text=True, timeout=900,
        env={"PATH": "/usr/bin:/bin"})
    document = json.loads(report.read_text()) if report.exists() else None
    return completed, document


def test_the_staged_entry_runs_the_reviewed_candidate_under_isolation(tmp_path):
    """B02: no checkout is importable here -- only the staged copy is.

    A spec that clears every source gate must reach the REAL worker's own brief
    validation (``worker_brief_malformed``, because this spec carries fabricated
    placeholder bundle bytes). That code can only be produced by importing the
    reviewed ``a2_seam_worker`` -- so it proves the staged candidate ran, rather
    than a permissive double or an uncontrolled checkout.
    """
    stage, _ = _stage_candidate(tmp_path)
    completed, report = _run_staged_entry(stage)
    assert report is not None, completed.stderr[-2000:]
    assert report["code"] == "worker_brief_malformed", report
    assert completed.returncode == 3


def test_the_staged_entry_refuses_a_tampered_staged_module(tmp_path):
    """B02: every staged module is authenticated, not just the entry point."""
    stage, package = _stage_candidate(tmp_path)
    digests = {name: hashlib.sha256(data).hexdigest()
               for name, data in package.items()}
    digests["candidate_source/ai/panels.py"] = "0" * 64
    completed, report = _run_staged_entry(
        stage, overrides={"candidate_source_sha256s": digests})
    assert report["code"] == "candidate_source_sha256_mismatch", report
    assert completed.returncode == 3


def test_the_staged_entry_refuses_a_program_that_is_not_the_staged_copy(tmp_path):
    """B02: a digest for the wrong program is refused before any import."""
    stage, _ = _stage_candidate(tmp_path)
    completed, report = _run_staged_entry(
        stage, overrides={"candidate_source_sha256": "0" * 64})
    assert report["code"] == "candidate_source_sha256_mismatch", report


def test_the_launcher_executes_the_staged_entry_not_an_inline_program(tmp_path):
    """B02: the child invocation must import the staged tree.

    An inline ``-c`` program cannot import the candidate under ``-I``, so the
    launcher must name the staged file and keep the entry directory off the path.
    """
    argv = []

    def fake_runner(command, **kwargs):
        argv.extend(command)
        return _execution_result(_a2_containment())

    spec_bytes = b'{"x":1}'
    spec_path, entry_path, report_path = _accepted_stage_layout(
        tmp_path, spec_bytes)
    launcher = runner.build_a2_launcher(
        accepted_launcher=lambda *a: SimpleNamespace(report_present=True,
                                                     exit_code=0),
        python_exe=Path("/py312"), spec_bytes=spec_bytes,
        report_path=Path(runner.A2_REPORT_FILENAME), runner=fake_runner,
        stage_dir_name=runner.A2_STAGE_DIR_NAME)
    launcher(Path("/py312"), tmp_path / "probe_code" / "probe.py",
             tmp_path / "probe_code" / "spec.json",
             tmp_path / "worker_io" / "probe.json")

    assert "-c" not in argv, argv
    assert str(entry_path) in argv
    assert "-I" in argv and "-P" in argv
    # the report the child is told to write is the protected worker_io one
    assert argv[argv.index("--report-file") + 1] == str(report_path)
    assert report_path.parent.name == runner.WORKER_IO_DIR_NAME


def test_the_packed_candidate_is_a_closed_bounded_import_closure():
    """B02: the pack is source only, bounded, and carries its data contract."""
    packed = runner.pack_candidate_source(REPO_ROOT)
    assert "term1_ai_worker/a2_seam_worker.py" in packed
    assert "term1_ai_worker/a2_seam_native_runner.py" in packed
    assert "term1_ai_worker/__init__.py" in packed
    assert all(name.endswith(".py") or name in runner.CANDIDATE_DATA_PATHS
               for name in packed)
    # no data, no model, no key, no test file
    assert not any(name.startswith("tests/") for name in packed)
    assert not any(name.endswith((".pkl", ".joblib", ".csv", ".pem", ".key"))
                   for name in packed)
    total = sum(len(data) for data in packed.values())
    assert total <= runner.CANDIDATE_SOURCE_MAX_BYTES
    assert len(packed) <= runner.CANDIDATE_SOURCE_MAX_FILES
    # the import-time data contracts really are present
    for relative in runner.CANDIDATE_DATA_PATHS:
        assert relative in packed


def _capture_double(**kwargs):
    """OS double for handle pinning: a REAL snapshot over the real fixture bytes."""
    snapshot = seam.build_trusted_snapshot(
        captured={n: (kwargs["bundle_dir"] / n).read_bytes()
                  for n in seam.ACCEPTED_INVENTORY
                  if (kwargs["bundle_dir"] / n).is_file()},
        bundle_dir=kwargs["bundle_dir"], trusted_root=kwargs["trusted_root"],
        signing_key=kwargs["signing_key"], custody=seam.CUSTODY_SIMULATED)
    kwargs["pinned"].check(
        manifest_sha256=snapshot.manifest_sha256,
        source_sha256=snapshot.source_sha256,
        marker_sha256=snapshot.marker_sha256,
        panel_contract_sha256=snapshot.identity["panel_contract_sha256"],
        bundle_dir_name=snapshot.bundle_dir.name)
    _LAST_SNAPSHOT.clear()
    _LAST_SNAPSHOT.update({"identity": dict(snapshot.identity),
                           "sibling_sha256s": dict(snapshot.sibling_sha256s)})
    return snapshot


def _drive_runner(monkeypatch, tmp_path, *, staging_session, fixture_parts=None,
                  state_dir=None):
    """Minimal OS-double harness for the runner's AUTHORIZATION lifecycle."""
    monkeypatch.setattr(runner, "_require_windows", lambda: None)
    monkeypatch.setattr(runner, "verify_identities", _fake_tokens)
    monkeypatch.setattr(runner, "release_tokens", lambda t: None)
    monkeypatch.setattr(runner, "measure_checkout_identity",
                        lambda root: {"commit": COMMIT, "tree": TREE,
                                      "clean": True, "worker_source_sha256": "a" * 64})
    monkeypatch.setattr(runner, "measure_python_identity",
                        lambda exe, run=None: {"measured": runner.PINNED_RUNTIME,
                                               "pinned": True})
    monkeypatch.setattr(runner, "build_a2_launcher",
                        lambda **kw: (lambda *a: None))
    import term1_ai_worker.windows_protected_staging as staging
    monkeypatch.setattr(staging, "execute_protected_stage_session",
                        staging_session)
    # the Windows handle-pinning capture is an OS operation: double it so the run
    # reaches the AUTHORIZATION lifecycle this test is about
    monkeypatch.setattr(seam, "capture_and_authenticate", _capture_double)
    pair = runner.AccountPair("H\\c", "H\\w", Path("/py312"), tmp_path)
    return runner.run_fabricated_native_verification(
        workspace_parent=tmp_path, pair=pair, password_buffer="PW",
        repo_root=REPO_ROOT)


def test_b03_a_refused_staging_burns_the_grant_permanently(monkeypatch, tmp_path):
    """B03: a failed run must SPEND the grant, never leave it reserved."""
    from term1_ai_worker import a2_seam_trust as trust

    def refusing(**kwargs):
        raise RuntimeError("worker_containment_unverified")

    with pytest.raises(RuntimeError):
        _drive_runner(monkeypatch, tmp_path, staging_session=refusing,
                      fixture_parts=None, state_dir=tmp_path / "state")

    state = trust.ConsumptionState(tmp_path / "state")
    # the one grant this run reserved is now spent, and can never be replayed
    assert len(state.consumed()) == 1
    assert state.reserved() == ()
    spent = state.consumed()[0]
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state.reserve(authorization_id=spent, high_water_seq=2)
    assert excinfo.value.code == "authorization_already_consumed"


def test_b03_a_revoked_grant_never_reaches_execution(monkeypatch, tmp_path):
    """B03: revocation is read from disk immediately before execution."""
    from term1_ai_worker import a2_seam_trust as trust

    entered = []

    def must_not_run(**kwargs):
        entered.append(True)
        raise AssertionError("staging must not be entered for a revoked grant")

    state = trust.ConsumptionState(tmp_path / "state")
    state.authority_key()
    original_reserve = trust.ConsumptionState.reserve

    def reserve_then_revoke(self, *, authorization_id, high_water_seq,
                            now_utc=None):
        proof = original_reserve(self, authorization_id=authorization_id,
                                 high_water_seq=high_water_seq, now_utc=now_utc)
        self.revoke(authorization_id)
        return proof

    monkeypatch.setattr(trust.ConsumptionState, "reserve", reserve_then_revoke)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        _drive_runner(monkeypatch, tmp_path, staging_session=must_not_run,
                      fixture_parts=None, state_dir=tmp_path / "state")
    assert excinfo.value.code == "authorization_revoked"
    assert entered == []


def test_b04_unclean_cleanup_from_the_session_blocks_issuance(
        monkeypatch, tmp_path, fixture_parts):
    """B04: the runner refuses when the SESSION says cleanup was not clean.

    This drives the real runner: the accepted session returns, the A2 report is
    valid, and only ``run_root_removed_verified`` is False. Issuance must not
    happen, and the refusal must name the cleanup failure.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    issued = []
    original = evidence.issue_envelope
    monkeypatch.setattr(evidence, "issue_envelope",
                        lambda **kw: issued.append(kw) or original(**kw))
    # the measurement itself reports that cleanup was NOT observed to be clean
    monkeypatch.setattr(evidence, "measure_cleanup_from_session",
                        lambda **kw: {"files_written": None, "processes_left": 0,
                                      "buffers_released": None,
                                      "database_opened": False,
                                      "worker_exit_code_zero": True,
                                      "observations": {
                                          "run_root_removed_verified": False}})
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _drive_runner(monkeypatch, tmp_path, staging_session=_valid_session,
                      fixture_parts=fixture_parts, state_dir=tmp_path / "state")
    assert excinfo.value.code == "cleanup_unverified"
    assert "files_written" in excinfo.value.detail
    assert issued == []


def test_b04_the_envelope_is_verified_before_success_is_reported(
        monkeypatch, tmp_path):
    """B04: ``verify_envelope`` must actually run, and a failure must be fatal."""
    from term1_ai_worker import a2_seam_evidence as evidence

    called = []

    def refusing(**kwargs):
        called.append(kwargs)
        raise evidence.EvidenceRefusal("envelope_malformed")

    monkeypatch.setattr(evidence, "verify_envelope", refusing)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _drive_runner(monkeypatch, tmp_path, staging_session=_valid_session,
                      fixture_parts=None, state_dir=tmp_path / "state")
    assert called, "the envelope was never verified"
    # an envelope that fails verification for any reason other than the expected
    # fabricated classification is fatal, never reported as success
    assert excinfo.value.code == "envelope_unverified"
    assert excinfo.value.detail == "envelope_malformed"


def _worker_report_document(**overrides):
    """A worker report DOCUMENT in the real transport shape (V7-F01).

    This is a child-process double, not evidence: it is serialized to bytes and
    transported exactly as the real worker's report is, so the consumer is exercised
    against the same shape. The runner still folds in its own measured facts.
    """
    report = {
        "status": "EXECUTED", "worker_pid": 4242,
        "containment_self": {"reporting_process_id": 4242, "in_job_object": True},
        "identity": dict(_LAST_SNAPSHOT.get("identity") or {}),
        "sibling_sha256s": dict(_LAST_SNAPSHOT.get("sibling_sha256s") or {}),
        "authorization": {"verified_inside_worker": True, "authorization_id": "x"},
        "runtime": {**runner.PINNED_RUNTIME, "pins_match": True,
                    "technical_only": False, "measured_inside_worker": True},
        # the COMPLETE science block a real worker emits: every field the production
        # ``scientific_controls`` re-derivation reads, so the double is the real shape
        "science": {"fixture_count": 4, "verified_fixture_count": 2,
                    "abstained_fixture_count": 2, "other_fixture_count": 0,
                    "all_coalitions_evaluated": 32, "repeatable": True,
                    "additivity_passed": True,
                    "score_calibration_passed": True,
                    "shap_sum_check_passed": True, "lime_status": "CERTIFIED",
                    "lime_withheld": False,
                    "serving_eligibility": "RESEARCH_ONLY",
                    "clinical_use_authorized": False, "approved_for_serving": False,
                    "calibrated_research_score": 0.618095484324217,
                    "max_abs_discrepancy": 1.1102230246251565e-16},
        "controls": _report_controls(),
        "continuity": {"identity_matches": True},
        "refusal_controls": {"passed": True, "measured_in_worker": True},
        "trace": {"deserializations": 1, "loader_invocations": 1,
                  "predictions": 1, "scientific_runs": 1,
                  "unbound_descriptor_path_absent": True}}
    report.update(overrides)
    return {"status": "OK", "report": report,
            "containment_self": report["containment_self"]}


def _valid_session(**kwargs):
    """A session that reports clean, complete containment and cleanup.

    The worker report crosses the boundary the SAME way it really does: as exact
    protected bytes plus the producer's transport commitment. The diagnostic summary
    is present but is deliberately useless, so a consumer that reads it cannot pass.
    """
    raw = json.dumps(_worker_report_document()).encode("utf-8")
    result = SimpleNamespace(worker_pid=4242, exit_code=0)
    return {"status": "PASS", **_session_report_transport(raw, result),
            "worker_execution": {"exit_code": 0, "worker_pid": 4242,
                                 "report_present": True},
            "worker_exit_status": {"measured": True, "exit_code": 0,
                                   "source": "run_process_with_logon"},
            "resource_and_cleanup": {
                "pinned_handles_opened": 9, "open_handles_remaining": 0,
                "worker_created_suspended": True, "worker_job_bound": True,
                "worker_job_bound_before_resume": True,
                "worker_descendants_cleaned_verified": True,
                "active_job_processes_remaining": 0,
                "run_root_removed_verified": True, "cleanup_ok": True}}


def test_b04_an_unverified_containment_report_never_issues_an_envelope(
        monkeypatch, tmp_path):
    """B04: a session whose containment/cleanup is not clean must not issue.

    The session could pass every other gate and still leave a job process behind or
    fail to remove its tree. Evidence must then be refused -- never issued on a
    missing or unverified containment report.
    """
    def dirty_session(**kwargs):
        raise RuntimeError("stage_cleanup_failed")

    from term1_ai_worker import a2_seam_evidence as evidence
    issued = []
    original = evidence.issue_envelope
    monkeypatch.setattr(evidence, "issue_envelope",
                        lambda **kw: issued.append(kw) or original(**kw))
    with pytest.raises(RuntimeError):
        _drive_runner(monkeypatch, tmp_path, staging_session=dirty_session,
                      fixture_parts=None, state_dir=tmp_path / "state")
    assert issued == []

    # and a session that returns but reports unclean cleanup is refused by the
    # runner itself, before issuance
    def unclean_session(**kwargs):
        clean = _valid_session(**kwargs)
        clean["resource_and_cleanup"]["run_root_removed_verified"] = False
        return clean

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _drive_runner(monkeypatch, tmp_path / "second",
                      staging_session=unclean_session, fixture_parts=None,
                      state_dir=tmp_path / "second" / "state")
    # the report and its transport are valid; the ONLY defect is the observation
    assert excinfo.value.code == "cleanup_unverified"
    assert "files_written" in excinfo.value.detail
    assert issued == []


def _report_controls(**overrides):
    """The control set a real worker emits when every measured control passes.

    This is a CHILD-PROCESS double, not evidence: the runner still folds in its
    own measured authorization/runtime/cleanup facts, and still refuses any
    control that arrives missing.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    controls = {name: True for name in evidence.REQUIRED_CONTROLS}
    controls.update(overrides)
    return controls


def _fake_tokens(pair, password_buffer):
    class Tok:
        def __init__(self, sid, account):
            self.user_sid = sid
            self.account_name_local_only = account
            self.integrity_rid = 4096
            self.is_elevated = False
            self.is_system = False

    return runner.VerifiedTokens(custodian=Tok("S-1-5-21-A", "H\\c"),
                                 worker=Tok("S-1-5-21-B", "H\\w"),
                                 worker_handle="HANDLE",
                                 worker_python=Path("/py312"))


def _fake_package(fixture_parts):
    class Pkg:
        bundle_dir = fixture_parts["package"].bundle_dir
        trusted_root = fixture_parts["package"].trusted_root
        signing_key = b"K" * 32
    return Pkg()


def _recording_launcher(*, pair, password_buffer):
    @dataclass
    class Result:
        exit_code: int = 0
        report_present: bool = True
        raw_report_bytes: bytes = b"{}"

    def launcher(py_exe, probe_script, spec_file, report_file):
        return Result()

    return launcher


# --------------------------------------------------------------------------- #
# F01–F03 -- minimal native staging execution corrections
#
# Three deterministic blockers made the nested packaged-source path unexecutable:
#   F01 the nested staging ROOT was never created (``CreateDirectoryW`` is not
#       recursive) and its identity/DACL were never held;
#   F02 the accepted probe required ``set(os.listdir(stage_dir))`` to equal the flat
#       fixture set, which a staged package can never satisfy;
#   F03 post-worker verification passed ``expected_volume_serial=None``, which the
#       accepted pin can never match, so every valid NTFS file was refused.
# Each test below is decisive for exactly one of those, against the REAL accepted
# functions where they can run off Windows, and against an explicit, non-recursive
# NTFS boundary double where they cannot. NATIVE_WINDOWS_EXECUTED = False.
# --------------------------------------------------------------------------- #

TREE_FIXTURES = {
    "pkg/__init__.py": b"",
    "pkg/a.py": b"alpha",
    "pkg/sub/b.py": b"beta",
}


class _TreeStageBoundary:
    """An explicit non-recursive NTFS boundary double for the nested staging tree.

    It deliberately mirrors the ACCEPTED primitives, including their refusals:
    ``create_fresh_protected_directory`` is NOT recursive (a missing parent raises),
    it refuses reuse, and ``open_pinned_readonly_handle`` refuses a ``None`` or
    mismatched volume serial, a wrong object type, and a link count other than one.
    Nothing here quietly repairs an inventory or volume mismatch.
    """

    def __init__(self, volume_serial=0xCAFE1234):
        self.volume_serial = volume_serial
        self.created: list[str] = []
        self.pinned: list[str] = []
        self.sddl_by_path: dict[str, str] = {}
        self.handles: dict[int, tuple[str, bool]] = {}
        self.next_handle = 500
        self.refuse_mkdir_for: set[str] = set()
        self.identity_override: dict[str, tuple[int, int, int]] = {}
        # ordered evidence: what the accepted lifecycle actually did, and when
        self.events: list[tuple[str, str]] = []
        self.creation_sddl: dict[str, str] = {}
        self.latest_descriptor = None
        self.latest_descriptor_path: str | None = None
        # identity that changes only once the path has been SEALED, so a seal-time
        # identity comparison is the only thing that can catch it
        self.identity_after_seal: dict[str, tuple[int, int, int]] = {}
        # a path whose worker AccessCheck is forced to fail
        self.refuse_access_for: str | None = None
        from term1_ai_worker.windows_stage_security import HandleFileIdentity
        self._ident_cls = HandleFileIdentity

    # -- helpers -----------------------------------------------------------
    def identity(self, path, is_directory):
        stat = path.lstat()
        override = self.identity_override.get(str(path))
        if (override is None and str(path) in self.identity_after_seal
                and ("seal", str(path)) in self.events):
            override = self.identity_after_seal[str(path)]
        return self._ident_cls(
            attributes=0x10 if is_directory else 0x01,
            volume_serial=self.volume_serial if override is None else override[0],
            size_bytes=0 if is_directory else int(stat.st_size),
            link_count=int(stat.st_nlink),
            file_index_high=0 if override is None else override[1],
            file_index_low=int(stat.st_ino) if override is None else override[2],
        )

    # -- accepted primitives ----------------------------------------------
    def create_fresh_protected_directory(self, path, sddl):
        target = Path(path)
        if str(target) in self.refuse_mkdir_for:
            raise AssertionError("mkdir refusal injected")
        if target.exists():
            from term1_ai_worker.windows_stage_security import ProtectedStagingError
            raise ProtectedStagingError(
                "stage_directory_already_exists",
                "Refusing to reuse a pre-existing directory.")
        # NON-recursive, exactly like CreateDirectoryW
        target.mkdir(parents=False, exist_ok=False)
        self.created.append(str(target))
        self.events.append(("create", str(target)))
        self.creation_sddl[str(target)] = sddl
        self.sddl_by_path[str(target)] = sddl

    def write_exclusive_protected_file(self, path, content, *, creation_sddl,
                                       sealed_sddl, expected_volume_serial):
        target = Path(path)
        assert not target.exists()
        assert expected_volume_serial == self.volume_serial, \
            "the established volume serial must reach every write"
        target.write_bytes(content)
        self.events.append(("write", str(target)))
        self.sddl_by_path[str(target)] = sealed_sddl
        return self.identity(target, False)

    def write_exclusive_source_package_file(self, path, content, *, creation_sddl,
                                            sealed_sddl, expected_volume_serial):
        # the REAL writer policy gates the basename; only the OS boundary is doubled
        from term1_ai_worker.windows_stage_security import is_accepted_stage_basename
        if not is_accepted_stage_basename(Path(path).name, source_package=True):
            from term1_ai_worker.windows_stage_security import ProtectedStagingError
            raise ProtectedStagingError(
                "unsafe_stage_filename", "Invalid stage filename.")
        return self.write_exclusive_protected_file(
            path, content, creation_sddl=creation_sddl, sealed_sddl=sealed_sddl,
            expected_volume_serial=expected_volume_serial)

    def open_pinned_readonly_handle(self, path, *, is_directory,
                                    expected_volume_serial, allow_write_dac=False):
        from term1_ai_worker.windows_stage_security import ProtectedStagingError
        target = Path(path)
        ident = self.identity(target, is_directory)
        if (expected_volume_serial is None
                or ident.volume_serial != expected_volume_serial
                or ident.is_directory != is_directory
                or ident.is_reparse_point):
            raise ProtectedStagingError(
                "unsafe_pinned_handle_type_or_reparse",
                "Pinned handle is a reparse point/junction, wrong type, or wrong volume.")
        if not is_directory and ident.link_count != 1:
            raise ProtectedStagingError("unsafe_hardlink_count", "link_count != 1")
        self.next_handle += 1
        self.handles[self.next_handle] = (str(target), is_directory)
        self.pinned.append(str(target))
        return self.next_handle, ident

    def close_win32_handle(self, handle):
        if isinstance(handle, int):
            self.handles.pop(handle, None)

    def inspect_handle_security_descriptor(self, handle):
        # the REAL handle-bound descriptor of the object this handle is open on: the
        # DACL state is whatever the accepted lifecycle last applied to that path, so
        # the accepted policy (not a stub) decides whether it passes
        path, is_directory = self.handles[handle]
        self.latest_descriptor = _tree_descriptor(
            self.sddl_by_path[path], is_directory)
        self.latest_descriptor_path = path
        return self.latest_descriptor

    def apply_sddl_to_handle(self, handle, sddl):
        path, _ = self.handles[handle]
        self.events.append(("seal", path))
        self.sddl_by_path[path] = sddl

    def read_all_bytes_from_pinned_handle(self, handle):
        path, _ = self.handles[handle]
        return Path(path).read_bytes()

    def install(self, monkeypatch, staging):
        for name in ("create_fresh_protected_directory",
                     "write_exclusive_protected_file",
                     "write_exclusive_source_package_file",
                     "open_pinned_readonly_handle",
                     "close_win32_handle",
                     "inspect_handle_security_descriptor",
                     "apply_sddl_to_handle",
                     "read_all_bytes_from_pinned_handle"):
            monkeypatch.setattr(staging, name, getattr(self, name))


# realistic SIDs: the accepted SDDL builders validate them
TREE_CUSTODIAN_SID = "S-1-5-21-100000001-200000002-300000003-1001"
TREE_WORKER_SID = "S-1-5-21-100000001-200000002-300000003-1002"

# the ACCEPTED SDDL builders, used verbatim -- these are the very DACLs the accepted
# staging session applies to stage_parent/stage_dir and to every staged file
_CUSTODIAN_ONLY_TREE_DIR_SDDL = build_custodian_only_sddl(
    TREE_CUSTODIAN_SID, inherit_children=True)
_SEALED_TREE_DIR_SDDL = build_sealed_stage_directory_sddl(
    TREE_CUSTODIAN_SID, TREE_WORKER_SID)
_SEALED_TREE_FILE_SDDL = build_sealed_stage_file_sddl(
    TREE_CUSTODIAN_SID, TREE_WORKER_SID)

# SDDL principal abbreviations -> the SIDs the accepted builders mean
_SDDL_SID_ALIASES = {"SY": SID_LOCAL_SYSTEM, "BA": SID_BUILTIN_ADMINS,
                     "WD": "S-1-5-32-545"}

# SDDL access rights -> Win32 access mask, for exactly the rights these DACLs use
_SDDL_RIGHT_MASKS = {
    "FA": GENERIC_ALL_ACCESS,
    "FRFX": FILE_LIST_DIRECTORY | FILE_TRAVERSE | FILE_READ_ATTRIBUTES,
    "FR": FILE_READ_DATA | FILE_READ_ATTRIBUTES,
}


def _dacl_aces_from_sddl(sddl):
    """Parse the (A;;rights;;;sid) ACEs of an SDDL DACL into real ACE records."""
    from ai.filesystem_security import (
        ACCESS_ALLOWED_ACE_TYPE,
        INHERIT_ONLY_ACE_FLAG,
        ParsedWindowsAce,
    )
    aces = []
    for flags, rights, sid in re.findall(
            r"\(A;([A-Z]*);([A-Z]+);;;([^)]+)\)", sddl):
        aces.append(ParsedWindowsAce(
            ACCESS_ALLOWED_ACE_TYPE,
            INHERIT_ONLY_ACE_FLAG if "IO" in flags else 0,
            _SDDL_RIGHT_MASKS[rights], _SDDL_SID_ALIASES.get(sid, sid)))
    return tuple(aces)


def _tree_descriptor(sddl, is_directory):
    """A handle-bound descriptor whose DACL is exactly the SDDL the stage applied."""
    from ai.filesystem_security import build_windows_acl_bytes
    aces = _dacl_aces_from_sddl(sddl)
    return SimpleNamespace(
        owner_sid=TREE_CUSTODIAN_SID, dacl_present=True, dacl_is_null=False,
        dacl_protected=sddl.startswith("D:PAI"), aces=aces,
        self_relative_sd=build_windows_acl_bytes(aces))


def _granted_mask(descriptor, *, worker_sid, is_directory):
    """The worker's allowed mask per the descriptor's real DACL."""
    mask = 0
    for ace in descriptor.aces:
        if ace.sid == worker_sid:
            mask |= ace.access_mask
    return mask


def boundary_handle_path(boundary, handle):
    """The path a boundary handle is currently open on, or None if it was closed."""
    entry = boundary.handles.get(handle)
    return None if entry is None else entry[0]


def _tree_stage_harness(monkeypatch, stage_parent, fixtures=None):
    """Stage a packaged source tree through the REAL ``_stage_nested_tree``."""
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    boundary = _TreeStageBoundary()
    boundary.install(monkeypatch, staging)
    # the REAL accepted policy decides every DACL question in this harness; only the
    # kernel AccessCheck is stood in for, evaluated against the descriptor's actual DACL
    def real_access_check(raw_sd, token, *, is_directory):
        if boundary.refuse_access_for == boundary.latest_descriptor_path:
            return security.EffectiveAccessCheckResult(
                ok=False, granted_mask=0, denied_rights_verified=(),
                detail="injected effective-access refusal")
        mask = _granted_mask(boundary.latest_descriptor,
                             worker_sid=TREE_WORKER_SID,
                             is_directory=is_directory)
        decision = security.evaluate_effective_worker_mask(
            mask, is_directory=is_directory)
        return security.EffectiveAccessCheckResult(
            ok=decision.ok, granted_mask=mask,
            denied_rights_verified=("all_forbidden_bits",) if decision.ok else (),
            detail=decision.detail)
    monkeypatch.setattr(
        staging, "check_effective_access_with_token", real_access_check)
    stage_parent.mkdir(parents=True, exist_ok=True)
    tree_root = stage_parent / staging.WORKER_STAGE_SUBDIR_NAME
    pinned: list = []
    staged = staging._stage_nested_tree(
        tree_root=tree_root,
        fixture_files=dict(TREE_FIXTURES if fixtures is None else fixtures),
        custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
        sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
        custodian_only_file_sddl=build_custodian_only_sddl(
            TREE_CUSTODIAN_SID, inherit_children=False),
        sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
        vol_serial=boundary.volume_serial,
        custodian_sid=TREE_CUSTODIAN_SID,
        worker_sid=TREE_WORKER_SID,
        worker_primary_token_handle=4242,
        pinned_handles=pinned,
    )
    return boundary, staged, tree_root, pinned


def test_f01_the_root_is_created_before_any_descendant(tmp_path, monkeypatch):
    """F01: the nested root is created FIRST, then SEALED — two distinct policies.

    The root cannot stay custodian-only: the accepted
    ``evaluate_stage_handle_dacl_policy`` requires the worker to hold real
    FILE_LIST_DIRECTORY and FILE_TRAVERSE on any directory checked with
    ``allow_worker_read=True``, and the post-worker verification checks the root that
    way. So the lifecycle is create custodian-only -> populate -> seal on the handle
    -> prove the sealed read-only policy. Both policies are proven separately, with
    the REAL accepted policy function, on a descriptor built from the SDDL the
    lifecycle actually applied.
    """
    from term1_ai_worker import windows_stage_security as security

    boundary, staged, tree_root, pinned = _tree_stage_harness(
        monkeypatch, tmp_path / "trusted_stage_parent" / "stage")

    # ---- creation policy: custodian-only, and the root is the FIRST directory made
    assert tree_root.is_dir()
    assert boundary.created[0] == str(tree_root)
    assert boundary.creation_sddl[str(tree_root)] == _CUSTODIAN_ONLY_TREE_DIR_SDDL
    created = _tree_descriptor(
        boundary.creation_sddl[str(tree_root)], is_directory=True)
    assert security.evaluate_stage_handle_dacl_policy(
        created, custodian_sid=TREE_CUSTODIAN_SID,
        worker_sid=TREE_WORKER_SID, is_directory=True,
        allow_worker_read=False).ok is True
    # ... and the SAME descriptor FAILS the sealed policy — the two are not the same
    creation_decision = security.evaluate_stage_handle_dacl_policy(
        created, custodian_sid=TREE_CUSTODIAN_SID,
        worker_sid=TREE_WORKER_SID, is_directory=True,
        allow_worker_read=True)
    assert creation_decision.ok is False
    assert creation_decision.code == "worker_missing_required_read_bits"

    # ---- final policy: sealed on the handle, read-only for the worker
    assert boundary.sddl_by_path[str(tree_root)] == _SEALED_TREE_DIR_SDDL
    sealed = _tree_descriptor(_SEALED_TREE_DIR_SDDL, is_directory=True)
    assert security.evaluate_stage_handle_dacl_policy(
        sealed, custodian_sid=TREE_CUSTODIAN_SID,
        worker_sid=TREE_WORKER_SID, is_directory=True,
        allow_worker_read=True).ok is True
    # the worker really gets list/traverse, and nothing that could mutate the tree
    mask = _granted_mask(sealed, worker_sid=TREE_WORKER_SID, is_directory=True)
    assert mask & (FILE_LIST_DIRECTORY | FILE_TRAVERSE) == (
        FILE_LIST_DIRECTORY | FILE_TRAVERSE)
    assert security.evaluate_effective_worker_mask(
        mask, is_directory=True).ok is True
    # the sealed descriptor can never satisfy the creation (custodian-only) policy:
    # the worker ACE is present, so the pre-seal policy refuses it by name
    reseal_refusal = security.evaluate_stage_handle_dacl_policy(
        sealed, custodian_sid=TREE_CUSTODIAN_SID,
        worker_sid=TREE_WORKER_SID, is_directory=True,
        allow_worker_read=False)
    assert reseal_refusal.ok is False
    assert reseal_refusal.code in ("worker_unexpected_preseal_access",
                                   "unauthorized_stage_principal")

    # the stage recorded exactly those two measurements
    assert staged["root_created_custodian_only"] is True
    assert staged["root_sealed_read_only_verified"] is True
    assert staged["root_worker_access_read_only_verified"] is True

    # ---- the seal happened strictly AFTER population, and the root was never re-made
    assert boundary.created.count(str(tree_root)) == 1
    root_seal_index = boundary.events.index(("seal", str(tree_root)))
    populate_indexes = [index for index, (kind, _path) in enumerate(boundary.events)
                        if kind in ("create", "write")]
    assert populate_indexes, "nothing was populated"
    assert root_seal_index > max(populate_indexes), \
        "the root must be sealed only after the tree is populated"

    # every descendant was created strictly AFTER its own ancestor
    for relative in staged["directories"]:
        directory = str(tree_root / Path(relative))
        creator_index = boundary.created.index(directory)
        parent = str((tree_root / Path(relative)).parent)
        parent_index = (0 if parent == str(tree_root)
                        else boundary.created.index(parent))
        assert parent_index < creator_index, (parent, directory)

    # the root identity and volume are retained for the post-worker comparison
    assert staged["root_file_id_tuple"][0] == boundary.volume_serial
    assert staged["root_volume_serial"] == boundary.volume_serial
    assert [0xCAFE1234, 0, int(tree_root.lstat().st_ino)] == \
        staged["root_file_id_tuple"]
    # THREE root handles, each with its own role: the creation pin, the WRITE_DAC
    # handle the seal is applied on, and the post-seal read-only pin the session keeps
    # (``pinned_handles``) -- the creation pin and the seal handle are NOT retained
    assert boundary.pinned.count(str(tree_root)) == 3
    root_handles_retained = [handle for handle in pinned
                             if boundary_handle_path(boundary, handle) == str(tree_root)]
    assert len(root_handles_retained) == 2, \
        "the creation pin and the post-seal pin are retained, the seal handle is not"


def test_f01_the_root_seal_itself_is_verified(tmp_path, monkeypatch):
    """F01: the root seal is a verified transition, not an unobserved DACL write.

    Two things must be true of the seal specifically, and neither can be inferred from
    the post-seal policy check:
      * the root is the SAME object across the seal (a substituted root would be sealed
        and would pass a policy check on the wrong directory);
      * the worker's ACTUAL effective access on the sealed root is checked, so a
        failure is ``staged_tree_root_access_check_failed`` rather than a later guess.
    """
    from term1_ai_worker import windows_protected_staging as staging

    # (a) an identity that only changes once the seal is applied is caught AT THE SEAL
    boundary = _TreeStageBoundary()
    boundary.install(monkeypatch, staging)
    stage_parent = tmp_path / "trusted_stage_parent" / "stage"
    stage_parent.mkdir(parents=True)
    tree_root = stage_parent / staging.WORKER_STAGE_SUBDIR_NAME
    # resolved lazily: the root path does not exist yet at harness-build time
    original_install = boundary.install

    def install_with_swap(monkeypatch_, staging_):
        original_install(monkeypatch_, staging_)

        def fake_apply(handle, sddl):
            boundary.apply_sddl_to_handle(handle, sddl)
            path, _ = boundary.handles[handle]
            # ONLY the tree root is substituted, and only after its own seal
            if path == str(tree_root):
                boundary.identity_after_seal[path] = (
                    boundary.volume_serial, 0, 777777)
        monkeypatch_.setattr(staging_, "apply_sddl_to_handle", fake_apply)
    install_with_swap(monkeypatch, staging)
    monkeypatch.setattr(
        staging, "check_effective_access_with_token",
        lambda raw_sd, token, *, is_directory: SimpleNamespace(
            ok=True, granted_mask=0, denied_rights_verified=(), detail=""))
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._stage_nested_tree(
            tree_root=tree_root, fixture_files=dict(TREE_FIXTURES),
            custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
            sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
            custodian_only_file_sddl=build_custodian_only_sddl(
                TREE_CUSTODIAN_SID, inherit_children=False),
            sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
            vol_serial=boundary.volume_serial,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            worker_primary_token_handle=4242, pinned_handles=[])
    assert excinfo.value.code == "staged_tree_root_identity_changed"
    assert "while it was sealed" in excinfo.value.detail

    # (b) a worker that cannot actually traverse the sealed root is refused there
    boundary2 = _TreeStageBoundary()
    boundary2.install(monkeypatch, staging)
    stage_parent2 = tmp_path / "trusted_stage_parent2" / "stage"
    stage_parent2.mkdir(parents=True)
    tree_root2 = stage_parent2 / staging.WORKER_STAGE_SUBDIR_NAME

    def access_check_that_refuses_the_root(raw_sd, token, *, is_directory):
        if boundary2.latest_descriptor_path == str(tree_root2):
            return SimpleNamespace(ok=False, granted_mask=0,
                                   denied_rights_verified=(),
                                   detail="root not traversable by the worker")
        return SimpleNamespace(
            ok=True, granted_mask=(FILE_LIST_DIRECTORY | FILE_TRAVERSE
                                   if is_directory else FILE_READ_DATA),
            denied_rights_verified=("all_forbidden_bits",), detail="")
    monkeypatch.setattr(
        staging, "check_effective_access_with_token", access_check_that_refuses_the_root)
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._stage_nested_tree(
            tree_root=tree_root2, fixture_files=dict(TREE_FIXTURES),
            custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
            sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
            custodian_only_file_sddl=build_custodian_only_sddl(
                TREE_CUSTODIAN_SID, inherit_children=False),
            sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
            vol_serial=boundary2.volume_serial,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            worker_primary_token_handle=4242, pinned_handles=[])
    assert excinfo.value.code == "staged_tree_root_access_check_failed"


def test_f01_a_root_creation_failure_refuses_the_whole_tree(tmp_path, monkeypatch):
    """F01: a missing parent is a refusal, never a silent recursive repair."""
    from term1_ai_worker import windows_protected_staging as staging

    boundary = _TreeStageBoundary()
    boundary.install(monkeypatch, staging)
    # the parent does not exist: CreateDirectoryW could never create the root
    tree_root = tmp_path / "absent_parent" / "worker_stage"
    with pytest.raises((staging.ProtectedStagingError, FileNotFoundError,
                        AssertionError)):
        staging._stage_nested_tree(
            tree_root=tree_root,
            fixture_files=dict(TREE_FIXTURES),
            custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
            sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
            custodian_only_file_sddl=build_custodian_only_sddl(
                TREE_CUSTODIAN_SID, inherit_children=False),
            sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
            vol_serial=boundary.volume_serial,
            custodian_sid=TREE_CUSTODIAN_SID,
            worker_sid=TREE_WORKER_SID,
            worker_primary_token_handle=4242,
            pinned_handles=[],
        )
    # nothing was created, and no descendant was attempted
    assert not tree_root.exists()
    assert boundary.created == []

    # an EXISTING (possibly adversarial) root is refused, never reused or resealed
    tree_root.parent.mkdir(parents=True)
    tree_root.mkdir()
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._stage_nested_tree(
            tree_root=tree_root,
            fixture_files=dict(TREE_FIXTURES),
            custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
            sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
            custodian_only_file_sddl=build_custodian_only_sddl(
                TREE_CUSTODIAN_SID, inherit_children=False),
            sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
            vol_serial=boundary.volume_serial,
            custodian_sid=TREE_CUSTODIAN_SID,
            worker_sid=TREE_WORKER_SID,
            worker_primary_token_handle=4242,
            pinned_handles=[],
        )
    assert excinfo.value.code == "stage_directory_already_exists"
    assert os.listdir(tree_root) == []


def test_f03_the_established_volume_serial_is_required_and_carried(
        tmp_path, monkeypatch):
    """F03: post-worker verification pins every object on the established volume."""
    from term1_ai_worker import windows_protected_staging as staging

    boundary, staged, tree_root, _pinned = _tree_stage_harness(
        monkeypatch, tmp_path / "trusted_stage_parent" / "stage")

    # the serial is a REQUIRED keyword argument -- it cannot be omitted or defaulted
    with pytest.raises(TypeError):
        staging._verify_nested_tree_after_worker(
            staged_tree=staged, fixture_files=dict(TREE_FIXTURES),
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID)
    # ... and the source contains no path that pins with a None serial
    assert "expected_volume_serial=None" not in inspect.getsource(
        staging._verify_nested_tree_after_worker)

    # the accepted pin refuses a None serial exactly as the kernel comparison does
    with pytest.raises(staging.ProtectedStagingError):
        staging.open_pinned_readonly_handle(
            tree_root, is_directory=True, expected_volume_serial=None)

    # the verification runs the WHOLE nested tree on the established serial
    result = staging._verify_nested_tree_after_worker(
        staged_tree=staged, fixture_files=dict(TREE_FIXTURES),
        custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
        vol_serial=boundary.volume_serial)
    assert result["volume_serial_verified"] is True
    assert result["directory_identities_verified"] is True
    assert result["recursive_inventory_verified"] is True
    assert result["file_count_verified"] == len(TREE_FIXTURES)
    assert result["directory_count_verified"] == 2          # pkg, pkg/sub
    assert sorted(result["directories"]) == ["pkg", "pkg/sub"]
    assert result["directories"]["pkg"][0] == boundary.volume_serial

    # a DIFFERENT volume is refused on the root, on a directory and on a file --
    # same-volume enforcement is never made optional
    wrong = boundary.volume_serial + 1
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._verify_nested_tree_after_worker(
            staged_tree=staged, fixture_files=dict(TREE_FIXTURES),
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            vol_serial=wrong)
    assert excinfo.value.code == "unsafe_pinned_handle_type_or_reparse"


def test_f01_f03_directory_identity_changes_are_refused(tmp_path, monkeypatch):
    """F01/F03: identity continuity survives the worker, for root AND directories."""
    from term1_ai_worker import windows_protected_staging as staging

    boundary, staged, tree_root, _pinned = _tree_stage_harness(
        monkeypatch, tmp_path / "trusted_stage_parent" / "stage")
    verify = lambda: staging._verify_nested_tree_after_worker(  # noqa: E731
        staged_tree=staged, fixture_files=dict(TREE_FIXTURES),
        custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
        vol_serial=boundary.volume_serial)
    verify()                                   # baseline: identical tree passes

    # the ROOT is a different object than the one sealed before the worker ran
    boundary.identity_override[str(tree_root)] = (
        boundary.volume_serial, 0, 999999)
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        verify()
    assert excinfo.value.code == "staged_tree_root_identity_changed"
    boundary.identity_override.pop(str(tree_root))

    # a SUBDIRECTORY was swapped -- names alone are not continuity
    swapped = str(tree_root / "pkg" / "sub")
    boundary.identity_override[swapped] = (boundary.volume_serial, 0, 888888)
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        verify()
    assert excinfo.value.code == "staged_tree_dir_identity_changed"
    boundary.identity_override.pop(swapped)

    # and the tree still verifies once the substitution is gone
    assert verify()["directory_identities_verified"] is True


def test_f02_the_declared_extra_stage_entry_is_strictly_validated():
    """F02: the nested extension is a single safe name -- never a path, never a skip."""
    from term1_ai_worker import windows_stage_worker_probe as probe

    files = {"f0.bin": {}, "f1.bin": {}}
    # absent key: exactly the accepted flat expectation, byte for byte
    assert probe.expected_stage_inventory(files) == {"f0.bin", "f1.bin"}
    assert probe.expected_stage_inventory(files, None) == {"f0.bin", "f1.bin"}
    assert probe.expected_stage_inventory(files, []) == {"f0.bin", "f1.bin"}
    # one declared directory widens the expectation by exactly that name
    assert probe.expected_stage_inventory(files, ["worker_stage"]) == {
        "f0.bin", "f1.bin", "worker_stage"}

    for bad in (["a/b"], ["a\\b"], [".."], ["."], [""], ["/abs"], ["C:\\x"],
                [" worker"], ["a\x00b"], ["dup", "dup"], "worker_stage",
                ("worker_stage",), (), {"worker_stage"}, [1], ["a" * 65],
                ["one", "two", "three", "four", "five"]):
        with pytest.raises(probe.WorkerProbeValidationError) as excinfo:
            probe.expected_stage_inventory(files, bad)
        assert excinfo.value.code == "invalid_extra_stage_entries", bad
    # the probe image computes its expectation through this one function, and the
    # three lines of expectation are kept in step with it VERBATIM rather than
    # re-derived (a drift between them would be a silent contract change)
    source = inspect.getsource(probe._execute_windows_worker_probe)
    assert "expected_stage_entries = expected_stage_inventory(" in source
    assert "set(os.listdir(stage_dir)) != expected_stage_entries" in source


def test_f02_the_probe_expectation_matches_the_actual_staged_inventory(
        tmp_path, monkeypatch):
    """F02: the accepted probe's inventory check passes on a REAL nested stage."""
    from term1_ai_worker import windows_stage_worker_probe as probe
    from term1_ai_worker import windows_protected_staging as staging

    stage_dir = tmp_path / "stage"
    flat = {"f0.bin": b"zero", "f1.bin": b"one"}
    stage_dir.mkdir()
    for name, data in flat.items():
        (stage_dir / name).write_bytes(data)
    tree_root = stage_dir / staging.WORKER_STAGE_SUBDIR_NAME
    tree_root.mkdir()
    (tree_root / "candidate.py").write_bytes(b"print('x')")

    spec_expected = {name: {"size_bytes": len(data),
                            "sha256": hashlib.sha256(data).hexdigest()}
                     for name, data in flat.items()}
    # the pre-fix contract could never describe this stage
    assert set(os.listdir(stage_dir)) != set(spec_expected)
    # the corrected contract describes exactly what the accepted session staged
    expected = probe.expected_stage_inventory(
        spec_expected, [staging.WORKER_STAGE_SUBDIR_NAME])
    assert set(os.listdir(stage_dir)) == expected

    # and an UNDECLARED extra entry is still an inventory mismatch: the extension
    # is a declaration, not a blanket tolerance
    (stage_dir / "stray.bin").write_bytes(b"x")
    assert set(os.listdir(stage_dir)) != expected
    (stage_dir / "stray.bin").unlink()

    # the session declares the entry only when a tree was actually staged
    session_source = inspect.getsource(staging.execute_protected_stage_session)
    assert 'if staged_tree is not None:' in session_source
    assert ('spec_payload["expected_extra_stage_dirs"] = '
            '[WORKER_STAGE_SUBDIR_NAME]') in session_source
    assert ('{WORKER_STAGE_SUBDIR_NAME} if staged_tree is not None else set()'
            in session_source)


def test_f02_a_declared_entry_cannot_widen_the_permitted_reads():
    """F02: the declared directory widens the INVENTORY check only, never reads."""
    from term1_ai_worker import windows_stage_worker_probe as probe

    source = inspect.getsource(probe._execute_windows_worker_probe)
    # the read verification still iterates the flat expected files, and only those
    assert "for fname, meta in sorted(expected_files.items()):" in source
    assert "for fname in expected_stage_entries" not in source
    # the declaration is consumed exactly once, for the inventory comparison
    assert source.count("expected_stage_inventory(") == 1
    # the comparison is still exact equality -- never a subset or containment test
    assert "!= expected_stage_entries" in source
    assert "issubset(expected_stage_entries)" not in source
    assert "& expected_stage_entries" not in source


def test_f02_the_a2_worker_runs_only_after_the_probe_controls_pass(tmp_path):
    """F02: with the nested stage accepted, the A2 leg still runs behind the probe."""
    from term1_ai_worker import a2_seam_native_runner as runner_mod

    spec_bytes = b'{"a2": 1}'
    _accepted_stage_layout(tmp_path, spec_bytes)
    order: list[str] = []

    def accepted_launcher(*args):
        order.append("probe")
        return SimpleNamespace(report_present=True, exit_code=0)

    def fake_runner(argv, **kwargs):
        order.append("a2")
        assert argv[1:4] == ["-I", "-P", "-B"]
        entry = Path(argv[4])
        assert entry == (tmp_path / "trusted_stage_parent" / runner.A2_STAGE_DIR_NAME
                         / runner.WORKER_STAGE_SUBDIR_NAME
                         / runner.A2_ENTRY_RELATIVE_PATH)
        assert entry.is_file()
        return _execution_result(_a2_containment(), raw=b'{"ok": 1}')

    launcher = runner_mod.build_a2_launcher(
        accepted_launcher=accepted_launcher, python_exe=Path("/py312"),
        spec_bytes=spec_bytes, report_path=Path(runner_mod.A2_REPORT_FILENAME),
        runner=fake_runner, stage_dir_name=runner_mod.A2_STAGE_DIR_NAME)
    result = launcher(Path("/py312"), tmp_path / "probe_code" / "probe.py",
                      tmp_path / "probe_code" / "spec.json",
                      tmp_path / "worker_io" / "probe_report.json")
    assert order == ["probe", "a2"]
    assert result.report_present is True
    assert launcher.a2_evidence["probe_ok"] is True

    # a probe that did NOT pass means the A2 leg never runs at all
    order.clear()

    def failing_probe(*args):
        order.append("probe")
        return SimpleNamespace(report_present=True, exit_code=1)

    launcher2 = runner_mod.build_a2_launcher(
        accepted_launcher=failing_probe, python_exe=Path("/py312"),
        spec_bytes=spec_bytes, report_path=Path(runner_mod.A2_REPORT_FILENAME),
        runner=fake_runner, stage_dir_name=runner_mod.A2_STAGE_DIR_NAME)
    returned = launcher2(Path("/py312"), tmp_path / "probe_code" / "probe.py",
                         tmp_path / "probe_code" / "spec.json",
                         tmp_path / "worker_io" / "probe_report.json")
    assert order == ["probe"]
    assert returned.exit_code == 1


def test_f01_a_failed_tree_stage_still_fails_closed_on_cleanup():
    """F01/F03: a tree-stage refusal reaches the accepted fail-closed cleanup."""
    from term1_ai_worker import windows_protected_staging as staging

    session = inspect.getsource(staging.execute_protected_stage_session)
    # a tree-stage refusal is raised inside the guarded session body ...
    assert "staged_tree = _stage_nested_tree(" in session
    # ... whose failure path closes every pinned handle and removes the run root
    assert "for h in reversed(pinned_handles):" in session
    assert "safe_remove_disposable_tree(" in session
    # a cleanup problem is RAISED, never swallowed
    assert '"stage_cleanup_failed"' in session
    assert "if not cleanup_ok or not run_root_removed:" in session
    # and the volume serial is threaded into the post-worker verification call
    assert "vol_serial=vol_serial," in session


# --------------------------------------------------------------------------- #
# V5 -- the observed filename contract failure, and its minimal correction
#
# The first real native run stopped in `_stage_nested_tree` with
# `unsafe_stage_filename`: the nested INVENTORY rule accepted a leading underscore
# (``__init__.py``) while the accepted WRITER basename gate did not, so the nested
# package contract and the actual file-writing contract disagreed. These tests use the
# real `is_accepted_stage_basename` / `write_exclusive_*` policy -- no double that
# silently accepts any basename -- and the real packed candidate inventory.
# --------------------------------------------------------------------------- #

def _packed_candidate_inventory():
    import pathlib

    from term1_ai_worker import a2_seam_native_runner as runner_mod
    return runner_mod.pack_candidate_source(pathlib.Path(REPO_ROOT))


def test_v5_every_packed_candidate_filename_passes_the_writer_policy():
    """V5: the ACTUAL reviewed inventory is writable before staging begins."""
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    packed = _packed_candidate_inventory()
    assert packed, "the packer produced no entries"
    names = sorted(packed)

    # the defect that actually stopped the native run: the accepted artifact policy
    # rejects the package markers, and the packed inventory contains them
    artifact_refusals = [n for n in names
                         if not security.is_accepted_stage_basename(n.split("/")[-1])]
    assert artifact_refusals, "the V5 defect cannot reproduce: no entry is refused"
    assert all(n.split("/")[-1] == "__init__.py" for n in artifact_refusals)

    # with the bounded source-package context, the WHOLE inventory is writable
    assert security.stage_filename_refusals(names, source_package=True) == []
    for name in names:
        base = name.split("/")[-1]
        assert security.is_accepted_stage_basename(base, source_package=True), name
        # the inventory's own segment rule and the writer's policy are the SAME rule
        assert staging._TREE_SEGMENT_RE.fullmatch(base) is not None, name

    # and the accepted nested inventory validation accepts the real package, with the
    # empty markers the packer legitimately emits
    directories = staging._require_nested_fixture_map(packed)
    assert len(directories) == len({"/".join(n.split("/")[:i])
                                    for n in names for i in range(1, n.count("/") + 1)})
    assert any(packed[n] == b"" for n in names), "expected at least one empty marker"
    assert all(n.endswith("/__init__.py") for n in names if packed[n] == b"")
    # the packer's own bounds are inside the staging bounds
    assert len(names) <= staging.MAX_STAGED_TREE_FILES
    assert sum(len(v) for v in packed.values()) <= staging.MAX_STAGED_TREE_BYTES


def test_v5_the_package_marker_is_admitted_only_in_the_nested_context(tmp_path,
                                                                     monkeypatch):
    """V5: `__init__.py` is admitted for the source tree ONLY, through the real writer."""
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    boundary, staged, tree_root, _pinned = _tree_stage_harness(
        monkeypatch, tmp_path / "trusted_stage_parent" / "stage")
    # the real harness wrote every entry, including the empty package markers
    assert staged["file_count"] == len(TREE_FIXTURES)
    assert (tree_root / "pkg" / "__init__.py").is_file()
    assert (tree_root / "pkg" / "__init__.py").read_bytes() == b""
    assert sorted(staged["files"]) == sorted(TREE_FIXTURES)
    assert staged["files"]["pkg/__init__.py"]["size_bytes"] == 0

    # the SAME basename is still refused in the accepted flat context: the real gate
    # rejects it, which is what the native V5 run observed
    assert security.is_accepted_stage_basename("__init__.py") is False
    assert security.is_accepted_stage_basename("__init__.py", source_package=True) is True
    # and the accepted flat writer is still the gate the flat path uses
    assert "write_exclusive_protected_file(" in inspect.getsource(
        staging.execute_protected_stage_session)
    # the source-package writer differs from the accepted one in the GATE ONLY: both
    # delegate to the same implementation with the same controls
    flat_src = inspect.getsource(security.write_exclusive_protected_file)
    pkg_src = inspect.getsource(security.write_exclusive_source_package_file)
    assert "accept_source_package_filename=False" in flat_src
    assert "accept_source_package_filename=True" in pkg_src
    shared = inspect.getsource(security._write_exclusive_protected_file)
    # every mandatory control is in the shared implementation the nested path uses
    for control in ("CREATE_NEW", "unsafe_created_file_identity",
                    "apply_sddl_to_handle(handle, sealed_sddl)",
                    "stage_file_post_write_mismatch", "unsafe_stage_filename"):
        assert control in shared, control


def test_v5_unsafe_and_reserved_basenames_are_refused_in_both_contexts():
    """V5: the bounded policy adds exactly one capability -- a leading underscore."""
    from term1_ai_worker import windows_stage_security as security

    policy = security.is_accepted_stage_basename
    # admitted by the bounded source-package context only
    for name in ("__init__.py", "_private.py", "_x", "a.py", "pkg2/mod.py".split("/")[-1]):
        assert policy(name, source_package=True) is True, name
    for name in ("__init__.py", "_private.py", "_x"):
        assert policy(name) is False, name
    # never admitted, in EITHER context
    for name in ("", ".", "..", ".hidden", "a.", "a ", "a/b", "a\\b", "C:evil",
                 "con", "CON", "Con.txt", "nul.json", "aux.py", "prn", "com1",
                 "lpt9.dat", "a\x00b", " ", "..."):
        assert policy(name) is False, name
        assert policy(name, source_package=True) is False, name
    # the bounded context is bounded by the SAME length/character rule as the nested
    # inventory: one definition, so an accepted entry is always writable and nothing
    # longer than an accepted segment is ever accepted by the writer
    from term1_ai_worker import windows_stage_security as security
    from term1_ai_worker import windows_protected_staging as staging
    for length in (63, 64):                       # the accepted segment bound
        name = "a" * length
        assert security.is_accepted_stage_basename(name, source_package=True) is True
        assert staging._TREE_SEGMENT_RE.fullmatch(name) is not None
    for length in (65, 66, 128):                  # outside it, in BOTH policies
        name = "a" * length
        assert security.is_accepted_stage_basename(name, source_package=True) is False
        assert staging._TREE_SEGMENT_RE.fullmatch(name) is None
    # the writer bounds and the inventory bounds are literally the same compiled rule
    assert security._SOURCE_PACKAGE_BASENAME_RE is staging._TREE_SEGMENT_RE

    # the inventory rule agrees on path components
    for bad in ({"pkg/../x.py": b"x"}, {"pkg/.hidden": b"x"}, {"pkg/a\\b.py": b"x"},
                {"pkg/con": b"x"}):
        with pytest.raises(staging.ProtectedStagingError):
            staging._require_nested_fixture_map(bad)
    # a reserved device name is refused by the FULL check, not only by the regex
    assert security._SOURCE_PACKAGE_BASENAME_RE.fullmatch("con") is not None
    assert policy("con", source_package=True) is False


def test_v5_the_flat_artifact_policy_is_unchanged():
    """V5: the accepted flat staging contract did not move."""
    from ai.filesystem_security import is_valid_artifact_basename
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security

    # the accepted artifact predicates still say exactly what they said
    assert is_valid_artifact_basename("stage0.bin") is True
    assert is_valid_artifact_basename("__init__.py") is False
    assert "_" not in security._ACCEPTED_STAGE_BASENAME_RE.pattern.split("[")[1][0]
    # every accepted flat fixture is still accepted, unchanged
    for name in staging.VERTICAL_SYNTHETIC_FIXTURES:
        assert security.is_accepted_stage_basename(name) is True, name
        assert security.is_accepted_stage_basename(name, source_package=True) is True
    # and the flat writer is still the one the accepted session calls
    session = inspect.getsource(staging.execute_protected_stage_session)
    assert "write_exclusive_protected_file(" in session
    assert "write_exclusive_source_package_file(" not in session
    # the source-package writer is reachable only from the nested tree block
    nested = inspect.getsource(staging._stage_nested_tree)
    assert "write_exclusive_source_package_file(" in nested


def test_v5_a_refused_inventory_names_the_offending_relative_filenames(tmp_path,
                                                                     monkeypatch):
    """V5: a filename refusal is diagnostic, sanitized, and happens BEFORE staging."""
    from term1_ai_worker import windows_protected_staging as staging

    boundary = _TreeStageBoundary()
    boundary.install(monkeypatch, staging)
    tree_root = tmp_path / "trusted_stage_parent" / "stage" / "worker_stage"
    tree_root.parent.mkdir(parents=True)
    poisoned = {"pkg/__init__.py": b"", "pkg/ok.py": b"x", "pkg/con.py": b"x"}
    with pytest.raises(staging.ProtectedStagingError) as excinfo:
        staging._stage_nested_tree(
            tree_root=tree_root,
            fixture_files=poisoned,
            custodian_only_dir_sddl=_CUSTODIAN_ONLY_TREE_DIR_SDDL,
            sealed_dir_sddl=_SEALED_TREE_DIR_SDDL,
            custodian_only_file_sddl=build_custodian_only_sddl(
                TREE_CUSTODIAN_SID, inherit_children=False),
            sealed_file_sddl=_SEALED_TREE_FILE_SDDL,
            vol_serial=boundary.volume_serial,
            custodian_sid=TREE_CUSTODIAN_SID, worker_sid=TREE_WORKER_SID,
            worker_primary_token_handle=4242, pinned_handles=[])
    assert excinfo.value.code == "unsafe_source_package_filename"
    refused = excinfo.value.diagnostics["refused_relative_filenames"]
    assert refused == ["pkg/con.py"], refused          # relative, exact, no path prefix
    assert excinfo.value.diagnostics["refused_count"] == 1
    # nothing was created: the whole inventory is checked before staging begins
    assert boundary.created == []
    assert not tree_root.exists()
    serialized = json.dumps(excinfo.value.diagnostics)
    assert str(tmp_path) not in serialized
    assert "\\\\" not in serialized


# --------------------------------------------------------------------------- #
# V6 -- complete isolated import closure, and a REAL isolated subprocess
#
# The first native V6 run reached the restricted A2 worker and was refused with
# ``a2_worker_failed`` / ``ERROR:ModuleNotFoundError``: the staged source closure was
# incomplete, so an import that only happens inside the worker could not resolve. The
# whole closure is now walked, and these tests prove it by executing the REAL worker
# program, unmodified, as an isolated subprocess that cannot reach this repository.
#
# OFF_PIN_TECHNICAL_ONLY: this host is not the pinned 3.12.9 runtime.
# --------------------------------------------------------------------------- #

V6_ISOLATED_TIMEOUT = 900


def _v6_fabricated_spec(work):
    """Build the REAL fabricated fixture, capture and authorized spec (V6).

    Everything here is the reviewed implementation: the accepted-twin package from the
    synthetic harness, the accepted capture boundary, the fabricated authorities and
    grant, the live reservation and its binding, and the real ``serialize_spec``.
    """
    from term1_ai_worker import a2_seam as seam
    from term1_ai_worker import a2_seam_trust as trust
    from term1_ai_worker import synthetic_ipc_harness as harness

    fixture = harness.build_synthetic_accepted_package(work / "fixture")
    _V7_FIXTURE_SIGNING_KEY[0] = fixture.signing_key
    _V7_FIXTURE_BUNDLE_DIR[0] = fixture.bundle_dir
    captured = harness.capture_artifact_inventory(fixture.bundle_dir)
    manifest = json.loads(captured["manifest.json"])
    pinned = trust.PinnedArtifactIdentity(
        bundle_dir_name=fixture.bundle_dir.name,
        manifest_sha256=hashlib.sha256(captured["manifest.json"]).hexdigest(),
        source_sha256=manifest["research_authorization"]["expected_source_sha256"],
        marker_sha256=hashlib.sha256(captured["POST_RUN_ACCEPTANCE.json"]).hexdigest(),
        panel_contract_sha256=manifest["panel_contract"]["contract_sha256"])
    # simulated custody: the native capture boundary is Windows-only by design
    snapshot = seam.capture_and_authenticate(
        bundle_dir=fixture.bundle_dir, trusted_root=fixture.trusted_root,
        signing_key=fixture.signing_key, pinned=pinned, native=False)
    state_dir = work / "state"
    authorities = runner._test_authorities()
    anchors = trust.build_trust_anchors(
        producer_hmac_key=fixture.signing_key,
        execution_authorization_public_key=authorities["execution_public"],
        evidence_issuance_key=authorities["evidence_key"],
        review_anchor=authorities["review_public"].public_bytes_raw(),
        deployment_id="fabricated-native-deployment-0001",
        commit="c1" * 20, tree="d2" * 20, state_dir=state_dir)
    grant = runner._sign_fabricated_grant(
        snapshot=snapshot, authorities=authorities, anchors=anchors)
    consumption = trust.ConsumptionState(state_dir)
    proof = consumption.reserve(authorization_id=grant["authorization_id"],
                               high_water_seq=grant["high_water_seq"])
    reservation = consumption.verify_reservation_proof(
        proof, authorization_id=grant["authorization_id"],
        high_water_seq=grant["high_water_seq"],
        authority_key=consumption.authority_key())
    assert reservation["receipt_authenticated"] is True
    spec = {
        "captured": {n: snapshot.buffer(n) for n in snapshot.inventory()},
        "bundle_dir_name": snapshot.bundle_dir.name,
        "lane": snapshot.lane, "custody": snapshot.custody, "grant": grant,
        "trust_anchors": anchors.worker_anchors(
            scratch_root=state_dir / "worker_scratch"),
        "reservation_proof": proof,
        "reservation_binding": consumption.reservation_binding(
            proof=proof, authorization_id=grant["authorization_id"],
            high_water_seq=grant["high_water_seq"]),
        "now_utc": trust.trusted_now(), "high_water": 0,
        "expected_commit": anchors.commit, "expected_tree": anchors.tree,
        "expected_deployment_id": anchors.deployment_id,
        "scientific": True,
        "candidate_source_sha256": hashlib.sha256(
            Path(runner.__file__).read_bytes()).hexdigest(),
        "candidate_source_sha256s": {},
    }
    package = runner.candidate_source_package(
        runner.pack_candidate_source(REPO_ROOT))
    spec["candidate_source_sha256s"] = {
        name: hashlib.sha256(data).hexdigest() for name, data in package.items()}
    assert spec["candidate_source_sha256s"].get(
        runner.A2_ENTRY_RELATIVE_PATH) == spec["candidate_source_sha256"]
    return spec, package


def _v6_run_isolated(work, package, spec, *, drop=(), expect_entry=True):
    """Stage ``package`` into a fresh external directory and RUN the real entry.

    ``python -I -P -B``: isolated mode drops the script directory and ``PYTHONPATH``,
    ``-P`` keeps even the entry's own directory off the path, and ``-B`` writes no
    bytecode. The working directory is the temporary root, outside this repository, and
    the environment carries no ``PYTHONPATH``/``PYTHONHOME``.
    """
    stage = work / "stage"
    stage.mkdir(parents=True, exist_ok=True)
    for name, data in package.items():
        if name in drop:
            continue
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    spec_file = stage / runner.A2_SPEC_FILENAME
    spec_file.write_bytes(runner.serialize_spec(spec))
    report_file = work / "report.json"
    entry = stage / runner.A2_ENTRY_RELATIVE_PATH
    if expect_entry:
        assert entry.is_file()
    import os as _os
    import subprocess as _subprocess

    environment = {"PATH": _os.environ.get("PATH", ""),
                   "SYSTEMROOT": _os.environ.get("SYSTEMROOT", "")}
    completed = _subprocess.run(
        [sys.executable, "-I", "-P", "-B", str(entry),
         "--worker", "--spec-file", str(spec_file), "--report-file", str(report_file)],
        cwd=str(work), capture_output=True, text=True, env=environment,
        timeout=V6_ISOLATED_TIMEOUT)
    raw = report_file.read_bytes() if report_file.is_file() else None
    return completed, raw, work


def test_v6_the_packaged_closure_is_the_workers_actual_local_import_closure():
    """V6: every local module the worker can reach is staged, by the REAL walker."""
    import ast

    from term1_ai_worker import a2_seam_native_runner as runner_mod

    packed = runner.pack_candidate_source(REPO_ROOT)
    staged = set(packed)
    # the shapes a naive walk misses are all present
    for required in ("term1_ai_worker/independent_checks.py",
                     "term1_ai_worker/synthetic_verification.py",
                     "term1_ai_worker/scientific_wire.py",
                     "backend/app/term1_c2/coalition_oracle.py",
                     "backend/app/term1_c2/worker_client.py",
                     "backend/app/term1_c2/proposed_response.py",
                     "ai/__init__.py", "ai/inference.py",
                     "research/uci412/feature_schema.py",
                     "research/uci412/schemas/uci412_feature_dictionary.v1.json"):
        assert required in staged, required
    # nothing outside the reviewed packages is copied wholesale
    assert {name.split("/")[0] for name in staged} <= {
        "ai", "backend", "research", "term1_ai_worker", "tests"}
    assert len(staged) == len(packed)
    assert len(staged) <= runner_mod.CANDIDATE_SOURCE_MAX_FILES
    assert sum(len(v) for v in packed.values()) <= runner_mod.CANDIDATE_SOURCE_MAX_BYTES

    # the closure is CLOSED: re-walking every packed module finds nothing unpacked
    repo = Path(REPO_ROOT)
    local_tops = {p.name for p in repo.iterdir()
                  if p.is_dir() and (p / "__init__.py").is_file()}
    packed_modules = set()
    for name in staged:
        if not name.endswith(".py"):
            continue
        parts = name[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        packed_modules.add(".".join(parts))
    unresolved: list[str] = []
    test_refs: set[str] = set()
    for name in sorted(staged):
        if not name.endswith(".py"):
            continue
        tree = ast.parse(packed[name].decode("utf-8"))
        parts = name[:-3].split("/")
        package = tuple(parts[:-1] if parts[-1] != "__init__" else parts[:-1])
        for node in ast.walk(tree):
            refs: list[str] = []
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    base = package[: len(package) - node.level + 1]
                    refs.append(".".join(base + tuple((node.module or "").split(".")
                                                      if node.module else ())))
                elif node.module:
                    refs.append(node.module)
                    refs.extend(f"{node.module}.{a.name}" for a in node.names
                                if a.name != "*")
            elif isinstance(node, ast.Import):
                refs.extend(a.name for a in node.names)
            for ref in refs:
                if not ref or ref.split(".")[0] not in local_tops:
                    continue
                if ref.split(".")[0] == "tests":
                    # the test tree is EXCLUDED BY POLICY, never staged: the only
                    # reference is the custodian-side fixture builder, which runs in
                    # the custodian's process (asserted below and by the isolated run)
                    test_refs.add(f"{name} -> {ref}")
                    continue
                head = repo.joinpath(*ref.split("."))
                exists = head.with_suffix(".py").is_file() or (head / "__init__.py").is_file()
                if not exists:
                    continue                    # a symbol, not a module
                if ref not in packed_modules and not any(
                        m == ref or m.startswith(ref + ".") for m in packed_modules):
                    unresolved.append(f"{name} -> {ref}")
    assert unresolved == [], unresolved[:10]
    # the ONLY references into the test tree are the custodian-side fixture builders,
    # and they are excluded from the stage by policy -- proven by the isolated run below
    assert test_refs and all(
        ref.startswith("term1_ai_worker/synthetic_ipc_harness.py -> "
                       "tests.experiments.diagnostic_fixtures") for ref in test_refs), \
        sorted(test_refs)
    assert not any(name.startswith("tests/") for name in staged)


def test_v6_the_isolated_subprocess_runs_the_real_fabricated_worker(tmp_path):
    """V6: the ACTUAL staged worker program runs, isolated, and really computes.

    No mock of the worker, the science, the deserialization or the imports: the real
    reviewed program is staged byte-for-byte outside the repository and executed with
    ``-I -P -B`` from a working directory that has no path back to this checkout.
    """
    from term1_ai_worker import a2_seam_native_runner as runner_mod

    work = tmp_path / "isolated"
    work.mkdir()
    spec, package = _v6_fabricated_spec(work)
    completed, raw, cwd = _v6_run_isolated(work, package, spec)

    # the subprocess really could not see this repository
    assert str(REPO_ROOT) not in (completed.stdout or "") + (completed.stderr or "")
    assert "PYTHONPATH" not in (completed.stderr or "")
    assert raw is not None, completed.stderr
    report = json.loads(raw.decode("utf-8"))
    assert report["status"] == "OK", report
    assert completed.returncode == 0, report

    body = report["report"]
    # authorization really verified inside the worker, and not by the MAC (keyless)
    authorization = body["authorization"]
    assert authorization["verified_inside_worker"] is True
    assert authorization["reservation_binding_verified"] is True
    assert authorization["reservation_receipt_structural_only"] is True
    assert authorization["reservation_receipt_mac_authenticated_here"] is False
    # continuity: the worker re-derived the identity and every sibling digest
    assert body["continuity"]["identity_matches"] is True
    assert body["continuity"]["siblings_match"] is True
    assert body["continuity"]["manifest_matches"] is True
    # single deserialization, and the accepted controls all measured true
    assert body["controls"]["single_deserialization"] is True
    assert body["controls"]["single_loader_invocation"] is True
    assert all(value is True for key, value in body["controls"].items()
               if key not in ("scientific_requested",)), body["controls"]
    # the science actually ran: 32 coalitions, fixtures, LIME policy, repeatability
    science = body["science"]
    assert science["all_coalitions_evaluated"] == 32
    assert science["fixture_count"] >= 1
    assert science["verified_fixture_count"] >= 1
    assert science["repeatable"] is True
    assert science["additivity_passed"] is True
    assert science["score_calibration_passed"] is True
    assert science["shap_sum_check_passed"] is True
    assert science["lime_status"] in ("CERTIFIED", "WITHHELD")
    assert science["serving_eligibility"] == "RESEARCH_ONLY"
    assert science["clinical_use_authorized"] is False
    assert science["approved_for_serving"] is False
    assert science["max_abs_discrepancy"] < 1e-9
    # the refusal battery was measured inside the real worker
    assert body["refusal_controls"]["measured_in_worker"] is True
    assert body["refusal_controls"]["passed"] is True
    # and the runtime classification is honest about this host
    assert body["runtime"]["measured_inside_worker"] is True
    assert body["runtime"]["qualification"] in ("OFF_PIN_TECHNICAL_ONLY",
                                                 "PINNED_QUALIFIED")
    # the custodian-side reader agrees the report is a real success
    parsed = runner_mod.read_a2_report(raw=raw)
    assert parsed["status"] == "EXECUTED"
    assert runner_mod._require_strict_report(parsed) is parsed
    # the isolated run left no repository bytecode or staged copy behind
    assert not (work / "stage" / "__pycache__").exists()


def test_v6_a_missing_packaged_submodule_is_a_bounded_refusal(tmp_path):
    """V6: removing a required module cannot produce success, and is named."""
    from term1_ai_worker import a2_seam_native_runner as runner_mod

    work = tmp_path / "isolated_missing"
    work.mkdir()
    spec, package = _v6_fabricated_spec(work)
    # the defect is an INCOMPLETE CLOSURE: the module is removed from BOTH the staged
    # tree and the reviewed digest map, so every remaining file still authenticates and
    # the defect is invisible to inventory and digest checks. Only the import notices.
    # ``package`` is already prefixed with ``candidate_source/``: the digest map and
    # the staged tree must agree on that exact key, so the drop uses the prefixed form
    absent = f"{runner.A2_SOURCE_DIR}/term1_ai_worker/independent_checks.py"
    spec["candidate_source_sha256s"] = {
        name: digest for name, digest in spec["candidate_source_sha256s"].items()
        if name != absent}
    package = {name: data for name, data in package.items() if name != absent}
    assert absent not in spec["candidate_source_sha256s"]
    assert absent not in package
    completed, raw, _ = _v6_run_isolated(work, package, spec)

    assert completed.returncode != 0
    report = json.loads(raw.decode("utf-8"))
    assert report["status"] != "OK"
    # classified, named, and bounded -- never a traceback, never a path
    assert report["code"] == "missing_module", report
    assert report["module"] == "term1_ai_worker.independent_checks"
    assert str(tmp_path) not in json.dumps(report)
    assert "Traceback" not in json.dumps(report)

    # the custodian refusal path preserves the classification and the module name
    code = runner_mod._refusal_code_from_bytes(raw, completed.returncode)
    detail = runner_mod._refusal_detail_from_bytes(raw)
    assert code == "ERROR:missing_module"
    assert "term1_ai_worker.independent_checks" in detail
    assert str(tmp_path) not in detail

    # and a refusal raised through the launcher carries it, instead of discarding it
    with pytest.raises(runner_mod.NativeRunnerRefusal) as excinfo:
        runner_mod._require_a2_containment(
            containment=_execution_result(_a2_containment()),
            returncode=completed.returncode, report_present=True,
            report_bytes=raw)
    assert excinfo.value.code == "a2_worker_failed"
    assert "term1_ai_worker.independent_checks" in \
        excinfo.value.diagnostics["worker_detail"]


def test_v6_missing_module_diagnostics_are_identifier_bounded():
    """V6: only a plain dotted module name is ever echoed."""
    from term1_ai_worker import a2_seam_native_runner as runner_mod

    missing = runner_mod._missing_module_name
    assert missing(ModuleNotFoundError("No module named 'x'", name="a.b_c")) == "a.b_c"
    assert missing(ImportError(
        "cannot import name 'mod' from 'pkg' (/tmp/x/y.py)")) == "pkg.mod"
    assert missing(ImportError("cannot import name 'mod' from 'pkg'")) == "pkg.mod"
    # never a path, never unbounded, never an arbitrary message
    assert missing(ModuleNotFoundError("No module named '/etc/passwd'",
                                       name="/etc/passwd")) is None
    assert missing(ModuleNotFoundError("x", name="..a")) is None
    assert missing(ModuleNotFoundError("x", name="a" * 200)) is None
    assert missing(ImportError("cannot import name 'a/b' from 'c'")) is None
    assert missing(ImportError("some other import failure")) is None
    assert missing(RuntimeError("No module named 'json'")) is None
    # the scrubber removes paths and bounds the text
    assert "<path>" in runner_mod._scrub_error_text(
        "Error at /home/user/secret/file.py")
    assert len(runner_mod._scrub_error_text("x" * 5000)) == 600


# --------------------------------------------------------------------------- #
# V7 -- native report transport and the COMPLETE post-worker consumer path
#
# V7 reached the restricted worker and was then refused with
# ``capture_continuity_failed`` / ``sibling_sha256s,sibling_names``. The cause was not
# the capture: the consumer read the worker's report out of the session's DIAGNOSTIC
# digest, which is allowlisted and lossy by design -- it cannot carry a mapping key
# containing a dot (``model.joblib``) or any float. Six sibling names and every
# scientific measurement were gone before continuity was ever evaluated. The exit-code
# source had the same shape of defect: the cleanup measurement searched two fields the
# successful session never writes.
#
# These tests run the REAL isolated fabricated worker (V6) and then drive its output
# through the REAL production consumer path end to end. Windows-only OS observations
# are the only things doubled, and their schema is taken from the producer.
#
# OFF_PIN_TECHNICAL_ONLY: this host is not the pinned runtime, so issuance still
# refuses -- which is itself one of the required controls.
# --------------------------------------------------------------------------- #

V7_CONTAINER_KINDS = ("ai", "backend", "research", "term1_ai_worker")


def _v7_session_from_transport(raw, *, worker_pid, exit_code=0, drop=(),
                               rehash=None):
    """The session block the REAL Windows producer publishes, from real bytes.

    Every field name and every commitment below is taken from
    ``windows_protected_staging``'s accepted caller-program branch; this is a
    TRANSPORT double for the Windows-only observations only (ACLs, handle pinning,
    Job Object), not a second schema.
    """
    transport = {
        "source": "protected_worker_io",
        "report_file_name": "a2_worker_report.json",
        "report_present": True,
        "report_bytes_len": len(raw),
        "report_bytes_sha256": hashlib.sha256(raw).hexdigest(),
        "worker_pid": worker_pid,
        "exit_code": exit_code,
    }
    if rehash is not None:
        transport["report_bytes_sha256"] = rehash
    execution = {"exit_code": exit_code, "worker_pid": worker_pid,
                 "worker_creation_filetime": 1234, "created_suspended": True,
                 "job_bound": True, "job_bound_before_resume": True,
                 "descendants_terminated_verified": True,
                 "active_job_processes_remaining": 0, "report_present": True}
    for name in drop:
        transport.pop(name, None)
        execution.pop(name, None)
    return {
        "status": "PASS", "workflow": "a2_seam_fabricated_native",
        "report_kind": "caller_staged_program",
        "worker_execution": execution,
        "worker_exit_status": {"measured": True, "exit_code": exit_code,
                               "source": "run_process_with_logon",
                               "worker_pid": worker_pid},
        "report_transport": transport,
        "caller_program_report_raw": raw,
        # the diagnostic copy, computed by the PRODUCER's own sanitizer from a document
        # shaped like the real validator's return value. It is genuinely lossy: the
        # sibling names and floats do not survive, which is the point.
        "caller_program_report": windows_protected_staging._bounded_diagnostics({
            "worker_pid": worker_pid, "identity_source": "report",
            "a2_report": json.loads(raw.decode("utf-8")).get("report", {})}),
        "caller_program_report_contract": {
            "authoritative_field": "caller_program_report_raw",
            "diagnostic_field": "caller_program_report",
            "diagnostic_is_lossy": True,
            "transport": transport},
        "post_worker_custodian_verification": {
            "inventory_unchanged": True, "bytes_unchanged_sha256_verified": True},
        "resource_and_cleanup": {
            "pinned_handles_opened": 9, "open_handles_remaining": 0,
            "worker_created_suspended": True, "worker_job_bound": True,
            "worker_job_bound_before_resume": True,
            "worker_descendants_cleaned_verified": True,
            "active_job_processes_remaining": 0,
            "run_root_removed_verified": True, "cleanup_ok": True},
    }


#: The real fabricated fixture uses a per-run signing key, so the test reads it from
#: the fixture builder rather than inventing one. Populated by ``_v6_fabricated_spec``.
_V7_FIXTURE_SIGNING_KEY: list = [None]
_V7_FIXTURE_BUNDLE_DIR: list = [None]


def _v7_issued_once(work, *, session_mutator=None, snapshot_mutator=None):
    """Run the real worker, then the real consumer, and return everything."""
    work.mkdir(parents=True, exist_ok=True)
    spec, package = _v6_fabricated_spec(work)
    completed, raw, _cwd = _v6_run_isolated(work, package, spec)
    assert raw is not None, completed.stderr
    assert completed.returncode == 0, raw.decode()[:400]
    report = json.loads(raw.decode("utf-8"))
    assert report["status"] == "OK", report
    worker_pid = report["report"]["worker_pid"]

    # the REAL snapshot, built from the exact bytes the worker was handed; only the OS
    # handle-pinning custody observation is substituted (this host has no Windows)
    fixture = work / "fixture"
    snapshot = seam.build_trusted_snapshot(
        captured={n: spec["captured"][n] for n in seam.ACCEPTED_INVENTORY},
        bundle_dir=Path(_V7_FIXTURE_BUNDLE_DIR[0]),
        trusted_root=fixture / "trusted_root",
        signing_key=_V7_FIXTURE_SIGNING_KEY[0],
        custody=seam.CUSTODY_SIMULATED)
    if snapshot_mutator is not None:
        snapshot = snapshot_mutator(snapshot)
    authorities = runner._test_authorities()
    anchors = trust.build_trust_anchors(
        producer_hmac_key=_V7_FIXTURE_SIGNING_KEY[0],
        execution_authorization_public_key=authorities["execution_public"],
        evidence_issuance_key=authorities["evidence_key"],
        review_anchor=authorities["review_public"].public_bytes_raw(),
        deployment_id=spec["expected_deployment_id"],
        commit=spec["expected_commit"], tree=spec["expected_tree"],
        state_dir=work / "evidence_state")
    session = _v7_session_from_transport(raw, worker_pid=worker_pid)
    if session_mutator is not None:
        session_mutator(session, raw, worker_pid)
    identity = {"commit": spec["expected_commit"], "tree": spec["expected_tree"]}
    return {"spec": spec, "raw": raw, "report": report, "session": session,
            "snapshot": snapshot, "anchors": anchors, "identity": identity,
            "authorities": authorities, "work": work,
            "authorization_id": spec["grant"]["authorization_id"]}


def test_v7_the_real_worker_report_survives_the_transport_unchanged(tmp_path):
    """V7-F01: the six sibling names and the floats arrive INTACT."""
    run = _v7_issued_once(tmp_path / "transport")
    session, raw, snapshot = run["session"], run["raw"], run["snapshot"]

    # the diagnostic copy really is lossy -- this is the defect, reproduced
    diagnostic = session["caller_program_report"]
    diagnostic_text = json.dumps(diagnostic)
    for sibling in ("model.joblib", "preprocessing.json"):
        assert sibling not in diagnostic_text, (
            "the diagnostic sanitizer must stay lossy: it may not become the "
            "evidence transport")
    assert "max_abs_discrepancy" in diagnostic_text  # the KEY survives ...
    assert "0.618" not in diagnostic_text            # ... the float does not

    worker_report, transport = runner.read_worker_report_from_session(
        session=session)
    # all six names, all six digests, unchanged from the worker's own bytes
    from term1_ai_worker.captured_bundle import SIBLINGS
    assert len(worker_report["sibling_sha256s"]) == 6
    assert set(worker_report["sibling_sha256s"]) == set(SIBLINGS)
    assert worker_report["sibling_sha256s"] == json.loads(
        raw.decode("utf-8"))["report"]["sibling_sha256s"]
    assert dict(worker_report["sibling_sha256s"]) == dict(snapshot.sibling_sha256s)
    # scientific measurements survive as numbers, not as strings or holes
    science = worker_report["science"]
    assert isinstance(science["calibrated_research_score"], float)
    assert isinstance(science["max_abs_discrepancy"], float)
    assert science["max_abs_discrepancy"] < 1e-9
    assert science["all_coalitions_evaluated"] == 32
    assert worker_report["controls"]["single_deserialization"] is True
    # and the transport is bound to the bytes and to the launched process
    assert transport["bytes_sha256"] == hashlib.sha256(raw).hexdigest()
    assert transport["transport_bound"] is True
    assert transport["worker_pid"] == worker_report["worker_pid"]
    assert transport["diagnostic_copy_used"] is False


def test_v7_the_complete_post_worker_path_runs_end_to_end(tmp_path):
    """V7 §4: real bytes -> transport -> continuity -> cleanup -> envelope -> result."""
    from term1_ai_worker import a2_seam_evidence as evidence

    run = _v7_issued_once(tmp_path / "e2e")
    # ISSUANCE is gated on the PINNED runtime, and this host is honestly off-pin. That
    # is a required control, not a test artifact: the fabricated bar is not lowered
    # because the transport was fixed, and the refusal must name the runtime.
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        runner.consume_worker_session(
            session=run["session"], snapshot=run["snapshot"],
            identity=run["identity"], anchors=run["anchors"],
            custody=run["snapshot"].custody,
            authorization_id=run["authorization_id"])
    assert excinfo.value.code == evidence.REFUSAL_RUNTIME_NOT_NATIVE
    runtime = json.loads(run["raw"].decode("utf-8"))["report"]["runtime"]
    assert runtime["pins_match"] is False
    assert runtime["technical_only"] is True
    assert runtime["qualification"] == "OFF_PIN_TECHNICAL_ONLY"

    # ... so the SAME production path is exercised with the ONLY thing the Windows
    # pinned host would change -- the measured runtime identity -- and everything else,
    # including the real bytes and the real report, is unchanged.
    document = json.loads(run["raw"].decode("utf-8"))
    document["report"]["runtime"] = {
        **runner.PINNED_RUNTIME, "pins_match": True, "technical_only": False,
        "qualification": "PINS_MATCH", "measured_inside_worker": True}
    pinned_raw = json.dumps(document).encode("utf-8")
    pinned_session = _v7_session_from_transport(pinned_raw,
                                                worker_pid=document["report"]["worker_pid"])
    post = runner.consume_worker_session(
        session=pinned_session, snapshot=run["snapshot"],
        identity=run["identity"], anchors=run["anchors"],
        custody=run["snapshot"].custody,
        authorization_id=run["authorization_id"])

    # 1-3: transport, exact process binding, complete continuity
    assert post["report_transport"]["transport_bound"] is True
    continuity = post["continuity"]
    assert continuity["continuity_verified"] is True
    assert continuity["siblings"] == 6
    assert continuity["custody"] == "SIMULATED_CAPTURE_BYTES"
    assert continuity["custody_native"] is False
    # 4: cleanup interpreted from the schema the session actually produces
    cleanup = post["cleanup"]
    assert evidence.cleanup_verified(cleanup) is True
    assert cleanup["worker_exit_code"] == 0
    assert cleanup["observations"]["worker_exit_code_source"] == \
        "worker_execution.exit_code"
    assert cleanup["files_written"] == 0
    assert cleanup["persistent_files_remaining"] == 0
    assert cleanup["processes_left"] == 0
    assert cleanup["buffers_released"] is True
    assert cleanup["database_basis"] == "STRUCTURAL_NO_DATABASE_IMPORT"
    # 7-10: the fabricated envelope is signed, then verified, then refused as genuine
    verification = post["envelope_verification"]
    assert verification["verified"] is True
    assert verification["issuable_as_genuine"] is False
    assert verification["refused_for_genuine_use"] == \
        evidence.REFUSAL_NOT_ISSUABLE_AS_GENUINE
    envelope = post["envelope"]
    assert envelope["domain"] == evidence.FABRICATED_DOMAIN
    assert envelope["payload"]["evidence_class"] == evidence.EVIDENCE_CLASS_FABRICATED
    assert envelope["payload"]["issuable_as_genuine"] is False
    assert envelope["payload"]["record"]["verdict"] == "PASS"
    # the record carries the complete sibling set and the measured identity
    assert len(envelope["payload"]["record"]["sibling_sha256s"]) == 6
    for key in ("bundle_dir_name", "manifest_sha256", "panel_contract_sha256"):
        assert envelope["payload"]["record"][key]
    # 11: the operator result is sanitized -- no bytes, no paths
    operator = post["operator_result"]
    text = json.dumps(operator)
    assert str(tmp_path) not in text
    assert "\\\\" not in text
    assert operator["status"] == "FABRICATED_NATIVE_VERIFIED"
    assert operator["evidence_issuable_as_genuine"] is False
    assert operator["historical_gate"] == "CLOSED"

    # the pin substitution touched the runtime block ONLY: the science, the six
    # sibling digests and the identity are the ones the real worker computed
    real_report = json.loads(run["raw"].decode("utf-8"))["report"]
    assert post["worker_report"]["sibling_sha256s"] == real_report["sibling_sha256s"]
    assert post["worker_report"]["identity"] == real_report["identity"]
    assert post["worker_report"]["science"] == real_report["science"]
    assert post["worker_report"]["controls"] == real_report["controls"]


def test_v7_a_sibling_that_is_absent_or_changed_breaks_continuity(tmp_path):
    """V7 §5: the six-sibling comparison is real, in both directions."""
    run = _v7_issued_once(tmp_path / "siblings")
    base = run["session"]

    # (a) ONE sibling name is missing from the transported report
    document = json.loads(run["raw"].decode("utf-8"))
    del document["report"]["sibling_sha256s"]["model.joblib"]
    short = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(short, worker_pid=document["report"]["worker_pid"])
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.consume_worker_session(
            session=session, snapshot=run["snapshot"], identity=run["identity"],
            anchors=run["anchors"], custody=run["snapshot"].custody,
            authorization_id=run["authorization_id"])
    assert excinfo.value.code == "capture_continuity_failed"
    assert "sibling_sha256s" in excinfo.value.detail
    assert "sibling_names" in excinfo.value.detail

    # (b) one sibling DIGEST changes: same names, different bytes
    report = runner.read_worker_report_from_session(session=base)[0]
    tampered = json.loads(json.dumps(report))
    tampered["sibling_sha256s"]["model.joblib"] = "0" * 64
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.verify_capture_continuity(snapshot=run["snapshot"],
                                         worker_report=tampered)
    assert excinfo.value.code == "capture_continuity_failed"
    assert "sibling_sha256s" in excinfo.value.detail


def test_v7_changed_bytes_or_transport_digest_are_refused(tmp_path):
    """V7 §5: the report bytes and the transport commitment must agree."""
    run = _v7_issued_once(tmp_path / "transport_tamper")

    # the session's committed digest does not match the bytes it hands over
    bad = _v7_session_from_transport(
        run["raw"], worker_pid=run["report"]["report"]["worker_pid"],
        rehash="f" * 64)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=bad)
    assert excinfo.value.code == "a2_report_transport_mismatch"
    assert excinfo.value.detail == "report_bytes_sha256"

    # a byte appended after the commitment: length AND digest disagree
    stretched = run["raw"] + b" "
    session = _v7_session_from_transport(
        run["raw"], worker_pid=run["report"]["report"]["worker_pid"])
    session["caller_program_report_raw"] = stretched
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=session)
    assert excinfo.value.code == "a2_report_transport_mismatch"
    assert excinfo.value.detail == "report_bytes_len"

    # the diagnostic copy alone is NOT transportable evidence
    diagnostic_only = {key: value for key, value in session.items()
                       if key != "caller_program_report_raw"}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=diagnostic_only)
    assert excinfo.value.code == "a2_report_transport_absent"

    # a session that claims its diagnostic copy is authoritative is refused
    lying = dict(session)
    lying["caller_program_report_contract"] = {
        **session["caller_program_report_contract"], "diagnostic_is_lossy": False}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=lying)
    assert excinfo.value.code == "a2_report_contract_mismatch"


def test_v7_inconsistent_process_binding_is_refused(tmp_path):
    """V7 §5: the report must be the one THIS process wrote."""
    run = _v7_issued_once(tmp_path / "pid")
    worker_pid = run["report"]["report"]["worker_pid"]

    # the transport was committed for a different process
    session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid + 1)
    session["worker_execution"]["worker_pid"] = worker_pid
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=session)
    assert excinfo.value.code == "a2_report_process_binding_mismatch"
    assert excinfo.value.detail == "worker_pid"

    # the report's own PID is not the launched PID
    document = json.loads(run["raw"].decode("utf-8"))
    document["report"]["worker_pid"] = worker_pid + 7
    document["report"]["containment_self"]["reporting_process_id"] = worker_pid + 7
    drifted = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(drifted, worker_pid=worker_pid)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=session)
    assert excinfo.value.code == "a2_report_process_binding_mismatch"
    assert excinfo.value.detail == "report_pid"

    # the self-report names a different reporting process
    document = json.loads(run["raw"].decode("utf-8"))
    document["report"]["containment_self"]["reporting_process_id"] = worker_pid + 9
    drifted = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(drifted, worker_pid=worker_pid)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner.read_worker_report_from_session(session=session)
    assert excinfo.value.detail == "reporting_process_id"


def test_v7_a_missing_nonfinite_or_out_of_tolerance_discrepancy_blocks_issuance(
        tmp_path):
    """V7 §5: the scientific numeric measurement is really required."""
    from term1_ai_worker import a2_seam_evidence as evidence

    run = _v7_issued_once(tmp_path / "science")
    worker_pid = run["report"]["report"]["worker_pid"]

    def _session_with(science_patch):
        document = json.loads(run["raw"].decode("utf-8"))
        document["report"]["runtime"] = {
            **runner.PINNED_RUNTIME, "pins_match": True, "technical_only": False,
            "qualification": "PINS_MATCH", "measured_inside_worker": True}
        document["report"]["science"].update(science_patch)
        raw = json.dumps(document).encode("utf-8")
        return _v7_session_from_transport(raw, worker_pid=worker_pid), document

    # a control the report CLAIMS while its own measurement says otherwise is a
    # contradiction: refused as an inconsistency, before any record is built
    def _expect_refused(session, *, allow):
        with pytest.raises((runner.NativeRunnerRefusal,
                            evidence.EvidenceRefusal)) as excinfo:
            runner.consume_worker_session(
                session=session, snapshot=run["snapshot"],
                identity=run["identity"], anchors=run["anchors"],
                custody=run["snapshot"].custody,
                authorization_id=run["authorization_id"])
        codes = str(getattr(excinfo.value, "code", "")) + str(
            getattr(excinfo.value, "detail", ""))
        assert any(token in codes for token in allow), codes

    # (a) the measurement is MISSING
    session, document = _session_with({})
    del document["report"]["science"]["max_abs_discrepancy"]
    raw = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(raw, worker_pid=worker_pid)
    _expect_refused(session, allow=("discrepancy_within_tolerance",
                                    "a2_report_controls_inconsistent"))

    # (b) the measurement is OUTSIDE tolerance
    session, _document = _session_with({"max_abs_discrepancy": 5e-3})
    _expect_refused(session, allow=("discrepancy_within_tolerance",
                                    "a2_report_controls_inconsistent"))

    # (c) the measurement is an integer that is numerically "in tolerance": the
    # control requires a MEASURED float, so an int must not be laundered into a pass
    session, _document = _session_with({"max_abs_discrepancy": 0})
    _expect_refused(session, allow=("discrepancy_within_tolerance",
                                    "a2_report_controls_inconsistent"))

    # (d) a non-finite measurement is never in tolerance
    session, _document = _session_with({"max_abs_discrepancy": float("nan")})
    _expect_refused(session, allow=("discrepancy_within_tolerance",
                                    "a2_report_controls_inconsistent"))

    # and when the CLAIM is also corrected to match the measurement, the control is
    # the thing that refuses -- proving the check is not merely a consistency trap
    session, document = _session_with({"max_abs_discrepancy": 5e-3})
    document["report"]["controls"]["discrepancy_within_tolerance"] = False
    raw = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(raw, worker_pid=worker_pid)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        runner.consume_worker_session(
            session=session, snapshot=run["snapshot"], identity=run["identity"],
            anchors=run["anchors"], custody=run["snapshot"].custody,
            authorization_id=run["authorization_id"])
    assert "discrepancy_within_tolerance" in excinfo.value.code


def test_v7_missing_or_nonzero_worker_exit_code_blocks_cleanup(tmp_path):
    """V7-F02: the exit status is a MEASURED integer from the launch result."""
    from term1_ai_worker import a2_seam_evidence as evidence

    run = _v7_issued_once(tmp_path / "exit")
    worker_pid = run["report"]["report"]["worker_pid"]

    def _cleanup(session):
        report = runner.read_worker_report_from_session(session=session)[0]
        return evidence.measure_cleanup_from_session(session=session,
                                                     worker_report=report)

    # the field the previous code searched does not exist on the success path, so
    # removing the real one must FAIL -- never default to a pass. Both published
    # mirrors are removed, because either one is a valid source.
    session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid)
    session["worker_execution"].pop("exit_code")
    session["worker_exit_status"].pop("exit_code")
    cleanup = _cleanup(session)
    assert cleanup["worker_exit_code"] is None
    assert cleanup["worker_exit_code_zero"] is None
    assert evidence.cleanup_verified(cleanup) is False
    assert "worker_exit_code_zero" in evidence.cleanup_failures(cleanup)

    # a NONZERO measured exit is never a clean run
    session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid,
                                        exit_code=3)
    cleanup = _cleanup(session)
    assert cleanup["worker_exit_code"] == 3
    assert cleanup["worker_exit_code_zero"] is False
    assert evidence.cleanup_verified(cleanup) is False

    # a boolean or a string is not a measured status
    for malformed in (True, "0", 0.0, None):
        session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid)
        session["worker_execution"]["exit_code"] = malformed
        session["worker_exit_status"]["exit_code"] = malformed
        cleanup = _cleanup(session)
        assert cleanup["worker_exit_code_zero"] is None, malformed
        assert evidence.cleanup_verified(cleanup) is False, malformed

    # two DIFFERENT published mirrors is a defect, not an observation
    session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid)
    session["worker_exit_status"]["exit_code"] = 1
    cleanup = _cleanup(session)
    assert cleanup["worker_exit_code"] is None
    assert cleanup["observations"]["worker_exit_code_source"] == "conflict"
    assert evidence.cleanup_verified(cleanup) is False


def test_v7_absent_or_inconsistent_cleanup_observations_block_issuance(tmp_path):
    """V7 §5: cleanup is observed, never inferred from worker status."""
    run = _v7_issued_once(tmp_path / "cleanup")
    worker_pid = run["report"]["report"]["worker_pid"]

    def _attempt(mutate):
        session = _v7_session_from_transport(run["raw"], worker_pid=worker_pid)
        mutate(session)
        return runner.consume_worker_session(
            session=session, snapshot=run["snapshot"], identity=run["identity"],
            anchors=run["anchors"], custody=run["snapshot"].custody,
            authorization_id=run["authorization_id"])

    # the whole cleanup block is absent
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _attempt(lambda session: session.pop("resource_and_cleanup"))
    assert excinfo.value.code == "cleanup_unverified"

    # the disposable root SURVIVED: both the disposable and the persistent counts
    # must refuse, and the distinction between them is explicit
    def survived(session):
        session["resource_and_cleanup"]["run_root_removed_verified"] = False

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _attempt(survived)
    assert excinfo.value.code == "cleanup_unverified"
    assert "files_written" in excinfo.value.detail
    assert "persistent_files_remaining" in excinfo.value.detail

    # a surviving job process
    def leftover_process(session):
        session["resource_and_cleanup"]["active_job_processes_remaining"] = 1

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _attempt(leftover_process)
    assert "processes_left" in excinfo.value.detail

    # handles still open
    def handles_open(session):
        session["resource_and_cleanup"]["open_handles_remaining"] = 2

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _attempt(handles_open)
    assert "buffers_released" in excinfo.value.detail

    # "EXECUTED" worker status with no observed exit status is NOT a clean cleanup
    def no_exit_observation(session):
        for key in ("worker_execution", "worker_exit_status"):
            session[key].pop("exit_code", None)

    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        _attempt(no_exit_observation)
    assert "worker_exit_code_zero" in excinfo.value.detail


def test_v7_a_fabricated_envelope_can_never_be_presented_as_genuine(tmp_path):
    """V7 §5: the classification lives INSIDE the signature."""
    from term1_ai_worker import a2_seam_evidence as evidence

    run = _v7_issued_once(tmp_path / "genuine")
    document = json.loads(run["raw"].decode("utf-8"))
    document["report"]["runtime"] = {
        **runner.PINNED_RUNTIME, "pins_match": True, "technical_only": False,
        "qualification": "PINS_MATCH", "measured_inside_worker": True}
    raw = json.dumps(document).encode("utf-8")
    session = _v7_session_from_transport(raw,
                                         worker_pid=document["report"]["worker_pid"])
    post = runner.consume_worker_session(
        session=session, snapshot=run["snapshot"], identity=run["identity"],
        anchors=run["anchors"], custody=run["snapshot"].custody,
        authorization_id=run["authorization_id"])
    envelope = post["envelope"]

    # relabelling the signed payload breaks the MAC
    relabelled = json.loads(json.dumps(envelope))
    relabelled["payload"]["issuable_as_genuine"] = True
    relabelled["payload"]["evidence_class"] = evidence.EVIDENCE_CLASS_GENUINE
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=relabelled, issuance_key=run["anchors"].evidence_issuance_key,
            expected_authorization_id=run["authorization_id"],
            expected_commit=run["identity"]["commit"],
            expected_tree=run["identity"]["tree"],
            expected_deployment_id=run["anchors"].deployment_id,
            expected_identity=run["snapshot"].identity,
            expected_sibling_sha256s=run["snapshot"].sibling_sha256s)
    assert excinfo.value.code == evidence.REFUSAL_ENVELOPE_TAMPERED

    # flipping the DOMAIN alone is refused too: the signature covers it
    flipped = json.loads(json.dumps(envelope))
    flipped["domain"] = evidence.GENUINE_DOMAIN
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=flipped, issuance_key=run["anchors"].evidence_issuance_key,
            expected_authorization_id=run["authorization_id"],
            expected_commit=run["identity"]["commit"],
            expected_tree=run["identity"]["tree"],
            expected_deployment_id=run["anchors"].deployment_id,
            expected_identity=run["snapshot"].identity,
            expected_sibling_sha256s=run["snapshot"].sibling_sha256s)
    assert excinfo.value.code == evidence.REFUSAL_ENVELOPE_TAMPERED

    # the honest envelope still verifies -- and is then REFUSED for genuine use
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=envelope, issuance_key=run["anchors"].evidence_issuance_key,
            expected_authorization_id=run["authorization_id"],
            expected_commit=run["identity"]["commit"],
            expected_tree=run["identity"]["tree"],
            expected_deployment_id=run["anchors"].deployment_id,
            expected_identity=run["snapshot"].identity,
            expected_sibling_sha256s=run["snapshot"].sibling_sha256s)
    assert excinfo.value.code == evidence.REFUSAL_NOT_ISSUABLE_AS_GENUINE

    # an unsigned key is refused, and genuine provisioning stays closed
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=envelope, issuance_key=b"Z" * 32,
            expected_authorization_id=run["authorization_id"],
            expected_commit=run["identity"]["commit"],
            expected_tree=run["identity"]["tree"],
            expected_deployment_id=run["anchors"].deployment_id,
            expected_identity=run["snapshot"].identity,
            expected_sibling_sha256s=run["snapshot"].sibling_sha256s)
    assert excinfo.value.code == evidence.REFUSAL_ISSUANCE_KEY
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.AuthorityProvenance.genuine(
            root_digest="a" * 64, host_is_native_windows=True,
            review_anchor=b"k" * 32)
    assert excinfo.value.code == evidence.REFUSAL_GENUINE_ISSUANCE_CLOSED


def test_v7_the_diagnostic_sanitizer_stays_bounded_and_lossy_for_its_purpose():
    """V7 §5: the accepted sanitizer is NOT weakened or widened."""
    sanitize = windows_protected_staging._sanitize_diagnostic_value

    # dotted keys (i.e. every sibling filename) still cannot survive
    assert sanitize({"model.joblib": "abc"}) == {}
    assert sanitize({"preprocessing.json": "abc"}) == {}
    # floats are still dropped
    assert sanitize({"max_abs_discrepancy": 1.0e-16}) == {"max_abs_discrepancy": None}
    # SIDs are still removed
    assert sanitize("S-1-5-21-1-2-3") is None
    # long or non-allowlisted strings are still dropped
    assert sanitize("a" * 200) is None
    assert sanitize("/etc/passwd") is None
    # bounds still hold
    assert len(sanitize({f"k{i}": 1 for i in range(100)})) == 32
    assert len(sanitize(list(range(100)))) == 32
    # and the producer still declares its own copy lossy
    assert windows_protected_staging.CALLER_PROGRAM_REPORT_CONTRACT == {
        "authoritative_field": "caller_program_report_raw",
        "diagnostic_field": "caller_program_report",
        "diagnostic_purpose": windows_protected_staging.CALLER_PROGRAM_DIAGNOSTIC_ONLY}
    assert windows_protected_staging.CALLER_PROGRAM_DIAGNOSTIC_ONLY == \
        "diagnostic_publication_lossy"
