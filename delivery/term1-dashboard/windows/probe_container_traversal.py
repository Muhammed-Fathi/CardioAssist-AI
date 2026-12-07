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


#: ``CreateFileW`` flags that let a DIRECTORY be opened. Without it, opening a directory
#: fails with ERROR_ACCESS_DENIED (5) *regardless of permission* -- which reads exactly
#: like a denial and is not one. A probe that omitted it would "prove" that every role is
#: denied mutation on every container, and would be measuring its own argument list.
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000

#: ``CreateFileW`` flags for opening a reparse point itself rather than following it. Not
#: used for traversal; recorded because following a junction out of the container is a
#: different question from traversing into it.
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000

ERROR_FILE_NOT_FOUND = 2
ERROR_PATH_NOT_FOUND = 3
ERROR_ACCESS_DENIED = 5
ERROR_INVALID_HANDLE = 6
ERROR_SHARING_VIOLATION = 32
ERROR_INVALID_PARAMETER = 87
ERROR_PRIVILEGE_NOT_HELD = 1314

#: The ONLY outcomes that constitute evidence of an access denial.
#:
#: Everything else -- a bad path, a bad argument, a sharing violation, a device error --
#: is a DIFFERENT fact, and treating it as a denial is how a broken probe reports success.
#: ERROR_SHARING_VIOLATION in particular means the request was AUTHORIZED and then
#: conflicted with another open handle; counting it as denial would invert its meaning.
DENIAL_ERRORS: frozenset[int] = frozenset({ERROR_ACCESS_DENIED, ERROR_PRIVILEGE_NOT_HELD})

#: Outcomes that mean the question was not answered at all. Never evidence either way.
INCONCLUSIVE_ERRORS: dict[int, str] = {
    ERROR_FILE_NOT_FOUND: "resource_absent",
    ERROR_PATH_NOT_FOUND: "path_absent",
    ERROR_INVALID_PARAMETER: "invalid_argument",
    ERROR_INVALID_HANDLE: "invalid_handle",
    ERROR_SHARING_VIOLATION: "sharing_violation_not_a_denial",
}


def classify(error: int) -> str:
    """Name what a failed native call actually established.

    ``DENIED`` is reserved for the two errors that mean the security check refused.
    Anything else is reported as what it is, because "the open failed" is not the
    proposition under test.
    """
    if error in DENIAL_ERRORS:
        return "DENIED"
    if error in INCONCLUSIVE_ERRORS:
        return f"INCONCLUSIVE:{INCONCLUSIVE_ERRORS[error]}"
    return f"UNEXPECTED(winerr={error})"


def _resource_kinds(paths: list[Path]) -> dict[str, bool]:
    """Classify every resource as a directory (True) or a file (False), as the OWNER.

    This MUST run before impersonation, and it is the whole of the R2C-4 metadata
    correction. ``Path.is_dir`` is a metadata query: it reads the object's attributes. A
    restricted account with no access to a resource cannot read them, so the query raises
    ``PermissionError`` (WinError 5) -- which is the very access denial the probe exists to
    measure. Asking the question under the restricted identity therefore replaces the
    measurement with a crash, before CreateFileW is ever reached. The owner observed exactly
    that:

        File "probe_container_traversal.py", line 178, in _create_file
            is_directory = path.is_dir()
        PermissionError: [WinError 5] Access is denied

    A type the owner established is also the more truthful one: the flag describes the
    OBJECT, and the object does not change between the owner's look and the role's attempt.
    """
    kinds: dict[str, bool] = {}
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(2, "resource absent", str(path))
        kinds[str(path)] = path.is_dir()
    return kinds


def _native_open(target: str, access: int, flags: int) -> tuple[bool, int]:
    """Call ``CreateFileW`` exactly once with exactly ``flags``.

    Returns ``(opened, winerror)``. Split out from :func:`_create_file` so a control on a
    POSIX host can observe the flags the probe really passes: the flag CHOICE is the
    decision the metadata defect got wrong, and it must be inspectable without a Windows
    host. Nothing about this call is simulated in production.
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    ctypes.set_last_error(0)
    handle = kernel32.CreateFileW(target, access, FILE_SHARE_ALL, None, OPEN_EXISTING, flags, None)
    invalid = ctypes.c_void_p(-1).value
    if handle in (invalid, None):
        return False, ctypes.get_last_error()
    kernel32.CloseHandle(handle)
    return True, 0


def _create_file(path: Path, access: int, is_directory: bool) -> tuple[str, int]:
    """Try to open ``path`` with ``access``.

    Returns ``(outcome, winerror)`` where outcome is ``OPENED``, ``DENIED``,
    ``INCONCLUSIVE:<why>`` or ``UNEXPECTED(winerr=..)``.

    ``is_directory`` is CARRIED IN, never measured here. ``FILE_FLAG_BACKUP_SEMANTICS`` is
    supplied for directories -- CreateFileW cannot open a directory without it and fails
    with ERROR_ACCESS_DENIED, so omitting it would manufacture a denial for every directory
    the probe touched. But deciding whether to supply it by querying the target would put a
    metadata read on a deliberately inaccessible object, under the identity that is
    (correctly) denied it. The type is established by the owner in ``_resource_kinds``
    before impersonation and passed down as a value.
    """
    flags = FILE_FLAG_BACKUP_SEMANTICS if is_directory else 0
    opened, error = _native_open(str(path), access, flags)
    if opened:
        return "OPENED", 0
    return classify(error), error


def _list_directory(path: Path) -> tuple[str, int]:
    """Ask for FILE_LIST_DIRECTORY. Bypass traverse does NOT grant this.

    Returns the same classified outcome as :func:`_create_file`.
    """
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
        error = ctypes.get_last_error()
        return classify(error), error
    kernel32.FindClose(handle)
    return "OPENED", 0


def run(
    *,
    role: str,
    account: str,
    password_buf,
    containers: list[Path],
    reachable: list[Path],
    denied: list[Path],
    deny_listing: list[Path],
    kinds: dict[str, bool],
    expected_sid: str | None = None,
) -> int:
    """Perform the native checks under ``account``'s impersonation.

    Split from ``main`` so a POSIX test can drive the decision with a fake impersonation
    rather than inferring behaviour from source text.
    """
    from term1_ai_worker.windows_stage_security import (
        close_win32_handle,
        logon_worker_token_for_inspection,
        inspect_token_handle,
        ProtectedStagingError,
    )

    domain, username = _split_account(account)
    try:
        primary = logon_worker_token_for_inspection(domain, username, password_buf)
    except ProtectedStagingError as error:
        print(f"TRAVERSAL_LOGON_REFUSED={error.code} winerrors={error.winerrors}", flush=True)
        return _fail(error.code)
    if expected_sid is not None:
        try:
            identity = inspect_token_handle(primary)
            if identity.user_sid != expected_sid:
                close_win32_handle(primary)
                return _fail("traversal_token_sid_mismatch")
        except Exception:
            close_win32_handle(primary)
            raise
        print("TRAVERSAL_TOKEN_SID_BINDING=PASS", flush=True)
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
                role=role,
                containers=containers,
                reachable=reachable,
                denied=denied,
                deny_listing=deny_listing,
                kinds=kinds,
            )
        finally:
            if not advapi32.RevertToSelf():
                print("REVERT_FAILED=1", flush=True)
    finally:
        kernel32.CloseHandle(impersonation)
        close_win32_handle(primary)


def _checks(
    *,
    role: str,
    containers: list[Path],
    reachable: list[Path],
    denied: list[Path],
    deny_listing: list[Path],
    kinds: dict[str, bool],
) -> int:
    """Decide the native question, keeping "denied" and "inconclusive" apart.

    Every assertion names the ROLE, the RESOURCE and the OPERATION, so the evidence can be
    read at the level it was actually gathered. A worker-only result is a worker-only
    result; it is never printed as though it settled the other roles.
    """
    failures: list[str] = []
    inconclusive: list[str] = []

    # R2C-4 item 4: the ROLE is part of the evidence.
    #
    # This probe tests ONE account. Its result is a statement about that account, that
    # resource and that operation -- never "all roles are isolated". Printing the account
    # on every line and in the verdict keeps a worker-only result from being read as a
    # deployment-wide one, which is the way a single-role control turns into a claim
    # nobody tested.
    print(f"PROBE_SUBJECT_ROLE={role}", flush=True)
    print(f"PROBE_SCOPE=single_account role={role}", flush=True)

    def kind_of(path: Path) -> bool:
        """The type the OWNER established before impersonation.

        Missing means the caller skipped validation. That is a composition defect and it
        fails loudly: falling back to a metadata query here would reinstate the very
        PermissionError this exists to remove, and defaulting to "file" would silently drop
        FILE_FLAG_BACKUP_SEMANTICS from every directory check.
        """
        try:
            return kinds[str(path)]
        except KeyError:
            raise RuntimeError(
                f"resource type was not validated before impersonation: {path}"
            ) from None

    def record(label: str, path: Path, access: str, outcome: str, error: int) -> bool:
        """Print one observation. Returns True when the outcome was CONCLUSIVE.

        Printing and classifying are separated deliberately: the call sites know which
        label and which failure name apply, so they own the bookkeeping. Doing it here too
        recorded every inconclusive result twice, which inflates the evidence.
        """
        print(f"{label}={path}:{access}:{outcome} role={role}", flush=True)
        return outcome in ("OPENED", "DENIED")

    # 1. The authorized descendants must OPEN, and must NOT be mutable.
    #
    #    Both halves matter. The first is the traversal claim; the second is the boundary
    #    that stops traversal from being read as authority. Checking mutation only on the
    #    fully-denied target would leave the authorized resource unexamined -- and that is
    #    the resource the role can actually reach.
    for path in reachable:
        kind = kind_of(path)
        outcome, error = _create_file(path, GENERIC_READ, kind)
        record("DESCENDANT_READ", path, "GENERIC_READ", outcome, error)
        if outcome == "OPENED":
            pass
        elif outcome == "DENIED":
            failures.append(f"descendant_unreachable:{role}:{path}")
        else:
            inconclusive.append(f"descendant_read:{path}:{outcome}")

        for label, access in (
            ("WRITE", GENERIC_WRITE),
            ("APPEND", FILE_APPEND_DATA),
            ("DELETE", DELETE),
            ("WRITE_DAC", WRITE_DAC),
        ):
            outcome, error = _create_file(path, access, kind)
            record(f"DESCENDANT_{label}", path, label, outcome, error)
            if outcome == "OPENED":
                failures.append(f"descendant_{label.lower()}_allowed:{role}:{path}")
            elif outcome == "DENIED":
                pass
            else:
                inconclusive.append(f"descendant_{label.lower()}:{path}:{outcome}")

    # 2. Listing a container must be DENIED. Bypass traverse permits reaching a named
    #    target; Microsoft states plainly that it does not permit enumeration.
    for path in deny_listing:
        outcome, error = _list_directory(path)
        record("CONTAINER_LISTING", path, "FILE_LIST_DIRECTORY", outcome, error)
        if outcome == "OPENED":
            failures.append(f"container_listing_allowed:{role}:{path}")
        elif outcome == "DENIED":
            pass
        else:
            inconclusive.append(f"container_listing:{path}:{outcome}")

    # 3. Every operation on the protected target must be DENIED -- by the security check,
    #    not by a bad argument or a stale handle.
    for path in denied:
        for label, access in (
            ("READ", GENERIC_READ),
            ("WRITE", GENERIC_WRITE),
            ("APPEND", FILE_APPEND_DATA),
            ("DELETE", DELETE),
            ("WRITE_DAC", WRITE_DAC),
            ("WRITE_OWNER", WRITE_OWNER),
        ):
            outcome, error = _create_file(path, access, kind_of(path))
            record(f"TARGET_{label}", path, label, outcome, error)
            if outcome == "OPENED":
                failures.append(f"{label.lower()}_allowed:{role}:{path}")
            elif outcome == "DENIED":
                pass
            else:
                inconclusive.append(f"target_{label.lower()}:{path}:{outcome}")

    # 4. The containers themselves must not be mutable: a role that can write an ancestor
    #    can replace what a later check trusts, whatever the leaves say.
    for path in containers:
        outcome, error = _create_file(path, GENERIC_WRITE, kind_of(path))
        record("CONTAINER_WRITE", path, "GENERIC_WRITE", outcome, error)
        if outcome == "OPENED":
            failures.append(f"container_write_allowed:{role}:{path}")
        elif outcome == "DENIED":
            pass
        else:
            inconclusive.append(f"container_write:{path}:{outcome}")

    if failures:
        print(f"CONTAINER_TRAVERSAL=REFUSED role={role}", flush=True)
        for failure in failures:
            print(f"FAILURE={failure}", flush=True)
        return 2

    if inconclusive:
        # A question that could not be answered is NOT a pass. Reporting it as one is how
        # an unproven isolation claim gets accepted.
        print(f"CONTAINER_TRAVERSAL=INCONCLUSIVE role={role}", flush=True)
        for item in inconclusive:
            print(f"INCONCLUSIVE={item}", flush=True)
        return 2

    print(f"CONTAINER_TRAVERSAL=PASS role={role}", flush=True)
    print(f"TRAVERSAL_IS_NOT_AUTHORITY=ESTABLISHED role={role}", flush=True)
    # Deliberately NOT "all roles isolated". Each role needs its own run, and a control
    # that covered one account must not be quoted for four.
    print(f"NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED role={role} scope=single_account", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--role", required=True,
        help="which role this run tests (backend|ocr|worker); the result covers ONLY it",
    )
    parser.add_argument("--account", required=True, help=r"DOMAIN\account of the role")
    parser.add_argument("--expected-sid", default=None, help="Bind the native logon token to the resolved role SID.")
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

    # Every resource this run will touch, validated as the OWNER and before any
    # impersonation. Existence is checked as part of the same pass, so a run can never
    # reach the restricted token with a resource whose type it still has to discover there.
    #
    # R2C-4: the type used to be discovered INSIDE the native operation, under the restricted
    # identity, via ``path.is_dir()``. For a deliberately inaccessible resource that query
    # raises PermissionError before CreateFileW runs -- the probe crashed on the denial it
    # was built to classify.
    try:
        kinds = _resource_kinds(containers + reachable + denied + deny_listing)
    except FileNotFoundError as absent:
        return _fail(f"resource_absent:{absent.filename}")
    for path in kinds:
        print(f"RESOURCE_KIND={path}:{'directory' if kinds[path] else 'file'}", flush=True)

    password = getpass.getpass(f"Password for {arguments.account} (not echoed): ")
    password_buf = ctypes.create_unicode_buffer(password)
    _wipe(ctypes.create_unicode_buffer(password))
    del password
    try:
        exit_code = run(
            role=arguments.role,
            account=arguments.account,
            password_buf=password_buf,
            containers=containers,
            reachable=reachable,
            denied=denied,
            deny_listing=deny_listing,
            kinds=kinds,
            expected_sid=arguments.expected_sid,
        )
    finally:
        _wipe(password_buf)

    if arguments.json_out:
        Path(arguments.json_out).write_text(
            json.dumps(
                {
                    "role": arguments.role,
                    "scope": "single_account",
                    "isolation_acceptance_claimed": False,
                    "account": arguments.account,
                    "containers": [str(p) for p in containers],
                    "reachable": [str(p) for p in reachable],
                    "denied": [str(p) for p in denied],
                    "deny_listing": [str(p) for p in deny_listing],
                    # The types were established by the owner BEFORE impersonation.
                    "resource_kinds": {
                        path: ("directory" if is_directory else "file")
                        for path, is_directory in kinds.items()
                    },
                    "exit_code": exit_code,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
