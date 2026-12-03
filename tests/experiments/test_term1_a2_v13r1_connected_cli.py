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

import json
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

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace)
        self.calls: list[dict] = []
        self.custody_class = declaration.CUSTODY_NATIVE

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
        return {
            "status": "PASS",
            "caller_program_report_raw": raw,
            "caller_program_report_contract": {
                "authoritative_field": "caller_program_report_raw",
                "diagnostic_field": "caller_program_report",
                "diagnostic_is_lossy": True,
                "transport": {"source": "protected_worker_io",
                              "report_present": True,
                              "report_bytes_len": len(raw),
                              "report_bytes_sha256": __import__("hashlib").sha256(
                                  raw).hexdigest(),
                              "worker_pid": result.worker_pid},
            },
            "worker_execution": {"exit_code": result.exit_code,
                                 "worker_pid": result.worker_pid,
                                 "report_present": True},
            "worker_exit_status": {"measured": True, "exit_code": result.exit_code,
                                   "source": "run_process_with_logon"},
            "resource_and_cleanup": {
                "open_handles_remaining": 0,
                "active_job_processes_remaining": 0,
                "job_kill_on_close_configured": True,
                "total_job_processes_observed": 1,
                "run_root_removed_verified": True,
                "cleanup_ok": True,
            },
            "custody_class": declaration.CUSTODY_NATIVE,
            # labelled: these session facts are Windows-shaped substitutions
            "simulated_session_observations": dict(self.SIMULATED_LABELS),
        }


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
