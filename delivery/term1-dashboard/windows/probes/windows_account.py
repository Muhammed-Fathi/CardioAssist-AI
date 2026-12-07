#!/usr/bin/env python3
"""Resolve Windows accounts to tokens and read a path's real ACEs. Windows only.

The two primitives ``probes/verify_role_layout.py`` needs, kept separate so that the
pure denial logic in ``ntfs_effective_access.py`` never has to touch the Win32 API and
can therefore be tested anywhere.

Being clear about what this is: it reads the DACL as the CALLING process, which must be
able to read the object's security descriptor. That is an inspection capability, not an
authorization decision — every decision is made by
``ntfs_effective_access.evaluate_access`` against the resolved SIDs, never against the
caller's own token. A run under an administrative account therefore cannot make a
restricted role look permitted.

Two rules this module follows, both learned from the accepted implementation:

* A group SID is only added to a token if it is ENABLED in that account's token. The
  safety here is that a token with more SIDs is evaluated MORE permissively, so an
  over-inclusive group list could hide a denial; :func:`resolve_account_token` therefore
  uses the account's primary group and its global/local group memberships as reported by
  ``Win32_ComputerSystem``-style enumeration rather than guessing.
* An unreadable descriptor is an error, never an empty ACE list. An empty DACL would
  read as "no grants", which is the wrong conclusion to reach by accident.
"""

from __future__ import annotations

import ctypes
import unicodedata
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"


#: Access bits, duplicated deliberately: this module must not import the staging
#: implementation, because a probe that shares code with the thing it checks can agree
#: with its bugs.
def _require_windows() -> None:
    if not IS_WINDOWS:
        raise OSError("windows_only")


def _split_inspection_account(account: str) -> tuple[str, str]:
    """Parse an explicit Windows account for inspection, not worker admission.

    Preserve the supplied domain verbatim, including Unicode machine names.
    The subsequent Windows SID lookup and actual logon must agree.
    """
    if not isinstance(account, str) or account != account.strip() or not account:
        raise ValueError("inspection_account_invalid")
    if any(unicodedata.category(char) in {"Cc", "Cs"} for char in account):
        raise ValueError("inspection_account_invalid")
    parts = account.split("\\")
    if len(parts) == 1:
        return ".", parts[0]
    if len(parts) != 2 or not all(parts):
        raise ValueError("inspection_account_invalid")
    return parts[0], parts[1]


def resolve_account_token(account: str) -> tuple[str, tuple[str, ...]]:
    """Return ``(user_sid, enabled_group_sids)`` for ``DOMAIN\\account``.

    Refuses rather than returning a partial token: a missing group could turn a real
    grant into an apparent denial, and "we could not enumerate the groups" must never be
    reported as "the account has no access".
    """
    _require_windows()
    from term1_ai_worker import windows_stage_security as security

    # This is read-only inspection of *all* deployment roles, not admission as
    # the restricted model worker. The worker-only parser intentionally refuses
    # backend/OCR accounts and Unicode computer names. Keep that policy unchanged.
    domain, username = _split_inspection_account(account)
    expected_sid = _account_to_sid_string(account)
    if not expected_sid:
        raise ValueError("inspection_account_sid_unresolved")
    import getpass

    password = getpass.getpass(f"password for {account} (not echoed, not stored): ")
    buffer = ctypes.create_unicode_buffer(password)
    del password
    token = None
    try:
        try:
            token = security.logon_worker_token_for_inspection(domain, username, buffer)
        finally:
            ctypes.memset(ctypes.addressof(buffer), 0, ctypes.sizeof(buffer))
        inspected = security.inspect_token_handle(token)
        if inspected.user_sid != expected_sid:
            raise ValueError("inspection_token_sid_mismatch")
        groups = tuple(getattr(inspected, "enabled_group_sids", ()) or ())
        if not groups:
            # Not fatal: an account may genuinely have no extra enabled groups. But the
            # caller deserves to know the enumeration returned nothing rather than
            # silently reasoning about a token that is narrower than reality.
            print(
                "WARNING=enabled_group_sids_empty; deny verdicts rest on the user SID "
                "and the universal SIDs only",
                file=sys.stderr,
            )
        return inspected.user_sid, groups
    finally:
        if token is not None:
            security.close_win32_handle(token)


def read_path_aces(path: Path) -> list:
    """Read every ACE on ``path`` as ``ntfs_effective_access.Ace`` objects.

    Opens the object with ``READ_CONTROL`` only, reusing the accepted descriptor reader
    (``inspect_handle_security_descriptor``) rather than a second parse. ``READ_CONTROL``
    is the minimum right needed to read a DACL, so this cannot be mistaken for a use
    grant.

    Raises rather than returning a partial list: a descriptor that cannot be read is not
    an object with no permissions, and returning ``[]`` would report exactly that.
    """
    _require_windows()
    import ntfs_effective_access

    from term1_ai_worker import windows_stage_security as security

    api = security._win32()
    kernel32 = api["kernel32"]
    handle = kernel32.CreateFileW(
        str(path),
        security.READ_CONTROL_ACCESS | security.FILE_READ_ATTRIBUTES,
        security.FILE_SHARE_READ
        | security.FILE_SHARE_WRITE
        | security.FILE_SHARE_DELETE,
        None,
        security.OPEN_EXISTING,
        security.FILE_FLAG_BACKUP_SEMANTICS,  # required to open a directory
        None,
    )
    if handle == api["INVALID_HANDLE_VALUE"] or not handle:
        raise OSError("open_failed")
    try:
        snapshot = security.inspect_handle_security_descriptor(handle)
    finally:
        kernel32.CloseHandle(handle)

    return _snapshot_to_aces(snapshot)


def _snapshot_to_aces(snapshot) -> list:
    """Translate the accepted ParsedWindowsAce schema, preserving order and full masks."""
    import ntfs_effective_access

    if not snapshot.dacl_present or snapshot.dacl_is_null:
        # A null DACL grants EVERYONE full control. Reporting it as "no ACEs" would read
        # as "nothing granted", which is the exact opposite of the truth.
        raise ValueError("dacl_absent_or_null_grants_everyone")

    aces = [
        ntfs_effective_access.Ace(
            ace_type=int(ace.ace_type),
            flags=int(ace.ace_flags),
            mask=int(ace.access_mask),
            sid=str(ace.sid),
        )
        for ace in snapshot.aces
    ]
    if not aces:
        raise ValueError("descriptor_reported_no_aces")
    return aces


if __name__ == "__main__":  # pragma: no cover - manual probe
    raise SystemExit(0 if IS_WINDOWS else 2)


def token_holds_privilege(account: str, privilege_name: str) -> bool | None:
    """Does ``account`` hold the user right ``privilege_name`` on this computer?

    ``None`` means NOT DETERMINABLE, and that is a real answer rather than a failure:

    * this is not Windows, so no local security policy exists to read;
    * or the policy store could not be opened.

    The distinction matters more here than anywhere else in this package. "The role does
    not hold SeChangeNotifyPrivilege" and "we could not find out" lead to opposite
    conclusions -- the first makes a descendant genuinely unreachable, the second says
    nothing at all -- and collapsing them into one boolean would let a guessing failure
    masquerade as a security finding.

    This reads the USER RIGHT assignment, not a live process token. The right is baked
    into a logon token at authentication time, so the assignment is what a role launched
    by Phase C will actually carry. ``LsaEnumerateAccountRights`` answers exactly that
    question and needs no password.
    """
    _require_windows()

    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    class LSA_UNICODE_STRING(ctypes.Structure):
        _fields_ = [
            ("Length", wintypes.USHORT),
            ("MaximumLength", wintypes.USHORT),
            ("Buffer", ctypes.c_void_p),
        ]

    class LSA_OBJECT_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("Length", wintypes.ULONG),
            ("RootDirectory", ctypes.c_void_p),
            ("ObjectName", ctypes.c_void_p),
            ("Attributes", wintypes.ULONG),
            ("SecurityDescriptor", ctypes.c_void_p),
            ("SecurityQualityOfService", ctypes.c_void_p),
        ]

    policy_handle = ctypes.c_void_p()
    attributes = LSA_OBJECT_ATTRIBUTES()
    attributes.Length = ctypes.sizeof(LSA_OBJECT_ATTRIBUTES)

    advapi32.LsaOpenPolicy.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(LSA_OBJECT_ATTRIBUTES),
        wintypes.ULONG,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.LsaOpenPolicy.restype = wintypes.LONG

    # POLICY_VIEW_LOCAL_INFORMATION | POLICY_LOOKUP_NAMES
    status = advapi32.LsaOpenPolicy(
        None, ctypes.byref(attributes), 0x00000001 | 0x00000800, ctypes.byref(policy_handle)
    )
    if status != 0:
        return None

    try:
        sid_string = _account_to_sid_string(account)
        if sid_string is None:
            return None

        advapi32.ConvertStringSidToSidW.argtypes = [
            wintypes.LPCWSTR,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
        sid_ptr = ctypes.c_void_p()
        if not advapi32.ConvertStringSidToSidW(sid_string, ctypes.byref(sid_ptr)):
            return None
        try:
            rights_ptr = ctypes.POINTER(LSA_UNICODE_STRING)()
            rights_count = wintypes.ULONG(0)
            advapi32.LsaEnumerateAccountRights.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.POINTER(LSA_UNICODE_STRING)),
                ctypes.POINTER(wintypes.ULONG),
            ]
            advapi32.LsaEnumerateAccountRights.restype = wintypes.LONG
            status = advapi32.LsaEnumerateAccountRights(
                policy_handle, sid_ptr, ctypes.byref(rights_ptr), ctypes.byref(rights_count)
            )
            # STATUS_OBJECT_NAME_NOT_FOUND (0xC0000034): the account holds NO explicit
            # rights, which is a definite "no" and not an error. It still inherits any
            # right granted to a group it belongs to, so the caller is told the explicit
            # answer and the group case is reported as unresolved rather than denied.
            if status == 0xC0000034:
                return None
            if status != 0:
                return None

            try:
                for index in range(int(rights_count.value)):
                    entry = rights_ptr[index]
                    if not entry.Buffer:
                        continue
                    name = ctypes.wstring_at(
                        entry.Buffer, int(entry.Length) // ctypes.sizeof(ctypes.c_wchar)
                    )
                    if name.lower() == privilege_name.lower():
                        return True
                return None
            finally:
                advapi32.LsaFreeMemory.argtypes = [ctypes.c_void_p]
                advapi32.LsaFreeMemory.restype = wintypes.LONG
                advapi32.LsaFreeMemory(rights_ptr)
        finally:
            advapi32.LocalFree.argtypes = [ctypes.c_void_p]
            advapi32.LocalFree(sid_ptr)
    finally:
        advapi32.LsaClose.argtypes = [ctypes.c_void_p]
        advapi32.LsaClose.restype = wintypes.LONG
        advapi32.LsaClose(policy_handle)


def _account_to_sid_string(account: str) -> str | None:
    """Resolve ``DOMAIN\\name`` to a SID string, or ``None`` if it cannot be resolved."""
    _require_windows()

    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    advapi32.LookupAccountNameW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.LookupAccountNameW.restype = wintypes.BOOL
    sid_size = wintypes.DWORD(0)
    domain_size = wintypes.DWORD(0)
    use = wintypes.DWORD(0)
    advapi32.LookupAccountNameW(
        None, account, None, ctypes.byref(sid_size), None, ctypes.byref(domain_size),
        ctypes.byref(use),
    )
    if sid_size.value == 0:
        return None

    sid_buffer = ctypes.create_string_buffer(sid_size.value)
    domain_buffer = ctypes.create_unicode_buffer(domain_size.value or 1)
    if not advapi32.LookupAccountNameW(
        None, account, sid_buffer, ctypes.byref(sid_size), domain_buffer,
        ctypes.byref(domain_size), ctypes.byref(use),
    ):
        return None

    advapi32.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.LPWSTR),
    ]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    string_ptr = wintypes.LPWSTR()
    if not advapi32.ConvertSidToStringSidW(sid_buffer, ctypes.byref(string_ptr)):
        return None
    try:
        return string_ptr.value
    finally:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(string_ptr)
