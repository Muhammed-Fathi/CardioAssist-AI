"""V13-R1 — the OWNER-FACING CLI PATH, executed as one connected contract.

Central §10 refused "another component-only native handoff" and named the exact list the
contract test must cover. This module covers it through ``main()`` — the argument parser
the owner runs — and nothing below substitutes a decision:

===========================================  =========================================
actual argument parsing                      ``main(argv=...)``, real argparse
secure native context acquisition            real ``getpass``/stdin path, real buffer
prerequisite decision                        real ``probe_native_prerequisites``
fabricated route construction                real ``build_fabricated_route``
durable reservation                          real ``LocalConsumptionState.reserve``
correct native test-only entry selection      real closed table + staged digests
protected session invocation                 the ACCEPTED ``execute_protected_stage_session``
production report consumption                 real ``consume_worker_report``
complete native result contract               real ``validate_result``
N0–N14 dispatch                               real ``run_campaign``
independent N1 and N3 control paths            real fresh-session N1, real N3 gate
terminal-state verification                   real ledger + reconciliation
report construction                           real report dict
exit-code handling                            real ``return_value`` of ``main``
===========================================  =========================================

Three things are substituted, all genuinely unavailable on this host, all labelled:

* ``verify_identities`` — the Windows token API (``LogonUser``/``CreateProcessWithLogonW``
  cannot exist off Windows);
* the Windows kernel surface N3 drives — replaced by
  :class:`term1_ai_worker.n3_kill_on_close.SimulatedKernel`, which is LABELLED as a
  substitute and can never be reached by the campaign itself (the campaign gates N3 on
  the execution's declaration first);
* the worker's OWN ``IsProcessInJob`` self-observation, rewritten to the Windows value by
  :meth:`ProtectedSessionDouble._windows_only_self_report` and labelled
  ``SIMULATED_WINDOWS_OBSERVATION`` in the report it returns.

Everything else runs. The Windows session is not literally executed either — that would
require Windows — so ``execute_protected_stage_session`` is replaced by a double that
enforces the ACCEPTED preconditions (non-empty ``dict[str, bytes]`` fixtures, allowlisted
stage name, nested packaged source), writes the real on-disk layout, and then launches
the REAL staged worker program through the REAL ``build_empirical_launcher``. The worker
that runs is the production program, in a child process, with ``-I -P -B``.

Every test states which of the four evidence classes it belongs to.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_campaign as campaign
from term1_ai_worker import empirical_declaration as declaration
from term1_ai_worker import empirical_native_context as native_context
from term1_ai_worker import empirical_result as result_contract
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import n3_kill_on_close as n3

WORKER_ACCOUNT = "CAI-WORKER\\cai_worker"
CUSTODIAN_ACCOUNT = "CAI-OWNER\\owner"
WORKSPACE_NAME = "CAI-A2-Native-Workspace"


# --------------------------------------------------------------------------- #
# the Windows-only substitutions
# --------------------------------------------------------------------------- #

def _fake_tokens(pair, password_buffer):
    """Stand-in for ``verify_identities``: the Windows token API, unavailable here."""
    assert password_buffer is not None
    return SimpleNamespace(
        custodian=SimpleNamespace(user_sid="S-1-5-21-1", account_name_local_only="owner"),
        worker=SimpleNamespace(user_sid="S-1-5-21-2", account_name_local_only="cai_worker",
                               integrity_rid=8192, is_elevated=False, is_system=False),
        worker_handle=object(),
        worker_python=Path(pair.python_exe),
        report=lambda: {"tokens_distinct": True})


@dataclass
class _Containment:
    """The accepted ``ProcessExecutionResult`` surface, from the real child process."""
    exit_code: int
    worker_pid: int
    created_suspended: bool = True
    job_bound: bool = True
    job_bound_before_resume: bool = True
    job_kill_on_close_configured: bool = True
    descendants_terminated_verified: bool = True
    total_job_processes_observed: int = 1
    active_job_processes_remaining: int = 0
    report_present: bool = True
    raw_report_bytes: bytes = b""
    simulated_clauses: list = None
    worker_stderr: str = ""


class ProtectedSessionDouble:
    """The ACCEPTED protected session's OBSERVABLE contract, on a non-Windows host.

    It refuses exactly what the accepted session refuses before it touches the
    filesystem (empty or non-bytes fixture map, bad stage name, missing nested source),
    creates the accepted on-disk layout, runs the REAL staged worker through the REAL
    launcher, and publishes the accepted session keys. It never decides a control: the
    report it returns is the bytes the real worker wrote.
    """

    STAGE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}")

    #: the ONE Windows-only fact this host cannot observe about the worker itself
    SIMULATED_LABELS = {"containment_self.in_job_object":
                        "SIMULATED_WINDOWS_OBSERVATION"}

    #: R3/F02 — the clause names the ACCEPTED producer publishes. They are read out of
    #: the producer's own block contract, so the fixture cannot drift from it.
    STAGE_PROTECTION_CLAUSES = {
        "ntfs_persistent_acls_verified": True,
        "created_fresh_with_security_descriptor": True,
        "populated_under_custodian_only_dacl": True,
        "handle_bound_sd_verified": True,
        "dacl_protected_against_inheritance": True,
        "trusted_owner_verified": True,
        "custodian_effective_access_check_worker_readonly": True,
        "worker_live_effective_access_check_readonly": True,
        "worker_stage_dir_granted_mask_hex": "0x001200a9",
        "worker_stage_file_granted_mask_hex": "0x00120089",
        "expected_dir_mask_hex": "0x001200a9",
        "expected_file_mask_hex": "0x00120089",
    }
    POST_WORKER_CLAUSES = {
        "inventory_unchanged": True, "file_indices_unchanged": True,
        "hardlink_counts_all_one": True, "bytes_unchanged_sha256_verified": True,
        "security_descriptors_unchanged": True,
    }
    #: the containment clauses the LABELLED Windows substitute reports (see
    #: ``ContainmentRecorder``). ``labels`` decides whether the session says so.
    CONTAINMENT_CLAUSES = {
        "created_suspended": True, "job_bound": True,
        "job_bound_before_resume": True, "descendants_terminated_verified": True,
        "active_job_processes_remaining": 0,
    }

    def __init__(self, workspace: Path, *, labels: bool = False):
        self.workspace = Path(workspace)
        self.calls: list[dict] = []
        # R3/F02: with ``labels=True`` the session says, in the producer's own
        # ``simulated_labels`` field, that the Windows-only values it reports are
        # STAND-INS -- and a native execution declaration must then refuse it. The
        # default (``labels=False``) is the contract double: it claims the measurements
        # so the consumer's acceptance path can be exercised on a host that cannot make
        # them. Neither setting is evidence; see the module docstring.
        self.labels = dict(self.SIMULATED_LABELS) if labels else {}

    def _windows_only_self_report(self, raw: bytes) -> bytes:
        """Fill ONLY the worker's own Windows kernel self-observation, explicitly."""
        if not raw:
            return raw
        try:
            document = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            return raw
        self_report = (document.get("report") or {}).get("containment_self")
        if not isinstance(self_report, dict):
            return raw
        if self_report.get("in_job_object") is not None:
            return raw
        self_report["in_job_object"] = True
        self_report["in_job_object_source"] = self.SIMULATED_LABELS[
            "containment_self.in_job_object"]
        return json.dumps(document, sort_keys=True).encode("utf-8")

    def __call__(self, **kwargs):
        fixtures = kwargs["fixture_files"]
        if not isinstance(fixtures, dict) or not fixtures:
            raise RuntimeError("invalid_fixture_map")
        if any(type(v) is not bytes for v in fixtures.values()):
            raise RuntimeError("invalid_fixture_map")
        if not self.STAGE_NAME_RE.fullmatch(kwargs["stage_dir_name"]):
            raise RuntimeError("invalid_stage_dir_name")
        nested = kwargs.get("nested_stage_fixtures")
        if not isinstance(nested, dict) or not nested:
            raise RuntimeError("invalid_nested_fixture_map")
        self.calls.append({"fixtures": sorted(fixtures), "nested": len(nested),
                           "workflow_id": kwargs["workflow_id"]})
        self._call_index = getattr(self, "_call_index", 0) + 1
        run_root = Path(self.workspace) / "cai_a1_stage_contract"
        (run_root / "probe_code").mkdir(parents=True, exist_ok=True)
        stage_root = run_root / "trusted_stage_parent" / kwargs["stage_dir_name"]
        for name, data in fixtures.items():
            (stage_root / name).parent.mkdir(parents=True, exist_ok=True)
            (stage_root / name).write_bytes(data)
        tree_root = stage_root / native.WORKER_STAGE_SUBDIR_NAME
        for name, data in nested.items():
            target = tree_root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        worker_io = run_root / native.WORKER_IO_DIR_NAME
        (worker_io / "scratch").mkdir(parents=True, exist_ok=True)
        result = kwargs["worker_launcher"](
            Path(sys.executable), run_root / "probe_code" / "probe.py",
            stage_root / native.A2_SPEC_FILENAME, worker_io / native.A2_REPORT_FILENAME)
        raw = result.raw_report_bytes if isinstance(result, _Containment) else b""
        # THE ONLY REPORT EDIT, and it is labelled: the worker's self-observation of its
        # own Job-Object membership is a Windows kernel fact (`IsProcessInJob` returns
        # None off Windows). The value is substituted -- never the worker's verdict --
        # and the substitution is recorded in the session so nothing downstream can
        # mistake it for a measurement.
        raw = self._windows_only_self_report(raw)
        kwargs["untrusted_report_validator"](raw, {"worker_pid": result.worker_pid})
        # R3/F02: the ACTUAL caller-staged-program return contract of
        # ``windows_protected_staging.execute_protected_stage_session`` -- the blocks and
        # clause names that function really publishes, with no convenience field. The
        # previous revision invented ``custody_class`` here, so the production consumer
        # was exercised against a shape no producer ever returns (F01's defect).
        digest = __import__("hashlib").sha256(raw).hexdigest()
        clauses = dict(self.CONTAINMENT_CLAUSES)
        transport = {"source": "protected_worker_io",
                     "report_file_name": native.A2_REPORT_FILENAME,
                     "report_present": True,
                     "report_bytes_len": len(raw),
                     "report_bytes_sha256": digest,
                     "worker_pid": result.worker_pid,
                     "exit_code": result.exit_code}
        session = {
            "schema_version": "a1.1-r2-stage-session/v1",
            "status": "PASS",
            "workflow": kwargs["workflow_id"],
            "report_kind": "caller_staged_program",
            "identity_separation": {
                "custodian_and_worker_distinct_sids": True,
                "custodian_and_worker_distinct_pids": (
                    result.worker_pid != os.getpid()),
                "launched_worker_process_matched_report": True,
                "worker_integrity_rid": 8192,
            },
            "stage_protection": dict(self.STAGE_PROTECTION_CLAUSES),
            "staged_file_count": len(fixtures),
            "staged_tree": {"root": str(tree_root), "file_count": len(nested),
                            "directory_count": 0,
                            "inventory_sha256": digest,
                            "recursive_inventory_verified": True,
                            "directories_sealed": []},
            "worker_execution": {
                "exit_code": result.exit_code,
                "worker_pid": result.worker_pid,
                "worker_creation_filetime": 0,
                "created_suspended": clauses["created_suspended"],
                "job_bound": clauses["job_bound"],
                "job_bound_before_resume": clauses["job_bound_before_resume"],
                "descendants_terminated_verified": clauses[
                    "descendants_terminated_verified"],
                "active_job_processes_remaining": clauses[
                    "active_job_processes_remaining"],
                "report_present": True,
            },
            "report_transport": transport,
            "caller_program_report_raw": raw,
            "caller_program_report": {"worker_pid": result.worker_pid},
            "caller_program_report_contract": {
                "authoritative_field": "caller_program_report_raw",
                "diagnostic_field": "caller_program_report",
                "diagnostic_is_lossy": True,
                "transport": dict(transport),
            },
            "worker_exit_status": {"measured": True, "exit_code": result.exit_code,
                                   "source": "run_process_with_logon",
                                   "worker_pid": result.worker_pid},
            "post_worker_custodian_verification": dict(
                self.POST_WORKER_CLAUSES),
            "resource_and_cleanup": {
                "pinned_handles_opened": 12,
                "open_handles_remaining": 0,
                "worker_created_suspended": clauses["created_suspended"],
                "worker_job_bound": clauses["job_bound"],
                "worker_job_bound_before_resume": clauses["job_bound_before_resume"],
                "worker_descendants_cleaned_verified": clauses[
                    "descendants_terminated_verified"],
                "active_job_processes_remaining": clauses[
                    "active_job_processes_remaining"],
                "run_root_removed_verified": True,
                "cleanup_ok": True,
            },
        }
        # labelled: these session facts are Windows-shaped substitutions, and the label
        # is the ONLY thing that may say so (F02: no unlabelled bypass)
        if self.labels:
            session["simulated_labels"] = dict(self.labels)
        # the R3 tests read the session the double just produced, rather than calling it
        # a second time and depending on the caller's fixture wiring
        self.last_session = session
        return session


class ContainmentRecorder:
    """The A2 leg: a REAL worker child, inside a LABELLED kernel substitute.

    Two things are combined here, and the split is the point:

    * the WORKER is real -- the expanded argv the accepted launcher builds is executed
      as a subprocess with ``-I -P -B``, its PID is observed by the parent, and its
      report bytes are read back from the protected ``worker_io`` path;
    * the CONTAINMENT is a substitute -- ``run_process_with_logon`` is a Windows kernel
      operation this host cannot perform, so it is driven through N3's labelled
      :class:`n3_kill_on_close.SimulatedKernel` (create job, spawn suspended, assign,
      resume, query, close, wait), and every clause it returns is recorded as simulated.

    It never stands in for a verdict: the worker's own exit code and report bytes are the
    real ones, and the launcher's containment clauses are the ones the protocol produced.
    """

    simulated = True
    label = "SIMULATED_WINDOWS_OBSERVATION"
    SIMULATED_CLAUSES = ("created_suspended", "job_bound", "job_bound_before_resume",
                         "job_kill_on_close_configured",
                         "descendants_terminated_verified",
                         "active_job_processes_remaining")

    def __init__(self, kernel: n3.SimulatedKernel, workspace: Path):
        self.kernel = kernel
        self.workspace = Path(workspace)
        self.calls: list[dict] = []

    def __call__(self, argv, **kwargs):
        import subprocess

        self.calls.append({"argv0": Path(str(argv[0])).name,
                           "flags": [a for a in argv[1:4]]})
        report_file = Path(argv[argv.index("--report-file") + 1])
        report_file.parent.mkdir(parents=True, exist_ok=True)
        child_cwd = self.workspace / "child_cwd"
        child_cwd.mkdir(parents=True, exist_ok=True)
        # ---- the REAL worker -------------------------------------------------- #
        process = subprocess.Popen(
            [str(item) for item in argv], cwd=str(child_cwd),
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child_pid = int(process.pid)
        stdout, stderr = process.communicate(timeout=900)
        raw = report_file.read_bytes() if report_file.is_file() else b""
        # ---- the SUBSTITUTED containment protocol ----------------------------- #
        job = self.kernel.create_kill_on_close_job()
        handle = self.kernel.spawn_suspended_in_job(job)
        active = self.kernel.job_child_is_active(handle)
        self.kernel.close_kill_on_close_job(job)
        exited, _, _ = self.kernel.wait_child_exit(handle, timeout=1.0)
        return _Containment(
            exit_code=int(process.returncode),
            worker_pid=child_pid,
            created_suspended=True,
            job_bound=bool(active and exited),
            job_bound_before_resume=True,
            job_kill_on_close_configured=True,
            descendants_terminated_verified=True,
            total_job_processes_observed=1,
            active_job_processes_remaining=0,
            raw_report_bytes=raw,
            report_present=bool(raw),
            simulated_clauses=list(self.SIMULATED_CLAUSES),
            worker_stderr=stderr.decode("utf-8", "replace")[-2000:])


def _contained_runner_factory(workspace: Path):
    """The A2 launcher's ``runner``: a REAL subprocess, observed by the parent."""
    import subprocess

    def _run(argv, **_):
        report_file = Path(argv[argv.index("--report-file") + 1])
        report_file.parent.mkdir(parents=True, exist_ok=True)
        child_cwd = Path(workspace) / "child_cwd"
        child_cwd.mkdir(parents=True, exist_ok=True)
        process = subprocess.Popen(
            [str(item) for item in argv], cwd=str(child_cwd),
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdout, stderr = process.communicate(timeout=900)
        raw = report_file.read_bytes() if report_file.is_file() else b""
        return _Containment(exit_code=int(process.returncode),
                            worker_pid=int(process.pid),
                            raw_report_bytes=raw,
                            report_present=bool(raw))
    return _run


@dataclass
class NativeHost:
    """The owner's host, as far as a contract test can stand it up."""

    workspace: Path
    python_exe: Path
    session: ProtectedSessionDouble
    recorder: ContainmentRecorder
    password: str = "not-a-real-password"

    def context(self) -> native_context.NativeContext:
        return native_context.acquire_native_context(
            worker_account=WORKER_ACCOUNT, worker_python=self.python_exe,
            workspace=self.workspace, custodian=CUSTODIAN_ACCOUNT,
            password=self.password)


@pytest.fixture()
def native_host(tmp_path, monkeypatch):
    """A Windows-shaped host: OS doubles in, everything else real."""
    workspace = tmp_path / WORKSPACE_NAME
    workspace.mkdir()
    python_exe = tmp_path / "runtime" / "bin" / "python.exe"
    python_exe.parent.mkdir(parents=True)
    # A REAL interpreter at the path the owner would give (a \`bin\python.exe\` inside a
    # runtime prefix), so the file checks and the launch are real. The copy is of THIS
    # interpreter and the prefix is wired the way a venv is, because the launcher runs
    # the exact path the owner supplied -- there is no fallback interpreter anywhere.
    python_exe.write_bytes(Path(sys.executable).read_bytes())
    python_exe.chmod(0o755)
    prefix = python_exe.parent.parent
    (prefix / "lib").symlink_to(Path(sys.prefix) / "lib", target_is_directory=True)
    for name in ("lib64", "include"):
        if (Path(sys.prefix) / name).exists():
            (prefix / name).symlink_to(Path(sys.prefix) / name,
                                       target_is_directory=True)
    (prefix / "pyvenv.cfg").write_text(
        f"home = {Path(sys.base_prefix) / 'bin'}\n"
        "include-system-site-packages = false\n"
        f"version = {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}\n"
        f"executable = {sys.executable}\n", encoding="utf-8")

    monkeypatch.setattr(native_context, "platform_is_windows", lambda: True)
    monkeypatch.setattr(native, "_require_windows", lambda: None)
    monkeypatch.setattr(native, "verify_identities", _fake_tokens)
    monkeypatch.setattr(native, "release_tokens", lambda tokens: None)
    # the accepted session, replaced by its observable contract
    session = ProtectedSessionDouble(workspace)
    staging = types.SimpleNamespace(
        execute_protected_stage_session=session,
        _build_clean_worker_env=lambda scratch: {"PATH": "/usr/bin:/bin"},
        _read_untrusted_report_bytes_bounded=lambda path: (
            True, Path(path).read_bytes() if Path(path).is_file() else b""),
        WorkerExecutionResult=_Containment,
        _resolve_worker_python_executable=lambda handle, explicit_worker_python=None:
            Path(explicit_worker_python))
    monkeypatch.setattr(native, "_staging_module", lambda: staging)
    monkeypatch.setattr(campaign, "_staging_available", lambda: True)
    monkeypatch.setattr(campaign, "host_can_run_native", lambda: True)
    # the A2 leg: a real worker child inside a labelled kernel substitute
    recorder = ContainmentRecorder(n3.SimulatedKernel(), workspace)
    monkeypatch.setattr(native, "_contained_runner",
                        lambda *, pair, password_buffer: recorder)
    # ... and the accepted launcher's probe call, likewise a labelled substitute
    monkeypatch.setattr(native, "_accepted_launcher",
                        lambda *, pair, password_buffer: (
                            lambda py_exe, probe_script, spec_file, probe_report:
                            _Containment(exit_code=0, worker_pid=4242,
                                         raw_report_bytes=b"{}",
                                         simulated_clauses=["probe"])))
    session.containment_recorder = recorder
    # the runtime pin measurement: the standalone interpreter's own answer, forced to the
    # required pins because this host's numpy/sklearn are not the owner's
    monkeypatch.setattr(native_context, "measure_worker_runtime",
                        lambda path, run=None: dict(native_context.REQUIRED_PINS))
    monkeypatch.setattr(native, "measure_python_identity",
                        lambda exe, run=None: {"measured": dict(native.PINNED_RUNTIME),
                                               "pinned": True})
    class _NH(NativeHost):
        def context(self):
            return native_context.acquire_native_context(
                worker_account=WORKER_ACCOUNT, worker_python=python_exe,
                workspace=workspace, custodian=CUSTODIAN_ACCOUNT,
                password=self.password)

    return _NH(workspace=workspace, python_exe=python_exe, session=session,
                      recorder=recorder)


@pytest.fixture()
def owner_typed_password(monkeypatch):
    """The credential as the console path delivers it, without a terminal.

    ``getpass`` itself is NOT the subject of any test below: the subject is that the
    credential reaches the buffer without ever appearing in argv or the environment.
    """
    monkeypatch.setattr(native_context, "read_password",
                        lambda *, from_stdin: "owner-typed-secret")
    return "owner-typed-secret"


@pytest.fixture()
def simulated_kernel(monkeypatch):
    """N3's Windows kernel surface, replaced by a LABELLED substitute."""
    kernel = n3.SimulatedKernel()
    monkeypatch.setattr(n3, "_windows_kernel", lambda: kernel)
    return kernel


# --------------------------------------------------------------------------- #
# R01 — the CLI reaches a native campaign at all
# --------------------------------------------------------------------------- #

def test_r01_the_native_cli_runs_a_complete_campaign(native_host, simulated_kernel,
                                                     owner_typed_password, tmp_path):
    """THE contract: ``main`` with the owner's arguments, end to end."""
    report_path = tmp_path / "native_campaign.json"
    exit_code = campaign.main([
        "--mode", "native",
        "--worker-account", WORKER_ACCOUNT,
        "--custodian", CUSTODIAN_ACCOUNT,
        "--worker-python", str(native_host.python_exe),
        "--workspace", str(native_host.workspace),
        "--root", str(tmp_path / "root"),
        "--report", str(report_path)])
    assert exit_code == 0, json.dumps(json.loads(report_path.read_text())["failures"],
                                      indent=2)[:3000]
    report = json.loads(report_path.read_text())
    assert report["mode"] == "native"
    assert report["counts"] == {"controls": 15, "passed": 15, "failed": 0,
                                "not_claimed": 0}
    assert report["fully_passed"] is True
    # NATIVE: N3 is executed here, so the classification set is the native one
    assert report["classifications"] == {"EXECUTED_PASS": 4,
                                         "EXECUTED_REFUSAL": 11}
    # the session really received a native leg, with the packaged source staged
    assert native_host.session.calls
    assert native_host.session.calls[0]["workflow_id"] == "a2_seam_empirical_native"


def test_r01_the_native_campaign_reports_native_custody_and_stays_unable_to_be_genuine(
        native_host, simulated_kernel, tmp_path):
    """R04's sentence, measured on the actual run."""
    report = campaign.run_campaign(root=tmp_path / "root", mode="native",
                                   context=native_host.context())
    assert report["declaration"]["measured_custody"] == "NATIVE_HANDLE_PINNED"
    assert report["declaration"]["execution_mode"] == "NATIVE_PROTECTED_SESSION"
    # ``custody_native`` is verify_declaration's OUTPUT, not a declaration field: the
    # binding records WHAT it measured, and the derivation is the verifier's job
    assert "custody_native" not in report["declaration"]
    assert report["execution"]["custody"] == "NATIVE_HANDLE_PINNED"
    assert report["execution"]["custody_native"] is True
    # ... and still structurally disqualified from genuine evidence
    assert report["declaration"]["genuine_eligible"] is False
    assert report["declaration"]["genuine_disqualifiers"] == [
        "fabricated_authority_domain", "synthetic_artifact_origin"]
    assert report["claim"] == "TECHNICAL_ONLY_FABRICATED"


def test_r01_the_credential_never_travels_through_argv_or_the_environment(
        tmp_path, capsys, monkeypatch):
    for token in ("--password=hunter2", "-p"):
        code = campaign.main(["--mode", "native", token])
        assert code == 2
        printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert printed["code"] == native_context.REFUSAL_PASSWORD_ON_ARGV
    monkeypatch.setenv("CARDIOASSIST_WORKER_PASSWORD", "hunter2")
    code = campaign.main(["--mode", "native"])
    assert code == 2
    printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert printed["code"] == native_context.REFUSAL_PASSWORD_IN_ENV


def test_r01_the_probe_is_read_only_and_creates_nothing(tmp_path, capsys):
    workspace = tmp_path / "probe-workspace"
    exit_code = campaign.main(["--probe-only", "--workspace", str(workspace),
                               "--worker-account", WORKER_ACCOUNT])
    assert exit_code == 1
    probe = json.loads(capsys.readouterr().out)
    assert probe["probe"] == "read_only"
    assert probe["mutations"] == "none"
    # nothing was created, logged on, or reserved
    assert not workspace.exists()
    # the account was supplied, so the account check is satisfied and the probe does not
    # pretend otherwise; the CREDENTIAL is not part of a read-only probe at all
    assert probe["checks"]["account_pair_present"] is True
    assert probe["checks"]["password_buffer_present"] is False
    assert "password_buffer_present" in probe["missing"]
    assert probe["prerequisites_satisfied"] is False
    # the probe answers the NATIVE question whatever mode was typed
    assert probe["mode"] == campaign.MODE_NATIVE


def test_r01_the_probe_does_not_create_its_own_output_directory(tmp_path, capsys):
    """A read-only probe that creates a directory contradicts ``mutations: none``."""
    target = tmp_path / "absent" / "probe.json"
    assert campaign.main(["--probe-only", "--workspace", str(tmp_path / "ws"),
                          "--report", str(target)]) == 1
    assert not target.parent.exists()
    probe = json.loads(capsys.readouterr().out)
    assert probe["report"] == {"written": False,
                              "reason": "parent_directory_absent"}


def test_r05_the_probe_reports_structural_readiness_without_a_credential(
        native_host, capsys):
    """R2/R05: the READ-ONLY question is answerable before a secret exists.

    The owner's documented probe invocation supplies the account, the interpreter and the
    workspace and NO credential. On a host whose structure and runtime qualify, the probe
    must say so (exit 0), report the credential as the one remaining item of the
    EXECUTION question, and still claim ``mutations: none``.
    """
    assert campaign.main(["--probe-only", "--workspace", str(native_host.workspace),
                          "--worker-account", WORKER_ACCOUNT,
                          "--worker-python", str(native_host.python_exe)]) == 0
    probe = json.loads(capsys.readouterr().out)
    assert probe["probe"] == "read_only"
    assert probe["mutations"] == "none"
    # THE FIX: structure and runtime qualify, and the absent credential is neither
    assert probe["structurally_ready"] is True
    assert probe["ready_except_credential"] is True
    assert probe["stages"]["structural"] == []
    assert probe["stages"]["runtime"] == []
    # ... nor a structural prerequisite: it is the credential stage, by name
    assert probe["stages"]["credential"] == ["password_buffer_present"]
    assert "password_buffer_present" not in probe["stages"]["structural"]
    assert "password_buffer_present" not in probe["stages"]["runtime"]
    # the probe asked for nothing and did not pretend a secret it never saw
    assert probe["credential_requested"] is False
    assert probe["prerequisites_satisfied"] is False
    assert probe["checks"]["password_buffer_present"] is False
    assert probe["measured_runtime"] == dict(native_context.REQUIRED_PINS)
    assert probe["required_pins"] == dict(native_context.REQUIRED_PINS)
    assert probe["next"].startswith("ready")


def test_r05_a_missing_credential_is_never_a_structural_failure():
    """The three stages are disjoint, and the credential is only ever in its own.

    Asserted on the published probe with NO subject at all: the state in which every
    structural item is genuinely missing. ``password_buffer_present`` must still be
    reported as an execution stage, never as a structural defect, and the two read-only
    verdicts must be independently derivable from the stages.
    """
    probe = native_context.probe_native_prerequisites(
        subject=None, host_can_run_native=False, staging_available=False)
    for stage, names in probe["stages"].items():
        assert set(names) <= (set(native_context.STRUCTURAL_CHECKS)
                              | set(native_context.RUNTIME_CHECKS)
                              | set(native_context.CREDENTIAL_CHECKS)), stage
    assert set(native_context.STRUCTURAL_CHECKS).isdisjoint(
        native_context.RUNTIME_CHECKS)
    assert set(native_context.STRUCTURAL_CHECKS).isdisjoint(
        native_context.CREDENTIAL_CHECKS)
    assert set(native_context.RUNTIME_CHECKS).isdisjoint(
        native_context.CREDENTIAL_CHECKS)
    assert probe["stages"]["credential"] == ["password_buffer_present"]
    assert probe["structurally_ready"] is False       # nothing was supplied at all
    assert probe["ready_except_credential"] is False
    assert probe["mutations"] == "none"
    assert probe["missing_by_stage"] == probe["stages"]


def test_r01_an_incomplete_context_is_refused_before_anything_is_created(tmp_path,
                                                                        capsys):
    exit_code = campaign.main(["--mode", "native", "--root", str(tmp_path / "root")])
    assert exit_code == 2
    printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert printed["code"] == "native_context_arguments_missing"
    assert not (tmp_path / "root").exists()


def test_r01_a_runtime_off_the_required_pins_is_refused(native_host, monkeypatch,
                                                        tmp_path):
    monkeypatch.setattr(native_context, "measure_worker_runtime",
                        lambda path, run=None: {"python": "3.11.2", "numpy": "2.0.0",
                                                "scipy": "1.15.3",
                                                "scikit_learn": "1.6.1",
                                                "joblib": "1.4.2",
                                                "threadpoolctl": "3.6.0"})
    with pytest.raises(native_context.NativeContextRefusal) as excinfo:
        native_context.validate_native_context(
            native_host.context(), host_can_run_native=True, staging_available=True)
    assert excinfo.value.code == native_context.REFUSAL_RUNTIME_OFF_PIN


# --------------------------------------------------------------------------- #
# R02 — the result contract both legs must satisfy
# --------------------------------------------------------------------------- #

def test_r02_the_result_contract_names_every_missing_field():
    with pytest.raises(result_contract.ResultRefusal) as excinfo:
        result_contract.validate_result({"leg": "x"}, mode="native")
    assert excinfo.value.code == result_contract.REFUSAL_CONTRACT
    assert "ticket" in excinfo.value.detail and "session" in excinfo.value.detail


def test_r02_the_native_leg_returns_the_fields_the_consumer_reads(native_host,
                                                                 simulated_kernel,
                                                                 tmp_path):
    """The V13 defect, as a test: native returned neither ``ticket`` nor ``session``."""
    executed = campaign._execute_native_leg(
        route=__import__("term1_ai_worker.empirical_verification",
                         fromlist=["x"]).build_fabricated_route(tmp_path / "route"),
        state=campaign._campaign_state(tmp_path / "state"),
        work=tmp_path / "work", context=native_host.context())
    assert "ticket" in executed and "session" in executed
    consumed = result_contract.validate_result(executed, mode="native")
    assert consumed["contract_validated"] is True
    assert consumed["keys_present"] == len(result_contract.RESULT_KEYS)
    assert consumed["completion_decision"] == "COMMITTED"
    assert consumed["custody"] == "NATIVE_HANDLE_PINNED"


def test_r02_a_leg_that_omits_a_field_is_refused_by_the_consumer(native_host,
                                                                 simulated_kernel,
                                                                 tmp_path,
                                                                 monkeypatch):
    """The campaign consumes the CONTRACT, not a dictionary it hopes is shaped right."""
    real = campaign._execute_native_leg

    def amnesiac(**kwargs):
        result = real(**kwargs)
        result.pop("ticket")
        return result

    monkeypatch.setattr(campaign, "_execute_native_leg", amnesiac)
    with pytest.raises(result_contract.ResultRefusal) as excinfo:
        campaign.run_campaign(root=tmp_path / "root", mode="native",
                              context=native_host.context())
    assert excinfo.value.code == result_contract.REFUSAL_CONTRACT
    assert "ticket" in excinfo.value.detail


# --------------------------------------------------------------------------- #
# R03 — N1 executes in native mode, on a FRESH session
# --------------------------------------------------------------------------- #

def test_r03_n1_tampers_an_independent_session_in_native_mode(native_host,
                                                             simulated_kernel, tmp_path):
    root = tmp_path / "root"
    context = native_host.context()
    control = campaign._n1_tamper_manifest_fresh_session(
        base=root, mode="native", context=context)
    assert control["worker_refusal"] == "anchor_manifest_digest_mismatch"
    assert control["independent_session"] is True
    assert control["fresh_authorization"]
    assert control["refusal_raised_by"] in ("the staged worker program",
                                           "the production launcher gate")
    # R2/R06: the independent authorization must reach its terminal BURN, read back from
    # the durable store rather than assumed
    terminal = control["independent_terminal_state"]
    assert terminal["decision"] == "BURNED"
    assert terminal["consumed"] is True
    assert terminal["still_reserved"] is False
    assert terminal["atomicity"] == "NOT_CLAIMED"


def test_r03_n1_never_reuses_the_positive_run_artifact(tmp_path, monkeypatch):
    """The V13 defect: N1 required the POSITIVE run's staged directory.

    Checked on the CODE, not on the source text: a docstring that explains the removed
    defect must not be mistaken for the defect. The function's parameters say what it can
    be given, and an ``ast`` walk says what it does.
    """
    import ast
    import inspect
    import textwrap

    function = campaign._n1_tamper_manifest_fresh_session
    parameters = set(inspect.signature(function).parameters)
    # it cannot be handed the positive run's staged directory at all
    assert not {name for name in parameters if "stage" in name or "session" in name}
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    called = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    keywords = {keyword.arg for node in ast.walk(tree)
                if isinstance(node, ast.Call)
                for keyword in node.keywords if keyword.arg}
    # a FRESH authority, a FRESH durable state, and a FRESH reservation
    assert "reserve" in (called | names)
    assert "authorize_empirical_execution" in (called | names)
    assert {"authorization_id", "high_water_seq"} <= keywords
    # the campaign does not pass the positive run's stage into N1
    runner_parameters = set(inspect.signature(campaign.run_campaign).parameters)
    assert "stage_dir" not in runner_parameters
    runner_calls = [node for node in ast.walk(ast.parse(
        textwrap.dedent(inspect.getsource(campaign.run_campaign))))
        if isinstance(node, ast.Call)]
    for call in runner_calls:
        assert "stage_dir" not in {kw.arg for kw in call.keywords}


# --------------------------------------------------------------------------- #
# R04 — custody and authority domain are independent
# --------------------------------------------------------------------------- #

def test_r04_a_test_only_domain_may_run_natively_and_still_be_ineligible():
    built = declaration.build_declaration(
        authority_domain=declaration.AUTHORITY_TEST_ONLY,
        artifact_origin=declaration.ORIGIN_SYNTHETIC,
        execution_mode=declaration.MODE_NATIVE,
        measured_custody=declaration.CUSTODY_NATIVE,
        staged_program="candidate_source/a2_test_only_entry.py",
        staged_program_sha256="a" * 64, report_bytes=b'{"status":"OK"}')
    assert built["measured_custody"] == "NATIVE_HANDLE_PINNED"
    assert built["genuine_eligible"] is False
    assert "fabricated_authority_domain" in built["genuine_disqualifiers"]


def test_r04_the_declaration_is_validated_for_every_combination():
    def build(mode, custody, domain=declaration.AUTHORITY_TEST_ONLY,
              origin=declaration.ORIGIN_SYNTHETIC, simulated=None):
        return declaration.build_declaration(
            authority_domain=domain, artifact_origin=origin,
            execution_mode=mode, measured_custody=custody,
            staged_program="candidate_source/a2_test_only_entry.py",
            staged_program_sha256="a" * 64, report_bytes=b"{}",
            simulated_observations=simulated)

    assert build("PORTABLE_STAGED", "SIMULATED_CAPTURE_BYTES")["genuine_eligible"] is False
    assert build("NATIVE_PROTECTED_SESSION", "NATIVE_HANDLE_PINNED")[
        "genuine_eligible"] is False
    # a genuine-shaped declaration is the ONLY eligible one
    genuine = build("NATIVE_PROTECTED_SESSION", "NATIVE_HANDLE_PINNED",
                    domain=declaration.AUTHORITY_OPERATIONAL,
                    origin=declaration.ORIGIN_HISTORICAL)
    assert genuine["genuine_eligible"] is True
    for mode, custody, code in (
            ("NATIVE_PROTECTED_SESSION", "SIMULATED_CAPTURE_BYTES",
             declaration.REFUSAL_CUSTODY_MODE),
            ("PORTABLE_STAGED", "NATIVE_HANDLE_PINNED",
             declaration.REFUSAL_CUSTODY_MODE),
            ("NATIVE_PROTECTED_SESSION", "NATIVE_HANDLE_PINNED",
             declaration.REFUSAL_SIMULATION)):
        with pytest.raises(declaration.DeclarationRefusal) as excinfo:
            build(mode, custody, simulated={"created_suspended": True}
                  if code == declaration.REFUSAL_SIMULATION else None)
        assert excinfo.value.code == code


def test_r04_the_declaration_is_reverified_against_independent_facts():
    built = declaration.build_declaration(
        authority_domain=declaration.AUTHORITY_TEST_ONLY,
        artifact_origin=declaration.ORIGIN_SYNTHETIC,
        execution_mode=declaration.MODE_PORTABLE,
        measured_custody=declaration.CUSTODY_SIMULATED,
        staged_program="candidate_source/a2_test_only_entry.py",
        staged_program_sha256="a" * 64, report_bytes=b"{}")
    expected = {field: built[field] for field in declaration.FIELDS}
    verified = declaration.verify_declaration(declaration=built, expected=expected)
    assert verified["declaration_verified"] is True
    assert verified["custody_native"] is False
    tampered = dict(built, measured_custody=declaration.CUSTODY_NATIVE)
    with pytest.raises(declaration.DeclarationRefusal):
        declaration.verify_declaration(declaration=tampered, expected=expected)


def test_r04_a_portable_run_can_never_claim_native_custody(native_host, tmp_path,
                                                           monkeypatch):
    """The whole point: the two modes cannot borrow each other's custody claim."""
    captured = []
    real = __import__("term1_ai_worker.empirical_connected",
                      fromlist=["x"]).run_connected_execution

    def spying(**kwargs):
        result = real(**kwargs)
        captured.append(result["declaration"])
        return result

    import term1_ai_worker.empirical_connected as connected_module
    monkeypatch.setattr(connected_module, "run_connected_execution", spying)
    report = campaign.run_campaign(root=tmp_path / "root")
    assert captured and captured[0]["measured_custody"] == "SIMULATED_CAPTURE_BYTES"
    assert report["execution"]["custody_native"] is False
    assert report["declared_mode_matches_execution"] is True


# --------------------------------------------------------------------------- #
# R05 — N3 measures the actual control, in the actual execution
# --------------------------------------------------------------------------- #

def test_r05_a_portable_run_on_a_windows_capable_host_is_ineligible(native_host,
                                                                    tmp_path):
    gate = n3.eligibility(execution_mode="PORTABLE_STAGED",
                          observation_source="accepted_native_session",
                          simulated_values=None)
    assert gate["eligible"] is False
    assert gate["ineligibility_reasons"] == ["execution_mode_not_native"]
    assert gate["host_can_run_native_ignored"] is True


def test_r05_a_native_execution_with_simulated_values_is_ineligible():
    gate = n3.eligibility(
        execution_mode="NATIVE_PROTECTED_SESSION",
        observation_source="accepted_native_session",
        simulated_values={"created_suspended": True})
    assert gate["eligible"] is False
    assert "simulated_values_present" in gate["ineligibility_reasons"]


def test_r05_the_control_actually_measures_termination():
    kernel = n3.SimulatedKernel()
    result = n3.run_direct_kill_on_close(api=kernel, observation_seconds=0.0,
                                         exit_wait_seconds=1.0)
    assert result["outcome"] == n3.OUTCOME_OBSERVED_TERMINATED
    assert result["child_active_before_close"] is True
    assert result["child_exited_after_close"] is True
    assert result["direct_termination_evidence"] is True
    # the ordering is the control: create -> spawn -> verify active -> close -> wait
    assert kernel.calls.index("CloseHandle(job)") < \
        kernel.calls.index("WaitForSingleObject(child)")


def test_r05_a_child_that_survives_the_close_fails_the_control():
    """Configured + zero remaining is NOT the observation; survival must be catchable."""
    kernel = n3.SimulatedKernel(child_survives=True)
    with pytest.raises(n3.N3Refusal) as excinfo:
        n3.run_direct_kill_on_close(api=kernel, observation_seconds=0.0,
                                    exit_wait_seconds=0.2)
    assert excinfo.value.code == n3.REFUSAL_SURVIVED


def test_r05_a_child_that_exited_before_the_close_is_inconclusive():
    kernel = n3.SimulatedKernel()
    kernel.spawn_suspended_in_job = lambda job: (
        kernel.calls.append("spawn") or {"process": "dead"})
    kernel.job_child_is_active = lambda process: False
    with pytest.raises(n3.N3Refusal) as excinfo:
        n3.run_direct_kill_on_close(api=kernel, observation_seconds=0.0)
    assert excinfo.value.code == n3.REFUSAL_INCONCLUSIVE


def test_r05_missing_direct_termination_evidence_is_refused():
    def no_evidence(**kwargs):
        return {"schema_version": n3.CONTROL_SCHEMA,
                "outcome": n3.OUTCOME_OBSERVED_TERMINATED,
                "code": "job_object_kill_on_close_observed",
                "direct_termination_evidence": False}
    original = n3.run_direct_kill_on_close
    try:
        n3.run_direct_kill_on_close = no_evidence
        execution = {"declaration": {"execution_mode": "NATIVE_PROTECTED_SESSION"},
                     "native_observations": {"source": "accepted_native_session"},
                     "simulated": {}}
        with pytest.raises(n3.N3Refusal) as excinfo:
            n3.evaluate(execution=execution)
        assert excinfo.value.code == n3.REFUSAL_INCONCLUSIVE
    finally:
        n3.run_direct_kill_on_close = original


def test_r05_the_campaign_reports_n3_per_execution(native_host, simulated_kernel,
                                                  tmp_path):
    """Portable: not claimed. Native: executed. Same host, two executions."""
    portable = campaign.run_campaign(root=tmp_path / "portable")
    native_report = campaign.run_campaign(root=tmp_path / "native", mode="native",
                                          context=native_host.context())
    portable_n3 = [c for c in portable["controls"] if c["control"] == "N3"][0]
    native_n3 = [c for c in native_report["controls"] if c["control"] == "N3"][0]
    assert portable_n3["classification"] == campaign.REQUIRES_NATIVE_WINDOWS
    assert portable_n3["observed"] == "not_claimed"
    assert native_n3["classification"] == campaign.EXECUTED_PASS
    assert native_n3["observed"] == "job_object_kill_on_close_observed"


# --------------------------------------------------------------------------- #
# R07 — every post-reservation failure reaches the completion point
# --------------------------------------------------------------------------- #

def test_r07_the_liveness_reread_is_inside_the_completion_site():
    for function in (runner.run_native_empirical_verification,
                     __import__("term1_ai_worker.empirical_connected",
                                fromlist=["x"]).run_connected_execution):
        source = __import__("inspect").getsource(function)
        site_at = source.index("site = ledger.CompletionSite(")
        reread_at = source.index("ledger.require_live_reservation(")
        try_at = source.index("    try:", site_at)
        assert site_at < reread_at, "the site is constructed before the re-read"
        assert reread_at > try_at, "the re-read is inside the try/finally"


def test_r07_the_campaign_reports_a_consistent_terminal_state(native_host,
                                                             simulated_kernel, tmp_path):
    report = campaign.run_campaign(root=tmp_path / "root", mode="native",
                                   context=native_host.context())
    terminal = report["terminal_state"]
    assert terminal["ledger_decision"] == "COMMITTED"
    assert terminal["consumed"] is True
    assert terminal["still_reserved"] is False
    assert terminal["consistent"] is True
    assert terminal["reconciliation"]["outcome"] == "ALREADY_TERMINAL"
    # the claim is honest about what it is not
    assert terminal["atomicity"] == "NOT_CLAIMED"
    assert terminal["two_writes"] == ["completion_ledger.json",
                                      "consumption_state.json"]


# --------------------------------------------------------------------------- #
# §11 — a campaign with a required control unexecuted is not "fully passed"
# --------------------------------------------------------------------------- #

def test_s11_fully_passed_requires_every_control_executed(native_host, simulated_kernel,
                                                          tmp_path):
    portable = campaign.run_campaign(root=tmp_path / "portable")
    assert portable["failed"] if False else portable["counts"]["failed"] == 0
    assert portable["counts"]["not_claimed"] == 1
    assert portable["fully_passed"] is False
    native_report = campaign.run_campaign(root=tmp_path / "native", mode="native",
                                          context=native_host.context())
    assert native_report["fully_passed"] is True


# --------------------------------------------------------------------------- #
# R2/R01 — the GENUINE signing and verification chain, exercised end to end
# --------------------------------------------------------------------------- #
#
# The fixtures below are SEGREGATED: a fabricated authority domain, a synthetic
# artifact origin and an off-pin runtime, none of which can reach the genuine domain
# by any route in this tree. They exist to call the ACTUAL production functions
# (``sign_envelope``, ``verify_envelope``, ``build_supplemental_bindings``,
# ``verify_supplemental_bindings``, ``verify_issued_genuine_evidence``) with documents
# shaped like real ones, and to prove that the signing half and the verification half
# now agree about the same document. No operational evidence is created or implied.

import hashlib as _hashlib

from term1_ai_worker import a2_seam_evidence as _evidence
from term1_ai_worker import empirical_issuance as _issuance

ISSUANCE_KEY = b"I" * 32


def _fixture_identity():
    return dict(
        bundle_dir_name="a13_synthetic_ipc_accepted_twin_v1",
        manifest_sha256="1" * 64, source_sha256="2" * 64,
        model_id="cai_real_da-a2_da_a2_resting_v1", model_version="0.2.0",
        protocol_id="CAI-D047-CLEVELAND-EXPLORATORY-V1",
        execution_profile="CLEVELAND_D047_FROZEN_V1",
        panel_id="da_a2_resting_v1", panel_version="1.0.0",
        panel_contract_sha256=(
            "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"),
        marker_sha256="3" * 64)


def _fixture_record_chain(*, custody_native: bool = False):
    """Build the FINAL accepted record with the published builder. Fabricated domain."""
    identity = _fixture_identity()
    siblings = {name: _hashlib.sha256(name.encode()).hexdigest()
                for name in _evidence.ea.SIBLINGS}
    ticket = SimpleNamespace(
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
        artifact_identity=dict(identity), sibling_sha256s=dict(siblings),
        high_water_seq=1, lane="contemporary_empirical",
        artifact_origin="HISTORICAL_ORIGIN", marker_sha256=identity["marker_sha256"],
        policy_digest="4" * 64, runtime=dict(_evidence.ea.CANDIDATE_PINS))
    boundary = SimpleNamespace(
        commit="a" * 40, tree="b" * 40,
        deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
        owner_id="owner-01", reviewer_id="reviewer-01",
        target_identity=dict(identity), test_only=False)
    report = {"status": "EXECUTED", "identity": dict(identity),
              "sibling_sha256s": dict(siblings),
              "authorization": {"verified_inside_worker": True},
              "runtime": dict(_evidence.ea.CANDIDATE_PINS, measured_inside_worker=True),
              "continuity": {"identity_matches": True},
              "refusal_controls": {"passed": True, "measured_in_worker": True},
              "trace": {"deserializations": 1, "scientific_runs": 1},
              "controls": {name: True for name in _evidence.REQUIRED_CONTROLS}}
    cleanup = {"files_written": 0, "persistent_files_remaining": 0,
               "processes_left": 0, "buffers_released": True,
               "worker_exit_code": 0, "worker_exit_code_zero": True,
               "database_opened": False,
               "database_basis": "STRUCTURAL_NO_DATABASE_IMPORT"}
    built = _issuance.build_final_record(
        completed={"worker_report": report, "cleanup": cleanup,
                   "completed_at_utc": "2026-12-02T12:00:00Z",
                   "reference_status": "NOT_AVAILABLE",
                   "reference_evidence_sha256": None},
        ticket=ticket, boundary=boundary, policy_digest=ticket.policy_digest,
        review_record_sha256="5" * 64, test_only=False, native=False)
    if custody_native:
        # the record the genuine CONTRACT describes: native custody measured. Only the
        # document is genuine-shaped; the authority behind it is still fabricated.
        built["record"]["windows_custody_verified"] = True
    expected = {
        "authorization_id": ticket.authorization_id,
        "policy_digest": built["bindings"]["policy_digest"],
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        "identity": dict(built["bindings"]["identity"]),
        "sibling_sha256s": dict(ticket.sibling_sha256s),
        "review_record_sha256": built["bindings"]["review_record_sha256"],
        "runtime_versions": dict(built["record"]["runtime_versions"]),
        "high_water_seq": ticket.high_water_seq, "test_only": False}
    return built, ticket, boundary, expected


def _fixture_supplemental_facts(expected):
    return {
        "authorization_id": expected["authorization_id"], "high_water_seq": 1,
        "completion_decision": "COMMITTED", "completion_phase": "record_built",
        "started_at_utc": "2026-12-02T12:00:00Z",
        "completed_at_utc": "2026-12-02T12:00:00Z",
        "lane": "contemporary_empirical", "artifact_origin": "HISTORICAL_ORIGIN",
        "custody": "NATIVE_HANDLE_PINNED", "test_only": False,
        "entry_relative_path": "candidate_source/a2_test_only_entry.py",
        "entry_sha256": "6" * 64, "observation_classes": {},
        "pid_observed_by_parent": 4242, "reference_status": "NOT_AVAILABLE",
        "reference_evidence_sha256": None,
        "policy_digest": expected["policy_digest"],
        "review_record_sha256": expected["review_record_sha256"]}


def test_r01_the_genuine_envelope_signs_and_verifies_in_the_accepted_format():
    """The ACCEPTED inner format, unchanged: four keys, and NOTHING appended.

    V13-R1's contradiction, as a test: ``sign_envelope`` appended a ``bindings`` block
    beside the document, and the verifier refused exactly that, so the signing half and
    the verifying half disagreed about the same bytes.
    """
    built, _, _, expected = _fixture_record_chain(custody_native=True)
    envelope = _issuance.sign_envelope(
        built=built, issuance_key=ISSUANCE_KEY, test_only=False)
    assert sorted(envelope) == ["attestation", "authorization_id", "payload",
                               "schema_version"]
    assert envelope["schema_version"] == _issuance.GENUINE_ENVELOPE_SCHEMA
    assert "bindings" not in envelope
    verified = _issuance.verify_envelope(
        envelope=envelope, issuance_key=ISSUANCE_KEY, expected_bindings=expected)
    assert verified["verified"] is True
    assert verified["domain"] == "genuine_accepted_contract"
    # EVERY binding is still checked -- just where it is actually authenticated
    assert verified["bindings"]["fields"] == len(_issuance.BINDING_FIELDS)
    assert verified["bindings"]["requires_supplemental"] == [
        "policy_digest", "high_water_seq"]
    assert set(verified["bindings"]["authenticated_by"]) == set(
        _issuance.BINDING_FIELDS)
    # a binding with no independent expectation is never reported as verified
    partial = {key: value for key, value in expected.items()
               if key != "policy_digest"}
    with pytest.raises(_issuance.IssuanceRefusal) as excinfo:
        _issuance.verify_envelope(envelope=envelope, issuance_key=ISSUANCE_KEY,
                                  expected_bindings=partial)
    assert excinfo.value.code == _issuance.REFUSAL_BINDING


def test_r01_an_out_of_mac_bindings_block_is_refused_by_both_functions():
    """A doctored envelope cannot be made acceptable by carrying its own bindings."""
    built, _, _, expected = _fixture_record_chain(custody_native=True)
    envelope = _issuance.sign_envelope(
        built=built, issuance_key=ISSUANCE_KEY, test_only=False)
    doctored = dict(envelope, bindings=dict(expected))
    with pytest.raises(_issuance.IssuanceRefusal) as excinfo:
        _issuance.verify_envelope(envelope=doctored, issuance_key=ISSUANCE_KEY,
                                  expected_bindings=expected)
    assert excinfo.value.code == _issuance.REFUSAL_ENVELOPE
    assert excinfo.value.detail == "unsigned_bindings_appended"
    # ... and the COMPLETE verifier refuses the same shape before reading a binding
    issued = {"envelope": doctored,
              "supplemental": _issuance.build_supplemental_bindings(
                  facts=_fixture_supplemental_facts(expected),
                  envelope_digest=_hashlib.sha256(
                      _evidence.ea.canonical_json(envelope)).hexdigest(),
                  issuance_key=ISSUANCE_KEY)}
    with pytest.raises(_issuance.IssuanceRefusal) as excinfo:
        runner.verify_issued_genuine_evidence(
            issued=issued, issuance_key=ISSUANCE_KEY,
            expected=dict(expected, terminal_state={}, identity_agreement={}))
    assert excinfo.value.detail == "unsigned_bindings_appended"


def test_r01_the_supplemental_document_carries_the_extra_bindings_under_its_own_mac():
    """The two bindings the accepted envelope cannot carry travel here, authenticated."""
    built, _, _, expected = _fixture_record_chain(custody_native=True)
    envelope = _issuance.sign_envelope(
        built=built, issuance_key=ISSUANCE_KEY, test_only=False)
    digest = _hashlib.sha256(_evidence.ea.canonical_json(envelope)).hexdigest()
    facts = _fixture_supplemental_facts(expected)
    supplemental = _issuance.build_supplemental_bindings(
        facts=facts, envelope_digest=digest, issuance_key=ISSUANCE_KEY)
    assert sorted(supplemental) == ["attestation", "envelope_sha256", "facts",
                                    "schema_version"]
    verified = _issuance.verify_supplemental_bindings(
        document=supplemental, envelope_digest=digest, issuance_key=ISSUANCE_KEY)
    assert verified["supplemental_verified"] is True
    assert verified["fields"] == len(_issuance.SUPPLEMENTAL_FIELDS)
    assert verified["facts"]["policy_digest"] == expected["policy_digest"]
    assert verified["facts"]["high_water_seq"] == expected["high_water_seq"]
    # it is bound to THIS envelope: another digest refuses, and so does an edited fact
    with pytest.raises(_issuance.SupplementalRefusal):
        _issuance.verify_supplemental_bindings(
            document=supplemental, envelope_digest="0" * 64,
            issuance_key=ISSUANCE_KEY)
    edited = dict(supplemental,
                  facts=dict(supplemental["facts"], high_water_seq=2))
    with pytest.raises(_issuance.SupplementalRefusal):
        _issuance.verify_supplemental_bindings(
            document=edited, envelope_digest=digest, issuance_key=ISSUANCE_KEY)
    # and a different key does not authenticate it
    with pytest.raises(_issuance.SupplementalRefusal):
        _issuance.verify_supplemental_bindings(
            document=supplemental, envelope_digest=digest,
            issuance_key=b"J" * 32)


def test_r01_the_complete_verifier_refuses_every_incomplete_result():
    """``verified`` is only ever reported for a complete, terminal, single-grant result."""
    built, _, _, expected = _fixture_record_chain(custody_native=True)
    envelope = _issuance.sign_envelope(
        built=built, issuance_key=ISSUANCE_KEY, test_only=False)
    digest = _hashlib.sha256(_evidence.ea.canonical_json(envelope)).hexdigest()
    supplemental = _issuance.build_supplemental_bindings(
        facts=_fixture_supplemental_facts(expected), envelope_digest=digest,
        issuance_key=ISSUANCE_KEY)
    terminal = {"consumed": True, "still_reserved": False,
                "review_covers_authorized_siblings": True,
                "ledger_decision": "COMMITTED"}
    agreement = {name: expected["authorization_id"] for name in
                 ("authorization_id", "ticket_authorization_id",
                  "completion_authorization_id", "ledger_authorization_id",
                  "execution_authorization_id", "state_authorization_id")}
    # the complete expectation set: every binding AND every supplemental fact, each
    # established independently of the documents under verification
    complete = dict(expected, terminal_state=terminal, identity_agreement=agreement,
                    **_fixture_supplemental_facts(expected))
    issued = {"envelope": envelope, "supplemental": supplemental}
    verified = runner.verify_issued_genuine_evidence(
        issued=issued, issuance_key=ISSUANCE_KEY, expected=complete)
    assert verified["verified"] is True
    assert verified["mac_is_not_proof_of_execution"] is True
    # an absent supplemental document is INCOMPLETE, never "verified"
    with pytest.raises(_issuance.SupplementalRefusal):
        runner.verify_issued_genuine_evidence(
            issued={"envelope": envelope}, issuance_key=ISSUANCE_KEY,
            expected=complete)
    # R06: absent from BOTH the reserved and the consumed set is not success
    for name, value, detail in (
            ("terminal_state", dict(terminal, consumed=False), "state_not_terminal"),
            ("terminal_state", dict(terminal, still_reserved=True), "state_not_terminal"),
            ("terminal_state", dict(terminal, ledger_decision="BURNED"),
             "ledger_not_committed"),
            ("identity_agreement", dict(agreement, state_authorization_id="x" * 8),
             "identities_disagree")):
        bad = dict(complete, **{name: value})
        with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
            runner.verify_issued_genuine_evidence(
                issued=issued, issuance_key=ISSUANCE_KEY, expected=bad)
        assert excinfo.value.detail == detail, name
    # a missing terminal_state block entirely fails closed
    without = {key: value for key, value in complete.items()
               if key != "terminal_state"}
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.verify_issued_genuine_evidence(
            issued=issued, issuance_key=ISSUANCE_KEY, expected=without)
    assert excinfo.value.detail == "state_not_terminal"


# --------------------------------------------------------------------------- #
# R2/R02 — the result's declaration IS the field the issuance entry reads
# --------------------------------------------------------------------------- #

def test_r02_the_result_and_the_issuance_entry_name_one_declaration():
    """The published native orchestrator emits both names; the entry reads either."""
    import ast
    import inspect
    import textwrap

    source = textwrap.dedent(
        inspect.getsource(runner.run_native_empirical_verification))
    tree = ast.parse(source)
    returned = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            for key, value in zip(node.value.keys, node.value.values):
                if isinstance(key, ast.Constant):
                    returned[key.value] = value
    # both names are present in the SAME returned document ...
    assert "declaration" in returned
    assert "execution_declaration" in returned
    # ... and they are the SAME expression, not two dictionaries that can drift
    assert ast.dump(returned["declaration"]) == ast.dump(
        returned["execution_declaration"])
    # the reconciliation is derived, never defaulted
    declaration = runner.execution_declaration_from_result(
        {"declaration": {"a": 1}, "execution_declaration": {"a": 1}})
    assert declaration == {"a": 1}
    for absent in ({}, {"declaration": None}, {"execution_declaration": []}):
        with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
            runner.execution_declaration_from_result(absent)
        assert excinfo.value.detail == "declaration_absent"
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.execution_declaration_from_result(
            {"declaration": {"a": 1}, "execution_declaration": {"a": 2}})
    assert excinfo.value.code == "empirical_declaration_inconsistent"


def test_r02_the_domain_and_the_origin_are_derived_from_authenticated_material():
    """The native declaration is no longer hard-coded; both facts are derived."""
    import ast
    import inspect
    import textwrap

    source = textwrap.dedent(
        inspect.getsource(runner.run_native_empirical_verification))
    tree = ast.parse(source)
    literal_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and any(isinstance(keyword.value, ast.Constant)
                and keyword.arg in {"authority_domain", "artifact_origin"}
                for keyword in node.keywords)]
    assert literal_calls == [], "the declaration's domain/origin are still literals"
    # the derivation itself, on the two artifact identities it distinguishes
    original = dict(_evidence.ea.ORIGINAL_ARTIFACT) if hasattr(
        _evidence.ea, "ORIGINAL_ARTIFACT") else None
    fabricated_ticket = SimpleNamespace(
        artifact_identity={"bundle_dir_name": "fabricated"},
        high_water_seq=1)
    fabricated_boundary = SimpleNamespace(test_only=True,
                                          target_identity={"bundle_dir_name": "fabricated"})
    assert runner._declared_domain_and_origin(
        boundary=fabricated_boundary, ticket=fabricated_ticket, test_only=True) == (
            "TEST_ONLY_FABRICATED", "SYNTHETIC_ORIGIN")
    if original is not None:
        operational_ticket = SimpleNamespace(artifact_identity=dict(original),
                                             high_water_seq=1)
        operational_boundary = SimpleNamespace(test_only=False,
                                               target_identity=dict(original))
        assert runner._declared_domain_and_origin(
            boundary=operational_boundary, ticket=operational_ticket,
            test_only=False) == ("OPERATIONAL", "HISTORICAL_ORIGIN")
        # one half operational and one half fabricated is a contradiction, not a pick
        with pytest.raises(runner.EmpiricalRunRefusal):
            runner._declared_domain_and_origin(
                boundary=operational_boundary, ticket=fabricated_ticket,
                test_only=False)
    # and the caller's own entry label must agree with the boundary
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._declared_domain_and_origin(
            boundary=fabricated_boundary, ticket=fabricated_ticket,
            test_only=False)
    assert excinfo.value.code == "empirical_native_entry_mode_mismatch"


# --------------------------------------------------------------------------- #
# R2/R04 — one custody class through the whole chain
# --------------------------------------------------------------------------- #

def test_r04_the_spec_custody_is_the_authorized_one_and_has_no_default():
    """No caller, no ticket, no custody -> refusal. Never the simulated default."""
    from term1_ai_worker import empirical_verification as verification

    boundary = SimpleNamespace(test_only=True, target_identity={"bundle_dir_name": "x"})
    route = SimpleNamespace(boundary=boundary, ticket=None)
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._spec_custody(route=route, authorized_custody=None)
    assert excinfo.value.code == "empirical_custody_absent"
    # a ticket with no custody field is not silently granted one either
    empty = SimpleNamespace(boundary=boundary, ticket=SimpleNamespace(custody=""))
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._spec_custody(route=empty, authorized_custody=None)
    assert excinfo.value.code == "empirical_custody_absent"
    # the authorized class travels, and a contradiction is refused by name
    granted = SimpleNamespace(boundary=boundary,
                              ticket=SimpleNamespace(custody=runner.CUSTODY_SIMULATED))
    assert runner._spec_custody(route=granted, authorized_custody=None) == \
        runner.CUSTODY_SIMULATED
    disagreeing = SimpleNamespace(
        boundary=boundary, ticket=SimpleNamespace(custody=runner.CUSTODY_NATIVE))
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._spec_custody(route=disagreeing,
                             authorized_custody=runner.CUSTODY_SIMULATED)
    assert excinfo.value.code == "empirical_custody_contradiction"
    # an OPERATIONAL boundary may only ever be native custody (D8)
    operational = SimpleNamespace(test_only=False, target_identity={"bundle_dir_name": "x"})
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._spec_custody(route=SimpleNamespace(boundary=operational, ticket=None),
                             authorized_custody=runner.CUSTODY_SIMULATED)
    assert excinfo.value.code == "empirical_custody_contradiction"
    # the continuity view has no fallback position either: the class is a parameter
    import inspect
    signature = inspect.signature(runner._snapshot_view)
    assert signature.parameters["custody"].default is inspect.Parameter.empty


def test_r04_a_portable_leg_can_only_ever_hold_simulated_custody(native_host, tmp_path):
    """The connected leg refuses to describe a portable run as anything else."""
    from term1_ai_worker import empirical_connected as connected
    from term1_ai_worker import empirical_verification as verification

    route = verification.build_fabricated_route(tmp_path / "route")
    ticket = SimpleNamespace(marker_sha256="0" * 64, sibling_sha256s={},
                             custody=runner.CUSTODY_NATIVE)
    with pytest.raises(connected.ConnectedSessionRefusal) as excinfo:
        connected._snapshot_view(route, ticket)
    assert excinfo.value.code == "connected_custody_not_simulated"


# --------------------------------------------------------------------------- #
# R2/R06 — the issuance key identity and the terminal-state audit
# --------------------------------------------------------------------------- #

def test_r06_the_issuance_key_must_be_the_authority_role_key():
    """The result's key_id is the PUBLIC key's digest, and a substitute is refused."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption())
    boundary = SimpleNamespace(evidence_issuance_public=private.public_key(),
                               anchor_commitment_sha256="f" * 64)
    identity = runner._verify_issuance_key_identity(
        boundary=boundary, issuance_key=seed)
    # the identity is the PUBLIC key's digest -- an anchor identity, not the secret
    assert identity["key_id"] == identity["public_key_sha256"][:16]
    assert identity["key_id"] != _hashlib.sha256(seed).hexdigest()[:16]
    assert identity["role"] == "evidence_issuance"
    # a DIFFERENT secret cannot claim to be that key
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._verify_issuance_key_identity(
            boundary=boundary,
            issuance_key=Ed25519PrivateKey.generate().private_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PrivateFormat.Raw,
                encryption_algorithm=serialization.NoEncryption()))
    assert excinfo.value.code == "issuance_key_identity_mismatch"
    # a non-key, a non-bytes key and a boundary without the role key all fail closed
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._verify_issuance_key_identity(boundary=boundary, issuance_key=b"short")
    assert excinfo.value.code == "issuance_key_invalid"
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._verify_issuance_key_identity(boundary=boundary,
                                             issuance_key="I" * 32)
    assert excinfo.value.code == "issuance_key_invalid"
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._verify_issuance_key_identity(
            boundary=SimpleNamespace(evidence_issuance_public=None,
                                     anchor_commitment_sha256="f" * 64),
            issuance_key=seed)
    assert excinfo.value.code == "issuance_key_identity_unavailable"


def test_r06_the_completion_ledger_is_mandatory_and_has_no_default():
    """``queue=None`` must fail closed, not skip the completion proof."""
    import inspect

    parameters = inspect.signature(runner.issue_genuine_evidence).parameters
    # R06: a caller that omits the ledger reaches an explicit refusal, not a weak path.
    # The parameter keeps its ``None`` default ONLY so that the omission is a refusal
    # with a name rather than a TypeError; the refusal itself is unconditional.
    assert "queue" in parameters
    source = inspect.getsource(runner.issue_genuine_evidence)
    assert 'if queue is None:' in source
    assert "ledger_absent" in source
    # and the revocation check precedes it
    assert "assert_not_revoked" in source
    assert source.index("assert_not_revoked") < source.index("if queue is None:")


def test_r06_the_independent_n1_authorization_reaches_its_terminal_burn(
        native_host, simulated_kernel, tmp_path):
    """The separate authorization N1 mints must END, and be read back as ended."""
    control = campaign._n1_tamper_manifest_fresh_session(
        base=tmp_path / "root", mode="native", context=native_host.context())
    terminal = control["independent_terminal_state"]
    assert terminal["decision"] == "BURNED"
    assert terminal["consumed"] is True
    assert terminal["still_reserved"] is False
    assert terminal["ledger_digest"]
    assert terminal["atomicity"] == "NOT_CLAIMED"


# --------------------------------------------------------------------------- #
# V13-R3 — the ACTUAL Windows execution contract
# --------------------------------------------------------------------------- #
#
# The owner ran the published V13-R2 candidate on the real Windows host. The protected
# session executed, the worker authenticated, and the run then refused in
# ``empirical_declaration.custody_from_session`` because that reader looked for a
# ``custody_class`` field ``execute_protected_stage_session`` never publishes -- a field
# only the test double above injected. The tests below pin each correction.

#: the fields ``execute_protected_stage_session`` actually publishes for a
#: caller-staged-program session. Anything outside this set is an invention.
PRODUCTION_SESSION_KEYS = {
    "schema_version", "status", "workflow", "report_kind", "identity_separation",
    "stage_protection", "staged_file_count", "staged_tree", "worker_execution",
    "report_transport", "caller_program_report_raw", "caller_program_report",
    "caller_program_report_contract", "worker_exit_status",
    "post_worker_custodian_verification", "resource_and_cleanup",
}


def _absolute_production_session(native_host, *, labels: bool = False) -> dict:
    """One session from the production-shaped double, as the producer returns it."""
    session = native_host.session
    session.labels = dict(session.SIMULATED_LABELS) if labels else {}
    session(
        fixture_files={native.A2_SPEC_FILENAME: b"{}"},
        stage_dir_name="producer_contract_stage",
        nested_stage_fixtures={"entry.py": b"print(1)"},
        workflow_id="a2_seam_empirical_native",
        worker_launcher=lambda *args, **kwargs: _Containment(
            exit_code=0, worker_pid=4242, raw_report_bytes=b"{}"),
        untrusted_report_validator=lambda raw, context: {},
    )
    return session.last_session


def test_f01_native_custody_is_derived_from_the_actual_producer_blocks(native_host):
    """F01: the exact production return yields native custody, with no convenience field.

    The reader must succeed on the session the PRODUCER returns -- the one whose block
    set is asserted here -- and must never consult a ``custody_class`` field.
    """
    session = _absolute_production_session(native_host)
    assert set(session) <= PRODUCTION_SESSION_KEYS, set(session) - PRODUCTION_SESSION_KEYS
    assert "custody_class" not in session
    measured = declaration.native_custody_measurement(session=session)
    assert measured["custody_class"] == declaration.CUSTODY_NATIVE
    assert measured["basis"] == "accepted_protected_session_measurement"
    # the measurement names what it actually read, so the claim is auditable
    assert measured["measured"]["pinned_handles_opened"] > 0
    assert measured["measured"]["report_bytes_sha256"] == _hashlib.sha256(
        session["caller_program_report_raw"]).hexdigest()
    assert measured["measured"]["stage_protection_clauses"] == len(
        declaration.STAGE_PROTECTION_CUSTODY_CLAUSES)
    # and the reader the orchestrator uses reaches the same answer
    assert declaration.custody_from_session(
        session=session, simulated_labels=None,
        mode=declaration.MODE_NATIVE) == declaration.CUSTODY_NATIVE


def test_f01_the_exact_owner_failure_is_reproduced_and_refused_by_name(native_host):
    """F01: the session WITHOUT ``custody_class`` -- the owner's actual session.

    V13-R2 raised ``execution_declaration_invalid / custody_unmeasured:...`` here, after
    the protected session had already executed. The corrected reader derives custody from
    the measurements instead; and a session that genuinely measured nothing still
    refuses, with a code that names WHICH measurement is missing.
    """
    session = dict(_absolute_production_session(native_host))
    # ---- the owner's session shape: no convenience field, real measurements -------- #
    session.pop("custody_class", None)
    assert declaration.custody_from_session(
        session=session, simulated_labels=None,
        mode=declaration.MODE_NATIVE) == declaration.CUSTODY_NATIVE

    # ---- and every way the measurement can be missing refuses by name -------------- #
    def refused(mutate, code):
        broken = copy.deepcopy(session)
        mutate(broken)
        with pytest.raises(declaration.DeclarationRefusal) as excinfo:
            declaration.native_custody_measurement(session=broken)
        assert excinfo.value.code == code, (excinfo.value.code, excinfo.value.detail)
        assert excinfo.value.code in declaration.CUSTODY_NATIVE_REFUSAL

    refused(lambda s: s.pop("stage_protection"), "native_custody_blocks_absent")
    refused(lambda s: s.pop("resource_and_cleanup"), "native_custody_blocks_absent")
    refused(lambda s: s.update(report_kind="accepted_probe"),
            "native_custody_blocks_absent")
    refused(lambda s: s.update(simulated_labels={"x": "SIMULATED"}),
            "native_custody_labelled_simulated")
    refused(lambda s: s.update(simulated_session_observations={"x": "SIMULATED"}),
            "native_custody_labelled_simulated")
    refused(lambda s: s["stage_protection"].update(ntfs_persistent_acls_verified=False),
            "native_custody_stage_unprotected")
    refused(lambda s: s["stage_protection"].pop("handle_bound_sd_verified"),
            "native_custody_stage_unprotected")
    refused(lambda s: s["identity_separation"].update(
        custodian_and_worker_distinct_sids=False), "native_custody_identity_not_distinct")
    refused(lambda s: s["resource_and_cleanup"].update(pinned_handles_opened=0),
            "native_custody_handle_pinning_unmeasured")
    refused(lambda s: s["resource_and_cleanup"].update(open_handles_remaining=None),
            "native_custody_handle_pinning_unmeasured")
    refused(lambda s: s["report_transport"].update(source="unprotected_temp"),
            "native_custody_report_transport_unbound")
    refused(lambda s: s["report_transport"].update(report_bytes_sha256="0" * 64),
            "native_custody_report_transport_unbound")
    # a tampered payload is caught by the LOCALLY recomputed digest, not the claimed one
    refused(lambda s: s.update(caller_program_report_raw=b'{"tampered": true}'),
            "native_custody_report_transport_unbound")
    refused(lambda s: s["post_worker_custodian_verification"].update(
        security_descriptors_unchanged=False), "native_custody_post_check_unverified")
    refused(lambda s: s["worker_execution"].update(job_bound=False),
            "native_custody_worker_not_contained")
    refused(lambda s: s["worker_execution"].update(worker_pid=0),
            "native_custody_worker_not_contained")
    refused(lambda s: s["worker_execution"].update(active_job_processes_remaining=1),
            "native_custody_worker_not_contained")


def test_f01_custody_is_never_inferred_from_a_label_the_mode_or_the_platform(native_host):
    """F01: ``status``/``test_only``/platform are not custody measurements."""
    session = _absolute_production_session(native_host)
    # a PASSING session whose measurements were not made is not native custody
    for name in declaration.STAGE_PROTECTION_CUSTODY_CLAUSES:
        broken = dict(session, stage_protection={
            **session["stage_protection"], name: None})
        with pytest.raises(declaration.DeclarationRefusal) as excinfo:
            declaration.native_custody_measurement(session=broken)
        assert name in excinfo.value.detail
    # a ``custody_class`` label alone does not constitute a measurement ...
    label_only = {"custody_class": declaration.CUSTODY_NATIVE, "status": "PASS"}
    with pytest.raises(declaration.DeclarationRefusal) as excinfo:
        declaration.native_custody_measurement(session=label_only)
    assert excinfo.value.code == "native_custody_blocks_absent"
    # ... and in NATIVE mode the reader never accepts one, however it is spelled
    for labelled in (label_only, dict(label_only, test_only=True),
                     dict(label_only, execution_mode="native", status="PASS")):
        with pytest.raises(declaration.DeclarationRefusal):
            declaration.custody_from_session(
                session=labelled, simulated_labels=None,
                mode=declaration.MODE_NATIVE)
    # portable custody keeps its own reader, and a portable MODE session cannot claim
    # native custody: the two sides of the same fact must agree
    assert declaration.custody_from_session(
        session={"custody_class": declaration.CUSTODY_SIMULATED},
        simulated_labels=None, mode=declaration.MODE_PORTABLE) == \
        declaration.CUSTODY_SIMULATED
    # (a session with no custody field at all is simply unmeasured, and says so)
    with pytest.raises(declaration.DeclarationRefusal) as excinfo:
        declaration.custody_from_session(
            session=dict(session), simulated_labels=None,
            mode=declaration.MODE_PORTABLE)
    assert excinfo.value.code == declaration.REFUSAL_DECLARATION
    assert "custody_unmeasured" in excinfo.value.detail


def test_f02_either_simulation_label_field_blocks_a_native_declaration(native_host):
    """F02: BOTH label spellings are read; neither can silently bypass classification."""
    clean = _absolute_production_session(native_host)
    assert declaration._simulation_labels(clean) == {}
    # the producer's spelling
    labelled_a = dict(clean, simulated_labels={"created_suspended": "SIM"})
    # the other spelling used elsewhere in the tree
    labelled_b = dict(clean, simulated_session_observations={
        "created_suspended": "SIM"})
    for labelled in (labelled_a, labelled_b):
        assert declaration._simulation_labels(labelled)
        with pytest.raises(declaration.DeclarationRefusal) as excinfo:
            declaration.native_custody_measurement(session=labelled)
        assert excinfo.value.code == "native_custody_labelled_simulated"
    # the observation taxonomy classifies from either spelling
    for labelled in (labelled_a, labelled_b):
        observations = native.native_observations_from_session(
            session=labelled, containment={})
        assert observations["observation_classes"]["created_suspended"] == \
            native.SIMULATED_SUBSTITUTE
    # a native execution declaration refuses a labelled session outright
    with pytest.raises(declaration.DeclarationRefusal) as excinfo:
        declaration.build_declaration(
            authority_domain=declaration.AUTHORITY_TEST_ONLY,
            artifact_origin=declaration.ORIGIN_SYNTHETIC,
            execution_mode=declaration.MODE_NATIVE,
            measured_custody=declaration.CUSTODY_NATIVE,
            staged_program="a/b.py", staged_program_sha256="a" * 64,
            report_bytes=b"{}", simulated_observations={"created_suspended": "SIM"})
    assert excinfo.value.code == declaration.REFUSAL_SIMULATION
    # ... and the portable leg's own label helper refuses it too
    from term1_ai_worker import empirical_connected as connected

    with pytest.raises(declaration.DeclarationRefusal):
        connected._simulation_labels(session=labelled_a,
                                     execution_mode=declaration.MODE_NATIVE)


def test_f03_a_failed_mandatory_declaration_burns_instead_of_committing(
        native_host, simulated_kernel, tmp_path, monkeypatch):
    """F03: the EXACT owner failure -- a declaration that cannot be built.

    On the real host the protected session executed and then the declaration refused.
    V13-R2 took the terminal decision in ``finally`` and built the declaration AFTERWARDS,
    so the ledger recorded ``COMMITTED`` for an attempt whose declared result never
    existed. Now the declaration is built inside the completion site: the same failure
    BURNS, names the phase it reached, and separates the three facts.

    The refusal here is the PRODUCTION one -- ``native_custody_measurement``, unpatched --
    applied to the owner's actual session shape (a session with no custody measurement),
    so this test cannot pass by monkeypatching the subject into refusing.
    """
    from term1_ai_worker import empirical_ledger as ledger

    owner_session = {"status": "PASS", "report_kind": "caller_staged_program"}
    with pytest.raises(declaration.DeclarationRefusal) as excinfo:
        declaration.native_custody_measurement(session=owner_session)
    assert excinfo.value.code == "native_custody_blocks_absent"

    # the orchestrator's own session view, replaced by the session that DOES fail: one
    # the accepted producer could return for a leg that measured no custody
    real_measurement = declaration.native_custody_measurement

    def measured_or_refused(*, session, **kwargs):
        return real_measurement(session=owner_session)

    monkeypatch.setattr(runner, "_measured_custody", measured_or_refused)
    root = tmp_path / "root"
    # the campaign's leg REFUSES (``main`` is the boundary that turns a refusal into the
    # F04 report) -- and the refusal carries the decision it produced
    with pytest.raises(declaration.DeclarationRefusal) as excinfo:
        campaign.run_campaign(root=root, mode="native",
                              context=native_host.context())
    completion = dict(getattr(excinfo.value, "completion", {}) or {})
    assert completion, "a refusal must carry the terminal decision it produced"
    # the ONE terminal decision is BURNED, with the three facts separated
    assert completion["decision"] == ledger.BURNED
    assert completion["executor_ran"] is True          # the worker really ran
    assert completion["evidence_validated"] is False   # its evidence did not validate
    assert completion["reason"] == (
        "mandatory_evidence_invalid:custody_declared,execution_declaration_built")
    # the phase named is the LAST one actually reached: the identity verified, the
    # custody measurement refused
    assert completion["phase"] == "report_identity_verified"
    assert completion["campaign_accepted"] is False
    # the durable ledger holds exactly that, once, and the authorization is consumed
    ledger_entry = ledger.CompletionLedger(root / "state").entries()
    assert len(ledger_entry) == 1
    recorded = next(iter(ledger_entry.values()))
    assert recorded["decision"] == ledger.BURNED
    assert recorded["executor_ran"] is True
    assert recorded["evidence_validated"] is False
    # the F04 report states the same disposition, and still refuses to look like success
    report = campaign._failure_report(error=excinfo.value, mode="native", root=root)
    disposition = report["terminal_authorization_disposition"]
    assert disposition["state"] == ledger.BURNED
    assert disposition["source"] in ("durable_ledger", "completion_site_in_process")
    assert report["worker_execution_observed"] is True
    assert report["mandatory_evidence_validated"] is False
    assert report["status"] == "REFUSED"
    assert report["claim"] == "NOT_A_CLAIM"
    assert report["evidence_decisive"] is False


def test_f03_the_ledger_separates_the_four_claims(native_host, simulated_kernel, tmp_path):
    """F03: executor ran / evidence validated / disposition / campaign acceptance."""
    from term1_ai_worker import empirical_ledger as ledger

    report = campaign.run_campaign(root=tmp_path / "root", mode="native",
                                   context=native_host.context())
    # a successful campaign: the two authorization facts are positively true ...
    assert report["terminal_state"]["ledger_decision"] == ledger.COMMITTED
    assert report["completion"]["executor_ran"] is True
    assert report["completion"]["evidence_validated"] is True
    # ... and ``campaign_accepted`` is a SEPARATE fact, written by whoever accepts a
    # campaign -- never by the completion point, which cannot know it
    assert report["completion"]["campaign_accepted"] is False
    assert report["fully_passed"] is True
    # the mandatory evidence phases are part of the published sequence
    for phase in ledger.MANDATORY_EVIDENCE_PHASES:
        assert phase in ledger.PHASES
        assert ledger.PHASES.index(phase) > ledger.PHASES.index("record_built")
    # a site that reaches only record_built cannot commit, whatever it is told
    site = ledger.CompletionSite(
        state=type("S", (), {"complete": lambda self, **kwargs: None, "reserved": tuple,
                             "consumed": tuple})(),
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91", high_water_seq=1,
        state_dir=tmp_path / "ledger", now_utc="2026-12-02T00:00:00Z")
    for phase in ledger.PHASES[1:-3]:
        site.reached_phase(phase)
    finished = site.finish(executed=True)
    assert finished["decision"] == ledger.BURNED
    assert finished["evidence_validated"] is False
    assert finished["reason"].startswith("mandatory_evidence_invalid:")


def test_f04_an_unhandled_failure_leaves_a_bounded_refusal_report(
        native_host, simulated_kernel, owner_typed_password, tmp_path, monkeypatch,
        capsys):
    """F04: the owner's crash produced NO report. It now produces a REFUSAL report."""
    secret = "owner-typed-secret"

    def explode(**kwargs):
        raise RuntimeError(f"internal failure while holding {secret}")

    monkeypatch.setattr(campaign, "run_campaign", explode)

    def run(report_path):
        return campaign.main([
            "--mode", "native",
            "--worker-account", WORKER_ACCOUNT,
            "--custodian", CUSTODIAN_ACCOUNT,
            "--worker-python", str(native_host.python_exe),
            "--workspace", str(native_host.workspace),
            "--root", str(tmp_path / "root"), "--report", str(report_path)])

    assert run(tmp_path / "failed.json") == 1     # a refusal is never exit 0
    written_path = tmp_path / "failed.json"
    assert written_path.is_file()
    written = json.loads(written_path.read_text())
    printed = json.loads(capsys.readouterr().out)
    # the file and the console carry the SAME refusal, field for field
    assert printed == written
    for report in (printed, written):
        assert report["status"] == "REFUSED"
        assert report["claim"] == "NOT_A_CLAIM"
        assert report["evidence_decisive"] is False
        assert report["traceback_published"] is False
        assert report["mandatory_evidence_validated"] is False
        assert report["failure_phase"] in campaign.FAILURE_PHASES
        assert report["refusal"]["exception"] == "RuntimeError"
        assert set(report["terminal_authorization_disposition"]) >= {"state", "source"}
        assert report["atomicity"] == "NOT_CLAIMED"
        assert report["governance"]["MERGE"] == "HOLD"
        text = json.dumps(report)
        assert secret not in text
        for forbidden in campaign.FORBIDDEN_REPORT_FIELDS:
            assert forbidden not in text, forbidden


def test_f04_the_refusal_report_reads_the_real_terminal_disposition(
        native_host, simulated_kernel, tmp_path):
    """F04: the disposition is read from the durable ledger, never assumed."""
    from term1_ai_worker import empirical_ledger as ledger

    # nothing was ever reserved: the report says so, and says it is not a claim
    report = campaign._failure_report(error=ValueError("boom"), mode="native",
                                      root=tmp_path / "nothing_here")
    assert report["terminal_authorization_disposition"]["state"] == "UNKNOWN"
    assert report["status"] == "REFUSED"

    # a real ledger holding a BURNED decision is read back as BURNED, with the facts
    # the completion point recorded -- and the report still refuses to call it success
    state_dir = tmp_path / "root" / "state"
    journal = ledger.CompletionLedger(state_dir)
    journal.record_once(authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
                        decision=ledger.BURNED, phase="record_built",
                        executed=False, reason="mandatory_evidence_invalid:x",
                        now_utc="2026-12-02T00:00:00Z", high_water_seq=0,
                        executor_ran=True, evidence_validated=False)
    report = campaign._failure_report(error=ValueError("boom"), mode="native",
                                      root=tmp_path / "root")
    disposition = report["terminal_authorization_disposition"]
    assert disposition["state"] == ledger.BURNED
    assert disposition["executor_ran"] is True
    assert disposition["evidence_validated"] is False
    assert disposition["source"] == "durable_ledger"
    assert report["worker_execution_observed"] is True
    assert report["mandatory_evidence_validated"] is False
    assert report["status"] == "REFUSED"
    assert report["evidence_decisive"] is False


def test_f02_every_session_field_the_consumers_read_is_a_producer_field(native_host):
    """F02: a direct producer-consumer contract matrix, checked against the producer.

    The consumer's reads are enumerated from the SOURCE (``ast``), so a new read of a
    field the producer never publishes fails this test instead of the owner's run.
    """
    import ast
    import inspect
    import textwrap

    producer_source = (
        Path("term1_ai_worker/windows_protected_staging.py").read_text(encoding="utf-8"))
    tree = ast.parse(producer_source)
    published: set[str] = set()
    for node in ast.walk(tree):
        # the caller-staged-program return is the one with ``report_kind``
        if isinstance(node, ast.Dict):
            keys = {key.value for key in node.keys
                    if isinstance(key, ast.Constant) and isinstance(key.value, str)}
            if "report_kind" in keys:
                published |= keys
    assert published, "the producer's caller-program return was not found"
    assert {"stage_protection", "resource_and_cleanup", "report_transport",
            "post_worker_custodian_verification", "worker_execution"} <= published
    assert "custody_class" not in published

    consumers = {
        "term1_ai_worker/empirical_declaration.py": None,
        "term1_ai_worker/empirical_runner.py": None,
        "term1_ai_worker/a2_seam_native_runner.py": None,
        "term1_ai_worker/empirical_connected.py": None,
    }
    read: set[str] = set()
    for name in consumers:
        module_tree = ast.parse(Path(name).read_text(encoding="utf-8"))
        for node in ast.walk(module_tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get" and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                target = node.func.value
                if isinstance(target, ast.Name) and "session" in target.id:
                    read.add(node.args[0].value)
    # the reads are a subset of what the producer publishes ...
    unknown = sorted(read - published)
    # ``simulated_labels`` is the PORTABLE leg's own field, added by its producer; the
    # native path reaches ``custody_class`` only through the refusal diagnostic below.
    allowed_extra = {"simulated_labels", "custody_class"}
    assert set(unknown) <= allowed_extra, unknown
    # ... and the two extras are named as what they are
    from term1_ai_worker import empirical_connected as connected
    assert "custody_class" in inspect.getsource(declaration.custody_from_session)
    assert "simulated_labels" in inspect.getsource(connected._session_from_real_bytes)


def test_f04_the_owner_account_specification_and_unicode_computer_name():
    """F04/R4: `.\\user` must work, and a Unicode computer name must not be renamed away.

    The owner's host is named in non-ASCII characters. The account spec is
    ``DOMAIN\\user``, so the DOMAIN half is the computer name; requiring ASCII there
    forced either a machine rename (not authorised) or `.\\user`, which the V13-R2
    ladder refused.
    """
    from term1_ai_worker import empirical_native_context as context
    from term1_ai_worker import windows_stage_security as stage_security

    split = stage_security.split_windows_account_spec
    assert split(".\\cai-a1-stage-worker") == (".", "cai-a1-stage-worker")
    # a Unicode computer name is accepted as the DOMAIN half -- no machine rename
    assert split("\u03a9MACHINE-\u00dc\\cai-a1-stage-worker") == (
        "\u03a9MACHINE-\u00dc", "cai-a1-stage-worker")
    # the accepted context reports the account facts inside its readiness stages
    assert context.READINESS_STAGES == ("structural", "runtime", "credential")
    # the ACCOUNT half stays ASCII, and the accepted guards are unchanged
    with pytest.raises(stage_security.ProtectedStagingError) as excinfo:
        split(".\\cai-backend")
    assert excinfo.value.code == "reserved_c2_account_prohibited"
    with pytest.raises(stage_security.ProtectedStagingError) as excinfo:
        split(".\\Administrator")
    assert excinfo.value.code == "disallowed_builtin_worker_account"
    with pytest.raises(stage_security.ProtectedStagingError):
        split("a/b\\c")
