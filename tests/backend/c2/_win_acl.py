"""Test-only Windows NTFS DACL provisioning for disposable C2 storage roots.

Production ``PrivateDocStore`` intentionally refuses to weaken or auto-invent a
Windows DACL: operators provision the private document root explicitly and
``PrivateDocStore.verify_access_policy()`` verifies the real NTFS DACL on disk
using locale-independent SIDs.

On native Windows, pytest's ``tmp_path`` inherits broad ACEs from the temp
parent directory. This test-only helper creates and protects ONLY a specific
disposable subdirectory under a test temp root so positive tests exercise real
``PrivateDocStore._verify_windows_acl()`` without monkeypatching security
checks and without ever altering permissions on the owner's ``TEMP`` folder,
user profile, or repository working tree.
"""

from __future__ import annotations

import ctypes
import os
import re
import tempfile
from pathlib import Path

from backend.app.term1_c2_documents.storage import _BROAD_SIDS, _is_reparse_or_symlink

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SID_RE = re.compile(r"^S-1-(?:\d+-)*\d+$")
_SYSTEM_SID = "S-1-5-18"
_ADMINS_SID = "S-1-5-32-544"


def build_restricted_test_sddl(
    user_sid: str, *, extra_aces: tuple[str, ...] = ()
) -> str:
    """Build a locale-independent protected SDDL granting access ONLY to
    SYSTEM, BUILTIN\\Administrators, and the specific current test user SID.

    ``extra_aces`` is reserved for negative Windows DACL tests that verify
    ``PrivateDocStore.verify_access_policy()`` rejects broad principals.
    """
    if not isinstance(user_sid, str) or not _SID_RE.match(user_sid):
        raise ValueError(f"Invalid Windows SID string: {user_sid!r}")
    if user_sid in _BROAD_SIDS:
        raise ValueError(f"Refusing to grant broad SID {user_sid!r} in restricted test DACL.")

    aces = [
        "(A;OICI;FA;;;SY)",  # NT AUTHORITY\SYSTEM (S-1-5-18)
        "(A;OICI;FA;;;BA)",  # BUILTIN\Administrators (S-1-5-32-544)
    ]
    if user_sid not in (_SYSTEM_SID, _ADMINS_SID):
        aces.append(f"(A;OICI;FA;;;{user_sid})")
    aces.extend(extra_aces)
    return "D:P" + "".join(aces)


def _protected_system_paths() -> list[Path]:
    paths: list[Path] = [_REPO_ROOT.resolve()]
    for env_key in ("TEMP", "TMP", "TMPDIR", "USERPROFILE", "HOME"):
        val = os.environ.get(env_key)
        if val:
            try:
                paths.append(Path(val).resolve())
            except OSError:
                pass
    try:
        paths.append(Path(tempfile.gettempdir()).resolve())
    except OSError:
        pass
    try:
        paths.append(Path.home().resolve())
    except (OSError, RuntimeError):
        pass
    return paths


def _guard_test_root_target(path: Path) -> Path:
    """Refuse to touch filesystem roots, TEMP/home roots, repo paths, or links."""
    target = Path(path)
    if not target.is_absolute():
        raise ValueError("Test private document root must be an absolute path.")
    if target.parent == target:
        raise ValueError("Refusing to provision a filesystem root.")
    if _is_reparse_or_symlink(target):
        raise ValueError("Refusing to provision a symlink/reparse point.")

    resolved = target.resolve(strict=False)
    repo_resolved = _REPO_ROOT.resolve()
    if resolved == repo_resolved or repo_resolved in resolved.parents:
        raise ValueError("Refusing to provision a path inside the repository working tree.")

    for protected in _protected_system_paths():
        if resolved == protected or resolved in protected.parents:
            raise ValueError(
                f"Refusing to alter ACL on protected directory or ancestor: {resolved}"
            )
    return target


def get_current_user_sid() -> str:
    """Return the current Windows process token user SID string (Windows only)."""
    if os.name != "nt":
        raise RuntimeError("get_current_user_sid is Windows-only.")
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    class SID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

    class TOKEN_USER(ctypes.Structure):
        _fields_ = [("User", SID_AND_ATTRIBUTES)]

    TOKEN_QUERY = 0x0008
    TokenUser = 1

    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL

    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)
    ):
        raise OSError(ctypes.get_last_error(), "OpenProcessToken failed")
    try:
        needed = wintypes.DWORD(0)
        advapi32.GetTokenInformation(token, TokenUser, None, 0, ctypes.byref(needed))
        if needed.value == 0:
            raise OSError(ctypes.get_last_error(), "GetTokenInformation sizing failed")
        buf = ctypes.create_string_buffer(needed.value)
        if not advapi32.GetTokenInformation(
            token, TokenUser, buf, needed.value, ctypes.byref(needed)
        ):
            raise OSError(ctypes.get_last_error(), "GetTokenInformation failed")
        token_user = TOKEN_USER.from_buffer(buf)
        if not token_user.User.Sid:
            raise OSError(ctypes.get_last_error(), "TokenUser SID pointer was null")
        sid_str_ptr = ctypes.c_void_p()
        if not advapi32.ConvertSidToStringSidW(
            ctypes.c_void_p(token_user.User.Sid), ctypes.byref(sid_str_ptr)
        ):
            raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
        try:
            sid_text = ctypes.wstring_at(sid_str_ptr.value)
        finally:
            kernel32.LocalFree(sid_str_ptr)
        if not _SID_RE.match(sid_text):
            raise RuntimeError(f"Unexpected SID returned by Windows token API: {sid_text!r}")
        return sid_text
    finally:
        kernel32.CloseHandle(token)


def apply_windows_sddl(path: Path, sddl: str, *, protected: bool = True) -> None:
    """Apply an explicit DACL from ``sddl`` to one disposable test directory."""
    if os.name != "nt":
        raise RuntimeError("apply_windows_sddl is Windows-only.")
    from ctypes import wintypes

    target = _guard_test_root_target(path)
    if not target.is_dir():
        raise FileNotFoundError(f"Test directory does not exist: {target}")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    SDDL_REVISION_1 = 1
    SE_FILE_OBJECT = 1
    DACL_SECURITY_INFORMATION = 0x00000004
    PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
    UNPROTECTED_DACL_SECURITY_INFORMATION = 0x20000000

    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.ULONG),
    ]
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
    advapi32.GetSecurityDescriptorDacl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.BOOL),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.BOOL),
    ]
    advapi32.GetSecurityDescriptorDacl.restype = wintypes.BOOL
    advapi32.SetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    advapi32.SetNamedSecurityInfoW.restype = wintypes.DWORD

    p_sd = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl, SDDL_REVISION_1, ctypes.byref(p_sd), None
    ):
        raise OSError(
            ctypes.get_last_error(),
            "ConvertStringSecurityDescriptorToSecurityDescriptorW failed",
        )
    try:
        dacl_present = wintypes.BOOL(0)
        dacl_defaulted = wintypes.BOOL(0)
        p_dacl = ctypes.c_void_p()
        if not advapi32.GetSecurityDescriptorDacl(
            p_sd, ctypes.byref(dacl_present), ctypes.byref(p_dacl), ctypes.byref(dacl_defaulted)
        ) or not dacl_present.value or not p_dacl.value:
            raise OSError(ctypes.get_last_error(), "GetSecurityDescriptorDacl failed")

        sec_info = DACL_SECURITY_INFORMATION | (
            PROTECTED_DACL_SECURITY_INFORMATION
            if protected
            else UNPROTECTED_DACL_SECURITY_INFORMATION
        )
        rc = advapi32.SetNamedSecurityInfoW(
            str(target), SE_FILE_OBJECT, sec_info, None, None, p_dacl, None
        )
        if rc != 0:
            raise OSError(rc, f"SetNamedSecurityInfoW failed (winerr {rc})")
    finally:
        kernel32.LocalFree(p_sd)


def provision_private_doc_root(path: Path) -> Path:
    """Provision one disposable test directory for positive ``PrivateDocStore`` use.

    * On POSIX: validates the target path is safe and returns ``path`` so
      ``PrivateDocStore`` creates it and applies ``0750`` permissions normally.
    * On Windows: creates ``path`` and applies a protected NTFS DACL granting
      Full Control ONLY to SYSTEM, BUILTIN\\Administrators, and the current test
      user SID (no broad SIDs), so production ``PrivateDocStore`` runs its real
      unpatched ``_verify_windows_acl()`` check against the real directory.
    """
    target = _guard_test_root_target(path)
    if os.name != "nt":
        return target
    target.mkdir(parents=True, exist_ok=True)
    if _is_reparse_or_symlink(target):
        raise ValueError("Refusing to provision a symlink/reparse point.")
    sddl = build_restricted_test_sddl(get_current_user_sid())
    apply_windows_sddl(target, sddl, protected=True)
    return target


def weaken_windows_root_with_broad_ace(
    path: Path, *, broad_sid: str, rights: str
) -> None:
    """Negative-test helper: keep restricted test access while adding a broad ACE."""
    sddl = build_restricted_test_sddl(
        get_current_user_sid(), extra_aces=(f"(A;OICI;{rights};;;{broad_sid})",)
    )
    apply_windows_sddl(path, sddl, protected=True)


def unprotect_windows_root_dacl(path: Path) -> None:
    """Negative-test helper: remove DACL inheritance protection on a test root."""
    sddl = build_restricted_test_sddl(get_current_user_sid())
    apply_windows_sddl(path, sddl, protected=False)
