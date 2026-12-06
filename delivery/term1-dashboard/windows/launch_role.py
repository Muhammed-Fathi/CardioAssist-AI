#!/usr/bin/env python3
"""Launch ONE role under its own Windows account, contained and identity-verified.

Run by ``phase-c-launch.ps1`` as the OWNER, on native Windows. This file exists because
the launch must be a reviewed, testable unit rather than a ``Start-Process`` line whose
behaviour depends on which account happened to run the script.

Why the owner runs this, and the role does not run itself
--------------------------------------------------------
``CreateProcessWithLogonW`` needs the role account's credentials, which the owner holds and
enters interactively. The password is read into a locked buffer, passed to the Win32 call,
and zeroed; it is never argued, echoed, logged or written.

What it prints (one machine-readable line per fact, never a secret)::

    ROLE=backend
    ROLE_PID=1234
    ROLE_ACCOUNT_SID=S-1-5-21-...
    ROLE_CREATION_FILETIME=...
    ROLE_SUSPENDED_AT_CREATION=True
    ROLE_JOB_BOUND_BEFORE_RESUME=True
    ROLE_IDENTITY_VERIFIED_BY_SID=True
    ROLE_ENV_NAMES=...
    ROLE_LAUNCH=OK

Exit codes: ``0`` launched   ``2`` refused (code in ``REFUSED=``)   ``3`` not Windows.

Readiness is NOT reported here. A listener is a separate fact, and
``phase-c-launch.ps1`` binds it to ``ROLE_PID`` using ``verify_listener_owner`` logic --
because a port that is already open belongs to somebody, and it is usually not this child.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _refuse(code: str) -> int:
    print(f"REFUSED={code}", flush=True)
    return 2


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True)
    parser.add_argument("--account", required=True, help=r"DOMAIN\user or .\user")
    parser.add_argument("--expected-sid", required=True, help="S-1-5-21-...")
    parser.add_argument("--executable", required=True)
    parser.add_argument("--working-directory", required=True)
    parser.add_argument(
        "--env-json",
        required=True,
        help="a protected file holding the COMPLETE environment for this role; it is "
        "read as data, never sourced from the owner's session",
    )
    parser.add_argument(
        "--stop-file",
        default="",
        help="this launcher terminates the role when this file appears; the owner "
        "creates it deliberately, so a stop is an act rather than a pattern match",
    )
    parser.add_argument(
        "--fact-log",
        default="",
        help="append the ROLE_* facts to this file as well as stdout, so a caller does "
        "not depend on pipe flush timing",
    )
    parser.add_argument(
        "--argument",
        action="append",
        default=[],
        help="repeatable; must not carry a secret",
    )
    arguments = parser.parse_args(argv)

    if sys.platform != "win32":
        print("LAUNCH_NOT_RUN=windows_only", flush=True)
        return 3

    from term1_ai_worker.d4r1_role_launcher import (
        RoleLaunchRefused,
        RoleLaunchRequest,
        launch_role,
    )

    env_path = Path(arguments.env_json)
    if not env_path.is_file():
        return _refuse(f"env_file_missing:{env_path.name}")
    try:
        environment = json.loads(env_path.read_text(encoding="utf-8"))
    except ValueError:
        return _refuse("env_file_not_json")
    if not isinstance(environment, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in environment.items()
    ):
        return _refuse("env_file_not_a_string_mapping")

    request = RoleLaunchRequest(
        role=arguments.role,
        account=arguments.account,
        executable=Path(arguments.executable),
        arguments=tuple(arguments.argument),
        working_directory=Path(arguments.working_directory),
        environment=environment,
        expected_sid=arguments.expected_sid,
        log_path=Path(arguments.working_directory),
    )

    # R4-R2 F05: the credential arrives on STDIN, from the phase script's own prompt.
    #
    # This process is started with -WindowStyle Hidden and redirected output, so it has no
    # console: getpass would have had nothing to prompt on. The previous version therefore
    # could not obtain a credential at all -- the owner was expected to type into a prompt
    # that was never displayed.
    #
    # One line, on a pipe. Not a command-line argument (readable from the process table),
    # not an environment variable (inherited by every child), not a file (something to
    # leave behind). stdin is closed by the writer, so EOF means "no more input", not
    # "empty password".
    if sys.stdin is None or sys.stdin.isatty():
        return _refuse("credential_must_arrive_on_stdin_not_a_terminal")
    password = sys.stdin.readline()
    if not password:
        return _refuse("credential_missing_on_stdin")
    password = password.rstrip("\r\n")
    if not password:
        return _refuse("credential_is_empty")
    buffer = ctypes.create_unicode_buffer(password)
    # The str is a separate copy from the buffer; drop the reference now so only the
    # unicode buffer holds it, and that buffer is zeroed in the finally below.
    del password
    try:
        launched = launch_role(request, password_buf=buffer)
    except RoleLaunchRefused as error:
        return _refuse(error.code)
    finally:
        ctypes.memset(ctypes.addressof(buffer), 0, ctypes.sizeof(buffer))

    print(f"ROLE={launched.role}")
    print(f"ROLE_PID={launched.pid}")
    print(f"ROLE_ACCOUNT_SID={launched.account_sid}")
    print(f"ROLE_CREATION_FILETIME={launched.creation_filetime}")
    print("ROLE_SUSPENDED_AT_CREATION=True")
    print("ROLE_JOB_BOUND_BEFORE_RESUME=True")
    print("ROLE_IDENTITY_VERIFIED_BY_SID=True")
    print("ROLE_ENV_NAMES=" + ",".join(sorted(environment)))
    print("ROLE_LAUNCH=OK", flush=True)

    # THIS PROCESS IS THE SUPERVISOR, and that is not incidental.
    #
    # The Job Object carries KILL_ON_JOB_CLOSE: when the last handle to it closes, every
    # process in the job is terminated. That is exactly the containment this checkpoint
    # asks for ("stop the launched process and its descendants"), and it also means the
    # role's lifetime is bounded by this process's lifetime -- which is the property we
    # want. A role that could outlive the launch that verified it would be an orphan
    # running under an identity nobody is watching any more.
    #
    # So the owner starts this launcher WITHOUT waiting (it is a supervisor, not a
    # command), it prints the facts above and then holds the job. Stopping the role is
    # stopping this process, and the OS then removes the tree. There is no PID file to go
    # stale and no "kill by command line" step whose matching is a guess.
    stop_file = Path(arguments.stop_file) if arguments.stop_file else None
    exit_status = 0
    try:
        while True:
            remaining = launched.active_processes_in_job()
            if remaining == 0:
                print("ROLE_EXITED_ON_ITS_OWN=True", flush=True)
                exit_status = 1
                break
            if stop_file is not None and stop_file.exists():
                print("ROLE_STOP_REQUESTED=True", flush=True)
                break
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("ROLE_STOP_REQUESTED=interrupt", flush=True)
    finally:
        drained, remaining = launched.stop(exit_status=exit_status or 0)
        print(f"ROLE_CLEANUP_COMPLETE={drained} remaining={remaining}", flush=True)
        launched.close()
    if not drained:
        # The job refused to drain. This is a real failure and it is reported, not
        # softened: say what is still running rather than claiming a clean stop.
        return _refuse(f"role_cleanup_incomplete:{remaining}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
