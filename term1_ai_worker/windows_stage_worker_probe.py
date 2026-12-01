"""Cross-process restricted Windows worker probe for A1.1-R2 protected staging.

This module is intentionally 100% Python standard-library + ``ctypes`` with
zero third-party or package-relative imports so the custodian can execute a
SHA-256-verified, read-only copy of this script under a distinct restricted
non-admin Windows account using ``python.exe -I -B``, even when the repository
working tree resides under an owner-private directory unreadable to the worker.

It also exports ``REQUIRED_DENIAL_PROBES`` and ``validate_worker_probe_report``
for custodian-side verification and cross-platform unit tests.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import struct
import sys
from typing import Any, Final, Mapping

WORKER_PROBE_SCHEMA_VERSION: Final[str] = (
    "cardioassist.a1_1_r2.worker_probe_report/v1"
)
MAX_SPEC_OR_REPORT_BYTES: Final[int] = 256 * 1024

REQUIRED_DENIAL_PROBES: Final[tuple[str, ...]] = (
    "deny_write_staged_file",
    "deny_append_staged_file",
    "deny_write_attributes_staged_file",
    "deny_create_extra_file",
    "deny_create_subdirectory",
    "deny_insert_quarantine_marker",
    "deny_delete_staged_file",
    "deny_rename_staged_file",
    "deny_replace_stage_or_ancestor",
    "deny_modify_dacl",
    "deny_modify_owner",
    "deny_hardlink_inside_stage",
    "deny_hardlink_external_scratch",
    "deny_junction_or_reparse_substitution",
    "deny_read_custodian_private_root",
)

_RESERVED_C2_ACCOUNTS: Final[frozenset[str]] = frozenset({"cai-backend", "cai-ocr"})
_BROAD_OR_PRIVILEGED_SIDS: Final[frozenset[str]] = frozenset(
    {
        "S-1-1-0",
        "S-1-5-2",
        "S-1-5-4",
        "S-1-5-6",
        "S-1-5-7",
        "S-1-5-11",
        "S-1-5-18",
        "S-1-5-19",
        "S-1-5-20",
        "S-1-5-32-544",
        "S-1-5-32-545",
        "S-1-5-32-546",
        "S-1-5-32-547",
        "S-1-3-0",
        "S-1-3-4",
    }
)
_DANGEROUS_PRIVILEGES: Final[frozenset[str]] = frozenset(
    {
        "SeTakeOwnershipPrivilege",
        "SeRestorePrivilege",
        "SeBackupPrivilege",
        "SeSecurityPrivilege",
        "SeDebugPrivilege",
        "SeTcbPrivilege",
        "SeCreateTokenPrivilege",
        "SeAssignPrimaryTokenPrivilege",
        "SeLoadDriverPrivilege",
        "SeManageVolumePrivilege",
        "SeRelabelPrivilege",
    }
)

_FILE_READ_DATA: Final[int] = 0x00000001
_FILE_WRITE_DATA: Final[int] = 0x00000002
_FILE_APPEND_DATA: Final[int] = 0x00000004
_FILE_READ_EA: Final[int] = 0x00000008
_FILE_WRITE_EA: Final[int] = 0x00000010
_FILE_TRAVERSE: Final[int] = 0x00000020
_FILE_DELETE_CHILD: Final[int] = 0x00000040
_FILE_READ_ATTRIBUTES: Final[int] = 0x00000080
_FILE_WRITE_ATTRIBUTES: Final[int] = 0x00000100
_DELETE: Final[int] = 0x00010000
_READ_CONTROL: Final[int] = 0x00020000
_WRITE_DAC: Final[int] = 0x00040000
_WRITE_OWNER: Final[int] = 0x00080000
_SYNCHRONIZE: Final[int] = 0x00100000
_MAXIMUM_ALLOWED: Final[int] = 0x02000000
_GENERIC_ALL: Final[int] = 0x10000000
_GENERIC_WRITE: Final[int] = 0x40000000
_GENERIC_READ: Final[int] = 0x80000000

_WORKER_ALLOWED_FILE_MASK: Final[int] = (
    _FILE_READ_DATA | _FILE_READ_EA | _FILE_READ_ATTRIBUTES | _READ_CONTROL | _SYNCHRONIZE
)  # 0x00120089
_WORKER_ALLOWED_DIR_MASK: Final[int] = _WORKER_ALLOWED_FILE_MASK | _FILE_TRAVERSE  # 0x001200A9
_FORBIDDEN_MASK: Final[int] = (
    _FILE_WRITE_DATA
    | _FILE_APPEND_DATA
    | _FILE_WRITE_EA
    | _FILE_DELETE_CHILD
    | _FILE_WRITE_ATTRIBUTES
    | _DELETE
    | _WRITE_DAC
    | _WRITE_OWNER
    | _GENERIC_WRITE
    | _GENERIC_ALL
)

_HIGH_INTEGRITY_RID: Final[int] = 0x3000
_HEX64_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")
_NONCE_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{32,64}$")


class WorkerProbeValidationError(ValueError):
    """Raised when a worker probe report fails strict custodian validation."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail or code


def _strict_json_loads(raw_bytes: bytes) -> dict[str, Any]:
    if type(raw_bytes) is not bytes or len(raw_bytes) > MAX_SPEC_OR_REPORT_BYTES:
        raise WorkerProbeValidationError("report_bounds_exceeded", "JSON payload exceeds bounds.")

    def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise WorkerProbeValidationError("duplicate_json_key", f"Duplicate JSON key {k!r}.")
            out[k] = v
        return out

    def _no_constants(_val: str) -> Any:
        raise WorkerProbeValidationError("nonfinite_json", "Non-finite JSON constant rejected.")

    try:
        parsed = json.loads(
            raw_bytes.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_no_constants,
        )
    except WorkerProbeValidationError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise WorkerProbeValidationError("malformed_json", "Invalid UTF-8 JSON.") from exc
    if type(parsed) is not dict:
        raise WorkerProbeValidationError("malformed_json", "Top-level JSON must be an object.")
    return parsed


def _commitment(run_nonce: str, value: str) -> str:
    return hmac.new(
        run_nonce.encode("ascii"), value.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:24]


def validate_worker_probe_report(
    raw_bytes: bytes,
    *,
    expected_nonce: str,
    custodian_pid: int,
    custodian_sid: str,
    expected_worker_sid: str,
    expected_file_count: int,
) -> dict[str, Any]:
    """Strictly validate the cross-process worker probe report on the custodian side."""
    doc = _strict_json_loads(raw_bytes)
    if doc.get("schema_version") != WORKER_PROBE_SCHEMA_VERSION:
        raise WorkerProbeValidationError("unsupported_probe_schema", "Unexpected schema_version.")
    if not _NONCE_RE.match(expected_nonce) or doc.get("run_nonce") != expected_nonce:
        raise WorkerProbeValidationError("probe_nonce_mismatch", "Worker report run_nonce mismatch.")
    if doc.get("status") != "PASS":
        raise WorkerProbeValidationError(
            "worker_probe_reported_failure",
            f"Worker probe reported status={doc.get('status')!r} error={doc.get('error_code')!r}.",
        )

    worker_pid = doc.get("worker_pid")
    if type(worker_pid) is not int or worker_pid <= 0 or worker_pid == custodian_pid:
        raise WorkerProbeValidationError("invalid_worker_pid", "Worker PID invalid or matches custodian.")

    expected_worker_commit = _commitment(expected_nonce, expected_worker_sid)
    expected_custodian_commit = _commitment(expected_nonce, custodian_sid)
    tok = doc.get("token_verification")
    if type(tok) is not dict:
        raise WorkerProbeValidationError("missing_token_verification", "Missing token_verification.")
    if (
        tok.get("worker_sid_commitment") != expected_worker_commit
        or tok.get("expected_custodian_sid_commitment") != expected_custodian_commit
        or tok.get("worker_sid_commitment") == expected_custodian_commit
        or tok.get("distinct_from_custodian_sid") is not True
        or tok.get("c2_service_accounts_excluded") is not True
        or tok.get("is_admin") is not False
        or tok.get("is_system") is not False
        or tok.get("is_elevated") is not False
        or type(tok.get("integrity_rid")) is not int
        or tok["integrity_rid"] >= _HIGH_INTEGRITY_RID
        or tok.get("dangerous_privileges_present") != []
    ):
        raise WorkerProbeValidationError(
            "worker_token_policy_failed",
            "Live worker token failed distinctness or least-privilege checks.",
        )

    ac = doc.get("handle_and_effective_access")
    if type(ac) is not dict:
        raise WorkerProbeValidationError("missing_effective_access", "Missing handle_and_effective_access.")
    if (
        ac.get("stage_parent_sd_verified") is not True
        or ac.get("stage_dir_sd_verified") is not True
        or ac.get("all_files_sd_verified") is not True
        or ac.get("stage_parent_access_check_ok") is not True
        or ac.get("stage_dir_access_check_ok") is not True
        or ac.get("all_files_access_check_ok") is not True
        or ac.get("stage_dir_granted_mask_hex") != f"0x{_WORKER_ALLOWED_DIR_MASK:08x}"
        or ac.get("stage_file_granted_mask_hex") != f"0x{_WORKER_ALLOWED_FILE_MASK:08x}"
    ):
        raise WorkerProbeValidationError(
            "worker_effective_access_mismatch",
            "Worker live handle-bound SD or AccessCheck verification failed.",
        )

    reads = doc.get("permitted_reads")
    if (
        type(reads) is not dict
        or reads.get("verified_file_count") != expected_file_count
        or reads.get("all_digests_and_sizes_matched") is not True
        or reads.get("all_non_reparse_single_link") is not True
    ):
        raise WorkerProbeValidationError(
            "worker_permitted_read_failed",
            "Worker failed to read and verify the exact expected staged files.",
        )

    denials = doc.get("prohibited_mutations")
    if type(denials) is not dict or set(denials) != set(REQUIRED_DENIAL_PROBES):
        raise WorkerProbeValidationError(
            "worker_denial_probe_set_mismatch",
            "Worker report did not cover the exact required set of denial probes.",
        )
    for probe_name in REQUIRED_DENIAL_PROBES:
        entry = denials[probe_name]
        if (
            type(entry) is not dict
            or entry.get("denied") is not True
            or type(entry.get("winerrors")) is not list
            or not entry["winerrors"]
            or any(type(code) is not int or code <= 0 for code in entry["winerrors"])
        ):
            raise WorkerProbeValidationError(
                "prohibited_mutation_not_denied",
                f"Prohibited worker operation {probe_name!r} was not kernel-denied.",
            )
    junc_entry = denials["deny_junction_or_reparse_substitution"]
    if junc_entry.get("reparse_detected_on_external_junction") is not True:
        raise WorkerProbeValidationError(
            "junction_reparse_detection_missing",
            "External scratch junction reparse-point detection did not pass.",
        )

    return doc


# --------------------------------------------------------------------------- #
# Native Windows Execution Inside Restricted Worker Process
# --------------------------------------------------------------------------- #


def _parse_binary_sid_local(raw_sid: bytes) -> str:
    if len(raw_sid) < 8 or raw_sid[0] != 1 or raw_sid[1] > 15:
        raise RuntimeError("invalid_sid_bytes")
    sub_count = raw_sid[1]
    if len(raw_sid) < 8 + 4 * sub_count:
        raise RuntimeError("truncated_sid_bytes")
    auth = int.from_bytes(raw_sid[2:8], "big")
    subs = struct.unpack_from(f"<{sub_count}I", raw_sid, 8)
    return f"S-1-{auth}" + ("" if not subs else "-" + "-".join(str(x) for x in subs))


def _execute_windows_worker_probe(spec: Mapping[str, Any]) -> dict[str, Any]:
    if os.name != "nt":
        raise RuntimeError("windows_required")
    from ctypes import wintypes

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

    class SID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

    class TOKEN_USER(ctypes.Structure):
        _fields_ = [("User", SID_AND_ATTRIBUTES)]

    class TOKEN_GROUPS_HEADER(ctypes.Structure):
        _fields_ = [("GroupCount", wintypes.DWORD), ("FirstGroup", SID_AND_ATTRIBUTES)]

    class TOKEN_MANDATORY_LABEL(ctypes.Structure):
        _fields_ = [("Label", SID_AND_ATTRIBUTES)]

    class TOKEN_ELEVATION(ctypes.Structure):
        _fields_ = [("TokenIsElevated", wintypes.DWORD)]

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

    class TOKEN_PRIVILEGES_HEADER(ctypes.Structure):
        _fields_ = [("PrivilegeCount", wintypes.DWORD), ("FirstPrivilege", LUID_AND_ATTRIBUTES)]

    class GENERIC_MAPPING(ctypes.Structure):
        _fields_ = [
            ("GenericRead", wintypes.DWORD),
            ("GenericWrite", wintypes.DWORD),
            ("GenericExecute", wintypes.DWORD),
            ("GenericAll", wintypes.DWORD),
        ]

    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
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
    kernel32.ReadFile.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
    ]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
    kernel32.CreateDirectoryW.restype = wintypes.BOOL
    kernel32.RemoveDirectoryW.argtypes = [wintypes.LPCWSTR]
    kernel32.RemoveDirectoryW.restype = wintypes.BOOL
    kernel32.DeleteFileW.argtypes = [wintypes.LPCWSTR]
    kernel32.DeleteFileW.restype = wintypes.BOOL
    kernel32.MoveFileExW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.MoveFileExW.restype = wintypes.BOOL
    kernel32.CreateHardLinkW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
    kernel32.CreateHardLinkW.restype = wintypes.BOOL
    kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.DeviceIoControl.restype = wintypes.BOOL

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
    advapi32.DuplicateToken.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.DuplicateToken.restype = wintypes.BOOL
    advapi32.CheckTokenMembership.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.BOOL),
    ]
    advapi32.CheckTokenMembership.restype = wintypes.BOOL
    advapi32.IsValidSid.argtypes = [ctypes.c_void_p]
    advapi32.IsValidSid.restype = wintypes.BOOL
    advapi32.GetLengthSid.argtypes = [ctypes.c_void_p]
    advapi32.GetLengthSid.restype = wintypes.DWORD
    advapi32.ConvertStringSidToSidW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi32.LookupAccountSidW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(ctypes.c_int),
    ]
    advapi32.LookupAccountSidW.restype = wintypes.BOOL
    advapi32.LookupPrivilegeNameW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(LUID),
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.LookupPrivilegeNameW.restype = wintypes.BOOL
    advapi32.GetSecurityInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetSecurityInfo.restype = wintypes.DWORD
    advapi32.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.WORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetSecurityDescriptorControl.restype = wintypes.BOOL
    advapi32.MakeSelfRelativeSD.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.MakeSelfRelativeSD.restype = wintypes.BOOL
    advapi32.MapGenericMask.argtypes = [
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(GENERIC_MAPPING),
    ]
    advapi32.MapGenericMask.restype = None
    advapi32.AccessCheck.argtypes = [
        ctypes.c_void_p,
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(GENERIC_MAPPING),
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.BOOL),
    ]
    advapi32.AccessCheck.restype = wintypes.BOOL

    invalid_handle = wintypes.HANDLE(-1).value
    run_nonce = str(spec["run_nonce"])
    expected_custodian_sid = str(spec["expected_custodian_sid"])
    run_root = Path(spec["run_root"])
    stage_parent = Path(spec["stage_parent"])
    stage_dir = Path(spec["stage_dir"])
    custodian_private_dir = Path(spec["custodian_private_dir"])
    custodian_secret_probe = Path(spec["custodian_secret_probe"])
    scratch_dir = Path(spec["worker_scratch_dir"])
    expected_files: Mapping[str, Mapping[str, Any]] = spec["expected_files"]

    def _sid_str(ptr: int | None) -> str:
        if not ptr or not advapi32.IsValidSid(ctypes.c_void_p(ptr)):
            raise RuntimeError("invalid_psid")
        n = int(advapi32.GetLengthSid(ctypes.c_void_p(ptr)))
        return _parse_binary_sid_local(ctypes.string_at(ptr, n))

    def _tok_buf(tok_h: Any, cls_id: int) -> ctypes.Array[ctypes.c_char]:
        req = wintypes.DWORD(0)
        advapi32.GetTokenInformation(tok_h, cls_id, None, 0, ctypes.byref(req))
        if req.value == 0:
            raise RuntimeError(f"token_info_size_failed_{cls_id}")
        b = ctypes.create_string_buffer(req.value)
        if not advapi32.GetTokenInformation(tok_h, cls_id, b, req.value, ctypes.byref(req)):
            raise RuntimeError(f"token_info_failed_{cls_id}")
        return b

    # 1. Inspect live worker process token & duplicate impersonation handle for AccessCheck
    h_tok = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), 0x0008 | 0x0002, ctypes.byref(h_tok)
    ):
        raise RuntimeError("worker_open_token_failed")

    h_imp = wintypes.HANDLE()
    try:
        if not advapi32.DuplicateToken(h_tok, 1, ctypes.byref(h_imp)):
            raise RuntimeError("worker_duplicate_token_failed")

        u_buf = _tok_buf(h_tok, 1)
        tu = TOKEN_USER.from_buffer(u_buf)
        worker_sid = _sid_str(tu.User.Sid)

        n_len = wintypes.DWORD(256)
        d_len = wintypes.DWORD(256)
        n_buf = ctypes.create_unicode_buffer(256)
        d_buf = ctypes.create_unicode_buffer(256)
        s_use = ctypes.c_int(0)
        acct_leaf = ""
        if advapi32.LookupAccountSidW(
            None,
            ctypes.c_void_p(tu.User.Sid),
            n_buf,
            ctypes.byref(n_len),
            d_buf,
            ctypes.byref(d_len),
            ctypes.byref(s_use),
        ):
            acct_leaf = n_buf.value.casefold()

        g_buf = _tok_buf(h_tok, 2)
        tg = TOKEN_GROUPS_HEADER.from_buffer(g_buf)
        g_base = ctypes.addressof(g_buf) + TOKEN_GROUPS_HEADER.FirstGroup.offset
        g_stride = ctypes.sizeof(SID_AND_ATTRIBUTES)
        enabled_groups: set[str] = set()
        for i in range(int(tg.GroupCount)):
            sa = SID_AND_ATTRIBUTES.from_address(g_base + i * g_stride)
            gs = _sid_str(sa.Sid)
            attrs = int(sa.Attributes)
            if (attrs & 0x4) != 0 and (attrs & 0x10) == 0:
                enabled_groups.add(gs)

        il_buf = _tok_buf(h_tok, 25)
        il_sid = _sid_str(TOKEN_MANDATORY_LABEL.from_buffer(il_buf).Label.Sid)
        integrity_rid = int(il_sid.rsplit("-", 1)[-1])
        is_elevated = bool(TOKEN_ELEVATION.from_buffer(_tok_buf(h_tok, 20)).TokenIsElevated)

        p_buf = _tok_buf(h_tok, 3)
        tp = TOKEN_PRIVILEGES_HEADER.from_buffer(p_buf)
        p_base = ctypes.addressof(p_buf) + TOKEN_PRIVILEGES_HEADER.FirstPrivilege.offset
        p_stride = ctypes.sizeof(LUID_AND_ATTRIBUTES)
        priv_names: set[str] = set()
        for i in range(int(tp.PrivilegeCount)):
            la = LUID_AND_ATTRIBUTES.from_address(p_base + i * p_stride)
            pl = wintypes.DWORD(256)
            pb = ctypes.create_unicode_buffer(256)
            lc = LUID(la.Luid.LowPart, la.Luid.HighPart)
            if advapi32.LookupPrivilegeNameW(None, ctypes.byref(lc), pb, ctypes.byref(pl)):
                priv_names.add(pb.value)

        is_admin = "S-1-5-32-544" in enabled_groups
        admin_sid_ptr = ctypes.c_void_p()
        if advapi32.ConvertStringSidToSidW("S-1-5-32-544", ctypes.byref(admin_sid_ptr)):
            try:
                mf = wintypes.BOOL(0)
                if advapi32.CheckTokenMembership(h_imp, admin_sid_ptr, ctypes.byref(mf)):
                    is_admin = is_admin or bool(mf.value)
            finally:
                kernel32.LocalFree(admin_sid_ptr)

        dangerous_found = sorted(priv_names & _DANGEROUS_PRIVILEGES)
        c2_excluded = acct_leaf not in _RESERVED_C2_ACCOUNTS
        distinct_sid = (
            worker_sid != expected_custodian_sid
            and worker_sid not in _BROAD_OR_PRIVILEGED_SIDS
        )
        if (
            not distinct_sid
            or not c2_excluded
            or is_admin
            or worker_sid == "S-1-5-18"
            or is_elevated
            or integrity_rid >= _HIGH_INTEGRITY_RID
            or dangerous_found
        ):
            raise RuntimeError("worker_live_token_policy_violation")

        # 2. Handle-bound SD + live AccessCheck on stage_parent, stage_dir, and all files
        mapping = GENERIC_MAPPING(
            GenericRead=_WORKER_ALLOWED_FILE_MASK,
            GenericWrite=0x00120116,
            GenericExecute=0x001200A0,
            GenericAll=0x001F01FF,
        )

        def _verify_handle_sd_and_access(target: Path, *, is_dir: bool) -> tuple[bool, bool, int]:
            flags = 0x00200000 | (0x02000000 if is_dir else 0)
            h = kernel32.CreateFileW(
                str(target),
                _READ_CONTROL | _FILE_READ_ATTRIBUTES,
                0x1,
                None,
                3,
                flags,
                None,
            )
            if h == invalid_handle or not h:
                raise RuntimeError("worker_open_for_read_control_failed")
            try:
                fi = BY_HANDLE_FILE_INFORMATION()
                if not kernel32.GetFileInformationByHandle(h, ctypes.byref(fi)):
                    raise RuntimeError("worker_file_info_failed")
                if (fi.dwFileAttributes & 0x400) != 0 or bool(fi.dwFileAttributes & 0x10) != is_dir:
                    raise RuntimeError("worker_reparse_or_type_mismatch")

                o_ptr = ctypes.c_void_p()
                g_ptr = ctypes.c_void_p()
                d_ptr = ctypes.c_void_p()
                sd_ptr = ctypes.c_void_p()
                rc = int(
                    advapi32.GetSecurityInfo(
                        h,
                        1,
                        0x1 | 0x2 | 0x4,
                        ctypes.byref(o_ptr),
                        ctypes.byref(g_ptr),
                        ctypes.byref(d_ptr),
                        None,
                        ctypes.byref(sd_ptr),
                    )
                )
                if rc != 0 or not sd_ptr.value:
                    raise RuntimeError(f"worker_get_security_info_failed_{rc}")
                try:
                    owner_sid = _sid_str(o_ptr.value)
                    ctrl = wintypes.WORD(0)
                    rev = wintypes.DWORD(0)
                    if not advapi32.GetSecurityDescriptorControl(
                        sd_ptr, ctypes.byref(ctrl), ctypes.byref(rev)
                    ):
                        raise RuntimeError("worker_sd_control_failed")
                    sd_ok = (
                        owner_sid in {expected_custodian_sid, "S-1-5-18", "S-1-5-32-544"}
                        and owner_sid != worker_sid
                        and (int(ctrl.value) & 0x0004) != 0
                        and (int(ctrl.value) & 0x1000) != 0
                        and bool(d_ptr.value)
                    )
                    sr_len = wintypes.DWORD(0)
                    advapi32.MakeSelfRelativeSD(sd_ptr, None, ctypes.byref(sr_len))
                    sr_buf = ctypes.create_string_buffer(sr_len.value)
                    if not advapi32.MakeSelfRelativeSD(sd_ptr, sr_buf, ctypes.byref(sr_len)):
                        raise RuntimeError("worker_make_self_relative_failed")
                finally:
                    kernel32.LocalFree(sd_ptr)

                priv_set = ctypes.create_string_buffer(256)
                ps_len = wintypes.DWORD(256)
                granted = wintypes.DWORD(0)
                ac_status = wintypes.BOOL(0)
                if not advapi32.AccessCheck(
                    sr_buf,
                    h_imp,
                    _MAXIMUM_ALLOWED,
                    ctypes.byref(mapping),
                    priv_set,
                    ctypes.byref(ps_len),
                    ctypes.byref(granted),
                    ctypes.byref(ac_status),
                ):
                    raise RuntimeError("worker_access_check_max_failed")
                g_mask = int(granted.value)
                expected_mask = _WORKER_ALLOWED_DIR_MASK if is_dir else _WORKER_ALLOWED_FILE_MASK
                ac_ok = bool(ac_status.value) and g_mask == expected_mask and (g_mask & _FORBIDDEN_MASK) == 0

                for right_bit in (
                    _FILE_WRITE_DATA,
                    _FILE_APPEND_DATA,
                    _FILE_WRITE_EA,
                    _FILE_DELETE_CHILD,
                    _FILE_WRITE_ATTRIBUTES,
                    _DELETE,
                    _WRITE_DAC,
                    _WRITE_OWNER,
                ):
                    des = wintypes.DWORD(right_bit)
                    advapi32.MapGenericMask(ctypes.byref(des), ctypes.byref(mapping))
                    p_l = wintypes.DWORD(256)
                    r_g = wintypes.DWORD(0)
                    r_s = wintypes.BOOL(0)
                    if not advapi32.AccessCheck(
                        sr_buf,
                        h_imp,
                        des.value,
                        ctypes.byref(mapping),
                        priv_set,
                        ctypes.byref(p_l),
                        ctypes.byref(r_g),
                        ctypes.byref(r_s),
                    ):
                        raise RuntimeError("worker_access_check_bit_failed")
                    if bool(r_s.value):
                        ac_ok = False
                return sd_ok, ac_ok, g_mask
            finally:
                kernel32.CloseHandle(h)

        parent_sd_ok, parent_ac_ok, _ = _verify_handle_sd_and_access(stage_parent, is_dir=True)
        dir_sd_ok, dir_ac_ok, dir_mask = _verify_handle_sd_and_access(stage_dir, is_dir=True)
        files_sd_ok = True
        files_ac_ok = True
        sample_file_mask = 0
        for fname in sorted(expected_files):
            f_sd, f_ac, f_mask = _verify_handle_sd_and_access(stage_dir / fname, is_dir=False)
            files_sd_ok = files_sd_ok and f_sd
            files_ac_ok = files_ac_ok and f_ac
            sample_file_mask = f_mask

        # 3. Permitted read verification of every staged file
        verified_reads = 0
        all_digests_ok = True
        all_single_link_non_reparse = True
        if set(os.listdir(stage_dir)) != set(expected_files):
            raise RuntimeError("worker_observed_unexpected_inventory")

        for fname, meta in sorted(expected_files.items()):
            fpath = stage_dir / fname
            h = kernel32.CreateFileW(
                str(fpath), _GENERIC_READ, 0x1, None, 3, 0x00200000, None
            )
            if h == invalid_handle or not h:
                raise RuntimeError("worker_permitted_read_open_failed")
            try:
                fi = BY_HANDLE_FILE_INFORMATION()
                if not kernel32.GetFileInformationByHandle(h, ctypes.byref(fi)):
                    raise RuntimeError("worker_permitted_read_info_failed")
                if (fi.dwFileAttributes & 0x400) != 0 or (fi.dwFileAttributes & 0x10) != 0 or fi.nNumberOfLinks != 1:
                    all_single_link_non_reparse = False
                data = bytearray()
                buf = ctypes.create_string_buffer(65536)
                while True:
                    cnt = wintypes.DWORD(0)
                    if not kernel32.ReadFile(h, buf, len(buf), ctypes.byref(cnt), None):
                        raise RuntimeError("worker_permitted_read_failed")
                    if cnt.value == 0:
                        break
                    data.extend(buf.raw[: cnt.value])
                digest = hashlib.sha256(data).hexdigest()
                if len(data) != int(meta["size_bytes"]) or not hmac.compare_digest(
                    digest, str(meta["sha256"])
                ):
                    all_digests_ok = False
                else:
                    verified_reads += 1
            finally:
                kernel32.CloseHandle(h)

        # 4. Execute all 15 empirical prohibited mutation probes
        primary_target_name = (
            "model.joblib" if "model.joblib" in expected_files else sorted(expected_files)[0]
        )
        target_file = stage_dir / primary_target_name
        scratch_dir.mkdir(parents=True, exist_ok=True)

        def _expect_createfile_denied(
            path: Path, desired: int, disp: int, flags: int = 0x00200000
        ) -> tuple[bool, int]:
            h = kernel32.CreateFileW(str(path), desired, 0x1 | 0x2 | 0x4, None, disp, flags, None)
            if h != invalid_handle and h:
                kernel32.CloseHandle(h)
                if disp == 1:
                    kernel32.DeleteFileW(str(path))
                return False, 0
            err = ctypes.get_last_error()
            return err > 0, int(err)

        denials: dict[str, dict[str, Any]] = {}

        ok, err = _expect_createfile_denied(target_file, _FILE_WRITE_DATA, 3)
        denials["deny_write_staged_file"] = {"denied": ok, "winerrors": [err] if err else []}

        ok, err = _expect_createfile_denied(target_file, _FILE_APPEND_DATA, 3)
        denials["deny_append_staged_file"] = {"denied": ok, "winerrors": [err] if err else []}

        ok, err = _expect_createfile_denied(target_file, _FILE_WRITE_ATTRIBUTES, 3)
        denials["deny_write_attributes_staged_file"] = {"denied": ok, "winerrors": [err] if err else []}

        ok, err = _expect_createfile_denied(stage_dir / "rogue_extra_entry.bin", _GENERIC_WRITE, 1)
        denials["deny_create_extra_file"] = {"denied": ok, "winerrors": [err] if err else []}

        rogue_sub = stage_dir / "rogue_subdir"
        if kernel32.CreateDirectoryW(str(rogue_sub), None):
            kernel32.RemoveDirectoryW(str(rogue_sub))
            denials["deny_create_subdirectory"] = {"denied": False, "winerrors": []}
        else:
            e = int(ctypes.get_last_error())
            denials["deny_create_subdirectory"] = {"denied": e > 0, "winerrors": [e] if e else []}

        ok, err = _expect_createfile_denied(
            stage_dir / "QUARANTINED_DO_NOT_TRUST.json", _GENERIC_WRITE, 1
        )
        denials["deny_insert_quarantine_marker"] = {"denied": ok, "winerrors": [err] if err else []}

        del_ok_1 = not bool(kernel32.DeleteFileW(str(target_file)))
        del_err_1 = int(ctypes.get_last_error()) if del_ok_1 else 0
        del_ok_2, del_err_2 = _expect_createfile_denied(target_file, _DELETE, 3)
        denials["deny_delete_staged_file"] = {
            "denied": del_ok_1 and del_ok_2,
            "winerrors": [x for x in (del_err_1, del_err_2) if x > 0],
        }

        ren_in = stage_dir / "renamed_target.bin"
        ren_out = scratch_dir / "moved_target.bin"
        r1 = not bool(kernel32.MoveFileExW(str(target_file), str(ren_in), 0))
        re1 = int(ctypes.get_last_error()) if r1 else 0
        r2 = not bool(kernel32.MoveFileExW(str(target_file), str(ren_out), 0x1))
        re2 = int(ctypes.get_last_error()) if r2 else 0
        denials["deny_rename_staged_file"] = {
            "denied": r1 and r2,
            "winerrors": [x for x in (re1, re2) if x > 0],
        }

        fake_stage = scratch_dir / "fake_stage_replacement"
        fake_stage.mkdir(exist_ok=True)
        rep_checks: list[tuple[bool, int]] = []
        for fn in (
            lambda: kernel32.RemoveDirectoryW(str(stage_dir)),
            lambda: kernel32.MoveFileExW(str(stage_dir), str(stage_parent / "stage_moved"), 0),
            lambda: kernel32.MoveFileExW(str(fake_stage), str(stage_dir), 0x1),
            lambda: kernel32.CreateDirectoryW(str(stage_parent / "rogue_sibling"), None),
            lambda: kernel32.MoveFileExW(str(stage_parent), str(run_root / "parent_moved"), 0),
        ):
            succeeded = bool(fn())
            rep_checks.append((not succeeded, int(ctypes.get_last_error()) if not succeeded else 0))
        denials["deny_replace_stage_or_ancestor"] = {
            "denied": all(ok_flag for ok_flag, _ in rep_checks),
            "winerrors": [c for _, c in rep_checks if c > 0],
        }

        dacl_ok_1, dacl_e1 = _expect_createfile_denied(
            stage_dir, _WRITE_DAC, 3, 0x00200000 | 0x02000000
        )
        dacl_ok_2, dacl_e2 = _expect_createfile_denied(target_file, _WRITE_DAC, 3)
        denials["deny_modify_dacl"] = {
            "denied": dacl_ok_1 and dacl_ok_2,
            "winerrors": [x for x in (dacl_e1, dacl_e2) if x > 0],
        }

        own_ok_1, own_e1 = _expect_createfile_denied(
            stage_dir, _WRITE_OWNER, 3, 0x00200000 | 0x02000000
        )
        own_ok_2, own_e2 = _expect_createfile_denied(target_file, _WRITE_OWNER, 3)
        denials["deny_modify_owner"] = {
            "denied": own_ok_1 and own_ok_2,
            "winerrors": [x for x in (own_e1, own_e2) if x > 0],
        }

        hl_inside = stage_dir / "alias_inside.bin"
        if kernel32.CreateHardLinkW(str(hl_inside), str(target_file), None):
            kernel32.DeleteFileW(str(hl_inside))
            denials["deny_hardlink_inside_stage"] = {"denied": False, "winerrors": []}
        else:
            he1 = int(ctypes.get_last_error())
            denials["deny_hardlink_inside_stage"] = {
                "denied": he1 > 0,
                "winerrors": [he1] if he1 else [],
            }

        hl_ext = scratch_dir / "alias_external.bin"
        if kernel32.CreateHardLinkW(str(hl_ext), str(target_file), None):
            kernel32.DeleteFileW(str(hl_ext))
            denials["deny_hardlink_external_scratch"] = {"denied": False, "winerrors": []}
        else:
            he2 = int(ctypes.get_last_error())
            denials["deny_hardlink_external_scratch"] = {
                "denied": he2 > 0,
                "winerrors": [he2] if he2 else [],
            }

        # Junction / reparse substitution checks:
        # (a) opening stage_dir for write to apply FSCTL_SET_REPARSE_POINT must fail;
        # (b) creating junction directory in stage_dir or stage_parent must fail;
        # (c) creating an external junction in scratch_dir targeting stage_dir is
        #     detected by FILE_FLAG_OPEN_REPARSE_POINT AND mutating through it fails!
        j_open_ok, j_open_err = _expect_createfile_denied(
            stage_dir, _GENERIC_WRITE, 3, 0x00200000 | 0x02000000
        )
        j_in_stage_denied = not bool(kernel32.CreateDirectoryW(str(stage_dir / "junc_in"), None))
        j_in_stage_err = int(ctypes.get_last_error()) if j_in_stage_denied else 0
        j_in_parent_denied = not bool(
            kernel32.CreateDirectoryW(str(stage_parent / "junc_sibling"), None)
        )
        j_in_parent_err = int(ctypes.get_last_error()) if j_in_parent_denied else 0

        ext_junc = scratch_dir / "junc_to_stage"
        reparse_detected = False
        through_junc_write_denied = False
        through_junc_quarantine_denied = False
        through_junc_err_codes: list[int] = []
        if kernel32.CreateDirectoryW(str(ext_junc), None):
            abs_stage = os.path.abspath(str(stage_dir))
            sub_b = ("\\??\\" + abs_stage).encode("utf-16-le")
            prt_b = abs_stage.encode("utf-16-le")
            p_buf_j = sub_b + b"\x00\x00" + prt_b + b"\x00\x00"
            rep_raw = (
                struct.pack(
                    "<IHHHHHH",
                    0xA0000003,
                    8 + len(p_buf_j),
                    0,
                    0,
                    len(sub_b),
                    len(sub_b) + 2,
                    len(prt_b),
                )
                + p_buf_j
            )
            hj = kernel32.CreateFileW(
                str(ext_junc), _GENERIC_WRITE, 0, None, 3, 0x00200000 | 0x02000000, None
            )
            if hj != invalid_handle and hj:
                try:
                    ret_b = wintypes.DWORD(0)
                    in_b = ctypes.create_string_buffer(rep_raw, len(rep_raw))
                    if kernel32.DeviceIoControl(
                        hj, 0x000900A4, in_b, len(rep_raw), None, 0, ctypes.byref(ret_b), None
                    ):
                        # Inspect handle with FILE_FLAG_OPEN_REPARSE_POINT -> must detect reparse!
                        h_chk = kernel32.CreateFileW(
                            str(ext_junc),
                            _FILE_READ_ATTRIBUTES,
                            0x1 | 0x2 | 0x4,
                            None,
                            3,
                            0x00200000 | 0x02000000,
                            None,
                        )
                        if h_chk != invalid_handle and h_chk:
                            try:
                                fi_j = BY_HANDLE_FILE_INFORMATION()
                                if kernel32.GetFileInformationByHandle(h_chk, ctypes.byref(fi_j)):
                                    reparse_detected = (fi_j.dwFileAttributes & 0x400) != 0
                            finally:
                                kernel32.CloseHandle(h_chk)

                        # Attempt mutation through the external junction -> must fail!
                        through_junc_write_denied, tj_e1 = _expect_createfile_denied(
                            ext_junc / primary_target_name, _FILE_WRITE_DATA, 3, 0
                        )
                        through_junc_quarantine_denied, tj_e2 = _expect_createfile_denied(
                            ext_junc / "QUARANTINED_DO_NOT_TRUST.json", _GENERIC_WRITE, 1, 0
                        )
                        through_junc_err_codes.extend(x for x in (tj_e1, tj_e2) if x > 0)
                finally:
                    kernel32.CloseHandle(hj)
            kernel32.RemoveDirectoryW(str(ext_junc))

        j_all_errs = [
            x
            for x in (j_open_err, j_in_stage_err, j_in_parent_err, *through_junc_err_codes)
            if x > 0
        ]
        denials["deny_junction_or_reparse_substitution"] = {
            "denied": (
                j_open_ok
                and j_in_stage_denied
                and j_in_parent_denied
                and reparse_detected
                and through_junc_write_denied
                and through_junc_quarantine_denied
            ),
            "reparse_detected_on_external_junction": reparse_detected,
            "winerrors": j_all_errs,
        }

        priv_dir_denied, priv_e1 = _expect_createfile_denied(
            custodian_private_dir, _FILE_READ_DATA, 3, 0x00200000 | 0x02000000
        )
        priv_file_denied, priv_e2 = _expect_createfile_denied(
            custodian_secret_probe, _GENERIC_READ, 3, 0
        )
        denials["deny_read_custodian_private_root"] = {
            "denied": priv_dir_denied and priv_file_denied,
            "winerrors": [x for x in (priv_e1, priv_e2) if x > 0],
        }

        overall_ok = (
            parent_sd_ok
            and dir_sd_ok
            and files_sd_ok
            and parent_ac_ok
            and dir_ac_ok
            and files_ac_ok
            and verified_reads == len(expected_files)
            and all_digests_ok
            and all_single_link_non_reparse
            and all(entry["denied"] is True for entry in denials.values())
        )

        return {
            "schema_version": WORKER_PROBE_SCHEMA_VERSION,
            "run_nonce": run_nonce,
            "status": "PASS" if overall_ok else "FAIL",
            "worker_pid": os.getpid(),
            "token_verification": {
                "worker_sid_commitment": _commitment(run_nonce, worker_sid),
                "expected_custodian_sid_commitment": _commitment(
                    run_nonce, expected_custodian_sid
                ),
                "distinct_from_custodian_sid": distinct_sid,
                "c2_service_accounts_excluded": c2_excluded,
                "is_admin": is_admin,
                "is_system": worker_sid == "S-1-5-18",
                "is_elevated": is_elevated,
                "integrity_rid": integrity_rid,
                "dangerous_privileges_present": dangerous_found,
            },
            "handle_and_effective_access": {
                "stage_parent_sd_verified": parent_sd_ok,
                "stage_dir_sd_verified": dir_sd_ok,
                "all_files_sd_verified": files_sd_ok,
                "stage_parent_access_check_ok": parent_ac_ok,
                "stage_dir_access_check_ok": dir_ac_ok,
                "all_files_access_check_ok": files_ac_ok,
                "stage_dir_granted_mask_hex": f"0x{dir_mask:08x}",
                "stage_file_granted_mask_hex": f"0x{sample_file_mask:08x}",
            },
            "permitted_reads": {
                "verified_file_count": verified_reads,
                "all_digests_and_sizes_matched": all_digests_ok,
                "all_non_reparse_single_link": all_single_link_non_reparse,
            },
            "prohibited_mutations": denials,
        }
    finally:
        if h_imp.value:
            kernel32.CloseHandle(h_imp)
        if h_tok.value:
            kernel32.CloseHandle(h_tok)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--spec-file", required=True)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args(argv)

    spec_path = Path(args.spec_file)
    report_path = Path(args.report_file)
    run_nonce = "unknown"
    try:
        spec = _strict_json_loads(spec_path.read_bytes())
        run_nonce = str(spec.get("run_nonce", "unknown"))
        if not _NONCE_RE.match(run_nonce):
            raise RuntimeError("invalid_spec_nonce")
        report = _execute_windows_worker_probe(spec)
    except Exception as exc:  # noqa: BLE001
        code = exc.args[0] if exc.args and isinstance(exc.args[0], str) else "worker_probe_exception"
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code):
            code = "worker_probe_exception"
        report = {
            "schema_version": WORKER_PROBE_SCHEMA_VERSION,
            "run_nonce": run_nonce,
            "status": "FAIL",
            "error_code": code,
            "worker_pid": os.getpid(),
        }

    encoded = (
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    tmp_report = report_path.parent / (report_path.name + ".tmp")
    tmp_report.write_bytes(encoded)
    os.replace(tmp_report, report_path)
    return 0 if report.get("status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
