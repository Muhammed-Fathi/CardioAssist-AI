"""Test-only Windows NTFS DACL provisioning for disposable C2 storage roots.

Production ``PrivateDocStore`` intentionally refuses to weaken or auto-invent a
Windows DACL: operators provision the private document root explicitly and
``PrivateDocStore.verify_access_policy()`` verifies the real NTFS DACL on disk
using locale-independent SIDs.

On native Windows, pytest's ``tmp_path`` inherits broad ACEs from the temp
parent directory. This test-only helper restricts ACL mutation strictly to
newly created subdirectories inside an explicitly designated disposable test
base root (e.g. pytest's ``tmp_path`` under the OS temp directory), checks
every lexical and resolved path component for symlinks/junctions/reparse
points, and applies DACLs via handle-based ``SetSecurityInfo`` over a
``FILE_FLAG_OPEN_REPARSE_POINT`` handle so unrelated directories can never be
modified even through a redirected ancestor.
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
_FILE_ATTRIBUTE_DIRECTORY = 0x10
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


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


def _assert_no_reparse_components(path: Path, *, label: str) -> None:
    """Refuse if ``path`` or ANY ancestor component is a symlink/junction/reparse point."""
    for component in (path, *path.parents):
        if _is_reparse_or_symlink(component):
            raise ValueError(
                f"Refusing to provision {label} through symlink/reparse component: {component}"
            )


def _guard_test_root_target(path: Path, *, allowed_base: Path) -> Path:
    """Restrict ACL target strictly to a non-reparse child inside ``allowed_base``.

    ``allowed_base`` must itself be an existing disposable directory strictly
    inside the OS temporary directory (such as pytest's ``tmp_path``), outside
    the repository working tree, and free of symlink/reparse ancestors. Every
    lexical and resolved component of both ``allowed_base`` and ``path`` is
    checked for symlinks, junctions, and reparse points.
    """
    base = Path(allowed_base)
    target = Path(path)

    if not base.is_absolute():
        raise ValueError("Designated test base must be an absolute path.")
    if not target.is_absolute():
        raise ValueError("Test private document root must be an absolute path.")
    if base.parent == base:
        raise ValueError("Refusing to use a filesystem root as a designated test base.")
    if target.parent == target:
        raise ValueError("Refusing to provision a filesystem root.")
    if ".." in base.parts or ".." in target.parts:
        raise ValueError("Refusing path containing '..' traversal components.")

    # Check lexical ancestors BEFORE resolve() collapses any symlink/junction.
    _assert_no_reparse_components(base, label="designated test base")
    if not base.is_dir():
        raise ValueError(f"Designated test base does not exist as a directory: {base}")

    base_resolved = base.resolve(strict=True)
    _assert_no_reparse_components(base_resolved, label="resolved test base")

    temp_root = Path(tempfile.gettempdir()).resolve()
    if temp_root not in base_resolved.parents:
        raise ValueError(
            f"Designated test base must lie strictly inside the OS temp directory ({temp_root}): {base_resolved}"
        )

    repo_resolved = _REPO_ROOT.resolve()
    if base_resolved == repo_resolved or repo_resolved in base_resolved.parents:
        raise ValueError("Refusing to provision inside the repository working tree.")

    # Strict lexical containment of target inside allowed_base.
    try:
        rel = target.relative_to(base)
    except ValueError as error:
        raise ValueError(
            f"Test private document root {target} must be strictly inside {base}."
        ) from error
    if not rel.parts:
        raise ValueError("Test private document root must be a strict child of allowed_base.")

    _assert_no_reparse_components(target, label="test private document root")

    target_resolved = target.resolve(strict=False)
    _assert_no_reparse_components(target_resolved, label="resolved test private document root")
    if base_resolved not in target_resolved.parents:
        raise ValueError(
            f"Resolved test private document root {target_resolved} escapes {base_resolved}."
        )
    if target_resolved == repo_resolved or repo_resolved in target_resolved.parents:
        raise ValueError("Refusing to provision a path inside the repository working tree.")
    for protected in _protected_system_paths():
        if target_resolved == protected or target_resolved in protected.parents:
            raise ValueError(
                f"Refusing to alter ACL on protected directory or ancestor: {target_resolved}"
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


def apply_windows_sddl(
    path: Path, sddl: str, *, allowed_base: Path, protected: bool = True
) -> None:
    """Apply an explicit DACL from ``sddl`` to one verified disposable test directory.

    Opens the directory handle with ``FILE_FLAG_OPEN_REPARSE_POINT`` and
    ``FILE_FLAG_BACKUP_SEMANTICS``, verifies via ``GetFileInformationByHandle``
    that the opened handle is a real directory and NOT a reparse point, and
    applies the DACL directly to the handle via ``SetSecurityInfo``.
    """
    if os.name != "nt":
        raise RuntimeError("apply_windows_sddl is Windows-only.")
    from ctypes import wintypes

    target = _guard_test_root_target(path, allowed_base=allowed_base)
    if not target.is_dir():
        raise FileNotFoundError(f"Test directory does not exist: {target}")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTime", wintypes.FILETIME),
            ("ftLastAccessTime", wintypes.FILETIME),
            ("ftLastWriteTime", wintypes.FILETIME),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    SDDL_REVISION_1 = 1
    SE_FILE_OBJECT = 1
    DACL_SECURITY_INFORMATION = 0x00000004
    PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
    UNPROTECTED_DACL_SECURITY_INFORMATION = 0x20000000
    DESIRED_ACCESS = 0x00040000 | 0x00020000 | 0x00000080  # WRITE_DAC | READ_CONTROL | FILE_READ_ATTRIBUTES
    SHARE_ALL = 0x1 | 0x2 | 0x4
    OPEN_EXISTING = 3
    DIR_NO_REPARSE_FLAGS = 0x00200000 | 0x02000000  # OPEN_REPARSE_POINT | BACKUP_SEMANTICS

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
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
    advapi32.SetSecurityInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    advapi32.SetSecurityInfo.restype = wintypes.DWORD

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

        handle = kernel32.CreateFileW(
            str(target),
            DESIRED_ACCESS,
            SHARE_ALL,
            None,
            OPEN_EXISTING,
            DIR_NO_REPARSE_FLAGS,
            None,
        )
        invalid = wintypes.HANDLE(-1).value
        if handle == invalid or not handle:
            raise OSError(ctypes.get_last_error(), f"CreateFileW failed on {target}")
        try:
            info = BY_HANDLE_FILE_INFORMATION()
            if not kernel32.GetFileInformationByHandle(handle, ctypes.byref(info)):
                raise OSError(ctypes.get_last_error(), "GetFileInformationByHandle failed")
            if info.dwFileAttributes & _FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(f"Refusing to alter ACL on reparse point: {target}")
            if not (info.dwFileAttributes & _FILE_ATTRIBUTE_DIRECTORY):
                raise ValueError(f"Refusing to alter ACL on non-directory: {target}")

            sec_info = DACL_SECURITY_INFORMATION | (
                PROTECTED_DACL_SECURITY_INFORMATION
                if protected
                else UNPROTECTED_DACL_SECURITY_INFORMATION
            )
            rc = advapi32.SetSecurityInfo(
                handle, SE_FILE_OBJECT, sec_info, None, None, p_dacl, None
            )
            if rc != 0:
                raise OSError(rc, f"SetSecurityInfo failed (winerr {rc})")
        finally:
            kernel32.CloseHandle(handle)
    finally:
        kernel32.LocalFree(p_sd)


def provision_private_doc_root(
    path: Path, *, allowed_base: Path, allow_existing: bool = False
) -> Path:
    """Provision one disposable test directory inside ``allowed_base``.

    * On POSIX: validates target containment/non-reparse/freshness and returns
      ``path`` so ``PrivateDocStore`` creates it and applies ``0750`` normally.
    * On Windows: creates ``path`` strictly inside ``allowed_base`` and applies
      a protected NTFS DACL granting Full Control ONLY to SYSTEM,
      BUILTIN\\Administrators, and the current test user SID (no broad SIDs),
      so production ``PrivateDocStore`` runs its real unpatched
      ``_verify_windows_acl()`` check against the real directory.
    """
    target = _guard_test_root_target(path, allowed_base=allowed_base)
    if not allow_existing and target.exists():
        raise ValueError(
            f"Refusing to provision an already-existing directory without allow_existing=True: {target}"
        )
    if os.name != "nt":
        return target
    if not target.parent.exists():
        # Create only relative segments inside allowed_base, verifying no reparse points.
        current = Path(allowed_base)
        for part in target.relative_to(allowed_base).parts[:-1]:
            current = current / part
            _assert_no_reparse_components(current, label="intermediate test directory")
            current.mkdir(exist_ok=True)
    target.mkdir(parents=False, exist_ok=allow_existing)
    _guard_test_root_target(target, allowed_base=allowed_base)
    sddl = build_restricted_test_sddl(get_current_user_sid())
    apply_windows_sddl(target, sddl, allowed_base=allowed_base, protected=True)
    return target


def weaken_windows_root_with_broad_ace(
    path: Path, *, allowed_base: Path, broad_sid: str, rights: str
) -> None:
    """Negative-test helper: keep restricted test access while adding a broad ACE."""
    sddl = build_restricted_test_sddl(
        get_current_user_sid(), extra_aces=(f"(A;OICI;{rights};;;{broad_sid})",)
    )
    apply_windows_sddl(path, sddl, allowed_base=allowed_base, protected=True)


def unprotect_windows_root_dacl(path: Path, *, allowed_base: Path) -> None:
    """Negative-test helper: remove DACL inheritance protection on a test root."""
    sddl = build_restricted_test_sddl(get_current_user_sid())
    apply_windows_sddl(path, sddl, allowed_base=allowed_base, protected=False)
