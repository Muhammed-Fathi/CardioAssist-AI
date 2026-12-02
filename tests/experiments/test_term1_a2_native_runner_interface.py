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
import json
import subprocess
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

    def fake_runner(argv, **kwargs):
        executed.append(argv)
        # the A2 report the child would have written (named flags, not positions)
        report_path = Path(argv[argv.index("--report-file") + 1])
        report_path.write_text(json.dumps({"status": "REFUSED",
                                           "code": "synthetic_test_stub"}),
                               encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    launcher = runner.build_a2_launcher(
        accepted_launcher=accepted_launcher, python_exe=Path("/py312"),
        spec_bytes=spec_bytes, report_path=tmp_path / "a2_report.json",
        runner=fake_runner)

    result = launcher(Path("/py312"), tmp_path / "windows_stage_worker_probe.py",
                      tmp_path / "probe_spec.json", tmp_path / "probe_report.json")

    # 1. the ACCEPTED probe ran, with its own arguments untouched
    assert len(accepted_calls) == 1
    assert accepted_calls[0][1].name == "windows_stage_worker_probe.py"
    assert accepted_calls[0][2].name == "probe_spec.json"
    assert accepted_calls[0][3].name == "probe_report.json"
    # 2. the A2 entry then ran, in the resolved worker interpreter
    assert len(executed) == 1
    assert executed[0][0] == "/py312"
    assert "--spec-file" in executed[0] and "--report-file" in executed[0]
    assert "a2_seam_native_runner" in executed[0][4]
    assert "worker_entry" in executed[0][4]
    # 3. the spec was written next to the probe and is the encoded form
    written = json.loads((accepted_calls[0][1].parent / runner.A2_SPEC_FILENAME).read_text())
    assert written["schema_version"] == runner.SPEC_SCHEMA
    assert result is not None and result.exit_code == 0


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

    monkeypatch.setattr(worker, "run_worker", spy)
    code = runner.worker_entry(spec_path, report_path)

    # a REFUSAL exits non-zero: the parent must not see success on the process
    # status even if it never reads the report
    assert code == 3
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


def test_report_reading_is_strict(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"status": "OK",
                                "report": {"status": "EXECUTED"}}))
    assert runner.read_a2_report(good) == {"status": "EXECUTED"}
    for payload in ({"status": "REFUSED", "code": "x"}, {"status": "OK"},
                    {"status": "OK", "report": {"status": "NOPE"}}, {}, []):
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps(payload))
        with pytest.raises(runner.NativeRunnerRefusal):
            runner.read_a2_report(bad)
    empty = tmp_path / "empty.json"
    empty.write_bytes(b"")
    with pytest.raises(runner.NativeRunnerRefusal):
        runner.read_a2_report(empty)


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
                          "--worker", "H\\w", "--python", sys.executable])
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
    monkeypatch.setattr(runner, "_accepted_launcher", _recording_launcher)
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

    # ---- the staging double: run the accepted launcher, return a session ---
    class FakeStaging:
        @staticmethod
        def execute_protected_stage_session(**kwargs):
            kwargs["worker_launcher"](
                Path("/py312"), tmp_path / "windows_stage_worker_probe.py",
                tmp_path / "probe_spec.json", tmp_path / "probe_report.json")
            return {"workflow_id": kwargs["workflow_id"],
                    "cleanup_completed": True}

    def fake_a2_runner(argv, **kwargs):
        report_path = Path(argv[argv.index("--report-file") + 1])
        spec_file = Path(argv[argv.index("--spec-file") + 1])
        child_spec = runner.deserialize_spec(spec_file.read_bytes())
        report_path.write_text(json.dumps({
            "status": "OK" if child_spec["scientific"] else "REFUSED",
            "report": {"status": "EXECUTED",
                       "identity": dict(snapshot_for_report["identity"]),
                       "sibling_sha256s": dict(
                           snapshot_for_report["sibling_sha256s"]),
                       "authorization": {"verified_inside_worker": True,
                                         "authorization_id": "x"},
                       "runtime": {**runner.PINNED_RUNTIME, "pins_match": True,
                                   "technical_only": False,
                                   "measured_inside_worker": True},
                       "science": {"fixture_count": 4,
                                   "verified_fixture_count": 2,
                                   "abstained_fixture_count": 2},
                       "controls": _report_controls(),
                       "continuity": {"identity_matches": True},
                       "refusal_controls": {"passed": True}}}), encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")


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
        workspace_parent=tmp_path, pair=pair, password_buffer="PW",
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
    # and the serialized form carries no private key material at all
    assert b"producer" not in captured_specs_bytes[0]
    assert b"review_private" not in captured_specs_bytes[0]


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
        return SimpleNamespace(exit_code=0)

    monkeypatch.setattr(security, "run_process_with_logon", fake_logon)

    def forbidden(*args, **kwargs):
        raise AssertionError("the A2 leg must not use a bare subprocess")

    monkeypatch.setattr(runner.subprocess, "run", forbidden)

    pair = runner.AccountPair("DOMAIN\\cust", "DOMAIN\\wk", Path("/py312"), tmp_path)
    report_path = tmp_path / "a2_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    (report_path.parent / "scratch").mkdir(exist_ok=True)
    contained = runner._contained_runner(pair=pair, password_buffer="PW")
    completed = contained(["/py312", "-I", "-B", "-c", runner.A2_ENTRY_CODE,
                           "--spec-file", str(tmp_path / "spec.json"),
                           "--report-file", str(report_path)])

    assert completed.returncode == 0
    assert completed.report_present is True
    # launched as the WORKER account, through the accepted containment
    assert seen["domain"] == "DOMAIN" and seen["username"] == "wk"
    assert seen["password_buf"] == "PW"
    assert Path(seen["executable"]) == Path("/py312")
    assert seen["arguments"][:4] == ["-I", "-B", "-c", runner.A2_ENTRY_CODE]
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
                                                              tmp_path):
    """N02: the transport carries exactly the accepted inventory, within bounds."""
    captured = fixture_parts["captured"]
    runner._require_bounded_inventory(captured)         # the real one passes

    extra = {**captured, "extra_sibling.json": b"{}"}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_bounded_inventory(extra)
    assert excinfo.value.code == "spec_inventory_unexpected"

    missing = {k: v for k, v in captured.items() if k != "protocol.md"}
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_bounded_inventory(missing)
    assert excinfo.value.code == "spec_inventory_unexpected"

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
        return SimpleNamespace(exit_code=3)

    monkeypatch.setattr(security, "run_process_with_logon", refusing_logon)
    pair = runner.AccountPair("D\\c", "D\\w", Path("/py312"), tmp_path)
    (tmp_path / "scratch").mkdir(exist_ok=True)
    completed = runner._contained_runner(pair=pair, password_buffer="PW")(
        ["/py312", "-B", "--spec-file", str(spec_path),
         "--report-file", str(report_path)])
    assert completed.returncode == 3

    launcher = runner.build_a2_launcher(
        accepted_launcher=lambda *a: SimpleNamespace(report_present=True,
                                                     exit_code=0),
        python_exe=Path("/py312"), spec_bytes=b"{}", report_path=report_path,
        runner=lambda *a, **k: completed)
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        launcher(Path("/py312"), tmp_path / "probe.py",
                 tmp_path / "probe_spec.json", tmp_path / "probe_report.json")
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
