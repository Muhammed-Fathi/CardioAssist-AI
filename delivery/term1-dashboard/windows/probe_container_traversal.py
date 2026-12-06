#!/usr/bin/env python3
"""Decide, NATIVELY, whether a restricted role can reach an authorized descendant.

Why this probe exists
---------------------
``probes/verify_role_layout.py`` classifies ACLs. It found that the ops root is
``strict_private`` -- owner, SYSTEM and Administrators -- while every role-readable object
lives beneath it, and it reported that as a contradiction. It was right about the DACLs
and wrong to conclude impossibility from them, for two reasons that no user-mode
``AccessCheck`` on an intermediate directory can model:

* Microsoft documents ``SeChangeNotifyPrivilege`` ("Bypass traverse checking") as letting a
  caller "navigate an object path in the NTFS file system ... without being checked for the
  Traverse Folder special access permission", while noting it "doesn't allow the user to
  list the contents of a folder". Everyone and Users hold it by default on a client
  computer.

* The check is performed by the I/O manager during ``IRP_MJ_CREATE``, not by a security
  check on each intermediate directory. The file system consults
  ``TOKEN_HAS_TRAVERSE_PRIVILEGE`` in its access state and skips the per-directory traverse
  check entirely.

So the question "can the worker open ``ops\\runtime\\worker\\tmp\\x``" is answered by opening
it under the worker's real token, and by nothing else.

What this probe does NOT claim
------------------------------
Traversal is not authority. The privilege permits reaching a target for which the DACL
already grants access; it grants no right to read, write, delete, replace or re-ACL the
target. Every mutation check here is therefore a DENIAL check: it requires the operation to
FAIL. A probe that only demonstrated "can open" would be evidence for the wrong proposition.

How it obtains the token
------------------------
``LogonUserW`` with the role's own credentials, via the accepted
``logon_worker_token_for_inspection``. A duplicate at ``SecurityImpersonation`` level is
applied to the current thread with ``ImpersonateLoggedOnUser``; every file operation below
then runs as that role. The token the accepted code inspects is at ``Identification``
level, which cannot be impersonated for file access -- that level is correct for
``AccessCheck`` and insufficient for this question, which is why a second duplicate at a
usable level is taken and released.

Exit codes
----------
``0``   every authorized descendant opened, and every mutation was denied.
``2``   a refusal; the code is on stdout. Descendant access is NOT established.
``3``   the probe was not run (operator declined, or not Windows). NOT a pass.

The password is read with ``getpass`` and wiped. It is never written to a file, an
environment variable, a log line or the report.

Arena has never executed this on Windows: ``WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED``.
A POSIX test can only prove the refusal paths and the shape of the decision.
"""

from __future__ import annotations

import argparse
import ctypes
import getpass
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

#: Duplicate-token level that may impersonate for file access. Identification (1) cannot.
SECURITY_IMPERSONATION_LEVEL = 2

TOKEN_QUERY = 0x0008
TOKEN_DUPLICATE = 0x0002
TOKEN_IMPERSONATE = 0x0004

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
DELETE = 0x00010000
FILE_APPEND_DATA = 0x0004
WRITE_DAC = 0x00040000
WRITE_OWNER = 0x00080000

FILE_SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004
OPEN_EXISTING = 3
ERROR_ACCESS_DENIED = 5
ERROR_PRIVILEGE_NOT_HELD = 1314


def _wipe(buf) -> None:
    try:
        ctypes.memset(ctypes.addressof(buf), 0, ctypes.sizeof(buf))
    except (TypeError, ValueError):  # pragma: no cover - defensive
        pass


def _fail(code: str) -> int:
    print(f"REFUSED={code}", flush=True)
    return 2


def _split_account(account: str) -> tuple[str, str]:
    domain, _, name = account.rpartition("\\")
    if not name:
        return ".", account
    if domain == ".":
        return ".", name
    return domain, name


def _create_file(path: Path, access: int) -> tuple[bool, int]:
    """Try to open ``path`` with ``access``. Returns ``(opened, winerror)``."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    ctypes.set_last_error(0)
    handle = kernel32.CreateFileW(
        str(path), access, FILE_SHARE_ALL, None, OPEN_EXISTING, 0, None
    )
    invalid = ctypes.c_void_p(-1).value
    if handle in (invalid, None):
        return False, ctypes.get_last_error()
    kernel32.CloseHandle(handle)
    return True, 0


def _list_directory(path: Path) -> tuple[bool, int]:
    """Ask for FILE_LIST_DIRECTORY. Bypass traverse does NOT grant this."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.FindFirstFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p]
    kernel32.FindFirstFileW.restype = ctypes.c_void_p
    kernel32.FindClose.argtypes = [ctypes.c_void_p]
    kernel32.FindClose.restype = ctypes.c_int

    # WIN32_FIND_DATAW is 592 bytes on both 32- and 64-bit Windows.
    buffer = ctypes.create_string_buffer(592)
    ctypes.set_last_error(0)
    handle = kernel32.FindFirstFileW(str(path / "*"), buffer)
    invalid = ctypes.c_void_p(-1).value
    if handle in (invalid, None):
        return False, ctypes.get_last_error()
    kernel32.FindClose(handle)
    return True, 0


def run(
    *,
    account: str,
    password_buf,
    containers: list[Path],
    reachable: list[Path],
    denied: list[Path],
    deny_listing: list[Path],
) -> int:
    """Perform the native checks under ``account``'s impersonation.

    Split from ``main`` so a POSIX test can drive the decision with a fake impersonation
    rather than inferring behaviour from source text.
    """
    from term1_ai_worker.windows_stage_security import (
        close_win32_handle,
        logon_worker_token_for_inspection,
    )

    domain, username = _split_account(account)
    primary = logon_worker_token_for_inspection(domain, username, password_buf)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    impersonation = ctypes.c_void_p()
    advapi32.DuplicateToken.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
    ]
    advapi32.DuplicateToken.restype = ctypes.c_int
    if not advapi32.DuplicateToken(
        primary, SECURITY_IMPERSONATION_LEVEL, ctypes.byref(impersonation)
    ):
        close_win32_handle(primary)
        return _fail(f"duplicate_token_failed:{ctypes.get_last_error()}")

    try:
        if not advapi32.ImpersonateLoggedOnUser(impersonation):
            return _fail(f"impersonation_failed:{ctypes.get_last_error()}")
        try:
            return _checks(
                containers=containers,
                reachable=reachable,
                denied=denied,
                deny_listing=deny_listing,
            )
        finally:
            if not advapi32.RevertToSelf():
                print("REVERT_FAILED=1", flush=True)
    finally:
        kernel32.CloseHandle(impersonation)
        close_win32_handle(primary)


def _checks(
    *,
    containers: list[Path],
    reachable: list[Path],
    denied: list[Path],
    deny_listing: list[Path],
) -> int:
    failures: list[str] = []

    # 1. The authorized descendants must OPEN. This is the whole point: if bypass traverse
    #    works, these succeed without any ACE on the containers above them.
    for path in reachable:
        opened, error = _create_file(path, GENERIC_READ)
        state = "OPENED" if opened else f"DENIED(winerr={error})"
        print(f"DESCENDANT_READ={path}:{state}", flush=True)
        if not opened:
            failures.append(f"descendant_unreachable:{path}:{error}")

    # 2. Listing a container must remain DENIED. Bypass traverse permits reaching a named
    #    target; it does not permit enumerating the directory.
    for path in deny_listing:
        listed, error = _list_directory(path)
        print(f"CONTAINER_LISTING={path}:{'ALLOWED' if listed else f'DENIED(winerr={error})'}", flush=True)
        if listed:
            failures.append(f"container_listing_allowed:{path}")

    # 3. Traversal is NOT authority. Every operation on a protected target must FAIL.
    for path in denied:
        for label, access in (
            ("READ", GENERIC_READ),
            ("WRITE", GENERIC_WRITE),
            ("APPEND", FILE_APPEND_DATA),
            ("DELETE", DELETE),
            ("WRITE_DAC", WRITE_DAC),
            ("WRITE_OWNER", WRITE_OWNER),
        ):
            opened, error = _create_file(path, access)
            print(
                f"TARGET_{label}={path}:{'ALLOWED' if opened else f'DENIED(winerr={error})'}",
                flush=True,
            )
            if opened:
                failures.append(f"{label.lower()}_allowed:{path}")

    # 4. The containers themselves must not be mutable by the role either: a role that can
    #    write an ancestor can replace what a later check trusts.
    for path in containers:
        opened, error = _create_file(path, GENERIC_WRITE)
        print(
            f"CONTAINER_WRITE={path}:{'ALLOWED' if opened else f'DENIED(winerr={error})'}",
            flush=True,
        )
        if opened:
            failures.append(f"container_write_allowed:{path}")

    if failures:
        print("CONTAINER_TRAVERSAL=REFUSED", flush=True)
        for failure in failures:
            print(f"FAILURE={failure}", flush=True)
        return 2

    print("CONTAINER_TRAVERSAL=PASS", flush=True)
    print("TRAVERSAL_IS_NOT_AUTHORITY=ESTABLISHED", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True, help=r"DOMAIN\account of the role")
    parser.add_argument(
        "--container", action="append", default=[],
        help="an ancestor that must NOT be writable or listable by the role",
    )
    parser.add_argument(
        "--reachable", action="append", default=[],
        help="an authorized descendant the role must be able to open",
    )
    parser.add_argument(
        "--denied", action="append", default=[],
        help="a protected target every mutation of which must be denied",
    )
    parser.add_argument(
        "--deny-listing", action="append", default=[],
        help="a container whose enumeration must be denied",
    )
    parser.add_argument("--json-out", default="")
    arguments = parser.parse_args()

    if sys.platform != "win32":
        print("CONTAINER_TRAVERSAL=NOT_RUN reason=not_windows", flush=True)
        return 3
    if not arguments.reachable:
        return _fail("no_reachable_resource_named")

    reachable = [Path(p) for p in arguments.reachable]
    containers = [Path(p) for p in arguments.container]
    denied = [Path(p) for p in arguments.denied]
    deny_listing = [Path(p) for p in arguments.deny_listing]

    missing = [str(p) for p in reachable + denied if not p.exists()]
    if missing:
        return _fail("resource_absent:" + ",".join(missing))

    password = getpass.getpass(f"Password for {arguments.account} (not echoed): ")
    password_buf = ctypes.create_unicode_buffer(password)
    _wipe(ctypes.create_unicode_buffer(password))
    del password
    try:
        exit_code = run(
            account=arguments.account,
            password_buf=password_buf,
            containers=containers,
            reachable=reachable,
            denied=denied,
            deny_listing=deny_listing,
        )
    finally:
        _wipe(password_buf)

    if arguments.json_out:
        Path(arguments.json_out).write_text(
            json.dumps(
                {
                    "account": arguments.account,
                    "containers": [str(p) for p in containers],
                    "reachable": [str(p) for p in reachable],
                    "denied": [str(p) for p in denied],
                    "deny_listing": [str(p) for p in deny_listing],
                    "exit_code": exit_code,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
