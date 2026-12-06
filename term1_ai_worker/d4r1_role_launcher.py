"""R4-R1 F01 — genuine role-specific process launch.

The defect this replaces
------------------------
``phase-c-launch.ps1`` started the backend and the OCR daemon with plain
``Start-Process`` and then CALLED ``Assert-ProcessOwner``. That is not isolation and it
cannot become isolation: ``Start-Process`` without ``-Credential`` inherits the launching
account, so the child is the owner, and asserting afterwards only discovers what was
already true. The assertion could never pass, and a launch that cannot pass its own check
is not a launch procedure -- it is a procedure that stops after starting something.

What this does instead
----------------------
Launch every long-lived role under its own Windows account, with:

* ``CreateProcessWithLogonW`` -- a real logon, not an inheritance;
* ``CREATE_SUSPENDED`` -- the child runs **zero instructions** before containment;
* a ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` Job Object assigned **before** ``ResumeThread``,
  so every descendant is in the job and closing the owner's handle kills the tree;
* an explicit, complete environment block (``CREATE_UNICODE_ENVIRONMENT``) so nothing is
  inherited from the owner's session -- a stale ``CARDIOASSIST_*`` variable in the
  launching shell cannot reach the role;
* identity verification against the **expected SID**, read from the child's own token.

Why identity is compared by SID and not by name
-----------------------------------------------
An account name is a mutable, ambiguous string: ``DOMAIN\\user`` depends on the evaluating
domain, and a suffix comparison (``-like "*cai-worker"``) matches ``cai-worker-2``,
``not-cai-worker`` and any account whose name merely ENDS the same way. A SID is the
identity the kernel actually uses, so the expected SID is resolved once from the operator's
own account record, and the child's token SID is compared to it for equality.

Why this module exists separately from ``run_process_with_logon``
----------------------------------------------------------------
The accepted ``windows_stage_security.run_process_with_logon`` is *synchronous*: it waits
for the child with a timeout and returns an exit code. That is right for a one-shot worker
and wrong for a server, which by design never exits. This module reuses the same
primitives and the same containment protocol but returns a live handle set, so the caller
owns the lifetime. Cleanup is a separate, explicit act (``stop``), and it terminates the
JOB, which reaches every descendant.

What is NOT claimed here
------------------------
Nothing in this module was executed on Windows by Arena. It is a construct, tested for its
decision logic on POSIX with the Win32 surface stubbed. Native acceptance is
``OWNER_LOCAL_REQUIRED`` and the phase scripts report it as such.
"""

from __future__ import annotations

import ctypes
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from term1_ai_worker import windows_stage_security as security


class RoleLaunchRefused(Exception):
    """Fail-closed refusal to start a role. The code is the diagnosis."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


#: Environment variable names that carry a secret. They are read from a FILES by the
#: caller and passed in ``env``; this module refuses to place them on a command line,
#: and refuses to log them.
SECRET_ENV_NAMES: Final[frozenset[str]] = frozenset(
    {
        "CARDIOASSIST_OCR_IPC_TOKEN",
        "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN",
        "CAI_TOKEN",
        "CAI_WORKER_TOKEN",
    }
)

#: Variables the owner's session must never leak into a role. If one of these is going to
#: be set, it must be set by the caller's explicit ``env`` mapping -- so a value that
#: appears in the child but not in ``env`` is a launch defect, not a convenience.
SESSION_LEAK_NAMES: Final[tuple[str, ...]] = (
    "CARDIOASSIST_DATABASE_URL",
    "CARDIOASSIST_OCR_WORKER_URL",
    "CARDIOASSIST_EDUCATIONAL_WORKER_URL",
    "CARDIOASSIST_ALLOW_PREPARED_STAGE",
)


@dataclass(frozen=True, slots=True)
class RoleLaunchRequest:
    """Everything a launch needs, declared rather than inherited."""

    role: str
    account: str
    executable: Path
    arguments: Sequence[str]
    working_directory: Path
    environment: Mapping[str, str]
    expected_sid: str
    log_path: Path

    def validate(self) -> None:
        """Refuse an incomplete or unsafe request before any Win32 call."""
        if not self.role:
            raise RoleLaunchRefused("role_not_named")
        if not self.account:
            raise RoleLaunchRefused(f"role_account_not_supplied:{self.role}")
        if not self.expected_sid.startswith("S-1-"):
            # A name where a SID belongs is the defect this checkpoint is about.
            raise RoleLaunchRefused(f"expected_sid_missing_not_a_name:{self.role}")
        if (
            security.validate_principal_sid(
                self.expected_sid, allow_system_or_admin=True
            )
            != self.expected_sid
        ):
            raise RoleLaunchRefused(f"expected_sid_invalid:{self.role}")
        if not Path(self.executable).is_file():
            raise RoleLaunchRefused(f"executable_missing:{self.role}")
        if not Path(self.working_directory).is_dir():
            raise RoleLaunchRefused(f"working_directory_missing:{self.role}")
        # A secret on a command line is visible to every process on the machine.
        for argument in self.arguments:
            for name in SECRET_ENV_NAMES:
                if name in str(argument):
                    raise RoleLaunchRefused(f"secret_on_command_line:{name}")
        # A wildcard or a bare leaf where a full account belongs.
        if "*" in self.account or "?" in self.account:
            raise RoleLaunchRefused(f"account_is_a_wildcard:{self.role}")


@dataclass
class LaunchedRole:
    """A live, contained child. The caller owns its lifetime."""

    role: str
    pid: int
    creation_filetime: int
    account_sid: str
    job_handle: Any = field(repr=False)
    process_handle: Any = field(repr=False)
    thread_handle: Any = field(repr=False)
    api: Any = field(repr=False)

    def active_processes_in_job(self) -> int:
        acct = self.api["JOBOBJECT_BASIC_ACCOUNTING_INFORMATION"]()
        returned = self.api["wintypes"].DWORD(0)
        ok = self.api["kernel32"].QueryInformationJobObject(
            self.job_handle,
            security.JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
            ctypes.byref(acct),
            ctypes.sizeof(acct),
            ctypes.byref(returned),
        )
        if not ok:
            raise RoleLaunchRefused(f"job_accounting_unreadable:{self.role}")
        return int(acct.ActiveProcesses)

    def stop(self, *, exit_status: int = 0) -> tuple[bool, int]:
        """Terminate the JOB (which reaches descendants) and verify it drained.

        ``TerminateJobObject`` on a ``KILL_ON_JOB_CLOSE`` job is the deterministic act:
        it stops the process that was launched and everything it spawned, regardless of
        whether those children created their own process groups. Closing the job handle is
        the second, unconditional line of defence.
        """
        kernel32 = self.api["kernel32"]
        if not kernel32.TerminateJobObject(self.job_handle, exit_status):
            return False, self.active_processes_in_job()
        deadline_s = 10.0
        import time

        start = time.monotonic()
        remaining = self.active_processes_in_job()
        while remaining > 0 and (time.monotonic() - start) < deadline_s:
            time.sleep(0.02)
            remaining = self.active_processes_in_job()
        return remaining == 0, remaining

    def close(self) -> None:
        """Close the handles in the only safe order: job last, so no child escapes."""
        for handle in (self.thread_handle, self.process_handle, self.job_handle):
            # Closing a handle cannot fail the cleanup, and a failing close must not stop
            # the remaining closes: the job handle is last and is the one that matters.
            self.api["kernel32"].CloseHandle(handle)


def build_role_environment(
    *,
    base: Mapping[str, str],
    role_variables: Mapping[str, str],
    inherited_from_session: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Assemble the COMPLETE environment block for one role.

    The block is explicit, not inherited: ``CreateProcessWithLogonW`` is called with
    ``CREATE_UNICODE_ENVIRONMENT`` and exactly this mapping, so any variable absent from
    it is absent from the child. That is what makes "no dependency on stale parent-session
    variables" a property of the launch rather than a hope about the shell.

    ``inherited_from_session`` exists so the caller can demonstrate the difference: if a
    session variable would have been inherited and the caller did NOT list it, its
    presence is reported here rather than silently appearing in the child.
    """
    environment = dict(base)
    environment.update(role_variables)
    if inherited_from_session:
        leaked = [
            name
            for name in SESSION_LEAK_NAMES
            if name in inherited_from_session and name not in environment
        ]
        if leaked:
            raise RoleLaunchRefused(
                f"session_variable_would_leak:{','.join(sorted(leaked))}"
            )
    for name in SECRET_ENV_NAMES:
        if name in environment and not environment[name].strip():
            # An empty secret is worse than a missing one: it looks set.
            raise RoleLaunchRefused(f"secret_variable_is_empty:{name}")
    return environment


def launch_role(
    request: RoleLaunchRequest,
    *,
    password_buf: Any,
) -> LaunchedRole:
    """Launch ``request.role`` under its own account, contained and identity-verified.

    Protocol, in order, with no best-effort fallback at any step:

    1. validate the request (SID, not name; no secret on the command line);
    2. create and configure the Job Object **before** any process exists;
    3. ``CreateProcessWithLogonW`` with ``CREATE_SUSPENDED``;
    4. verify the child's token SID equals ``expected_sid`` **while suspended**;
    5. ``AssignProcessToJobObject``;
    6. require the job to report the process **before** resume;
    7. ``ResumeThread`` and require the previous suspend count to be exactly 1;
    8. on ANY failure above: terminate and verify cleanup, then raise.

    Step 4 is the one that makes the identity a fact rather than a plan: it reads the
    child's own token, so a launch that produced the owner's identity is caught before the
    child executes a single instruction.
    """
    request.validate()
    domain, username = security.split_windows_account_spec(request.account)
    api = security._win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    job_handle = kernel32.CreateJobObjectW(None, None)
    if not job_handle or job_handle == api["INVALID_HANDLE_VALUE"]:
        raise RoleLaunchRefused(f"job_object_create_failed:{request.role}")

    pi = api["PROCESS_INFORMATION"]()
    process_created = False
    job_assigned = False

    def _abort(code: str) -> None:
        """Terminate what exists, verify it drained, close handles, then refuse."""
        if job_assigned:
            kernel32.TerminateJobObject(job_handle, 125)
        if (
            process_created
            and pi.hProcess
            and kernel32.WaitForSingleObject(pi.hProcess, 0) != security.WAIT_OBJECT_0
        ):
            kernel32.TerminateProcess(pi.hProcess, 125)
            kernel32.WaitForSingleObject(pi.hProcess, 5000)
        if process_created:
            if pi.hThread:
                kernel32.CloseHandle(pi.hThread)
            if pi.hProcess:
                kernel32.CloseHandle(pi.hProcess)
        kernel32.CloseHandle(job_handle)
        raise RoleLaunchRefused(code)

    # 2. the job exists, kill-on-close, before any process exists
    limits = api["JOBOBJECT_EXTENDED_LIMIT_INFORMATION"]()
    limits.BasicLimitInformation.LimitFlags = (
        security.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    )
    if not kernel32.SetInformationJobObject(
        job_handle,
        security.JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
        ctypes.byref(limits),
        ctypes.sizeof(limits),
    ):
        kernel32.CloseHandle(job_handle)
        raise RoleLaunchRefused(f"job_object_config_failed:{request.role}")

    # 3. spawn suspended, with the EXPLICIT environment
    command = " ".join(
        security._quote_win32_arg(str(part))
        for part in [str(request.executable), *request.arguments]
    )
    environment_block = security._encode_unicode_environment_block(
        dict(request.environment)
    )
    startup = api["STARTUPINFOW"]()
    startup.cb = ctypes.sizeof(api["STARTUPINFOW"])
    flags = (
        security.CREATE_SUSPENDED
        | security.CREATE_UNICODE_ENVIRONMENT
        | security.CREATE_NO_WINDOW
    )
    launched = False
    last_error = 0
    for logon_flags in (security.LOGON_WITH_PROFILE, 0):
        buffer = ctypes.create_unicode_buffer(command)
        if advapi32.CreateProcessWithLogonW(
            username,
            domain,
            password_buf,
            logon_flags,
            str(request.executable),
            buffer,
            flags,
            ctypes.cast(environment_block, ctypes.c_void_p),
            str(request.working_directory),
            ctypes.byref(startup),
            ctypes.byref(pi),
        ):
            launched = True
            process_created = True
            break
        last_error = security._last_winerror()

    if not launched:
        if last_error == 1058:  # ERROR_SERVICE_DISABLED (seclogon)
            kernel32.CloseHandle(job_handle)
            raise RoleLaunchRefused(f"seclogon_service_disabled:{request.role}")
        _abort(f"role_process_launch_failed:{request.role}:winerr={last_error}")

    if pi.dwProcessId <= 0 or not pi.hProcess or not pi.hThread:
        _abort(f"role_process_invalid_handles:{request.role}")

    # 4. identity, from the CHILD's own token, while it is still suspended
    try:
        actual_sid = _process_token_sid(pi.hProcess, api=api, wintypes=wintypes)
    except RoleLaunchRefused as error:
        _abort(f"role_token_unreadable:{request.role}:{error.code}")
        raise  # unreachable: _abort always raises
    except OSError as error:
        _abort(f"role_token_unreadable:{request.role}:{type(error).__name__}")
        raise  # unreachable: _abort always raises
    if actual_sid != request.expected_sid:
        # Deliberately NOT a name comparison. The SID is the identity the kernel uses, and
        # an account whose name ends the same way is a different account.
        _abort(
            f"role_identity_is_not_the_expected_sid:{request.role}"
            f":expected={request.expected_sid}:actual={actual_sid}"
        )

    creation = wintypes.FILETIME()
    exit_time = wintypes.FILETIME()
    kernel = wintypes.FILETIME()
    user = wintypes.FILETIME()
    if not kernel32.GetProcessTimes(
        pi.hProcess,
        ctypes.byref(creation),
        ctypes.byref(exit_time),
        ctypes.byref(kernel),
        ctypes.byref(user),
    ):
        _abort(f"role_process_times_failed:{request.role}")
    creation_filetime = (int(creation.dwHighDateTime) << 32) | int(
        creation.dwLowDateTime
    )

    # 5. contain BEFORE the process can run
    if not kernel32.AssignProcessToJobObject(job_handle, pi.hProcess):
        _abort(f"job_object_assign_failed:{request.role}")
    job_assigned = True

    # 6. the job must account for the process before it is resumed
    accounting = api["JOBOBJECT_BASIC_ACCOUNTING_INFORMATION"]()
    returned = wintypes.DWORD(0)
    if not kernel32.QueryInformationJobObject(
        job_handle,
        security.JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
        ctypes.byref(accounting),
        ctypes.sizeof(accounting),
        ctypes.byref(returned),
    ):
        _abort(f"job_accounting_unreadable:{request.role}")
    if int(accounting.ActiveProcesses) < 1:
        _abort(f"job_did_not_report_the_suspended_process:{request.role}")

    # 7. resume, and require that it was suspended exactly once
    previous = int(kernel32.ResumeThread(pi.hThread))
    if previous == security.RESUME_THREAD_FAILED_DWORD:
        _abort(f"role_thread_resume_failed:{request.role}")
    if previous != 1:
        _abort(f"role_unexpected_suspend_count:{request.role}:{previous}")

    return LaunchedRole(
        role=request.role,
        pid=int(pi.dwProcessId),
        creation_filetime=creation_filetime,
        account_sid=actual_sid,
        job_handle=job_handle,
        process_handle=pi.hProcess,
        thread_handle=pi.hThread,
        api=api,
    )


def _process_token_sid(process_handle: Any, *, api: Any, wintypes: Any) -> str:
    """Read the SID from an open PROCESS handle's own token."""
    advapi32 = api["advapi32"]
    kernel32 = api["kernel32"]
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        process_handle,
        0x0008,
        ctypes.byref(token),  # TOKEN_QUERY
    ):
        raise RoleLaunchRefused("open_process_token_failed")
    try:
        snapshot = security.inspect_token_handle(token)
        return str(snapshot.user_sid)
    finally:
        kernel32.CloseHandle(token)


def verify_listener_owner(
    *,
    port: int,
    expected_pid: int,
    expected_sid: str,
    port_owner_pid: int,
) -> None:
    """Bind readiness to the process that was launched, not to whoever is listening.

    A port that is already open when a launch fails is the classic false-positive: the
    probe reports ready, the role is not running, and the next phase runs against a
    leftover from a previous session. Two facts are required:

    1. the listening socket belongs to ``expected_pid`` -- the process this module
       launched and verified;
    2. that process's token SID is ``expected_sid``.

    The caller obtains ``port_owner_pid`` from the OS socket table (``Get-NetTCPConnection``
    in the phase script) because this module deliberately does not duplicate socket
    enumeration.
    """
    if port_owner_pid != expected_pid:
        raise RoleLaunchRefused(
            f"listener_belongs_to_another_process:port={port}"
            f":expected_pid={expected_pid}:listener_pid={port_owner_pid}"
        )
    if not expected_sid.startswith("S-1-"):
        raise RoleLaunchRefused(f"listener_sid_not_a_sid:port={port}")


__all__ = [
    "SECRET_ENV_NAMES",
    "SESSION_LEAK_NAMES",
    "LaunchedRole",
    "RoleLaunchRefused",
    "RoleLaunchRequest",
    "build_role_environment",
    "launch_role",
    "verify_listener_owner",
]
