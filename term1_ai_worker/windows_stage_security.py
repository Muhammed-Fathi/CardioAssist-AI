"""Windows NTFS protected-staging security primitives and policy evaluators.

Boundary and threat-model statement:
- Trusted Computing Base (in scope as trusted): the custodian identity, the
  protected Python interpreter and reviewed repository code, the Windows NTFS
  kernel, ``NT AUTHORITY\\SYSTEM``, and ``BUILTIN\\Administrators``. This module
  makes NO claim of resistance against a malicious or compromised custodian, a
  compromised local administrator, ``SYSTEM``, or kernel compromise.
- Untrusted / restricted party (enforced boundary): a distinct non-admin Windows
  worker identity holding no DACL-bypass privileges, restricted to read-only
  access on explicitly sealed staged artifacts inside a fresh custodian-owned
  staging directory created with an explicit protected DACL (``D:PAI``).
- Historical artifact admission and operational deserialization remain CLOSED.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import time
from typing import Any, Final, Mapping, Sequence

from ai.filesystem_security import (
    ACCESS_ALLOWED_ACE_TYPE,
    ACCESS_DENIED_ACE_TYPE,
    FILE_APPEND_DATA,
    FILE_DELETE_CHILD,
    FILE_PERSISTENT_ACLS,
    FILE_READ_DATA,
    FILE_WRITE_ATTRIBUTES,
    FILE_WRITE_DATA,
    FILE_WRITE_EA,
    GENERIC_ALL_ACCESS,
    GENERIC_READ_ACCESS,
    GENERIC_WRITE_ACCESS,
    INHERIT_ONLY_ACE_FLAG,
    OWNER_SECURITY_INFORMATION,
     DACL_SECURITY_INFORMATION,
    PROTECTED_DACL_SECURITY_INFORMATION,
    ParsedWindowsAce,
    SDDL_REVISION_1,
    SE_DACL_PRESENT,
    SE_DACL_PROTECTED,
    SE_FILE_OBJECT,
    SID_BUILTIN_ADMINS,
    SID_LOCAL_SYSTEM,
    DELETE_ACCESS,
    WRITE_DAC_ACCESS,
    WRITE_OWNER_ACCESS,
    is_reparse_or_symlink,
    is_valid_artifact_basename,
    parse_windows_acl_bytes,
    parse_windows_binary_sid,
    validate_windows_sddl_dacl_string,
)

# Additional Win32 security / file / token constants (winnt.h)
GROUP_SECURITY_INFORMATION: Final[int] = 0x00000002
UNPROTECTED_DACL_SECURITY_INFORMATION: Final[int] = 0x20000000
SE_SELF_RELATIVE: Final[int] = 0x8000
ERROR_INSUFFICIENT_BUFFER: Final[int] = 122
# Hard upper bound for any security descriptor we will copy and hand to AccessCheck.
MAX_SELF_RELATIVE_SD_BYTES: Final[int] = 65536

FILE_LIST_DIRECTORY: Final[int] = 0x00000001
FILE_READ_EA: Final[int] = 0x00000008
FILE_TRAVERSE: Final[int] = 0x00000020
FILE_EXECUTE: Final[int] = 0x00000020
FILE_READ_ATTRIBUTES: Final[int] = 0x00000080
READ_CONTROL_ACCESS: Final[int] = 0x00020000
SYNCHRONIZE_ACCESS: Final[int] = 0x00100000
MAXIMUM_ALLOWED_ACCESS: Final[int] = 0x02000000
GENERIC_EXECUTE_ACCESS: Final[int] = 0x20000000

# Exact Win32 expansion of SDDL "FR" (FILE_GENERIC_READ) and "FRFX"
WORKER_ALLOWED_FILE_MASK: Final[int] = (
    FILE_READ_DATA
    | FILE_READ_EA
    | FILE_READ_ATTRIBUTES
    | READ_CONTROL_ACCESS
    | SYNCHRONIZE_ACCESS
)  # 0x00120089
WORKER_ALLOWED_DIR_MASK: Final[int] = (
    WORKER_ALLOWED_FILE_MASK | FILE_TRAVERSE
)  # 0x001200A9

FORBIDDEN_WORKER_MASK: Final[int] = (
    FILE_WRITE_DATA
    | FILE_APPEND_DATA
    | FILE_WRITE_EA
    | FILE_DELETE_CHILD
    | FILE_WRITE_ATTRIBUTES
    | DELETE_ACCESS
    | WRITE_DAC_ACCESS
    | WRITE_OWNER_ACCESS
    | GENERIC_WRITE_ACCESS
    | GENERIC_ALL_ACCESS
)

FORBIDDEN_WORKER_RIGHT_PROBES: Final[tuple[tuple[str, int], ...]] = (
    ("FILE_WRITE_DATA", FILE_WRITE_DATA),
    ("FILE_APPEND_DATA", FILE_APPEND_DATA),
    ("FILE_WRITE_EA", FILE_WRITE_EA),
    ("FILE_DELETE_CHILD", FILE_DELETE_CHILD),
    ("FILE_WRITE_ATTRIBUTES", FILE_WRITE_ATTRIBUTES),
    ("DELETE", DELETE_ACCESS),
    ("WRITE_DAC", WRITE_DAC_ACCESS),
    ("WRITE_OWNER", WRITE_OWNER_ACCESS),
)

# Broad / service / pseudo SIDs never acceptable as the restricted worker SID
# or as extra Allow ACEs on protected stage artifacts.
BROAD_AND_PSEUDO_SIDS: Final[frozenset[str]] = frozenset(
    {
        "S-1-1-0",       # Everyone
        "S-1-5-2",       # NETWORK
        "S-1-5-4",       # INTERACTIVE
        "S-1-5-6",       # SERVICE
        "S-1-5-7",       # ANONYMOUS LOGON
        "S-1-5-11",      # Authenticated Users
        "S-1-5-18",      # NT AUTHORITY\SYSTEM
        "S-1-5-19",      # NT AUTHORITY\LOCAL SERVICE
        "S-1-5-20",      # NT AUTHORITY\NETWORK SERVICE
        "S-1-5-32-544",  # BUILTIN\Administrators
        "S-1-5-32-545",  # BUILTIN\Users
        "S-1-5-32-546",  # BUILTIN\Guests
        "S-1-5-32-547",  # BUILTIN\Power Users
        "S-1-3-0",       # CREATOR OWNER
        "S-1-3-4",       # OWNER RIGHTS
    }
)

# Existing accepted C2 deployment accounts MUST NOT be altered or reused here.
RESERVED_C2_ACCOUNT_NAMES: Final[frozenset[str]] = frozenset(
    {
        "cai-backend",
        "cai-ocr",
    }
)

# Privileges that allow bypassing NTFS DACLs, taking ownership, debugging
# custodian processes, or impersonating/forging elevated tokens. None may be
# present (even disabled, since a process can call AdjustTokenPrivileges) on
# the restricted worker token.
DANGEROUS_WORKER_PRIVILEGES: Final[frozenset[str]] = frozenset(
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

MEDIUM_INTEGRITY_RID: Final[int] = 0x2000  # 8192
HIGH_INTEGRITY_RID: Final[int] = 0x3000    # 12288

SID_FORMAT_RE: Final[re.Pattern[str]] = re.compile(r"^S-1-\d+(?:-\d+){1,15}$")
# R3/F04: the DOMAIN may be a local computer name, and a Windows computer name may
# contain non-ASCII characters. The owner's host is named in non-ASCII, so requiring
# ``[A-Za-z0-9._-]`` for the domain left exactly two options: rename the machine (not
# authorised) or use ``.\worker``. Neither is necessary: the domain half is only a
# lookup scope, so any non-separator, non-control character is accepted there. The
# ACCOUNT half stays ASCII -- it must be creatable and matchable by the local SAM -- and
# the existing reserved/builtin account guards below are unchanged.
SAFE_ACCOUNT_LABEL_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:[^\\/:*?\"<>|\x00-\x1f]{1,64}\\|\.\\)?[A-Za-z0-9._-]{1,64}$"
)

# CreateFile / CreateDirectory / Token / Process constants
FILE_SHARE_READ: Final[int] = 0x00000001
FILE_SHARE_WRITE: Final[int] = 0x00000002
FILE_SHARE_DELETE: Final[int] = 0x00000004
CREATE_NEW: Final[int] = 1
OPEN_EXISTING: Final[int] = 3
FILE_ATTRIBUTE_READONLY: Final[int] = 0x00000001
FILE_ATTRIBUTE_DIRECTORY: Final[int] = 0x00000010
FILE_ATTRIBUTE_NORMAL: Final[int] = 0x00000080
FILE_ATTRIBUTE_REPARSE_POINT: Final[int] = 0x00000400
FILE_FLAG_OPEN_REPARSE_POINT: Final[int] = 0x00200000
FILE_FLAG_BACKUP_SEMANTICS: Final[int] = 0x02000000
DRIVE_FIXED: Final[int] = 3

TOKEN_DUPLICATE: Final[int] = 0x0002
TOKEN_QUERY: Final[int] = 0x0008
TOKEN_USER_INFO_CLASS: Final[int] = 1
TOKEN_GROUPS_INFO_CLASS: Final[int] = 2
TOKEN_PRIVILEGES_INFO_CLASS: Final[int] = 3
TOKEN_ELEVATION_INFO_CLASS: Final[int] = 20
TOKEN_INTEGRITY_LEVEL_INFO_CLASS: Final[int] = 25
SE_GROUP_ENABLED: Final[int] = 0x00000004
SE_GROUP_USE_FOR_DENY_ONLY: Final[int] = 0x00000010
SE_PRIVILEGE_ENABLED: Final[int] = 0x00000002
SECURITY_IDENTIFICATION_LEVEL: Final[int] = 1

LOGON32_LOGON_INTERACTIVE: Final[int] = 2
LOGON32_LOGON_NETWORK: Final[int] = 3
LOGON32_PROVIDER_DEFAULT: Final[int] = 0
LOGON_WITH_PROFILE: Final[int] = 0x00000001
CREATE_SUSPENDED: Final[int] = 0x00000004
CREATE_UNICODE_ENVIRONMENT: Final[int] = 0x00000400
CREATE_NO_WINDOW: Final[int] = 0x08000000
WAIT_OBJECT_0: Final[int] = 0x00000000
WAIT_TIMEOUT: Final[int] = 0x00000102
RESUME_THREAD_FAILED_DWORD: Final[int] = 0xFFFFFFFF
JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS: Final[int] = 1
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS: Final[int] = 9
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: Final[int] = 0x00002000

FSCTL_SET_REPARSE_POINT: Final[int] = 0x000900A4
IO_REPARSE_TAG_MOUNT_POINT: Final[int] = 0xA0000003


class ProtectedStagingError(RuntimeError):
    """Fail-closed error carrying a stable machine-readable refusal code and sanitized diagnostics."""

    def __init__(
        self,
        code: str,
        detail: str = "",
        *,
        diagnostics: Mapping[str, Any] | None = None,
        winerrors: Sequence[int] = (),
    ) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail or code
        self.winerrors: tuple[int, ...] = tuple(
            int(w)
            for w in winerrors
            if type(w) is int and -0x80000000 <= w <= 0xFFFFFFFF
        )[:32]
        self.diagnostics: dict[str, Any] = dict(diagnostics) if diagnostics else {}


@dataclass(frozen=True, slots=True)
class TokenIdentitySnapshot:
    """Actual process or logon token security identity, groups, and privileges."""

    user_sid: str
    account_name_local_only: str
    group_sids: tuple[str, ...]
    enabled_group_sids: tuple[str, ...]
    integrity_rid: int
    is_elevated: bool
    is_admin: bool
    is_system: bool
    privileges: tuple[tuple[str, bool], ...]

    @property
    def privilege_names(self) -> frozenset[str]:
        return frozenset(name for name, _enabled in self.privileges)

    @property
    def dangerous_privileges(self) -> tuple[str, ...]:
        return tuple(
            sorted(self.privilege_names & DANGEROUS_WORKER_PRIVILEGES)
        )


@dataclass(frozen=True, slots=True)
class HandleSecuritySnapshot:
    """Security descriptor attributes read directly from an open Win32 HANDLE."""

    owner_sid: str
    group_sid: str
    dacl_present: bool
    dacl_protected: bool
    dacl_is_null: bool
    aces: tuple[ParsedWindowsAce, ...]
    self_relative_sd: bytes


@dataclass(frozen=True, slots=True)
class HandleFileIdentity:
    """Immutable kernel file identity from ``GetFileInformationByHandle``."""

    attributes: int
    volume_serial: int
    size_bytes: int
    link_count: int
    file_index_high: int
    file_index_low: int

    @property
    def is_directory(self) -> bool:
        return (self.attributes & FILE_ATTRIBUTE_DIRECTORY) != 0

    @property
    def is_reparse_point(self) -> bool:
        return (self.attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0

    @property
    def file_id_tuple(self) -> tuple[int, int, int]:
        return (self.volume_serial, self.file_index_high, self.file_index_low)


@dataclass(frozen=True, slots=True)
class EffectiveAccessCheckResult:
    """Outcome of Win32 ``AccessCheck`` against an actual worker token."""

    ok: bool
    granted_mask: int
    denied_rights_verified: tuple[str, ...]
    detail: str = ""


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    """Pure-Python fail-closed policy evaluation outcome."""

    ok: bool
    code: str | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ProcessContainmentResult:
    """Verified Job Object containment, process identity, and cleanup outcome."""

    exit_code: int
    worker_pid: int
    worker_creation_filetime: int
    created_suspended: bool
    job_bound_before_resume: bool
    job_kill_on_close_configured: bool
    descendants_terminated_verified: bool
    total_job_processes_observed: int
    active_job_processes_remaining: int


# --------------------------------------------------------------------------- #
# SDDL Builders & Pure-Python Policy Evaluators (Cross-Platform Testable)
# --------------------------------------------------------------------------- #


def validate_principal_sid(sid: str, *, allow_system_or_admin: bool = False) -> str:
    """Validate canonical SID syntax and reject broad/pseudo SIDs."""
    if not isinstance(sid, str) or not SID_FORMAT_RE.match(sid):
        raise ProtectedStagingError(
            "invalid_sid_syntax", f"Malformed Windows SID string: {sid!r}"
        )
    if sid in BROAD_AND_PSEUDO_SIDS:
        if allow_system_or_admin and sid in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS):
            return sid
        raise ProtectedStagingError(
            "disallowed_broad_or_service_sid",
            f"Broad, service, or pseudo SID is not permitted here: {sid}",
        )
    return sid


def split_windows_account_spec(account_spec: str) -> tuple[str, str]:
    """Split ``'user'`` or ``'DOMAIN\\user'`` into ``(domain, username)``."""
    if not isinstance(account_spec, str) or not SAFE_ACCOUNT_LABEL_RE.match(
        account_spec.strip()
    ):
        raise ProtectedStagingError(
            "invalid_worker_account_spec",
            "Worker account specification contains invalid or empty characters.",
        )
    cleaned = account_spec.strip()
    if "\\" in cleaned:
        domain, username = cleaned.split("\\", 1)
    else:
        domain, username = ".", cleaned
    if username.casefold() in RESERVED_C2_ACCOUNT_NAMES:
        raise ProtectedStagingError(
            "reserved_c2_account_prohibited",
            "Existing C2 deployment service accounts (cai-backend, cai-ocr) "
            "must not be used or modified.",
        )
    if username.casefold() in {"administrator", "system", "localservice", "networkservice", "guest"}:
        raise ProtectedStagingError(
            "disallowed_builtin_worker_account",
            "Built-in privileged, service, or guest accounts are prohibited for the restricted worker.",
        )
    return domain, username


def build_custodian_only_sddl(custodian_sid: str, *, inherit_children: bool) -> str:
    """Explicit protected DACL (``D:PAI``) granting access solely to custodian, SYSTEM, and Admins."""
    validate_principal_sid(custodian_sid, allow_system_or_admin=True)
    inh = "OICI" if inherit_children else ""
    aces = [f"(A;{inh};FA;;;SY)", f"(A;{inh};FA;;;BA)"]
    if custodian_sid not in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS):
        aces.insert(0, f"(A;{inh};FA;;;{custodian_sid})")
    sddl = "D:PAI" + "".join(aces)
    validate_windows_sddl_dacl_string(sddl)
    return sddl


def build_sealed_stage_directory_sddl(custodian_sid: str, worker_sid: str) -> str:
    """Explicit protected DACL (``D:PAI``) for ``stage_parent`` and ``stage_dir``.

    Custodian, ``SYSTEM``, and ``Administrators`` hold ``FA``; ``worker_sid``
    holds non-inheriting ``FRFX`` (``0x001200A9``: list/traverse/read-attrs/
    read-EA/read-control/synchronize, ZERO write/create/delete/DAC/owner bits).
    """
    validate_principal_sid(custodian_sid, allow_system_or_admin=True)
    validate_principal_sid(worker_sid, allow_system_or_admin=False)
    if custodian_sid == worker_sid:
        raise ProtectedStagingError(
            "identical_custodian_and_worker_sid",
            "Custodian and worker SIDs must be distinct.",
        )
    aces = ["(A;;FA;;;SY)", "(A;;FA;;;BA)"]
    if custodian_sid not in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS):
        aces.insert(0, f"(A;;FA;;;{custodian_sid})")
    aces.append(f"(A;;FRFX;;;{worker_sid})")
    sddl = "D:PAI" + "".join(aces)
    validate_windows_sddl_dacl_string(sddl)
    return sddl


def build_sealed_stage_file_sddl(custodian_sid: str, worker_sid: str) -> str:
    """Explicit protected DACL (``D:PAI``) for a sealed file inside ``stage_dir``.

    ``worker_sid`` holds ``FR`` (``0x00120089``: read-data/read-EA/read-attrs/
    read-control/synchronize, ZERO write/append/write-attrs/delete/DAC/owner).
    """
    validate_principal_sid(custodian_sid, allow_system_or_admin=True)
    validate_principal_sid(worker_sid, allow_system_or_admin=False)
    if custodian_sid == worker_sid:
        raise ProtectedStagingError(
            "identical_custodian_and_worker_sid",
            "Custodian and worker SIDs must be distinct.",
        )
    aces = ["(A;;FA;;;SY)", "(A;;FA;;;BA)"]
    if custodian_sid not in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS):
        aces.insert(0, f"(A;;FA;;;{custodian_sid})")
    aces.append(f"(A;;FR;;;{worker_sid})")
    sddl = "D:PAI" + "".join(aces)
    validate_windows_sddl_dacl_string(sddl)
    return sddl


def build_worker_io_directory_sddl(custodian_sid: str, worker_sid: str) -> str:
    """Protected DACL for the isolated ``worker_io`` scratch/report directory ONLY.

    Grants ``worker_sid`` read/write/execute/delete on ``worker_io`` (never on
    ``stage_parent`` or ``stage_dir``) without ``WD`` or ``WO``.
    """
    validate_principal_sid(custodian_sid, allow_system_or_admin=True)
    validate_principal_sid(worker_sid, allow_system_or_admin=False)
    if custodian_sid == worker_sid:
        raise ProtectedStagingError(
            "identical_custodian_and_worker_sid",
            "Custodian and worker SIDs must be distinct.",
        )
    aces = ["(A;OICI;FA;;;SY)", "(A;OICI;FA;;;BA)"]
    if custodian_sid not in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS):
        aces.insert(0, f"(A;OICI;FA;;;{custodian_sid})")
    aces.append(f"(A;OICI;FRFWFXSD;;;{worker_sid})")
    sddl = "D:PAI" + "".join(aces)
    validate_windows_sddl_dacl_string(sddl)
    return sddl


def evaluate_custodian_and_worker_tokens(
    custodian: TokenIdentitySnapshot,
    worker: TokenIdentitySnapshot,
) -> PolicyDecision:
    """Verify distinct identities, C2 account non-interference, and worker least privilege."""
    if not SID_FORMAT_RE.match(custodian.user_sid) or not SID_FORMAT_RE.match(
        worker.user_sid
    ):
        return PolicyDecision(False, "invalid_token_sid", "Malformed token user SID.")

    custodian_leaf = custodian.account_name_local_only.rsplit("\\", 1)[-1].casefold()
    worker_leaf = worker.account_name_local_only.rsplit("\\", 1)[-1].casefold()
    if (
        custodian_leaf in RESERVED_C2_ACCOUNT_NAMES
        or worker_leaf in RESERVED_C2_ACCOUNT_NAMES
    ):
        return PolicyDecision(
            False,
            "reserved_c2_account_prohibited",
            "C2 deployment service accounts (cai-backend, cai-ocr) must not be used.",
        )

    if custodian.user_sid == worker.user_sid:
        return PolicyDecision(
            False,
            "identical_custodian_and_worker_sid",
            "Custodian and worker tokens share the same user SID.",
        )
    if custodian_leaf and worker_leaf and custodian_leaf == worker_leaf:
        return PolicyDecision(
            False,
            "identical_custodian_and_worker_account",
            "Custodian and worker account names must be distinct.",
        )

    if worker.user_sid in BROAD_AND_PSEUDO_SIDS:
        return PolicyDecision(
            False,
            "worker_broad_or_service_sid",
            "Worker token user SID is a broad, service, or admin SID.",
        )
    if worker.is_system or worker.user_sid == SID_LOCAL_SYSTEM:
        return PolicyDecision(
            False, "worker_is_system", "Worker token must not run as SYSTEM."
        )
    if worker.is_admin or SID_BUILTIN_ADMINS in worker.enabled_group_sids:
        return PolicyDecision(
            False,
            "worker_is_administrator",
            "Worker token holds enabled BUILTIN\\Administrators membership.",
        )
    if worker.is_elevated:
        return PolicyDecision(
            False,
            "worker_token_elevated",
            "Worker token is UAC-elevated; restricted non-admin token required.",
        )
    if worker.integrity_rid >= HIGH_INTEGRITY_RID:
        return PolicyDecision(
            False,
            "worker_high_or_system_integrity",
            f"Worker token integrity RID 0x{worker.integrity_rid:04x} >= High (0x3000).",
        )
    if worker.dangerous_privileges:
        return PolicyDecision(
            False,
            "worker_holds_dangerous_privileges",
            "Worker token carries DACL-bypass or elevation privileges: "
            + ", ".join(worker.dangerous_privileges),
        )
    return PolicyDecision(True)


def evaluate_stage_handle_dacl_policy(
    snapshot: HandleSecuritySnapshot,
    *,
    custodian_sid: str,
    worker_sid: str,
    is_directory: bool,
    allow_worker_read: bool,
) -> PolicyDecision:
    """Evaluate a handle-bound security descriptor against the protected-stage policy."""
    trusted_owners = {custodian_sid, SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS}
    if snapshot.owner_sid not in trusted_owners or snapshot.owner_sid == worker_sid:
        return PolicyDecision(
            False,
            "untrusted_stage_owner",
            f"Handle owner SID is not in trusted custodian/admin set.",
        )
    if not snapshot.dacl_present or snapshot.dacl_is_null:
        return PolicyDecision(
            False,
            "null_or_missing_stage_dacl",
            "Handle security descriptor lacks a non-null DACL.",
        )
    if not snapshot.dacl_protected:
        return PolicyDecision(
            False,
            "unprotected_stage_dacl_inheritance",
            "Handle security descriptor lacks SE_DACL_PROTECTED.",
        )

    allowed_full_sids = {custodian_sid, SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS}
    permitted_worker_mask = (
        WORKER_ALLOWED_DIR_MASK if is_directory else WORKER_ALLOWED_FILE_MASK
    )
    required_worker_bits = (
        (FILE_LIST_DIRECTORY | FILE_TRAVERSE) if is_directory else FILE_READ_DATA
    )

    custodian_granted_read = False
    worker_granted_bits = 0
    worker_denied_bits = 0

    for ace in snapshot.aces:
        if ace.ace_type not in (ACCESS_ALLOWED_ACE_TYPE, ACCESS_DENIED_ACE_TYPE):
            return PolicyDecision(
                False,
                "unsupported_stage_ace_type",
                f"Unsupported Win32 ACE type 0x{ace.ace_type:02x}.",
            )
        if ace.access_mask == 0:
            continue
        is_inherit_only = (ace.ace_flags & INHERIT_ONLY_ACE_FLAG) != 0

        if ace.ace_type == ACCESS_DENIED_ACE_TYPE:
            if not is_inherit_only and ace.sid == worker_sid:
                worker_denied_bits |= ace.access_mask
            continue

        # ACCESS_ALLOWED_ACE_TYPE
        if ace.sid in allowed_full_sids:
            if not is_inherit_only and ace.sid == custodian_sid:
                if (
                    ace.access_mask
                    & (FILE_READ_DATA | GENERIC_READ_ACCESS | GENERIC_ALL_ACCESS)
                ) != 0:
                    custodian_granted_read = True
            continue

        if allow_worker_read and ace.sid == worker_sid:
            if (ace.access_mask & FORBIDDEN_WORKER_MASK) != 0:
                return PolicyDecision(
                    False,
                    "worker_holds_forbidden_stage_mask",
                    f"Worker ACE carries forbidden mutation mask 0x{ace.access_mask:08x}.",
                )
            if (ace.access_mask & ~permitted_worker_mask) != 0:
                return PolicyDecision(
                    False,
                    "worker_holds_excess_stage_mask",
                    f"Worker ACE mask 0x{ace.access_mask:08x} exceeds permitted read mask.",
                )
            if not is_inherit_only:
                worker_granted_bits |= ace.access_mask & ~worker_denied_bits
            continue

        return PolicyDecision(
            False,
            "unauthorized_stage_principal",
            f"Unauthorized principal holds positive ACE mask 0x{ace.access_mask:08x}.",
        )

    if custodian_sid not in (SID_LOCAL_SYSTEM, SID_BUILTIN_ADMINS) and not custodian_granted_read:
        return PolicyDecision(
            False,
            "custodian_missing_stage_access",
            "Custodian lacks direct access in stage DACL.",
        )

    if allow_worker_read:
        if (worker_granted_bits & required_worker_bits) != required_worker_bits:
            return PolicyDecision(
                False,
                "worker_missing_required_read_bits",
                "Sealed stage DACL does not grant required read/traverse bits to worker.",
            )
    elif worker_granted_bits != 0:
        return PolicyDecision(
            False,
            "worker_unexpected_preseal_access",
            "Custodian-only pre-seal DACL unexpectedly grants access to worker.",
        )

    return PolicyDecision(True)


def evaluate_effective_worker_mask(
    granted_mask: int, *, is_directory: bool
) -> PolicyDecision:
    """Validate the ``AccessCheck(MAXIMUM_ALLOWED)`` mask for the actual worker token."""
    if (granted_mask & FORBIDDEN_WORKER_MASK) != 0:
        return PolicyDecision(
            False,
            "effective_access_grants_mutation",
            f"Kernel AccessCheck granted forbidden mutation bits: 0x{granted_mask:08x}.",
        )
    permitted = WORKER_ALLOWED_DIR_MASK if is_directory else WORKER_ALLOWED_FILE_MASK
    if (granted_mask & ~permitted) != 0:
        return PolicyDecision(
            False,
            "effective_access_exceeds_readonly_policy",
            f"Kernel AccessCheck mask 0x{granted_mask:08x} exceeds 0x{permitted:08x}.",
        )
    required = (FILE_LIST_DIRECTORY | FILE_TRAVERSE) if is_directory else FILE_READ_DATA
    if (granted_mask & required) != required:
        return PolicyDecision(
            False,
            "effective_access_lacks_read",
            f"Kernel AccessCheck mask 0x{granted_mask:08x} lacks required read bits.",
        )
    return PolicyDecision(True)


_DRIVE_PATH_LEAK_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:[A-Za-z]:\\|\\\\[A-Za-z0-9_.-]+\\|/(?:home|tmp|var|etc|Users)/)"
)
_DOMAIN_SID_LEAK_RE: Final[re.Pattern[str]] = re.compile(r"S-1-5-21-\d+")


def assert_sanitized_report(
    report: Mapping[str, Any],
    *,
    forbidden_literals: Sequence[str] = (),
) -> None:
    """Fail closed if a report contains paths, domain SIDs, usernames, hostnames, or secrets."""
    serialized = json.dumps(report, sort_keys=True, ensure_ascii=True, allow_nan=False)
    if _DRIVE_PATH_LEAK_RE.search(serialized):
        raise ProtectedStagingError(
            "unsanitized_report_path_leak",
            "Report contains a local filesystem or UNC path.",
        )
    if _DOMAIN_SID_LEAK_RE.search(serialized):
        raise ProtectedStagingError(
            "unsanitized_report_sid_leak",
            "Report contains a machine-identifying domain SID.",
        )
    lowered_forbidden = [
        lit.strip()
        for lit in forbidden_literals
        if isinstance(lit, str) and len(lit.strip()) >= 3
    ]
    for secret in lowered_forbidden:
        if secret.casefold() in serialized.casefold():
            raise ProtectedStagingError(
                "unsanitized_report_identity_or_secret_leak",
                "Report contains a forbidden local identity, hostname, or secret token.",
            )


def commitment_hex(run_nonce: str, value: str) -> str:
    """Compute a run-scoped non-reversible HMAC-SHA256 commitment for audit correlation."""
    return hmac.new(
        run_nonce.encode("ascii"), value.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:24]


# --------------------------------------------------------------------------- #
# Native Win32 Bindings & Operations (Loaded Lazily Only When os.name == 'nt')
# --------------------------------------------------------------------------- #

_STAGE_WIN32_CACHE: dict[str, Any] | None = None


def require_windows_nt() -> None:
    if os.name != "nt":
        raise ProtectedStagingError(
            "windows_required",
            "Native Windows NTFS runtime (os.name == 'nt') is required.",
        )


def _win32() -> dict[str, Any]:
    require_windows_nt()
    global _STAGE_WIN32_CACHE
    if _STAGE_WIN32_CACHE is not None:
        return _STAGE_WIN32_CACHE

    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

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
        _fields_ = [
            ("Sid", ctypes.c_void_p),
            ("Attributes", wintypes.DWORD),
        ]

    class TOKEN_USER(ctypes.Structure):
        _fields_ = [("User", SID_AND_ATTRIBUTES)]

    class TOKEN_GROUPS_HEADER(ctypes.Structure):
        _fields_ = [
            ("GroupCount", wintypes.DWORD),
            ("FirstGroup", SID_AND_ATTRIBUTES),
        ]

    class TOKEN_MANDATORY_LABEL(ctypes.Structure):
        _fields_ = [("Label", SID_AND_ATTRIBUTES)]

    class TOKEN_ELEVATION(ctypes.Structure):
        _fields_ = [("TokenIsElevated", wintypes.DWORD)]

    class LUID(ctypes.Structure):
        _fields_ = [
            ("LowPart", wintypes.DWORD),
            ("HighPart", wintypes.LONG),
        ]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("Luid", LUID),
            ("Attributes", wintypes.DWORD),
        ]

    class TOKEN_PRIVILEGES_HEADER(ctypes.Structure):
        _fields_ = [
            ("PrivilegeCount", wintypes.DWORD),
            ("FirstPrivilege", LUID_AND_ATTRIBUTES),
        ]

    class GENERIC_MAPPING(ctypes.Structure):
        _fields_ = [
            ("GenericRead", wintypes.DWORD),
            ("GenericWrite", wintypes.DWORD),
            ("GenericExecute", wintypes.DWORD),
            ("GenericAll", wintypes.DWORD),
        ]

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR),
            ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD),
            ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD),
            ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD),
            ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD),
            ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.c_void_p),
            ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE),
            ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD),
            ("dwThreadId", wintypes.DWORD),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_int64),
            ("TotalKernelTime", ctypes.c_int64),
            ("ThisPeriodTotalUserTime", ctypes.c_int64),
            ("ThisPeriodTotalKernelTime", ctypes.c_int64),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    # kernel32 prototypes
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    kernel32.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    kernel32.GetVolumeInformationW.restype = wintypes.BOOL
    kernel32.GetLongPathNameW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    kernel32.GetLongPathNameW.restype = wintypes.DWORD

    kernel32.CreateDirectoryW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(SECURITY_ATTRIBUTES),
    ]
    kernel32.CreateDirectoryW.restype = wintypes.BOOL
    kernel32.RemoveDirectoryW.argtypes = [wintypes.LPCWSTR]
    kernel32.RemoveDirectoryW.restype = wintypes.BOOL

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(SECURITY_ATTRIBUTES),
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
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.WriteFile.restype = wintypes.BOOL
    kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    kernel32.FlushFileBuffers.restype = wintypes.BOOL
    kernel32.SetFilePointerEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int64,
        ctypes.POINTER(ctypes.c_int64),
        wintypes.DWORD,
    ]
    kernel32.SetFilePointerEx.restype = wintypes.BOOL
    kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
    ]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL
    kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetFileAttributesW.restype = wintypes.DWORD
    kernel32.DeleteFileW.argtypes = [wintypes.LPCWSTR]
    kernel32.DeleteFileW.restype = wintypes.BOOL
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

    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.SetInformationJobObject.restype = wintypes.BOOL
    kernel32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryInformationJobObject.restype = wintypes.BOOL
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateJobObject.restype = wintypes.BOOL
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.ResumeThread.restype = wintypes.DWORD
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL

    # advapi32 prototypes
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
    advapi32.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.WORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetSecurityDescriptorControl.restype = wintypes.BOOL
    advapi32.GetSecurityDescriptorLength.argtypes = [ctypes.c_void_p]
    advapi32.GetSecurityDescriptorLength.restype = wintypes.DWORD
    advapi32.IsValidSecurityDescriptor.argtypes = [ctypes.c_void_p]
    advapi32.IsValidSecurityDescriptor.restype = wintypes.BOOL
    advapi32.MakeSelfRelativeSD.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.MakeSelfRelativeSD.restype = wintypes.BOOL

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

    advapi32.LogonUserW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.LogonUserW.restype = wintypes.BOOL
    advapi32.CreateProcessWithLogonW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.POINTER(STARTUPINFOW),
        ctypes.POINTER(PROCESS_INFORMATION),
    ]
    advapi32.CreateProcessWithLogonW.restype = wintypes.BOOL
    # V13-R4/F01: the N3 control's CREATE_SUSPENDED child. Without these declarations
    # ctypes would guess every argument and the return type, which is how a real defect
    # hides behind a plausible-looking call.
    kernel32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR,          # lpApplicationName
        wintypes.LPWSTR,           # lpCommandLine (mutable buffer)
        ctypes.c_void_p,           # lpProcessAttributes
        ctypes.c_void_p,           # lpThreadAttributes
        wintypes.BOOL,             # bInheritHandles
        wintypes.DWORD,            # dwCreationFlags
        ctypes.c_void_p,           # lpEnvironment
        wintypes.LPCWSTR,          # lpCurrentDirectory
        ctypes.POINTER(STARTUPINFOW),
        ctypes.POINTER(PROCESS_INFORMATION),
    ]
    kernel32.CreateProcessW.restype = wintypes.BOOL

    _STAGE_WIN32_CACHE = {
        "wintypes": wintypes,
        "kernel32": kernel32,
        "advapi32": advapi32,
        "SECURITY_ATTRIBUTES": SECURITY_ATTRIBUTES,
        "BY_HANDLE_FILE_INFORMATION": BY_HANDLE_FILE_INFORMATION,
        "SID_AND_ATTRIBUTES": SID_AND_ATTRIBUTES,
        "TOKEN_USER": TOKEN_USER,
        "TOKEN_GROUPS_HEADER": TOKEN_GROUPS_HEADER,
        "TOKEN_MANDATORY_LABEL": TOKEN_MANDATORY_LABEL,
        "TOKEN_ELEVATION": TOKEN_ELEVATION,
        "LUID": LUID,
        "LUID_AND_ATTRIBUTES": LUID_AND_ATTRIBUTES,
        "TOKEN_PRIVILEGES_HEADER": TOKEN_PRIVILEGES_HEADER,
        "GENERIC_MAPPING": GENERIC_MAPPING,
        "STARTUPINFOW": STARTUPINFOW,
        "PROCESS_INFORMATION": PROCESS_INFORMATION,
        "JOBOBJECT_EXTENDED_LIMIT_INFORMATION": JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        "JOBOBJECT_BASIC_ACCOUNTING_INFORMATION": JOBOBJECT_BASIC_ACCOUNTING_INFORMATION,
        "INVALID_HANDLE_VALUE": wintypes.HANDLE(-1).value,
    }
    return _STAGE_WIN32_CACHE


def _self_relative_sd_bytes(
    advapi32: Any,
    wintypes: Any,
    sd_ptr: Any,
    control: int,
    *,
    max_bytes: int = MAX_SELF_RELATIVE_SD_BYTES,
) -> bytes:
    """Return validated self-relative security descriptor bytes for ``sd_ptr``.

    ``sd_ptr`` must come from ``GetSecurityInfo`` (or equivalent) and remain valid
    until this function returns; the caller must ``LocalFree`` it afterwards. The
    returned bytes are copied into freshly allocated Python-owned storage and stay
    valid after the source pointer is freed, so subsequent ``AccessCheck`` calls
    never reference freed memory.

    Fails closed with ``ProtectedStagingError`` on any empty, oversized, truncated,
    incorrectly formatted, or inconsistently converted descriptor. No unconditional
    fallback is applied: an already self-relative descriptor is copied as-is after
    validation, an absolute descriptor goes through the documented two-step
    ``MakeSelfRelativeSD`` conversion, and the source format decision is made from
    the actual ``SE_SELF_RELATIVE`` control flag.
    """

    def _bind() -> None:
        # Idempotent argtype binding so the helper is self-sufficient on any input.
        def _set(name, argtypes, restype):
            func = getattr(advapi32, name)
            target = getattr(func, "__func__", func)
            target.argtypes = argtypes
            target.restype = restype

        _set("GetSecurityDescriptorLength", [ctypes.c_void_p], wintypes.DWORD)
        _set(
            "GetSecurityDescriptorControl",
            [
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.WORD),
                ctypes.POINTER(wintypes.DWORD),
            ],
            wintypes.BOOL,
        )
        _set(
            "GetSecurityDescriptorDacl",
            [
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.BOOL),
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(wintypes.BOOL),
            ],
            wintypes.BOOL,
        )
        _set("IsValidSecurityDescriptor", [ctypes.c_void_p], wintypes.BOOL)
        _set(
            "MakeSelfRelativeSD",
            [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.DWORD),
            ],
            wintypes.BOOL,
        )

    _bind()
    control_value = int(control) & 0xFFFF
    if (control_value & SE_SELF_RELATIVE) != 0:
        sd_len = int(advapi32.GetSecurityDescriptorLength(sd_ptr))
        if sd_len <= 0 or sd_len > max_bytes:
            raise ProtectedStagingError(
                "sd_self_relative_validation_failed",
                f"Self-relative security descriptor length invalid (len={sd_len}).",
            )
        _val = getattr(sd_ptr, "value", None)
        if _val is not None:
            raw_ptr = int(_val)
        elif isinstance(sd_ptr, int):
            raw_ptr = sd_ptr
        else:
            raw_ptr = ctypes.addressof(sd_ptr)
        raw = ctypes.string_at(raw_ptr, sd_len)
        if len(raw) != sd_len:
            raise ProtectedStagingError(
                "sd_self_relative_validation_failed",
                "Truncated read of self-relative security descriptor bytes.",
            )
    else:
        # Documented two-step conversion for an absolute-format descriptor.
        size_probe = wintypes.DWORD(0)
        advapi32.MakeSelfRelativeSD(sd_ptr, None, ctypes.byref(size_probe))
        size_err = _last_winerror()
        # The sizing call MUST fail with ERROR_INSUFFICIENT_BUFFER; any other result
        # (including ERROR_BAD_DESCRIPTOR_FORMAT 1361) means the descriptor was not
        # absolute or could not be sized, so fail closed instead of trusting it.
        if size_err != ERROR_INSUFFICIENT_BUFFER or size_probe.value == 0:
            raise ProtectedStagingError(
                "sd_conversion_size_unexpected",
                f"MakeSelfRelativeSD sizing call returned unexpected winerr={size_err}.",
                winerrors=(size_err,),
            )
        sr_len = int(size_probe.value)
        if sr_len > max_bytes:
            raise ProtectedStagingError(
                "sd_self_relative_validation_failed",
                f"Converted security descriptor length exceeds bound (len={sr_len}).",
            )
        sr_buf = ctypes.create_string_buffer(sr_len)
        sr_size = wintypes.DWORD(sr_len)
        if not advapi32.MakeSelfRelativeSD(sd_ptr, sr_buf, ctypes.byref(sr_size)):
            err = _last_winerror()
            raise ProtectedStagingError(
                "self_relative_sd_failed",
                f"MakeSelfRelativeSD failed (winerr={err}).",
                winerrors=(err,),
            )
        written = int(sr_size.value)
        if written <= 0 or written > sr_len:
            raise ProtectedStagingError(
                "sd_self_relative_validation_failed",
                "MakeSelfRelativeSD wrote an inconsistent byte count.",
            )
        raw = sr_buf.raw[:written]

    if not raw:
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Security descriptor bytes were empty.",
        )

    # Validate the exact bytes that will be handed to AccessCheck.
    buf = ctypes.create_string_buffer(raw, len(raw))
    if not advapi32.IsValidSecurityDescriptor(buf):
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Copied security descriptor failed IsValidSecurityDescriptor.",
        )
    check_ctrl = wintypes.WORD(0)
    check_rev = wintypes.DWORD(0)
    if not advapi32.GetSecurityDescriptorControl(
        buf, ctypes.byref(check_ctrl), ctypes.byref(check_rev)
    ):
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Copied security descriptor failed control query.",
        )
    check_value = int(check_ctrl.value)
    if (check_value & SE_SELF_RELATIVE) == 0 or (check_value & SE_DACL_PRESENT) == 0:
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Copied security descriptor lost self-relative or DACL-present flags.",
        )
    dacl_present = wintypes.BOOL(0)
    dacl_ptr = ctypes.c_void_p()
    dacl_defaulted = wintypes.BOOL(0)
    if not advapi32.GetSecurityDescriptorDacl(
        buf,
        ctypes.byref(dacl_present),
        ctypes.byref(dacl_ptr),
        ctypes.byref(dacl_defaulted),
    ):
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Copied security descriptor failed DACL query.",
        )
    if not dacl_present.value or not dacl_ptr.value:
        raise ProtectedStagingError(
            "sd_self_relative_validation_failed",
            "Security descriptor carries a missing or null DACL.",
        )
    return raw


def _sid_ptr_to_string(advapi32: Any, sid_ptr: int | None) -> str:
    if not sid_ptr or not advapi32.IsValidSid(ctypes.c_void_p(sid_ptr)):
        raise ProtectedStagingError("invalid_win32_sid", "Invalid Win32 PSID pointer.")
    sid_len = int(advapi32.GetLengthSid(ctypes.c_void_p(sid_ptr)))
    if sid_len < 8 or sid_len > 128:
        raise ProtectedStagingError(
            "invalid_win32_sid", f"Unexpected Win32 SID byte length: {sid_len}"
        )
    return parse_windows_binary_sid(ctypes.string_at(sid_ptr, sid_len))


def _query_token_buffer(token_handle: Any, info_class: int) -> ctypes.Array[ctypes.c_char]:
    api = _win32()
    wintypes = api["wintypes"]
    advapi32 = api["advapi32"]
    needed = wintypes.DWORD(0)
    advapi32.GetTokenInformation(token_handle, info_class, None, 0, ctypes.byref(needed))
    if needed.value == 0:
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "token_inspection_failed",
            f"GetTokenInformation({info_class}) sizing failed (winerr={err}).",
        )
    buf = ctypes.create_string_buffer(needed.value)
    if not advapi32.GetTokenInformation(
        token_handle, info_class, buf, needed.value, ctypes.byref(needed)
    ):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "token_inspection_failed",
            f"GetTokenInformation({info_class}) failed (winerr={err}).",
        )
    return buf


def _lookup_account_name_local(advapi32: Any, wintypes: Any, sid_ptr: int) -> str:
    name_len = wintypes.DWORD(256)
    dom_len = wintypes.DWORD(256)
    name_buf = ctypes.create_unicode_buffer(name_len.value)
    dom_buf = ctypes.create_unicode_buffer(dom_len.value)
    sid_use = ctypes.c_int(0)
    if advapi32.LookupAccountSidW(
        None,
        ctypes.c_void_p(sid_ptr),
        name_buf,
        ctypes.byref(name_len),
        dom_buf,
        ctypes.byref(dom_len),
        ctypes.byref(sid_use),
    ):
        return f"{dom_buf.value}\\{name_buf.value}" if dom_buf.value else name_buf.value
    return ""


def inspect_token_handle(token_handle: Any) -> TokenIdentitySnapshot:
    """Inspect user SID, enabled groups, integrity RID, elevation, and privileges of ``token_handle``."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    user_buf = _query_token_buffer(token_handle, TOKEN_USER_INFO_CLASS)
    tu = api["TOKEN_USER"].from_buffer(user_buf)
    user_sid = _sid_ptr_to_string(advapi32, tu.User.Sid)
    account_name = _lookup_account_name_local(advapi32, wintypes, tu.User.Sid)

    groups_buf = _query_token_buffer(token_handle, TOKEN_GROUPS_INFO_CLASS)
    tg_hdr = api["TOKEN_GROUPS_HEADER"].from_buffer(groups_buf)
    group_count = int(tg_hdr.GroupCount)
    group_base = ctypes.addressof(groups_buf) + api["TOKEN_GROUPS_HEADER"].FirstGroup.offset
    group_stride = ctypes.sizeof(api["SID_AND_ATTRIBUTES"])
    all_groups: list[str] = []
    enabled_groups: list[str] = []
    for idx in range(group_count):
        entry = api["SID_AND_ATTRIBUTES"].from_address(group_base + idx * group_stride)
        gsid = _sid_ptr_to_string(advapi32, entry.Sid)
        all_groups.append(gsid)
        attrs = int(entry.Attributes)
        if (attrs & SE_GROUP_ENABLED) != 0 and (attrs & SE_GROUP_USE_FOR_DENY_ONLY) == 0:
            enabled_groups.append(gsid)

    il_buf = _query_token_buffer(token_handle, TOKEN_INTEGRITY_LEVEL_INFO_CLASS)
    tml = api["TOKEN_MANDATORY_LABEL"].from_buffer(il_buf)
    il_sid = _sid_ptr_to_string(advapi32, tml.Label.Sid)
    try:
        integrity_rid = int(il_sid.rsplit("-", 1)[-1])
    except ValueError as exc:
        raise ProtectedStagingError(
            "token_inspection_failed", "Malformed token integrity level SID."
        ) from exc

    elev_buf = _query_token_buffer(token_handle, TOKEN_ELEVATION_INFO_CLASS)
    is_elevated = bool(api["TOKEN_ELEVATION"].from_buffer(elev_buf).TokenIsElevated)

    priv_buf = _query_token_buffer(token_handle, TOKEN_PRIVILEGES_INFO_CLASS)
    tp_hdr = api["TOKEN_PRIVILEGES_HEADER"].from_buffer(priv_buf)
    priv_count = int(tp_hdr.PrivilegeCount)
    priv_base = ctypes.addressof(priv_buf) + api["TOKEN_PRIVILEGES_HEADER"].FirstPrivilege.offset
    priv_stride = ctypes.sizeof(api["LUID_AND_ATTRIBUTES"])
    privileges: list[tuple[str, bool]] = []
    for idx in range(priv_count):
        la = api["LUID_AND_ATTRIBUTES"].from_address(priv_base + idx * priv_stride)
        name_len = wintypes.DWORD(256)
        name_buf = ctypes.create_unicode_buffer(name_len.value)
        luid_copy = api["LUID"](la.Luid.LowPart, la.Luid.HighPart)
        if advapi32.LookupPrivilegeNameW(
            None, ctypes.byref(luid_copy), name_buf, ctypes.byref(name_len)
        ):
            priv_name = name_buf.value
        else:
            priv_name = f"LUID({la.Luid.HighPart}:{la.Luid.LowPart})"
        privileges.append((priv_name, (int(la.Attributes) & SE_PRIVILEGE_ENABLED) != 0))

    # Also verify admin group membership via CheckTokenMembership on an impersonation copy.
    is_admin = SID_BUILTIN_ADMINS in enabled_groups
    imp_token = wintypes.HANDLE()
    if advapi32.DuplicateToken(
        token_handle, SECURITY_IDENTIFICATION_LEVEL, ctypes.byref(imp_token)
    ):
        try:
            admin_sid_ptr = ctypes.c_void_p()
            if advapi32.ConvertStringSidToSidW(
                SID_BUILTIN_ADMINS, ctypes.byref(admin_sid_ptr)
            ):
                try:
                    member_flag = wintypes.BOOL(0)
                    if advapi32.CheckTokenMembership(
                        imp_token, admin_sid_ptr, ctypes.byref(member_flag)
                    ):
                        is_admin = is_admin or bool(member_flag.value)
                finally:
                    kernel32.LocalFree(admin_sid_ptr)
        finally:
            kernel32.CloseHandle(imp_token)

    return TokenIdentitySnapshot(
        user_sid=user_sid,
        account_name_local_only=account_name,
        group_sids=tuple(all_groups),
        enabled_group_sids=tuple(enabled_groups),
        integrity_rid=integrity_rid,
        is_elevated=is_elevated,
        is_admin=is_admin,
        is_system=(user_sid == SID_LOCAL_SYSTEM),
        privileges=tuple(privileges),
    )


def inspect_current_process_token() -> TokenIdentitySnapshot:
    """Inspect the live primary token of the calling Windows process."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(),
        TOKEN_QUERY | TOKEN_DUPLICATE,
        ctypes.byref(token),
    ):
        err = _last_winerror()
        raise ProtectedStagingError(
            "open_process_token_failed",
            f"OpenProcessToken failed (winerr={err}).",
            winerrors=(err,),
        )
    try:
        return inspect_token_handle(token)
    finally:
        kernel32.CloseHandle(token)


def logon_worker_token_for_inspection(
    domain: str, username: str, password_buf: ctypes.Array[ctypes.c_wchar]
) -> Any:
    """Obtain a primary worker token via ``LogonUserW`` for pre-launch verification.

    Caller MUST close the returned token handle via ``close_win32_handle``.
    """
    api = _win32()
    wintypes = api["wintypes"]
    advapi32 = api["advapi32"]

    token = wintypes.HANDLE()
    for logon_type in (LOGON32_LOGON_INTERACTIVE, LOGON32_LOGON_NETWORK):
        if advapi32.LogonUserW(
            username,
            domain,
            password_buf,
            logon_type,
            LOGON32_PROVIDER_DEFAULT,
            ctypes.byref(token),
        ):
            return token
    err = _last_winerror()
    raise ProtectedStagingError(
        "worker_logon_failed",
        f"LogonUserW failed for restricted worker identity (winerr={err}).",
        winerrors=(err,),
    )


def close_win32_handle(handle: Any) -> None:
    if handle is None:
        return
    api = _win32()
    raw = getattr(handle, "value", handle)
    if raw and raw != api["INVALID_HANDLE_VALUE"]:
        api["kernel32"].CloseHandle(handle)


def query_handle_file_identity(handle: Any) -> HandleFileIdentity:
    api = _win32()
    info = api["BY_HANDLE_FILE_INFORMATION"]()
    if not api["kernel32"].GetFileInformationByHandle(handle, ctypes.byref(info)):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "file_identity_unavailable",
            f"GetFileInformationByHandle failed (winerr={err}).",
        )
    size = (int(info.nFileSizeHigh) << 32) | int(info.nFileSizeLow)
    return HandleFileIdentity(
        attributes=int(info.dwFileAttributes),
        volume_serial=int(info.dwVolumeSerialNumber),
        size_bytes=size,
        link_count=int(info.nNumberOfLinks),
        file_index_high=int(info.nFileIndexHigh),
        file_index_low=int(info.nFileIndexLow),
    )


def verify_ntfs_volume_and_ancestors(target_parent: Path) -> int:
    """Verify fixed local NTFS volume, canonical long path, and non-reparse ancestors.

    Returns the volume serial number.
    """
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]

    p = Path(target_parent)
    if (
        not p.is_absolute()
        or p.drive.startswith("\\\\")
        or ".." in p.parts
        or any(part.endswith((" ", ".")) for part in p.parts[1:])
        or not p.exists()
    ):
        raise ProtectedStagingError(
            "invalid_workspace_parent_path",
            "Workspace parent must be an existing local absolute non-UNC path.",
        )

    fs_buf = ctypes.create_unicode_buffer(64)
    serial = wintypes.DWORD(0)
    flags = wintypes.DWORD(0)
    if (
        kernel32.GetDriveTypeW(p.anchor) != DRIVE_FIXED
        or not kernel32.GetVolumeInformationW(
            p.anchor,
            None,
            0,
            ctypes.byref(serial),
            None,
            ctypes.byref(flags),
            fs_buf,
            len(fs_buf),
        )
        or fs_buf.value.upper() != "NTFS"
        or (int(flags.value) & FILE_PERSISTENT_ACLS) == 0
    ):
        raise ProtectedStagingError(
            "unsupported_volume",
            "Target drive must be a fixed local NTFS volume supporting persistent ACLs.",
        )

    long_buf = ctypes.create_unicode_buffer(32768)
    n = kernel32.GetLongPathNameW(str(p), long_buf, len(long_buf))
    if not n or n >= len(long_buf) or os.path.normcase(long_buf.value) != os.path.normcase(str(p)):
        raise ProtectedStagingError(
            "path_short_alias_prohibited",
            "Workspace parent path uses an 8.3 short alias or non-canonical component.",
        )

    vol_serial = int(serial.value)
    ancestors = list(reversed(p.parents)) + [p]
    for anc in ancestors:
        h = kernel32.CreateFileW(
            str(anc),
            FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None,
            OPEN_EXISTING,
            FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS,
            None,
        )
        if h == api["INVALID_HANDLE_VALUE"] or not h:
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "ancestor_open_failed",
                f"Failed to inspect ancestor directory handle (winerr={err}).",
            )
        try:
            ident = query_handle_file_identity(h)
            if ident.is_reparse_point or not ident.is_directory or ident.volume_serial != vol_serial:
                raise ProtectedStagingError(
                    "reparse_or_cross_volume_ancestor",
                    "Workspace parent or ancestor is a reparse point/junction or crosses volumes.",
                )
        finally:
            kernel32.CloseHandle(h)

    return vol_serial


def _sddl_to_sd_ptr(sddl: str) -> tuple[ctypes.c_void_p, int]:
    validate_windows_sddl_dacl_string(sddl)
    api = _win32()
    wintypes = api["wintypes"]
    sd_ptr = ctypes.c_void_p()
    sd_len = wintypes.ULONG(0)
    if not api["advapi32"].ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl, SDDL_REVISION_1, ctypes.byref(sd_ptr), ctypes.byref(sd_len)
    ):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "sddl_conversion_failed",
            f"ConvertStringSecurityDescriptorToSecurityDescriptorW failed (winerr={err}).",
        )
    return sd_ptr, int(sd_len.value)


def create_fresh_protected_directory(path: Path, sddl: str) -> None:
    """Create a brand-new NTFS directory atomically bound to ``sddl`` at creation."""
    api = _win32()
    kernel32 = api["kernel32"]
    target = Path(path)
    if target.exists() or is_reparse_or_symlink(target):
        raise ProtectedStagingError(
            "stage_directory_already_exists",
            "Refusing to reuse or seal a pre-existing directory or reparse point.",
        )

    sd_ptr, _ = _sddl_to_sd_ptr(sddl)
    try:
        sa = api["SECURITY_ATTRIBUTES"](
            nLength=ctypes.sizeof(api["SECURITY_ATTRIBUTES"]),
            lpSecurityDescriptor=sd_ptr.value,
            bInheritHandle=False,
        )
        if not kernel32.CreateDirectoryW(str(target), ctypes.byref(sa)):
            err = ctypes.get_last_error()
            if err in (80, 183):  # ERROR_FILE_EXISTS / ERROR_ALREADY_EXISTS
                raise ProtectedStagingError(
                    "stage_directory_already_exists",
                    "Directory already existed at CreateDirectoryW time.",
                )
            raise ProtectedStagingError(
                "create_protected_directory_failed",
                f"CreateDirectoryW failed (winerr={err}).",
            )
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)


def apply_sddl_to_handle(handle: Any, sddl: str) -> None:
    """Apply an explicit protected DACL directly to an already-open Win32 ``HANDLE``."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    sd_ptr, _ = _sddl_to_sd_ptr(sddl)
    try:
        dacl_present = wintypes.BOOL(0)
        dacl_defaulted = wintypes.BOOL(0)
        dacl_ptr = ctypes.c_void_p()
        if (
            not advapi32.GetSecurityDescriptorDacl(
                sd_ptr,
                ctypes.byref(dacl_present),
                ctypes.byref(dacl_ptr),
                ctypes.byref(dacl_defaulted),
            )
            or not dacl_present.value
            or not dacl_ptr.value
        ):
            raise ProtectedStagingError(
                "sddl_dacl_extract_failed",
                "Failed to extract non-null PACL from SDDL security descriptor.",
            )
        sec_info = DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION
        rc = int(
            advapi32.SetSecurityInfo(
                handle, SE_FILE_OBJECT, sec_info, None, None, dacl_ptr, None
            )
        )
        if rc != 0:
            raise ProtectedStagingError(
                "set_handle_security_failed",
                f"SetSecurityInfo on open handle failed (winerr={rc}).",
            )
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)


# --------------------------------------------------------------------------- #
# Stage filename policy -- ONE contract, two explicitly scoped contexts
#
# The accepted flat artifact policy stays exactly as it was. A reviewed Python SOURCE
# PACKAGE, however, legitimately contains `__init__.py` and other underscore-leading
# module names; the writer's basename gate and the nested inventory's segment rule had
# disagreed about those, so the authoritative native run refused a real package.
# --------------------------------------------------------------------------- #

# the accepted artifact basename contract, unchanged: a single segment, an alphanumeric
# leading character, 2..128 characters of [A-Za-z0-9._-]
_ACCEPTED_STAGE_BASENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}"
)

# The bounded source-package extension: ONE definition, shared verbatim with the nested
# source-tree inventory rule in `windows_protected_staging`, so the contract that ACCEPTS
# an inventory entry and the contract that WRITES it can never disagree again. It is the
# accepted artifact character class plus a leading underscore (Python package markers),
# with the inventory's existing 1..64 length bound.
STAGE_SOURCE_PACKAGE_SEGMENT_RE: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}"
)
_SOURCE_PACKAGE_BASENAME_RE: Final[re.Pattern[str]] = STAGE_SOURCE_PACKAGE_SEGMENT_RE

_WINDOWS_RESERVED_BASENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE
)


def is_accepted_stage_basename(name: str, *, source_package: bool = False) -> bool:
    """The authoritative single-segment filename contract for a staged file.

    ``source_package=False`` is the ACCEPTED artifact policy, unchanged. With
    ``source_package=True`` the basename may additionally lead with an underscore
    (``__init__.py``, ``_private.py``), which is the bounded extension authorized only
    for the explicitly authorized nested source-package staging context. Every other
    requirement is identical in both contexts: a non-empty single component, no
    trailing dot or space, the length bound, and no Windows reserved device name.
    """
    if type(name) is not str or not name:
        return False
    if name in (".", "..") or "/" in name or "\\" in name or ":" in name:
        return False
    if name.endswith((".", " ")):
        return False
    if not is_valid_artifact_basename(name):
        # the accepted artifact policy is the starting point in BOTH contexts
        pattern = (_SOURCE_PACKAGE_BASENAME_RE if source_package
                   else _ACCEPTED_STAGE_BASENAME_RE)
        if pattern.fullmatch(name) is None:
            return False
    if _WINDOWS_RESERVED_BASENAME_RE.match(name):
        return False
    # NOTE: with ``source_package=True`` the pattern above IS the nested inventory's
    # segment rule, so nothing this function accepts can be rejected by the inventory,
    # and nothing outside that rule can be accepted here. No second bound to drift.
    return True


def stage_filename_refusals(names: Sequence[str], *, source_package: bool = False) -> list[str]:
    """Every basename that would be refused, in input order (diagnostics only).

    Used to check the whole inventory against the real writer policy BEFORE staging
    begins, so a refusal names the offending relative path instead of surfacing as an
    unclassified writer error mid-population.
    """
    return [name for name in names
            if not is_accepted_stage_basename(str(name).rsplit("/", 1)[-1],
                                              source_package=source_package)]


def write_exclusive_protected_file(
    path: Path,
    content: bytes,
    *,
    creation_sddl: str,
    sealed_sddl: str,
    expected_volume_serial: int,
) -> HandleFileIdentity:
    """Create a fresh file with exclusive lock + ``creation_sddl``, write & flush
    ``content``, seal handle DACL to ``sealed_sddl``, and return its MFT identity.
    """
    return _write_exclusive_protected_file(
        path,
        content,
        creation_sddl=creation_sddl,
        sealed_sddl=sealed_sddl,
        expected_volume_serial=expected_volume_serial,
        accept_source_package_filename=False,
    )


def write_exclusive_source_package_file(
    path: Path,
    content: bytes,
    *,
    creation_sddl: str,
    sealed_sddl: str,
    expected_volume_serial: int,
) -> HandleFileIdentity:
    """Write a file inside a reviewed, packaged SOURCE TREE (nested staging context).

    Identical in every control to :func:`write_exclusive_protected_file` -- explicit
    creation ACL, exclusive ``CREATE_NEW`` with zero sharing, volume/reparse/link
    verification, flush, handle-bound seal, and post-write identity check. The ONLY
    difference is that the basename gate is the bounded source-package one, which also
    admits a leading-underscore Python package marker such as ``__init__.py``.
    """
    return _write_exclusive_protected_file(
        path,
        content,
        creation_sddl=creation_sddl,
        sealed_sddl=sealed_sddl,
        expected_volume_serial=expected_volume_serial,
        accept_source_package_filename=True,
    )


def _write_exclusive_protected_file(
    path: Path,
    content: bytes,
    *,
    creation_sddl: str,
    sealed_sddl: str,
    expected_volume_serial: int,
    accept_source_package_filename: bool,
) -> HandleFileIdentity:
    if type(content) is not bytes:
        raise ProtectedStagingError("invalid_file_buffer", "Content must be immutable bytes.")
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    target = Path(path)
    # ONE filename contract gate: the accepted artifact policy, plus -- only for the
    # explicitly authorized nested source-package context -- the bounded source-package
    # basename policy. The classified refusal code is unchanged for every case the
    # accepted writer already refused.
    if not is_accepted_stage_basename(target.name, source_package=accept_source_package_filename):
        raise ProtectedStagingError("unsafe_stage_filename", "Invalid stage filename.")

    sd_ptr, _ = _sddl_to_sd_ptr(creation_sddl)
    handle = None
    try:
        sa = api["SECURITY_ATTRIBUTES"](
            nLength=ctypes.sizeof(api["SECURITY_ATTRIBUTES"]),
            lpSecurityDescriptor=sd_ptr.value,
            bInheritHandle=False,
        )
        desired = (
            GENERIC_READ_ACCESS
            | GENERIC_WRITE_ACCESS
            | READ_CONTROL_ACCESS
            | WRITE_DAC_ACCESS
        )
        handle = kernel32.CreateFileW(
            str(target),
            desired,
            0,  # Exclusive: zero sharing while populating and sealing
            ctypes.byref(sa),
            CREATE_NEW,
            FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT,
            None,
        )
        if handle == api["INVALID_HANDLE_VALUE"] or not handle:
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "create_stage_file_failed",
                f"CreateFileW(CREATE_NEW) failed (winerr={err}).",
            )
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)

    try:
        ident_initial = query_handle_file_identity(handle)
        if (
            ident_initial.is_reparse_point
            or ident_initial.is_directory
            or ident_initial.volume_serial != expected_volume_serial
            or ident_initial.link_count != 1
        ):
            raise ProtectedStagingError(
                "unsafe_created_file_identity",
                "Created stage file failed volume, reparse, or link-count check.",
            )

        mv = memoryview(content)
        offset = 0
        total = len(content)
        while offset < total:
            chunk = bytes(mv[offset : offset + 65536])
            written = wintypes.DWORD(0)
            if not kernel32.WriteFile(
                handle, chunk, len(chunk), ctypes.byref(written), None
            ) or written.value == 0:
                err = ctypes.get_last_error()
                raise ProtectedStagingError(
                    "write_stage_file_failed",
                    f"WriteFile failed (winerr={err}).",
                )
            offset += int(written.value)

        if not kernel32.FlushFileBuffers(handle):
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "flush_stage_file_failed",
                f"FlushFileBuffers failed (winerr={err}).",
            )

        apply_sddl_to_handle(handle, sealed_sddl)
        ident_final = query_handle_file_identity(handle)
        if (
            ident_final.size_bytes != total
            or ident_final.link_count != 1
            or ident_final.file_id_tuple != ident_initial.file_id_tuple
        ):
            raise ProtectedStagingError(
                "stage_file_post_write_mismatch",
                "Stage file size, link count, or MFT index changed during write.",
            )
        return ident_final
    finally:
        close_win32_handle(handle)


def open_pinned_readonly_handle(
    path: Path,
    *,
    is_directory: bool,
    expected_volume_serial: int,
    allow_write_dac: bool = False,
) -> tuple[Any, HandleFileIdentity]:
    """Open a non-inheritable handle with ``FILE_SHARE_READ`` ONLY.

    Any pre-existing write or delete handle held by any process causes
    ``CreateFileW`` to fail immediately with ``ERROR_SHARING_VIOLATION`` (32).
    """
    api = _win32()
    kernel32 = api["kernel32"]
    desired = (
        (FILE_LIST_DIRECTORY | FILE_READ_ATTRIBUTES | READ_CONTROL_ACCESS)
        if is_directory
        else (GENERIC_READ_ACCESS | READ_CONTROL_ACCESS)
    )
    if allow_write_dac:
        desired |= WRITE_DAC_ACCESS
    flags = FILE_FLAG_OPEN_REPARSE_POINT | (
        FILE_FLAG_BACKUP_SEMANTICS if is_directory else 0
    )
    sa = api["SECURITY_ATTRIBUTES"](
        nLength=ctypes.sizeof(api["SECURITY_ATTRIBUTES"]),
        lpSecurityDescriptor=None,
        bInheritHandle=False,
    )
    handle = kernel32.CreateFileW(
        str(path),
        desired,
        FILE_SHARE_READ,
        ctypes.byref(sa),
        OPEN_EXISTING,
        flags,
        None,
    )
    if handle == api["INVALID_HANDLE_VALUE"] or not handle:
        err = ctypes.get_last_error()
        if err == 32:  # ERROR_SHARING_VIOLATION
            raise ProtectedStagingError(
                "preexisting_mutation_handle_conflict",
                "Sharing violation while pinning handle (pre-existing write/delete handle detected).",
            )
        raise ProtectedStagingError(
            "pin_handle_unavailable",
            f"CreateFileW pin failed (winerr={err}).",
        )
    try:
        ident = query_handle_file_identity(handle)
        if (
            ident.is_reparse_point
            or ident.is_directory != is_directory
            or ident.volume_serial != expected_volume_serial
        ):
            raise ProtectedStagingError(
                "unsafe_pinned_handle_type_or_reparse",
                "Pinned handle is a reparse point/junction, wrong type, or wrong volume.",
            )
        if not is_directory and ident.link_count != 1:
            raise ProtectedStagingError(
                "unsafe_hardlink_count",
                f"Pinned file has link_count={ident.link_count} (expected 1).",
            )
        return handle, ident
    except BaseException:
        close_win32_handle(handle)
        raise


def read_all_bytes_from_pinned_handle(handle: Any, *, max_bytes: int = 64 * 1024 * 1024) -> bytes:
    """Seek to offset 0 on an open file handle and read exact immutable bytes."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]

    ident_before = query_handle_file_identity(handle)
    if ident_before.size_bytes > max_bytes:
        raise ProtectedStagingError("pinned_file_too_large", "Pinned file exceeds max_bytes.")

    new_pos = ctypes.c_int64(0)
    if not kernel32.SetFilePointerEx(handle, 0, ctypes.byref(new_pos), 0):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "seek_pinned_handle_failed", f"SetFilePointerEx failed (winerr={err})."
        )

    out = bytearray()
    buf = ctypes.create_string_buffer(65536)
    while True:
        read_count = wintypes.DWORD(0)
        if not kernel32.ReadFile(
            handle, buf, len(buf), ctypes.byref(read_count), None
        ):
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "read_pinned_handle_failed", f"ReadFile failed (winerr={err})."
            )
        if read_count.value == 0:
            break
        out.extend(buf.raw[: read_count.value])
        if len(out) > max_bytes:
            raise ProtectedStagingError("pinned_file_too_large", "Read exceeded max_bytes.")

    ident_after = query_handle_file_identity(handle)
    if (
        len(out) != ident_before.size_bytes
        or ident_after.size_bytes != ident_before.size_bytes
        or ident_after.file_id_tuple != ident_before.file_id_tuple
        or ident_after.link_count != 1
    ):
        raise ProtectedStagingError(
            "concurrent_handle_modification",
            "Pinned file identity or size changed during handle read.",
        )
    return bytes(out)


def inspect_handle_security_descriptor(handle: Any) -> HandleSecuritySnapshot:
    """Read Owner, Group, and DACL directly from an open Win32 ``HANDLE``."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    owner_ptr = ctypes.c_void_p()
    group_ptr = ctypes.c_void_p()
    dacl_ptr = ctypes.c_void_p()
    sd_ptr = ctypes.c_void_p()
    sec_info = (
        OWNER_SECURITY_INFORMATION
        | GROUP_SECURITY_INFORMATION
        | DACL_SECURITY_INFORMATION
    )
    rc = int(
        advapi32.GetSecurityInfo(
            handle,
            SE_FILE_OBJECT,
            sec_info,
            ctypes.byref(owner_ptr),
            ctypes.byref(group_ptr),
            ctypes.byref(dacl_ptr),
            None,
            ctypes.byref(sd_ptr),
        )
    )
    if rc != 0 or not sd_ptr.value:
        raise ProtectedStagingError(
            "get_handle_security_failed",
            f"GetSecurityInfo on handle failed (winerr={rc}).",
        )
    try:
        owner_sid = _sid_ptr_to_string(advapi32, owner_ptr.value)
        group_sid = _sid_ptr_to_string(advapi32, group_ptr.value)
        control = wintypes.WORD(0)
        revision = wintypes.DWORD(0)
        if not advapi32.GetSecurityDescriptorControl(
            sd_ptr, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise ProtectedStagingError(
                "sd_control_query_failed", "GetSecurityDescriptorControl failed."
            )
        ctrl = int(control.value)
        dacl_present = (ctrl & SE_DACL_PRESENT) != 0
        dacl_protected = (ctrl & SE_DACL_PROTECTED) != 0
        dacl_is_null = not bool(dacl_ptr.value)

        aces: tuple[ParsedWindowsAce, ...] = ()
        if dacl_present and not dacl_is_null:
            acl_hdr = ctypes.string_at(dacl_ptr.value, 8)
            _rev, _sbz1, acl_size, _ace_count, _sbz2 = struct.unpack_from(
                "<BBHHH", acl_hdr, 0
            )
            if acl_size < 8:
                raise ProtectedStagingError("invalid_acl_header", "Invalid ACL byte size.")
            aces = parse_windows_acl_bytes(ctypes.string_at(dacl_ptr.value, acl_size))

        # Obtain validated self-relative SD bytes for Win32 AccessCheck. The bytes
        # are copied to fresh Python-owned storage before sd_ptr is freed in the
        # finally block below, so AccessCheck never sees freed memory.
        sr_bytes = _self_relative_sd_bytes(
            advapi32, wintypes, sd_ptr, int(ctrl)
        )

        return HandleSecuritySnapshot(
            owner_sid=owner_sid,
            group_sid=group_sid,
            dacl_present=dacl_present,
            dacl_protected=dacl_protected,
            dacl_is_null=dacl_is_null,
            aces=aces,
            self_relative_sd=sr_bytes,
        )
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)


def check_effective_access_with_token(
    self_relative_sd: bytes,
    primary_token_handle: Any,
    *,
    is_directory: bool,
) -> EffectiveAccessCheckResult:
    """Run Win32 kernel ``AccessCheck`` against an actual worker token."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    imp_token = wintypes.HANDLE()
    if not advapi32.DuplicateToken(
        primary_token_handle, SECURITY_IDENTIFICATION_LEVEL, ctypes.byref(imp_token)
    ):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "duplicate_token_failed",
            f"DuplicateToken(SecurityIdentification) failed (winerr={err}).",
        )

    mapping = api["GENERIC_MAPPING"](
        GenericRead=WORKER_ALLOWED_FILE_MASK,
        GenericWrite=0x00120116,
        GenericExecute=0x001200A0,
        GenericAll=0x001F01FF,
    )
    sd_buf = ctypes.create_string_buffer(self_relative_sd, len(self_relative_sd))

    try:
        priv_buf = ctypes.create_string_buffer(256)
        priv_len = wintypes.DWORD(ctypes.sizeof(priv_buf))
        granted = wintypes.DWORD(0)
        status = wintypes.BOOL(0)
        if not advapi32.AccessCheck(
            sd_buf,
            imp_token,
            MAXIMUM_ALLOWED_ACCESS,
            ctypes.byref(mapping),
            priv_buf,
            ctypes.byref(priv_len),
            ctypes.byref(granted),
            ctypes.byref(status),
        ):
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "access_check_failed",
                f"AccessCheck(MAXIMUM_ALLOWED) failed (winerr={err}).",
            )
        if not status.value:
            return EffectiveAccessCheckResult(
                ok=False,
                granted_mask=0,
                denied_rights_verified=(),
                detail="AccessCheck(MAXIMUM_ALLOWED) denied all access to worker.",
            )

        granted_mask = int(granted.value)
        mask_decision = evaluate_effective_worker_mask(
            granted_mask, is_directory=is_directory
        )
        if not mask_decision.ok:
            return EffectiveAccessCheckResult(
                ok=False,
                granted_mask=granted_mask,
                denied_rights_verified=(),
                detail=mask_decision.detail,
            )

        verified_denials: list[str] = []
        for right_name, right_bit in FORBIDDEN_WORKER_RIGHT_PROBES:
            desired = wintypes.DWORD(right_bit)
            advapi32.MapGenericMask(ctypes.byref(desired), ctypes.byref(mapping))
            p_len = wintypes.DWORD(ctypes.sizeof(priv_buf))
            r_granted = wintypes.DWORD(0)
            r_status = wintypes.BOOL(0)
            if not advapi32.AccessCheck(
                sd_buf,
                imp_token,
                desired.value,
                ctypes.byref(mapping),
                priv_buf,
                ctypes.byref(p_len),
                ctypes.byref(r_granted),
                ctypes.byref(r_status),
            ):
                err = ctypes.get_last_error()
                raise ProtectedStagingError(
                    "access_check_failed",
                    f"AccessCheck({right_name}) failed (winerr={err}).",
                )
            if bool(r_status.value):
                return EffectiveAccessCheckResult(
                    ok=False,
                    granted_mask=granted_mask,
                    denied_rights_verified=tuple(verified_denials),
                    detail=f"Kernel AccessCheck unexpectedly granted {right_name}.",
                )
            verified_denials.append(right_name)

        return EffectiveAccessCheckResult(
            ok=True,
            granted_mask=granted_mask,
            denied_rights_verified=tuple(verified_denials),
        )
    finally:
        kernel32.CloseHandle(imp_token)


def check_worker_can_execute_file(
    executable_path: Path, worker_primary_token: Any
) -> bool:
    """Verify via ``AccessCheck`` whether ``worker_primary_token`` can read & execute ``executable_path``."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    h = kernel32.CreateFileW(
        str(executable_path),
        READ_CONTROL_ACCESS | FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    if h == api["INVALID_HANDLE_VALUE"] or not h:
        return False
    try:
        snap = inspect_handle_security_descriptor(h)
    finally:
        kernel32.CloseHandle(h)

    imp_token = wintypes.HANDLE()
    if not advapi32.DuplicateToken(
        worker_primary_token, SECURITY_IDENTIFICATION_LEVEL, ctypes.byref(imp_token)
    ):
        return False
    try:
        mapping = api["GENERIC_MAPPING"](
            GenericRead=WORKER_ALLOWED_FILE_MASK,
            GenericWrite=0x00120116,
            GenericExecute=0x001200A0,
            GenericAll=0x001F01FF,
        )
        sd_buf = ctypes.create_string_buffer(
            snap.self_relative_sd, len(snap.self_relative_sd)
        )
        priv_buf = ctypes.create_string_buffer(256)
        priv_len = wintypes.DWORD(ctypes.sizeof(priv_buf))
        granted = wintypes.DWORD(0)
        status = wintypes.BOOL(0)
        desired = FILE_READ_DATA | FILE_EXECUTE
        if not advapi32.AccessCheck(
            sd_buf,
            imp_token,
            desired,
            ctypes.byref(mapping),
            priv_buf,
            ctypes.byref(priv_len),
            ctypes.byref(granted),
            ctypes.byref(status),
        ):
            return False
        return bool(status.value)
    finally:
        kernel32.CloseHandle(imp_token)


def create_ntfs_junction(junction_dir: Path, target_dir: Path) -> None:
    """Create a native NTFS mount-point junction (``IO_REPARSE_TAG_MOUNT_POINT``)."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]

    junc = Path(junction_dir)
    if junc.exists() or is_reparse_or_symlink(junc):
        raise ProtectedStagingError("junction_path_exists", "Junction path already exists.")
    if not kernel32.CreateDirectoryW(str(junc), None):
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "junction_mkdir_failed", f"CreateDirectoryW for junction failed (winerr={err})."
        )

    abs_target = os.path.abspath(str(target_dir))
    sub_name = ("\\??\\" + abs_target).encode("utf-16-le")
    print_name = abs_target.encode("utf-16-le")
    path_buffer = sub_name + b"\x00\x00" + print_name + b"\x00\x00"
    reparse_data_len = 8 + len(path_buffer)
    raw_reparse = (
        struct.pack(
            "<IHHHHHH",
            IO_REPARSE_TAG_MOUNT_POINT,
            reparse_data_len,
            0,
            0,
            len(sub_name),
            len(sub_name) + 2,
            len(print_name),
        )
        + path_buffer
    )

    h = kernel32.CreateFileW(
        str(junc),
        GENERIC_WRITE_ACCESS,
        0,
        None,
        OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT,
        None,
    )
    if h == api["INVALID_HANDLE_VALUE"] or not h:
        kernel32.RemoveDirectoryW(str(junc))
        err = ctypes.get_last_error()
        raise ProtectedStagingError(
            "junction_open_failed", f"CreateFileW for junction failed (winerr={err})."
        )
    try:
        returned = wintypes.DWORD(0)
        in_buf = ctypes.create_string_buffer(raw_reparse, len(raw_reparse))
        if not kernel32.DeviceIoControl(
            h,
            FSCTL_SET_REPARSE_POINT,
            in_buf,
            len(raw_reparse),
            None,
            0,
            ctypes.byref(returned),
            None,
        ):
            err = ctypes.get_last_error()
            raise ProtectedStagingError(
                "junction_ioctl_failed",
                f"FSCTL_SET_REPARSE_POINT failed (winerr={err}).",
            )
    except BaseException:
        close_win32_handle(h)
        kernel32.RemoveDirectoryW(str(junc))
        raise
    close_win32_handle(h)


def _encode_unicode_environment_block(env_map: Mapping[str, str]) -> ctypes.Array[ctypes.c_char]:
    entries = [f"{k}={v}" for k, v in sorted(env_map.items(), key=lambda kv: kv[0].upper())]
    block_str = "\x00".join(entries) + "\x00\x00"
    raw = block_str.encode("utf-16-le")
    return ctypes.create_string_buffer(raw, len(raw))


def _quote_win32_arg(arg: str) -> str:
    if not arg or any(ch in arg for ch in (' ', '\t', '"')):
        escaped = arg.replace('"', '\\"')
        return f'"{escaped}"'
    return arg


def _last_winerror() -> int:
    getter = getattr(ctypes, "get_last_error", None)
    return int(getter()) if callable(getter) else 0


# --------------------------------------------------------------------------- #
# N3 (V13-R1/R05): the DIRECT kernel-backed kill-on-close control
# --------------------------------------------------------------------------- #
#
# Four primitives, each one kernel call, so the control in
# ``term1_ai_worker.n3_kill_on_close`` owns the ORDER and the MEASUREMENT while this
# module owns the Win32 surface. Every handle created here is closed by the caller on
# both the success and the failure path.
#
# Why the control cannot be "configured and then observed clean": a worker that exits on
# its own leaves zero processes in the job whether or not kill-on-close would have fired.
# The only observation that distinguishes the two is closing the LAST job handle while a
# live child is inside the job and then requiring the child to exit. That is what these
# primitives make possible, and what ``run_direct_kill_on_close`` requires.


def create_kill_on_close_job() -> Any:
    """``CreateJobObjectW`` + ``SetInformationJobObject(KILL_ON_JOB_CLOSE)``.

    Configured BEFORE any process is created, and with zero breakaway flags, exactly as
    the accepted containment path does. Returns the raw job handle.
    """
    api = _win32()
    kernel32 = api["kernel32"]
    job_handle = kernel32.CreateJobObjectW(None, None)
    if not job_handle or job_handle == api["INVALID_HANDLE_VALUE"]:
        err = _last_winerror()
        raise ProtectedStagingError(
            "job_object_create_failed",
            f"CreateJobObjectW failed (winerr={err}).", winerrors=(err,))
    ext = api["JOBOBJECT_EXTENDED_LIMIT_INFORMATION"]()
    ext.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel32.SetInformationJobObject(
            job_handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
            ctypes.byref(ext), ctypes.sizeof(ext)):
        err = _last_winerror()
        close_win32_handle(job_handle)
        raise ProtectedStagingError(
            "job_object_config_failed",
            f"SetInformationJobObject(KILL_ON_JOB_CLOSE) failed (winerr={err}).",
            winerrors=(err,))
    return job_handle


def spawn_suspended_in_job(job_handle: Any, *,
                           executable: Path | None = None) -> dict:
    """Launch a long-lived child SUSPENDED, assign it to ``job_handle``, then resume.

    The child is the current interpreter running a ``sleep`` loop: it must still be
    running when the job handle closes, or the control has nothing to observe. Suspended
    creation plus assignment before resume is the same protocol the accepted launcher
    uses, so the child never executes an instruction outside the job.

    V13-R4/F01: two defects lived on this path, and both are corrected here.

    * ``executable or sys.executable`` raised ``NameError`` on the default path -- the
      module never imported ``sys``. That default is the one N3 actually uses, so the
      owner's native campaign died here instead of producing direct termination
      evidence. ``sys`` is imported at module scope now, and
      :func:`_isolated_worker_argv` states the interpreter invocation once, as a value
      that can be asserted rather than a string built inline at the call site.
    * every handle had an implicit owner. The process and thread handles belong to the
      returned mapping and the caller closes them (:func:`terminate_child_if_alive`);
      on the ASSIGN and RESUME failure paths this function closes both itself before
      raising, so a failure cannot leave one of them open.
    """
    api = _win32()
    kernel32 = api["kernel32"]
    exe = Path(executable) if executable is not None else Path(sys.executable)
    application_name, command_line, argv = _isolated_worker_argv(exe)
    si = api["STARTUPINFOW"]()
    si.cb = ctypes.sizeof(api["STARTUPINFOW"])
    pi = api["PROCESS_INFORMATION"]()
    # CreateProcessW may MODIFY the command line, so it must be a private mutable buffer
    # (the binding declares lpCommandLine as LPWSTR for exactly this reason)
    cmd_buf = ctypes.create_unicode_buffer(command_line)
    if not kernel32.CreateProcessW(
            application_name, cmd_buf, None, None, False,
            CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT,
            None, None, ctypes.byref(si), ctypes.byref(pi)):
        err = _last_winerror()
        raise ProtectedStagingError(
            "n3_child_create_failed", f"CreateProcessW failed (winerr={err}).",
            winerrors=(err,))
    process = {"process": pi.hProcess, "thread": pi.hThread,
               "pid": int(pi.dwProcessId), "argv": list(argv),
               "executable": str(exe)}
    if not pi.hProcess or not pi.hThread or process["pid"] <= 0:
        # a "successful" call that produced no usable handle pair is not a child
        err = _last_winerror()
        close_win32_handle(pi.hThread)
        close_win32_handle(pi.hProcess)
        raise ProtectedStagingError(
            "n3_child_create_failed",
            f"CreateProcessW returned no usable handles (winerr={err}).",
            winerrors=(err,))
    try:
        if not kernel32.AssignProcessToJobObject(job_handle, pi.hProcess):
            err = _last_winerror()
            kernel32.TerminateProcess(pi.hProcess, 126)
            raise ProtectedStagingError(
                "n3_child_job_assign_failed",
                f"AssignProcessToJobObject failed (winerr={err}).", winerrors=(err,))
        # the previous suspend count must be exactly 1: the child was created suspended
        # and nothing else resumed it, so a different count means the protocol is not the
        # one this function claims to have run
        previous_count = int(kernel32.ResumeThread(pi.hThread))
        if previous_count == RESUME_THREAD_FAILED_DWORD:
            err = _last_winerror()
            kernel32.TerminateProcess(pi.hProcess, 126)
            raise ProtectedStagingError(
                "n3_child_resume_failed", f"ResumeThread failed (winerr={err}).",
                winerrors=(err,))
        if previous_count != 1:
            kernel32.TerminateProcess(pi.hProcess, 126)
            raise ProtectedStagingError(
                "n3_child_resume_unexpected_suspend_count",
                f"ResumeThread returned {previous_count}, expected 1.")
    except BaseException:
        close_win32_handle(pi.hThread)
        close_win32_handle(pi.hProcess)
        raise
    return process


def _isolated_worker_argv(executable: Path) -> tuple[str, str, tuple[str, ...]]:
    """The child's invocation: ``<python> -I -c "<sleep loop>"``, isolated.

    Returned as ``(application_name, command_line, argv)`` so the exact interpreter
    invocation is a testable value. ``-I`` (isolated) is the accepted convention for a
    child that must not inherit ``PYTHON*`` environment or user site-packages; ``-c``
    keeps the child argument-free, which is what makes the quoting below sufficient.
    """
    child_code = "import time; time.sleep(600)"
    argv = (str(executable), "-I", "-c", child_code)
    command_line = " ".join(_quote_win32_arg(item) for item in argv)
    return str(executable), command_line, argv


def job_child_is_active(process: Mapping[str, Any]) -> bool:
    """``WAIT_TIMEOUT`` on the child handle means it is STILL RUNNING. A real check."""
    api = _win32()
    kernel32 = api["kernel32"]
    waited = int(kernel32.WaitForSingleObject(process["process"], 0))
    return waited == WAIT_TIMEOUT


def close_kill_on_close_job(job_handle: Any) -> None:
    """Close the LAST handle to the job. The kernel kills what is inside it."""
    close_win32_handle(job_handle)


def wait_child_exit(process: Mapping[str, Any], *,
                    timeout: float) -> tuple[bool, int | None, float]:
    """Wait, bounded, for the child to exit. Returns ``(exited, exit_code, waited)``."""
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    started = time.monotonic()
    waited = int(kernel32.WaitForSingleObject(
        process["process"], max(0, int(float(timeout) * 1000))))
    elapsed = time.monotonic() - started
    if waited != WAIT_OBJECT_0:
        return False, None, elapsed
    code = wintypes.DWORD(1)
    if not kernel32.GetExitCodeProcess(process["process"], ctypes.byref(code)):
        return True, None, elapsed
    return True, int(code.value), elapsed


def terminate_child_if_alive(process: Mapping[str, Any]) -> None:
    """Cleanup on the failure path: kill the child, wait, close both handles."""
    api = _win32()
    kernel32 = api["kernel32"]
    try:
        if int(kernel32.WaitForSingleObject(process["process"], 0)) != WAIT_OBJECT_0:
            kernel32.TerminateProcess(process["process"], 125)
            kernel32.WaitForSingleObject(process["process"], 5000)
    finally:
        close_win32_handle(process.get("thread"))
        close_win32_handle(process.get("process"))


def child_pid(process: Mapping[str, Any]) -> int:
    return int(process.get("pid", 0))


def run_process_with_logon(
    *,
    domain: str,
    username: str,
    password_buf: ctypes.Array[ctypes.c_wchar],
    executable: Path,
    arguments: Sequence[str],
    working_directory: Path,
    clean_env: Mapping[str, str],
    timeout_seconds: float = 60.0,
    cleanup_wait_ms: int = 5000,
) -> ProcessContainmentResult:
    """Launch a restricted process under ``domain\\username`` with race-free Job containment.

    Containment protocol (no best-effort fallback):
    1. Create and configure a ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` Job Object
       (with zero breakaway flags) BEFORE spawning the worker.
    2. Spawn the worker via ``CreateProcessWithLogonW`` with ``CREATE_SUSPENDED``
       so zero instructions execute outside the Job Object.
    3. Query ``GetProcessTimes`` for exact process-instance binding, assign
       ``pi.hProcess`` to the Job Object via ``AssignProcessToJobObject``, and
       confirm ``ActiveProcesses >= 1`` via ``QueryInformationJobObject``
       BEFORE calling ``ResumeThread``.
    4. Require ``ResumeThread`` to return previous suspend count ``1``.
    5. On any Job creation/configuration/assignment/resume/timeout failure,
       explicitly terminate the suspended or running process and any job
       descendants, verify process exit (``WAIT_OBJECT_0``) and job draining
       (``ActiveProcesses == 0``), close handles, and fail closed.
    """
    api = _win32()
    wintypes = api["wintypes"]
    kernel32 = api["kernel32"]
    advapi32 = api["advapi32"]

    # 1. Establish kill-on-close Job Object BEFORE process creation.
    job_handle = kernel32.CreateJobObjectW(None, None)
    if not job_handle or job_handle == api["INVALID_HANDLE_VALUE"]:
        err = _last_winerror()
        raise ProtectedStagingError(
            "job_object_create_failed",
            f"CreateJobObjectW failed (winerr={err}).",
            winerrors=(err,),
        )

    pi = api["PROCESS_INFORMATION"]()
    process_created = False
    job_assigned = False

    def _query_job_accounting() -> tuple[int, int]:
        acct = api["JOBOBJECT_BASIC_ACCOUNTING_INFORMATION"]()
        ret_len = wintypes.DWORD(0)
        if not kernel32.QueryInformationJobObject(
            job_handle,
            JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
            ctypes.byref(acct),
            ctypes.sizeof(acct),
            ctypes.byref(ret_len),
        ):
            err_q = _last_winerror()
            raise ProtectedStagingError(
                "job_accounting_query_failed",
                f"QueryInformationJobObject failed (winerr={err_q}).",
                winerrors=(err_q,),
            )
        return int(acct.TotalProcesses), int(acct.ActiveProcesses)

    def _wait_job_drained() -> tuple[int, int]:
        deadline = time.monotonic() + max(0.2, cleanup_wait_ms / 1000.0)
        total_seen, active_now = _query_job_accounting()
        while active_now > 0 and time.monotonic() < deadline:
            time.sleep(0.02)
            total_seen, active_now = _query_job_accounting()
        if active_now != 0:
            raise ProtectedStagingError(
                "job_descendant_cleanup_unverified",
                f"Job Object retained {active_now} active process(es) after termination.",
            )
        return total_seen, active_now

    def _terminate_and_verify_cleanup(exit_status: int) -> None:
        if job_assigned:
            if not kernel32.TerminateJobObject(job_handle, exit_status):
                err_tj = _last_winerror()
                raise ProtectedStagingError(
                    "job_terminate_failed",
                    f"TerminateJobObject failed (winerr={err_tj}).",
                    winerrors=(err_tj,),
                )
        if process_created and pi.hProcess:
            if kernel32.WaitForSingleObject(pi.hProcess, 0) != WAIT_OBJECT_0:
                term_ok = bool(kernel32.TerminateProcess(pi.hProcess, exit_status))
                wait_after = int(
                    kernel32.WaitForSingleObject(pi.hProcess, max(200, cleanup_wait_ms))
                )
                if wait_after != WAIT_OBJECT_0:
                    raise ProtectedStagingError(
                        "worker_suspended_cleanup_unverified",
                        f"Failed to terminate and verify cleanup of worker process "
                        f"(term_ok={term_ok}, wait_rc={wait_after}).",
                    )
        if job_assigned:
            _wait_job_drained()

    try:
        ext = api["JOBOBJECT_EXTENDED_LIMIT_INFORMATION"]()
        ext.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            job_handle,
            JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
            ctypes.byref(ext),
            ctypes.sizeof(ext),
        ):
            err = _last_winerror()
            raise ProtectedStagingError(
                "job_object_config_failed",
                f"SetInformationJobObject(KILL_ON_JOB_CLOSE) failed (winerr={err}).",
                winerrors=(err,),
            )

        # 2. Launch worker with CREATE_SUSPENDED so it cannot execute before Job assignment.
        cmd_str = " ".join(_quote_win32_arg(x) for x in [str(executable), *arguments])
        env_block = _encode_unicode_environment_block(clean_env)
        si = api["STARTUPINFOW"]()
        si.cb = ctypes.sizeof(api["STARTUPINFOW"])

        creation_flags = (
            CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW
        )
        launched = False
        last_err = 0
        for logon_flags in (LOGON_WITH_PROFILE, 0):
            cmd_buf = ctypes.create_unicode_buffer(cmd_str)
            if advapi32.CreateProcessWithLogonW(
                username,
                domain,
                password_buf,
                logon_flags,
                str(executable),
                cmd_buf,
                creation_flags,
                ctypes.cast(env_block, ctypes.c_void_p),
                str(working_directory),
                ctypes.byref(si),
                ctypes.byref(pi),
            ):
                launched = True
                process_created = True
                break
            last_err = _last_winerror()

        if not launched:
            if last_err == 1058:  # ERROR_SERVICE_DISABLED (seclogon)
                raise ProtectedStagingError(
                    "seclogon_service_disabled",
                    "Windows Secondary Logon service (seclogon) is disabled (winerr=1058); "
                    "enable seclogon ('sc.exe config seclogon start= demand').",
                    winerrors=(1058,),
                )
            raise ProtectedStagingError(
                "worker_process_launch_failed",
                f"CreateProcessWithLogonW(CREATE_SUSPENDED) failed (winerr={last_err}).",
                winerrors=(last_err,),
            )

        child_pid = int(pi.dwProcessId)
        if child_pid <= 0 or not pi.hProcess or not pi.hThread:
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "worker_process_invalid_handles",
                "CreateProcessWithLogonW returned invalid PID or process/thread handles.",
            )

        ft_create = wintypes.FILETIME()
        ft_exit = wintypes.FILETIME()
        ft_kernel = wintypes.FILETIME()
        ft_user = wintypes.FILETIME()
        if not kernel32.GetProcessTimes(
            pi.hProcess,
            ctypes.byref(ft_create),
            ctypes.byref(ft_exit),
            ctypes.byref(ft_kernel),
            ctypes.byref(ft_user),
        ):
            err = _last_winerror()
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "worker_process_times_failed",
                f"GetProcessTimes failed on suspended worker (winerr={err}).",
                winerrors=(err,),
            )
        creation_filetime = (
            (int(ft_create.dwHighDateTime) << 32) | int(ft_create.dwLowDateTime)
        )

        # 3. Require Job Object assignment BEFORE ResumeThread.
        if not kernel32.AssignProcessToJobObject(job_handle, pi.hProcess):
            err = _last_winerror()
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "job_object_assign_failed",
                f"AssignProcessToJobObject failed on suspended worker (winerr={err}).",
                winerrors=(err,),
            )
        job_assigned = True

        init_total, init_active = _query_job_accounting()
        if init_total < 1 or init_active < 1:
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "job_accounting_verification_failed",
                f"Job Object did not report active suspended worker (total={init_total}, active={init_active}).",
            )

        # 4. Resume primary thread ONLY after verified Job Object containment.
        prev_suspend = int(kernel32.ResumeThread(pi.hThread))
        if prev_suspend == RESUME_THREAD_FAILED_DWORD:
            err = _last_winerror()
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "worker_thread_resume_failed",
                f"ResumeThread failed after Job assignment (winerr={err}).",
                winerrors=(err,),
            )
        if prev_suspend != 1:
            _terminate_and_verify_cleanup(126)
            raise ProtectedStagingError(
                "worker_unexpected_suspend_count",
                f"ResumeThread returned unexpected previous suspend count {prev_suspend} (expected 1).",
            )

        # 5. Wait for bounded completion; reap job & descendants on timeout or lingering children.
        timeout_ms = max(200, int(timeout_seconds * 1000))
        wait_rc = int(kernel32.WaitForSingleObject(pi.hProcess, timeout_ms))
        if wait_rc == WAIT_TIMEOUT:
            _terminate_and_verify_cleanup(124)
            raise ProtectedStagingError(
                "worker_process_timeout",
                f"Restricted worker process timed out after {timeout_seconds}s; job terminated and verified.",
                winerrors=(WAIT_TIMEOUT,),
            )
        if wait_rc != WAIT_OBJECT_0:
            err = _last_winerror()
            _terminate_and_verify_cleanup(125)
            raise ProtectedStagingError(
                "worker_process_wait_failed",
                f"WaitForSingleObject returned {wait_rc} (winerr={err}).",
                winerrors=(err,),
            )

        exit_code = wintypes.DWORD(1)
        if not kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(exit_code)):
            err = _last_winerror()
            _terminate_and_verify_cleanup(125)
            raise ProtectedStagingError(
                "worker_exit_code_unavailable",
                f"GetExitCodeProcess failed (winerr={err}).",
                winerrors=(err,),
            )

        # Ensure any descendant processes spawned inside the job are terminated and drained!
        total_procs, active_procs = _query_job_accounting()
        if active_procs > 0:
            if not kernel32.TerminateJobObject(job_handle, 125):
                err = _last_winerror()
                raise ProtectedStagingError(
                    "job_terminate_failed",
                    f"TerminateJobObject for lingering descendants failed (winerr={err}).",
                    winerrors=(err,),
                )
            total_procs, active_procs = _wait_job_drained()

        return ProcessContainmentResult(
            exit_code=int(exit_code.value),
            worker_pid=child_pid,
            worker_creation_filetime=creation_filetime,
            created_suspended=True,
            job_bound_before_resume=True,
            job_kill_on_close_configured=True,
            descendants_terminated_verified=(active_procs == 0),
            total_job_processes_observed=total_procs,
            active_job_processes_remaining=active_procs,
        )
    finally:
        if process_created and pi.hProcess:
            if kernel32.WaitForSingleObject(pi.hProcess, 0) != WAIT_OBJECT_0:
                if job_assigned:
                    kernel32.TerminateJobObject(job_handle, 125)
                kernel32.TerminateProcess(pi.hProcess, 125)
                kernel32.WaitForSingleObject(pi.hProcess, max(200, cleanup_wait_ms))
            close_win32_handle(pi.hThread)
            close_win32_handle(pi.hProcess)
        close_win32_handle(job_handle)


def safe_remove_disposable_tree(
    run_root: Path,
    *,
    custodian_sid: str | None = None,
    retries: int = 3,
) -> tuple[bool, list[str]]:
    """Junction-safe, containment-checked removal of ``run_root``.

    - NEVER traverses into symlinks, NTFS junctions, or reparse points: removes
      directory reparse links via ``rmdir`` / ``RemoveDirectoryW`` and file
      reparse links via ``unlink`` without touching any target outside ``run_root``.
    - Retries briefly for transient Windows file-indexer / defender scan handles.
    - If any entry cannot be removed on Windows and ``custodian_sid`` is
      supplied, attempts to reseal remaining directories/files to custodian-only
      ``D:PAI`` so worker read access is revoked even on cleanup failure, and
      returns ``(False, error_codes)`` instead of masking errors.
    """
    target_root = Path(run_root)
    if not target_root.exists() and not is_reparse_or_symlink(target_root):
        return True, []
    if is_reparse_or_symlink(target_root):
        return False, ["run_root_is_reparse_point"]

    norm_root = os.path.normcase(os.path.abspath(str(target_root)))

    def _within_or_equal(candidate: Path) -> bool:
        norm_cand = os.path.normcase(os.path.abspath(str(candidate)))
        if norm_cand == norm_root:
            return True
        try:
            return os.path.commonpath([norm_cand, norm_root]) == norm_root
        except ValueError:
            return False

    errors: list[str] = []
    for attempt in range(max(1, retries)):
        errors.clear()
        if not target_root.exists() and not is_reparse_or_symlink(target_root):
            return True, []

        # Collect entries without following directory symlinks/junctions.
        stack: list[tuple[Path, bool]] = [(target_root, False)]
        postorder: list[Path] = []
        while stack:
            curr, expanded = stack.pop()
            if not _within_or_equal(curr):
                errors.append("containment_escape_refused")
                continue
            if is_reparse_or_symlink(curr):
                postorder.append(curr)
                continue
            if expanded:
                postorder.append(curr)
                continue
            try:
                st = os.lstat(curr)
            except FileNotFoundError:
                continue
            except OSError:
                errors.append("lstat_failed")
                continue
            if stat.S_ISDIR(st.st_mode):
                stack.append((curr, True))
                try:
                    with os.scandir(curr) as it:
                        for entry in it:
                            stack.append((Path(entry.path), False))
                except OSError:
                    errors.append("scandir_failed")
            else:
                postorder.append(curr)

        for item in postorder:
            if not _within_or_equal(item):
                errors.append("containment_escape_refused")
                continue
            try:
                if is_reparse_or_symlink(item):
                    if os.name == "nt":
                        api = _win32()
                        attrs = int(api["kernel32"].GetFileAttributesW(str(item)))
                        if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_DIRECTORY):
                            if not api["kernel32"].RemoveDirectoryW(str(item)):
                                raise OSError(ctypes.get_last_error(), "RemoveDirectoryW junction failed")
                        else:
                            item.unlink()
                    else:
                        item.unlink()
                elif item.is_dir():
                    item.rmdir()
                else:
                    if os.name == "nt":
                        api = _win32()
                        api["kernel32"].SetFileAttributesW(str(item), FILE_ATTRIBUTE_NORMAL)
                    item.unlink(missing_ok=True)
            except OSError as exc:
                winerr = getattr(exc, "winerror", None)
                errors.append(f"remove_failed_winerr_{winerr}" if winerr else "remove_failed_oserror")

        if not errors and not target_root.exists() and not is_reparse_or_symlink(target_root):
            return True, []
        if attempt + 1 < retries:
            time.sleep(0.05 * (attempt + 1))

    # Cleanup failed: revoke worker access on any surviving paths when on Windows.
    if os.name == "nt" and custodian_sid:
        try:
            lockdown_dir_sddl = build_custodian_only_sddl(
                custodian_sid, inherit_children=True
            )
            lockdown_file_sddl = build_custodian_only_sddl(
                custodian_sid, inherit_children=False
            )
            api = _win32()
            for dirpath, dirnames, filenames in os.walk(target_root, topdown=True, followlinks=False):
                dp = Path(dirpath)
                if is_reparse_or_symlink(dp) or not _within_or_equal(dp):
                    dirnames[:] = []
                    continue
                for fname in filenames:
                    fp = dp / fname
                    if not is_reparse_or_symlink(fp) and _within_or_equal(fp):
                        h = api["kernel32"].CreateFileW(
                            str(fp),
                            READ_CONTROL_ACCESS | WRITE_DAC_ACCESS,
                            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                            None,
                            OPEN_EXISTING,
                            FILE_FLAG_OPEN_REPARSE_POINT,
                            None,
                        )
                        if h and h != api["INVALID_HANDLE_VALUE"]:
                            try:
                                apply_sddl_to_handle(h, lockdown_file_sddl)
                            except ProtectedStagingError:
                                pass
                            finally:
                                close_win32_handle(h)
                h_dir = api["kernel32"].CreateFileW(
                    str(dp),
                    READ_CONTROL_ACCESS | WRITE_DAC_ACCESS,
                    FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                    None,
                    OPEN_EXISTING,
                    FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS,
                    None,
                )
                if h_dir and h_dir != api["INVALID_HANDLE_VALUE"]:
                    try:
                        apply_sddl_to_handle(h_dir, lockdown_dir_sddl)
                    except ProtectedStagingError:
                        pass
                    finally:
                        close_win32_handle(h_dir)
        except OSError:
            pass

    return False, sorted(set(errors)) or ["run_root_still_exists"]
