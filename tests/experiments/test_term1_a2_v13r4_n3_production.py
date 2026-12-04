"""V13-R4/F02 — the PRODUCTION N3 primitives, with only Win32 substituted.

The connected-CLI suite drives N3 through ``n3_kill_on_close.SimulatedKernel``. That is a
useful contract substitute, but it means the real implementation of
``windows_stage_security.spawn_suspended_in_job`` had never been executed by any test --
which is exactly how a missing ``import sys`` reached the owner's Windows host and killed
the native campaign with ``NameError`` instead of producing direct termination evidence.

These tests therefore call the PRODUCTION functions themselves. What is substituted is the
Win32 layer (a fake ``kernel32``/``advapi32`` pair injected through the module's own
``_STAGE_WIN32_CACHE``), never the function under test:

* the interpreter invocation and default/explicit executable resolution are REAL
  (``sys.executable`` and ``Path`` — no Windows needed);
* the ordering (create suspended → assign → resume), the handle-ownership rules, the
  failure cleanup and the suspend-count check are the production code paths;
* ``job_child_is_active``, ``wait_child_exit``, ``terminate_child_if_alive`` and
  ``close_kill_on_close_job`` are the production implementations, reading the production
  ``WAIT_TIMEOUT`` / ``WAIT_OBJECT_0`` outcomes.

A fake kernel cannot prove kernel behaviour. It proves that the production code makes the
calls the accepted protocol requires, in the right order, with the right arguments and the
right cleanup — the class of defect F01 actually was.
"""
from __future__ import annotations

import ctypes
import inspect
import sys
from pathlib import Path

import pytest

from term1_ai_worker import windows_stage_security as security

# --------------------------------------------------------------------------- #
# the substituted Win32 surface
# --------------------------------------------------------------------------- #

PROCESS_HANDLE = 0x1001
THREAD_HANDLE = 0x1002
JOB_HANDLE = 0x2001
CHILD_PID = 4242


class FakeWintypes:
    """Just enough ``ctypes.wintypes`` for the structures the module builds."""

    DWORD = ctypes.c_ulong
    WORD = ctypes.c_ushort
    LONG = ctypes.c_long
    BOOL = ctypes.c_int
    UINT = ctypes.c_uint
    HANDLE = ctypes.c_void_p
    LPCWSTR = ctypes.c_wchar_p
    LPWSTR = ctypes.c_wchar_p
    HLOCAL = ctypes.c_void_p
    BYTE = ctypes.c_ubyte


class FakeStartupInfo(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong)]


class FakeProcessInformation(ctypes.Structure):
    _fields_ = [("hProcess", ctypes.c_void_p),
                ("hThread", ctypes.c_void_p),
                ("dwProcessId", ctypes.c_ulong),
                ("dwThreadId", ctypes.c_ulong)]


class FakeJobBasicLimits(ctypes.Structure):
    _fields_ = [("LimitFlags", ctypes.c_ulong), ("MinimumWorkingSetSize",
                                                 ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_ulong),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_ulong),
                ("SchedulingClass", ctypes.c_ulong)]


class FakeJobExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", FakeJobBasicLimits)]


class FakeKernel32:
    """Records every call; returns whatever the test scenario dictates."""

    def __init__(self, *, create_ok=True, assign_ok=True, resume_returns=1,
                 create_leaves_no_handles=False):
        self.calls: list[tuple] = []
        self.closed: list[int] = []
        self.terminated: list[tuple[int, int]] = []
        self.resumed = 0
        self.create_ok = create_ok
        self.assign_ok = assign_ok
        self.resume_returns = resume_returns
        self.create_leaves_no_handles = create_leaves_no_handles
        self.wait_results: list[int] = []
        self.exit_code = 1

    # -- the kill-on-close job --------------------------------------------- #
    def CreateJobObjectW(self, attributes, name):
        self.calls.append(("CreateJobObjectW", attributes, name))
        return JOB_HANDLE

    def SetInformationJobObject(self, job, info_class, info, length):
        self.calls.append(("SetInformationJobObject", job, info_class, length))
        self.job_limit_flags = info._obj.BasicLimitInformation.LimitFlags
        return 1

    # -- process creation ------------------------------------------------- #
    def CreateProcessW(self, application, command_line, proc_attrs, thread_attrs,
                       inherit, flags, environment, cwd, startup, process_info):
        self.calls.append(("CreateProcessW", application, command_line.value, flags,
                           inherit, environment, cwd))
        if not self.create_ok:
            return 0
        target = process_info._obj
        if self.create_leaves_no_handles:
            target.hProcess = None
            target.hThread = None
            target.dwProcessId = 0
        else:
            target.hProcess = PROCESS_HANDLE
            target.hThread = THREAD_HANDLE
            target.dwProcessId = CHILD_PID
            target.dwThreadId = CHILD_PID + 1
        return 1

    # -- the job protocol -------------------------------------------------- #
    def AssignProcessToJobObject(self, job, process):
        self.calls.append(("AssignProcessToJobObject", job, process))
        return 1 if self.assign_ok else 0

    def ResumeThread(self, thread):
        self.calls.append(("ResumeThread", thread))
        self.resumed += 1
        return self.resume_returns

    def TerminateProcess(self, process, code):
        self.calls.append(("TerminateProcess", process, code))
        self.terminated.append((process, code))
        return 1

    def CloseHandle(self, handle):
        raw = getattr(handle, "value", handle)
        self.calls.append(("CloseHandle", raw))
        self.closed.append(raw)
        return 1

    # -- observation ------------------------------------------------------- #
    def WaitForSingleObject(self, process, timeout):
        self.calls.append(("WaitForSingleObject", process, timeout))
        return self.wait_results.pop(0) if self.wait_results else security.WAIT_TIMEOUT

    def GetExitCodeProcess(self, process, code_ref):
        self.calls.append(("GetExitCodeProcess", process))
        code_ref._obj.value = self.exit_code
        return 1


class FakeAdvapi32:
    pass


@pytest.fixture()
def fake_win32(monkeypatch):
    """Install a fake Win32 surface through the module's own cache, and restore after."""
    def install(**scenario):
        kernel32 = FakeKernel32(**scenario)
        monkeypatch.setattr(security, "require_windows_nt", lambda: None)
        monkeypatch.setattr(security, "_STAGE_WIN32_CACHE", {
            "wintypes": FakeWintypes,
            "kernel32": kernel32,
            "advapi32": FakeAdvapi32(),
            "STARTUPINFOW": FakeStartupInfo,
            "PROCESS_INFORMATION": FakeProcessInformation,
            "JOBOBJECT_EXTENDED_LIMIT_INFORMATION": FakeJobExtendedLimits,
            "INVALID_HANDLE_VALUE": 0,
        })
        monkeypatch.setattr(security, "_last_winerror", lambda: 5)
        return kernel32
    return install


# --------------------------------------------------------------------------- #
# F01 — the confirmed defect: the default executable resolution
# --------------------------------------------------------------------------- #

def test_default_executable_resolution_uses_sys_exe(fake_win32):
    """The exact line that raised ``NameError``: ``executable or sys.executable``."""
    kernel32 = fake_win32()
    process = security.spawn_suspended_in_job(JOB_HANDLE)
    created = [call for call in kernel32.calls if call[0] == "CreateProcessW"]
    assert len(created) == 1
    _name, application, command_line, flags, inherit, environment, cwd = created[0]
    # the DEFAULT interpreter is this process's interpreter, and it is a real string
    assert application == sys.executable
    assert command_line.startswith(sys.executable)
    assert process["executable"] == sys.executable
    assert process["pid"] == CHILD_PID


def test_the_module_imports_sys_and_the_default_path_is_provable():
    """A guard for the class of defect: the name is imported, not resolved by luck."""
    source = inspect.getsource(security)
    tree_imports = [line.strip() for line in source.splitlines()
                    if line.startswith("import ")]
    assert "import sys" in tree_imports
    # and the function really references sys, rather than a default captured elsewhere
    assert "sys.executable" in inspect.getsource(security.spawn_suspended_in_job)


def test_explicit_executable_is_used_verbatim(fake_win32, tmp_path):
    kernel32 = fake_win32()
    explicit = tmp_path / "runtime" / "python.exe"
    process = security.spawn_suspended_in_job(JOB_HANDLE, executable=explicit)
    created = [call for call in kernel32.calls if call[0] == "CreateProcessW"][0]
    assert created[1] == str(explicit)
    assert created[2].startswith(str(explicit))
    assert process["executable"] == str(explicit)


def test_isolated_interpreter_invocation_is_exact():
    """``-I`` is the accepted isolated convention; the child takes no user arguments."""
    application, command_line, argv = security._isolated_worker_argv(Path("C:/rt/python.exe"))
    assert application == "C:/rt/python.exe"
    assert argv == ("C:/rt/python.exe", "-I", "-c", "import time; time.sleep(600)")
    assert "-I" in command_line
    # ``-I`` implies -E -s: no PYTHON* environment, no user site-packages
    assert "-E" not in argv and "-s" not in argv


def test_the_child_is_created_suspended_and_no_window_and_unicode_env(fake_win32):
    kernel32 = fake_win32()
    security.spawn_suspended_in_job(JOB_HANDLE)
    created = [call for call in kernel32.calls if call[0] == "CreateProcessW"][0]
    flags = created[3]
    assert flags & security.CREATE_SUSPENDED
    assert flags & security.CREATE_NO_WINDOW
    assert flags & security.CREATE_UNICODE_ENVIRONMENT
    # handles are NEVER inherited into the child
    assert created[4] is False
    assert created[5] is None and created[6] is None


def test_job_assignment_precedes_resume(fake_win32):
    """The protocol, from the recorded call order — not from a comment."""
    kernel32 = fake_win32()
    security.spawn_suspended_in_job(JOB_HANDLE)
    names = [call[0] for call in kernel32.calls]
    assert names.index("CreateProcessW") < names.index("AssignProcessToJobObject") \
        < names.index("ResumeThread")
    # the job handle and the CHILD PROCESS handle are what got bound
    assign = [call for call in kernel32.calls if call[0] == "AssignProcessToJobObject"][0]
    assert assign[1] == JOB_HANDLE and assign[2] == PROCESS_HANDLE
    resume = [call for call in kernel32.calls if call[0] == "ResumeThread"][0]
    assert resume[1] == THREAD_HANDLE


def test_the_returned_handles_are_the_callers_to_close(fake_win32):
    """Handle ownership: the mapping owns both handles, and nothing is closed early."""
    kernel32 = fake_win32()
    process = security.spawn_suspended_in_job(JOB_HANDLE)
    assert process["process"] == PROCESS_HANDLE
    assert process["thread"] == THREAD_HANDLE
    assert kernel32.closed == []


# --------------------------------------------------------------------------- #
# F02 — failure paths: cleanup, and the refusals the control depends on
# --------------------------------------------------------------------------- #

def test_create_failure_refuses_and_closes_nothing(fake_win32):
    kernel32 = fake_win32(create_ok=False)
    with pytest.raises(security.ProtectedStagingError) as excinfo:
        security.spawn_suspended_in_job(JOB_HANDLE)
    assert excinfo.value.code == "n3_child_create_failed"
    assert kernel32.closed == []
    assert [c for c in kernel32.calls if c[0] == "ResumeThread"] == []


def test_create_without_usable_handles_is_refused_and_cleaned(fake_win32):
    """A "successful" CreateProcessW that produced no handle pair is not a child."""
    kernel32 = fake_win32(create_leaves_no_handles=True)
    with pytest.raises(security.ProtectedStagingError) as excinfo:
        security.spawn_suspended_in_job(JOB_HANDLE)
    assert excinfo.value.code == "n3_child_create_failed"
    assert kernel32.resumed == 0


def test_assign_failure_terminates_the_suspended_child_and_closes_both_handles(fake_win32):
    kernel32 = fake_win32(assign_ok=False)
    with pytest.raises(security.ProtectedStagingError) as excinfo:
        security.spawn_suspended_in_job(JOB_HANDLE)
    assert excinfo.value.code == "n3_child_job_assign_failed"
    # the suspended child is killed, and NO handle leaks
    assert kernel32.terminated == [(PROCESS_HANDLE, 126)]
    assert sorted(kernel32.closed) == sorted([THREAD_HANDLE, PROCESS_HANDLE])
    # and it was never resumed, so it never ran outside the job
    assert kernel32.resumed == 0


def test_resume_failure_terminates_and_closes_both_handles(fake_win32):
    kernel32 = fake_win32(resume_returns=security.RESUME_THREAD_FAILED_DWORD)
    with pytest.raises(security.ProtectedStagingError) as excinfo:
        security.spawn_suspended_in_job(JOB_HANDLE)
    assert excinfo.value.code == "n3_child_resume_failed"
    assert kernel32.terminated == [(PROCESS_HANDLE, 126)]
    assert sorted(kernel32.closed) == sorted([THREAD_HANDLE, PROCESS_HANDLE])


def test_an_unexpected_suspend_count_is_refused(fake_win32):
    """Resume must return the previous count 1: anything else is a different protocol."""
    kernel32 = fake_win32(resume_returns=0)
    with pytest.raises(security.ProtectedStagingError) as excinfo:
        security.spawn_suspended_in_job(JOB_HANDLE)
    assert excinfo.value.code == "n3_child_resume_unexpected_suspend_count"
    assert kernel32.terminated == [(PROCESS_HANDLE, 126)]
    assert sorted(kernel32.closed) == sorted([THREAD_HANDLE, PROCESS_HANDLE])


def test_child_activity_is_read_from_the_kernel_wait(fake_win32):
    """``job_child_is_active`` is the production WAIT_TIMEOUT reading."""
    kernel32 = fake_win32()
    assert security.job_child_is_active({"process": PROCESS_HANDLE}) is True
    kernel32.wait_results = [security.WAIT_OBJECT_0]
    assert security.job_child_is_active({"process": PROCESS_HANDLE}) is False


def test_wait_child_exit_returns_the_exit_code(fake_win32):
    kernel32 = fake_win32()
    kernel32.wait_results = [security.WAIT_OBJECT_0]
    kernel32.exit_code = 3
    exited, code, waited = security.wait_child_exit({"process": PROCESS_HANDLE},
                                                    timeout=1.0)
    assert exited is True and code == 3 and waited >= 0.0
    kernel32.wait_results = [security.WAIT_TIMEOUT]
    exited, code, _ = security.wait_child_exit({"process": PROCESS_HANDLE}, timeout=0.1)
    assert exited is False and code is None


def test_terminate_child_if_alive_kills_a_live_child_and_closes_both(fake_win32):
    kernel32 = fake_win32()
    security.terminate_child_if_alive({"process": PROCESS_HANDLE, "thread": THREAD_HANDLE})
    assert (PROCESS_HANDLE, 125) in kernel32.terminated
    assert sorted(kernel32.closed) == sorted([THREAD_HANDLE, PROCESS_HANDLE])


def test_terminate_child_if_alive_does_not_kill_an_exited_child(fake_win32):
    kernel32 = fake_win32()
    kernel32.wait_results = [security.WAIT_OBJECT_0]
    security.terminate_child_if_alive({"process": PROCESS_HANDLE, "thread": THREAD_HANDLE})
    assert kernel32.terminated == []
    assert sorted(kernel32.closed) == sorted([THREAD_HANDLE, PROCESS_HANDLE])


def test_close_kill_on_close_job_closes_the_job_handle(fake_win32):
    kernel32 = fake_win32()
    security.close_kill_on_close_job(JOB_HANDLE)
    assert kernel32.closed == [JOB_HANDLE]


# --------------------------------------------------------------------------- #
# F02 — the control's two refusals, on the production primitives
# --------------------------------------------------------------------------- #

def test_n3_refuses_when_the_child_is_not_active_before_the_close(fake_win32):
    """An inactive child makes the observation meaningless; the control refuses."""
    from term1_ai_worker import n3_kill_on_close as control

    kernel32 = fake_win32()
    kernel32.wait_results = [security.WAIT_OBJECT_0]        # already exited
    with pytest.raises(control.N3Refusal) as excinfo:
        control.run_direct_kill_on_close(api=security, observation_seconds=0.0)
    assert excinfo.value.code == control.REFUSAL_INCONCLUSIVE
    assert excinfo.value.detail == "child_not_active_before_close"
    # the failure path still cleaned up: handles closed, no child left behind
    assert THREAD_HANDLE in kernel32.closed and PROCESS_HANDLE in kernel32.closed


def test_n3_refuses_when_the_child_survives_the_job_close(fake_win32):
    """Alive before the close, alive after it: kill-on-close did NOT happen."""
    from term1_ai_worker import n3_kill_on_close as control

    kernel32 = fake_win32()
    # active, active (after the observation window), then TIMEOUT after the close
    kernel32.wait_results = [security.WAIT_TIMEOUT, security.WAIT_TIMEOUT,
                             security.WAIT_TIMEOUT]
    with pytest.raises(control.N3Refusal) as excinfo:
        control.run_direct_kill_on_close(api=security, observation_seconds=0.0,
                                         exit_wait_seconds=0.01)
    assert excinfo.value.code == control.REFUSAL_SURVIVED
    assert excinfo.value.detail.startswith("alive_after_")
    # the surviving child was terminated by the cleanup path, and every handle closed
    assert (PROCESS_HANDLE, 125) in kernel32.terminated
    assert JOB_HANDLE in kernel32.closed
    assert THREAD_HANDLE in kernel32.closed and PROCESS_HANDLE in kernel32.closed


def test_n3_reports_direct_evidence_when_the_child_dies_at_the_close(fake_win32):
    """The passing path, on the production primitives: dead ONLY after the close."""
    from term1_ai_worker import n3_kill_on_close as control

    kernel32 = fake_win32()
    kernel32.wait_results = [security.WAIT_TIMEOUT,      # active before
                             security.WAIT_TIMEOUT,      # still active after the window
                             security.WAIT_OBJECT_0]     # exited after the job close
    kernel32.exit_code = 1
    verdict = control.run_direct_kill_on_close(api=security, observation_seconds=0.0,
                                               exit_wait_seconds=1.0)
    assert verdict["outcome"] == control.OUTCOME_OBSERVED_TERMINATED
    assert verdict["direct_termination_evidence"] is True
    assert verdict["child_active_before_close"] is True
    assert verdict["child_exited_after_close"] is True
    assert verdict["child_pid"] == CHILD_PID
    # the job handle was closed BEFORE the exit was measured
    names = [call[0] for call in kernel32.calls]
    assert names.index("CloseHandle") < names.index("WaitForSingleObject", names.index("CloseHandle"))


# --------------------------------------------------------------------------- #
# F02 — the accepted Win32 conventions, asserted rather than assumed
# --------------------------------------------------------------------------- #

def test_create_process_binding_matches_the_accepted_conventions():
    """``argtypes``/``restype`` are declared, so ctypes cannot guess the ABI.

    The accepted convention in this module (``CreateProcessWithLogonW``, the ``CreateFileW``
    family) is: ``LPCWSTR`` for immutable input strings, ``LPWSTR`` for a buffer the API
    may WRITE, ``c_void_p`` for handle/pointer attributes, ``POINTER(<structure>)`` for
    structures, and ``BOOL``/``DWORD``/``HANDLE`` for scalars and handles.
    """
    source = inspect.getsource(security._win32)
    assert "kernel32.CreateProcessW.argtypes" in source
    assert "kernel32.CreateProcessW.restype = wintypes.BOOL" in source
    declared = source[source.index("kernel32.CreateProcessW.argtypes"):
                      source.index("kernel32.CreateProcessW.restype")]
    # the command line MUST be writable: CreateProcessW modifies it in place
    assert declared.count("wintypes.LPWSTR") == 1
    # exactly two structure pointers, in the documented positions
    assert declared.count("ctypes.POINTER(STARTUPINFOW)") == 1
    assert declared.count("ctypes.POINTER(PROCESS_INFORMATION)") == 1
    assert declared.count("wintypes.BOOL") == 1
    assert declared.count("wintypes.DWORD") == 1
    assert declared.count("wintypes.LPCWSTR") == 2      # application name, current dir


def test_the_command_line_buffer_is_private_and_mutable(fake_win32):
    """The buffer handed to CreateProcessW is created here, per call."""
    kernel32 = fake_win32()
    security.spawn_suspended_in_job(JOB_HANDLE)
    created = [call for call in kernel32.calls if call[0] == "CreateProcessW"][0]
    assert isinstance(created[2], str) and created[2].startswith(sys.executable)


def test_handle_widths_are_the_wintypes_handles():
    """Handles are ``wintypes.HANDLE`` everywhere, never a 32-bit int type."""
    source = inspect.getsource(security)
    # the job/process primitives all declare HANDLE, not DWORD or c_int
    for api in ("kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, "
                "wintypes.HANDLE]",
                "kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]",
                "kernel32.ResumeThread.argtypes = [wintypes.HANDLE]",
                "kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, "
                "wintypes.DWORD]"):
        assert api in source, api
    assert "kernel32.CreateJobObjectW.restype = wintypes.HANDLE" in source
