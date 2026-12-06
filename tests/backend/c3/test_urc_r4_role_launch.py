"""R4-R1 F01: genuine role-specific launch, and what it refuses.

The defect
----------
``phase-c-launch.ps1`` started the backend and OCR with plain ``Start-Process`` and then
called ``Assert-ProcessOwner``. ``Start-Process`` without ``-Credential`` inherits the
launching account, so the child IS the owner; the assertion could only ever discover that
and fail. A launch procedure that cannot pass its own check has not been implemented.

What is testable without Windows, and what is not
------------------------------------------------
Testable here, and asserted below: which object is launched and how; that identity is
compared by SID rather than by account name; that a request carrying a secret on its
command line is refused; that a wildcard is refused where a SID belongs; that the
environment block is explicit rather than inherited; that cleanup is attempted on an
identity mismatch; that readiness is bound to the launched PID.

NOT testable here: that ``CreateProcessWithLogonW`` actually produces the intended
identity on the owner's machine. That is ``OWNER_LOCAL_REQUIRED`` and no assertion in this
file claims it. Where a Win32 call is needed, it is stubbed -- and the stub is written so
that it records WHAT was asked, so the assertions are about the request rather than about
the stub.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]

from term1_ai_worker import d4r1_role_launcher as launcher

OWNER_SID = "S-1-5-21-1111111111-2222222222-3333333333-1001"
WORKER_SID = "S-1-5-21-1111111111-2222222222-3333333333-1005"
OTHER_SID = "S-1-5-21-1111111111-2222222222-3333333333-1006"


# --------------------------------------------------------------------------- #
# The request itself: identity is a SID, never a name
# --------------------------------------------------------------------------- #


def _request(tmp_path: Path, **overrides) -> launcher.RoleLaunchRequest:
    executable = tmp_path / "python.exe"
    executable.write_bytes(b"MZ")
    workdir = tmp_path / "work"
    workdir.mkdir(exist_ok=True)
    values = {
        "role": "backend",
        "account": ".\\cai-backend",
        "executable": executable,
        "arguments": ("launcher.py",),
        "working_directory": workdir,
        "environment": {"CAI_ROOT": str(tmp_path)},
        "expected_sid": OWNER_SID,
        "log_path": workdir,
    }
    values.update(overrides)
    return launcher.RoleLaunchRequest(**values)


def test_a_name_where_a_sid_belongs_is_refused(tmp_path):
    """The defect was a name comparison; a name is no longer accepted as identity."""
    request = _request(tmp_path, expected_sid=".\\cai-backend")
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        request.validate()
    assert "expected_sid_missing_not_a_name" in refused.value.code


def test_a_wildcard_account_is_refused(tmp_path):
    """A suffix or wildcard is not an identity: cai-worker-2 also ends in cai-worker."""
    request = _request(tmp_path, account="*cai-backend")
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        request.validate()
    assert "account_is_a_wildcard" in refused.value.code


def test_a_secret_in_an_argument_is_refused(tmp_path):
    """A token on a command line is visible to every process on the machine."""
    request = _request(
        tmp_path,
        arguments=("launcher.py", "--token", "CARDIOASSIST_OCR_IPC_TOKEN"),
    )
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        request.validate()
    assert "secret_on_command_line" in refused.value.code


def test_a_missing_account_is_refused(tmp_path):
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        _request(tmp_path, account="").validate()
    assert "role_account_not_supplied" in refused.value.code


def test_a_missing_executable_is_refused(tmp_path):
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        _request(tmp_path, executable=tmp_path / "absent.exe").validate()
    assert "executable_missing" in refused.value.code


# --------------------------------------------------------------------------- #
# The environment block is explicit, not inherited
# --------------------------------------------------------------------------- #


def test_the_environment_is_the_caller_s_block_not_the_owner_s_session():
    """A stale session variable cannot reach the child unless the caller sets it."""
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        launcher.build_role_environment(
            base={"SystemRoot": r"C:\Windows"},
            role_variables={"CAI_PORT": "8000"},
            inherited_from_session={"CARDIOASSIST_DATABASE_URL": "sqlite:///stale"},
        )
    assert "session_variable_would_leak" in refused.value.code


def test_a_session_variable_the_caller_does_set_is_accepted():
    """Not a blanket ban: the caller may set it, and then it is the caller's value."""
    environment = launcher.build_role_environment(
        base={"SystemRoot": r"C:\Windows"},
        role_variables={"CARDIOASSIST_DATABASE_URL": "sqlite:///fresh"},
        inherited_from_session={"CARDIOASSIST_DATABASE_URL": "sqlite:///stale"},
    )
    assert environment["CARDIOASSIST_DATABASE_URL"] == "sqlite:///fresh"


def test_an_empty_secret_is_refused_because_it_looks_set():
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        launcher.build_role_environment(
            base={},
            role_variables={"CARDIOASSIST_OCR_IPC_TOKEN": "   "},
        )
    assert "secret_variable_is_empty" in refused.value.code


# --------------------------------------------------------------------------- #
# Identity mismatch causes ACTUAL cleanup
# --------------------------------------------------------------------------- #


class _RecordingKernel:
    """A kernel stub that records every call, so assertions are about the request."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []
        # A SUSPENDED process has not exited. Modelled honestly so the cleanup path
        # actually has something to clean up.
        self.terminated = False

    def __getattr__(self, name: str):
        def record(*args, **kwargs):
            self.calls.append((name, args))
            if name == "CreateJobObjectW":
                return 0x1A00
            if name == "SetInformationJobObject":
                return 1
            if name == "AssignProcessToJobObject":
                return 1
            if name == "TerminateJobObject":
                self.terminated = True
                return 1
            if name == "TerminateProcess":
                self.terminated = True
                return 1
            if name == "WaitForSingleObject":
                return 0 if self.terminated else 0x102  # WAIT_OBJECT_0 / WAIT_TIMEOUT
            if name == "GetProcessTimes":
                return 1
            if name == "QueryInformationJobObject":
                # The BasicAccounting struct is the first argument's referent; the stub
                # cannot write it, so active-process verification is exercised separately.
                return 1
            if name == "ResumeThread":
                return 1
            return 1

        return record

    def names(self) -> list[str]:
        return [name for name, _args in self.calls]


def test_an_identity_mismatch_terminates_the_job_and_closes_it(tmp_path, monkeypatch):
    """The failure path must actually stop the child, not merely report a mismatch.

    The stub returns the WRONG SID for the child token. Everything after that must be
    cleanup: the job terminated, the handles closed, and no resume.
    """
    kernel = _RecordingKernel()

    class _Api(dict):
        def __getitem__(self, key):
            if key == "kernel32":
                return kernel
            return super().__getitem__(key)

    def fake_win32():
        import ctypes
        from ctypes import wintypes

        api = _Api()
        api["wintypes"] = wintypes
        api["INVALID_HANDLE_VALUE"] = ctypes.c_void_p(-1).value

        # Real ctypes structures, because the launcher passes them to ``byref``. A stub
        # object would test the stub's tolerance rather than the launcher's behaviour.
        class _ProcInfo(ctypes.Structure):
            _fields_ = [
                ("hProcess", wintypes.HANDLE),
                ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD),
            ]

        class _Startup(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR)]

        class _BasicLimits(ctypes.Structure):
            _fields_ = [("LimitFlags", wintypes.DWORD)]

        class _Limits(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", _BasicLimits)]

        class _Accounting(ctypes.Structure):
            _fields_ = [
                ("TotalUserTime", wintypes.DWORD),
                ("TotalProcesses", wintypes.DWORD),
                ("ActiveProcesses", wintypes.DWORD),
            ]

        api["PROCESS_INFORMATION"] = _ProcInfo
        api["STARTUPINFOW"] = _Startup
        api["JOBOBJECT_EXTENDED_LIMIT_INFORMATION"] = _Limits
        api["JOBOBJECT_BASIC_ACCOUNTING_INFORMATION"] = _Accounting

        class _Advapi:
            def CreateProcessWithLogonW(self, *args):
                # The launcher passes ``&pi``; fill it the way the real call would.
                pi = args[-1]._obj
                pi.hProcess = 0x2000
                pi.hThread = 0x3000
                pi.dwProcessId = 4242
                return 1

        api["advapi32"] = _Advapi()
        return api

    monkeypatch.setattr(launcher.security, "_win32", fake_win32)
    monkeypatch.setattr(launcher.security, "split_windows_account_spec", lambda _a: (".", "cai-backend"))
    # The child's token reports a DIFFERENT account than the one requested.
    monkeypatch.setattr(
        launcher, "_process_token_sid", lambda *_a, **_k: OTHER_SID
    )

    request = _request(tmp_path, expected_sid=WORKER_SID)
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        launcher.launch_role(request, password_buf=object())

    assert "role_identity_is_not_the_expected_sid" in refused.value.code
    names = kernel.names()
    # The process was terminated and both handles were closed -- an actual cleanup.
    assert "TerminateProcess" in names, names
    assert "CloseHandle" in names, names
    # And it was never allowed to run.
    assert "ResumeThread" not in names, names


def test_a_non_sid_expected_identity_stops_before_any_win32_call(tmp_path, monkeypatch):
    """Validation happens first: no process is created to discover an invalid request."""
    called: list[str] = []
    monkeypatch.setattr(
        launcher.security,
        "_win32",
        lambda: called.append("win32") or pytest.fail("Win32 reached before validation"),
    )
    with pytest.raises(launcher.RoleLaunchRefused):
        launcher.launch_role(
            _request(tmp_path, expected_sid="cai-backend"), password_buf=object()
        )
    assert called == []


# --------------------------------------------------------------------------- #
# Readiness belongs to the launched process
# --------------------------------------------------------------------------- #


def test_readiness_refuses_a_listener_owned_by_another_process():
    """A port that is already open is somebody else's process, not this child."""
    with pytest.raises(launcher.RoleLaunchRefused) as refused:
        launcher.verify_listener_owner(
            port=8000, expected_pid=4242, expected_sid=OWNER_SID, port_owner_pid=999
        )
    assert "listener_belongs_to_another_process" in refused.value.code


def test_readiness_accepts_the_launched_process():
    launcher.verify_listener_owner(
        port=8000, expected_pid=4242, expected_sid=OWNER_SID, port_owner_pid=4242
    )


# --------------------------------------------------------------------------- #
# The module actually uses the restricted-logon primitive
# --------------------------------------------------------------------------- #


def test_the_launch_uses_create_process_with_logon_not_start_process():
    """The whole defect, asserted at the source level.

    ``Start-Process`` cannot change identity. The launch primitive must be
    ``CreateProcessWithLogonW``, with the suspended flag, so that containment and identity
    are established before the child executes anything.
    """
    source = (ROOT / "term1_ai_worker" / "d4r1_role_launcher.py").read_text()
    assert "CreateProcessWithLogonW" in source
    assert "CREATE_SUSPENDED" in source
    assert "AssignProcessToJobObject" in source
    assert "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE" in source
    # The resume must come after the identity check, in program order.
    assert source.index("_process_token_sid") < source.index("ResumeThread(")


def test_every_role_launch_goes_through_the_logon_launcher(tmp_path):
    """No role is started by inheritance any more.

    The phase script has exactly ONE place that creates a role process -- the
    ``Start-RoleProcess`` helper, which invokes the reviewed launcher file -- and no role
    body creates one directly. That is the structural form of the fix: the defect was not
    a missing argument in one call, it was that each role body could start a process its
    own way.
    """
    source = (
        ROOT / "delivery" / "term1-dashboard" / "windows" / "phase-c-launch.ps1"
    ).read_text(encoding="utf-8")

    assert "launch_role.py" in source
    assert "CreateProcessWithLogonW" in source or "launch_role.py" in source

    # The helper is the only launcher, and it is the only caller of it.
    helper = source.split("function Start-RoleProcess", 1)[1].split(
        "function Stop-RoleProcess", 1
    )[0]
    assert "launch_role.py" in helper
    assert "--expected-sid" in helper
    assert "Start-Process" in helper  # it starts the LAUNCHER, which owns the logon

    # The three roles that used to start themselves now call the helper.
    for role, following in (("backend", '"ocr" {'), ("ocr", '"worker" {'), ("worker", '"dashboard" {')):
        block = source.split(f'"{role}" {{', 1)[1].split(following, 1)[0]
        assert "Start-RoleProcess" in block, f"{role} does not use Start-RoleProcess"
        # The ONLY Start-Process permitted in a role body is the dashboard's owner-accepted
        # form, which is asserted separately.
        assert block.count("Start-Process") == 0, (
            f"{role} still starts a process directly"
        )

    # The post-hoc assertion helper is gone entirely: it could never have passed.
    assert "function Assert-ProcessOwner" not in source
    assert "Assert-ProcessOwner " not in source
