"""Cross-process restricted Windows worker probe for A1.1-R2 protected staging.

This module is intentionally 100% Python standard-library + ``ctypes`` with
zero third-party or package-relative imports so the custodian can execute a
SHA-256-verified, read-only copy of this script under a distinct restricted
non-admin Windows account using ``python.exe -I -B``, even when the repository
working tree resides under an owner-private directory unreadable to the worker.

Security evidence rules (F02):
- Never treat arbitrary positive Win32 error codes (such as ``ERROR_FILE_NOT_FOUND``,
  ``ERROR_PATH_NOT_FOUND``, ``ERROR_INVALID_PARAMETER``, ``ERROR_NOT_SUPPORTED``,
  or ``ERROR_DIR_NOT_EMPTY``) as security denials.
- Every denial probe defines exact expected security Win32 error codes and
  exact sub-attempt counts.
- Every corresponding mutation/security capability is first proven to succeed
  via positive controls in ``worker_scratch_dir`` under the live worker token.
- Every tested protected object is verified to exist with its exact expected
  NTFS ``(volume_serial, file_index_high, file_index_low)`` identity both
  before and after probing, and the launched worker ``(pid, creation_filetime)``
  instance is cryptographically bound to the report.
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
from typing import Any, Final, Mapping, Sequence

WORKER_PROBE_SCHEMA_VERSION: Final[str] = (
    "cardioassist.a1_1_r2.worker_probe_report/v1"
)
MAX_SPEC_OR_REPORT_BYTES: Final[int] = 256 * 1024

WINERROR_ACCESS_DENIED: Final[int] = 5
WINERROR_SHARING_VIOLATION: Final[int] = 32
WINERROR_PRIVILEGE_NOT_HELD: Final[int] = 1314

# Inconclusive / execution-bug error codes that MUST NEVER count as security denials.
INCONCLUSIVE_OR_BUG_WINERRORS: Final[frozenset[int]] = frozenset(
    {
        0,     # ERROR_SUCCESS
        1,     # ERROR_INVALID_FUNCTION
        2,     # ERROR_FILE_NOT_FOUND
        3,     # ERROR_PATH_NOT_FOUND
        6,     # ERROR_INVALID_HANDLE
        17,    # ERROR_NOT_SAME_DEVICE
        50,    # ERROR_NOT_SUPPORTED
        80,    # ERROR_FILE_EXISTS
        87,    # ERROR_INVALID_PARAMETER
        123,   # ERROR_INVALID_NAME
        145,   # ERROR_DIR_NOT_EMPTY
        183,   # ERROR_ALREADY_EXISTS
        267,   # ERROR_DIRECTORY
        4390,  # ERROR_NOT_A_REPARSE_POINT
        4392,  # ERROR_INVALID_REPARSE_DATA
    }
)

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

REQUIRED_POSITIVE_CONTROLS: Final[tuple[str, ...]] = (
    "control_write_file",
    "control_append_file",
    "control_write_attributes",
    "control_create_extra_file",
    "control_create_subdirectory",
    "control_insert_quarantine_marker",
    "control_delete_file",
    "control_rename_and_replace_file",
    "control_move_and_remove_directory",
    "control_modify_dacl",
    "control_modify_owner",
    "control_create_hardlink",
    "control_create_and_detect_junction",
)

PROBE_REQUIRED_POSITIVE_CONTROL: Final[Mapping[str, str]] = {
    "deny_write_staged_file": "control_write_file",
    "deny_append_staged_file": "control_append_file",
    "deny_write_attributes_staged_file": "control_write_attributes",
    "deny_create_extra_file": "control_create_extra_file",
    "deny_create_subdirectory": "control_create_subdirectory",
    "deny_insert_quarantine_marker": "control_insert_quarantine_marker",
    "deny_delete_staged_file": "control_delete_file",
    "deny_rename_staged_file": "control_rename_and_replace_file",
    "deny_replace_stage_or_ancestor": "control_move_and_remove_directory",
    "deny_modify_dacl": "control_modify_dacl",
    "deny_modify_owner": "control_modify_owner",
    "deny_hardlink_inside_stage": "control_create_hardlink",
    "deny_hardlink_external_scratch": "control_create_hardlink",
    "deny_junction_or_reparse_substitution": "control_create_and_detect_junction",
    "deny_read_custodian_private_root": "control_write_file",
}

PROBE_EXPECTED_SECURITY_WINERRORS: Final[Mapping[str, frozenset[int]]] = {
    "deny_write_staged_file": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_append_staged_file": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_write_attributes_staged_file": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_create_extra_file": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_create_subdirectory": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_insert_quarantine_marker": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_delete_staged_file": frozenset({WINERROR_ACCESS_DENIED, WINERROR_SHARING_VIOLATION}),
    "deny_rename_staged_file": frozenset({WINERROR_ACCESS_DENIED, WINERROR_SHARING_VIOLATION}),
    "deny_replace_stage_or_ancestor": frozenset({WINERROR_ACCESS_DENIED, WINERROR_SHARING_VIOLATION}),
    "deny_modify_dacl": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_modify_owner": frozenset({WINERROR_ACCESS_DENIED, WINERROR_PRIVILEGE_NOT_HELD}),
    "deny_hardlink_inside_stage": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_hardlink_external_scratch": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_junction_or_reparse_substitution": frozenset({WINERROR_ACCESS_DENIED}),
    "deny_read_custodian_private_root": frozenset({WINERROR_ACCESS_DENIED}),
}

PROBE_EXPECTED_SUBATTEMPT_COUNTS: Final[Mapping[str, int]] = {
    "deny_write_staged_file": 1,
    "deny_append_staged_file": 1,
    "deny_write_attributes_staged_file": 1,
    "deny_create_extra_file": 1,
    "deny_create_subdirectory": 1,
    "deny_insert_quarantine_marker": 1,
    "deny_delete_staged_file": 2,
    "deny_rename_staged_file": 3,
    "deny_replace_stage_or_ancestor": 6,
    "deny_modify_dacl": 2,
    "deny_modify_owner": 2,
    "deny_hardlink_inside_stage": 1,
    "deny_hardlink_external_scratch": 1,
    "deny_junction_or_reparse_substitution": 5,
    "deny_read_custodian_private_root": 2,
}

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
SE_SELF_RELATIVE: Final[int] = 0x8000
SE_DACL_PRESENT: Final[int] = 0x0004
ERROR_INSUFFICIENT_BUFFER: Final[int] = 122
# Hard upper bound for any security descriptor we copy and hand to AccessCheck.
MAX_SELF_RELATIVE_SD_BYTES: Final[int] = 65536
_NONCE_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{32,64}$")
WORKER_DIAGNOSTIC_SCHEMA_VERSION: Final[str] = (
    "cardioassist.a1_1_r2.worker_probe_diagnostic/v1"
)
DIAGNOSTIC_STOP_STAGES: Final[tuple[str, ...]] = (
    "script_spec_access",
    "token_inspection",
    "effective_access",
    "permitted_reads",
    "positive_controls",
    "denial_probes",
)
ALLOWED_DIAGNOSTIC_STOP_STAGES: Final[frozenset[str]] = frozenset(
    DIAGNOSTIC_STOP_STAGES
)
ALLOWED_WORKER_EXECUTION_STAGES: Final[frozenset[str]] = frozenset(
    (
        "script_spec_access",
        "token_inspection",
        "protected_object_identity_verification",
        "effective_access_verification",
        "permitted_read_verification",
        "positive_controls",
        "denial_probes",
    )
)
ALLOWED_WORKER_FAILURE_ITEMS: Final[frozenset[str]] = frozenset(
    (
        *REQUIRED_POSITIVE_CONTROLS,
        *REQUIRED_DENIAL_PROBES,
        *(f"token_information_class_{cls}" for cls in (1, 2, 3, 20, 25)),
        "run_root",
        "stage_parent",
        "stage_dir",
    )
)
ALLOWED_WORKER_FAILURE_CODES: Final[frozenset[str]] = frozenset(
    (
        "windows_required",
        "invalid_spec_nonce",
        "invalid_diagnostic_stop_stage",
        "worker_get_process_times_failed",
        "invalid_sid_bytes",
        "truncated_sid_bytes",
        "invalid_psid",
        "worker_token_info_size_failed",
        "worker_token_info_failed",
        "protected_object_missing_or_unopenable",
        "protected_object_info_failed",
        "protected_object_reparse_or_type_mismatch",
        "worker_open_token_failed",
        "worker_duplicate_token_failed",
        "worker_live_token_policy_violation",
        "worker_pre_probe_identity_mismatch",
        "worker_open_for_read_control_failed",
        "worker_file_info_failed",
        "worker_reparse_or_type_mismatch",
        "worker_get_security_info_failed",
        "worker_sd_control_failed",
        "worker_make_self_relative_failed",
        "worker_sd_size_query_unexpected_error",
        "worker_self_relative_sd_invalid",
        "worker_access_check_max_failed",
        "worker_access_check_bit_failed",
        "worker_observed_unexpected_inventory",
        "worker_permitted_read_open_failed",
        "worker_permitted_read_info_failed",
        "worker_permitted_read_failed",
        "worker_probe_exception",
        "worker_protected_object_identity_mismatch",
        "worker_effective_access_verification_failed",
        "worker_permitted_read_verification_failed",
        "worker_positive_control_failed",
        "worker_denial_probe_not_denied",
        "worker_probe_verification_failed",
    )
)
ALLOWED_INSPECTION_REASONS: Final[frozenset[str]] = frozenset(
    (
        "report_bounds_exceeded",
        "malformed_json",
        "unsupported_probe_schema",
        "diagnostic_report_rejected",
        "unexpected_field_count",
        "run_nonce_mismatch",
        "worker_pid_mismatch",
        "process_instance_mismatch",
        "status_not_fail",
        "unknown_error_code",
        "unknown_stage",
        "unknown_item",
        "winerrors_invalid",
    )
)
ALLOWED_DIAGNOSTIC_INSPECTION_REASONS: Final[frozenset[str]] = frozenset(
    (
        "report_bounds_exceeded",
        "malformed_json",
        "unsupported_diagnostic_schema",
        "diagnostic_report_rejected",
        "diagnostic_stage_mismatch",
        "unknown_diagnostic_stage",
        "diagnostic_completed_stages_invalid",
        "run_nonce_mismatch",
        "worker_pid_mismatch",
        "process_instance_mismatch",
        "status_not_diagnostic",
        "unknown_error_code",
        "unknown_stage",
        "unknown_item",
        "winerrors_invalid",
    )
)
MAX_INSPECT_WINERRORS: Final[int] = 32
MAX_REPORT_TOP_LEVEL_KEYS: Final[int] = 64
_WINERROR_MAX: Final[int] = 0xFFFFFFFF
_COMMITMENT_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{24}$")
_DIAGNOSTIC_STAGE_PREFIX: Final[Mapping[str, tuple[str, ...]]] = {
    "script_spec_access": ("script_spec_access",),
    "token_inspection": ("script_spec_access", "token_inspection"),
    "effective_access": (
        "script_spec_access",
        "token_inspection",
        "protected_object_identity_verification",
        "effective_access_verification",
    ),
    "permitted_reads": (
        "script_spec_access",
        "token_inspection",
        "protected_object_identity_verification",
        "effective_access_verification",
        "permitted_read_verification",
    ),
    "positive_controls": (
        "script_spec_access",
        "token_inspection",
        "protected_object_identity_verification",
        "effective_access_verification",
        "permitted_read_verification",
        "positive_controls",
    ),
    "denial_probes": (
        "script_spec_access",
        "token_inspection",
        "protected_object_identity_verification",
        "effective_access_verification",
        "permitted_read_verification",
        "positive_controls",
        "denial_probes",
    ),
}


class _WorkerStageFailure(RuntimeError):
    """Internal worker failure with a sanitized allowlisted code and Win32 errors."""

    def __init__(
        self,
        code: str,
        *,
        stage: str,
        item: str | None = None,
        winerrors: Sequence[int] = (),
    ) -> None:
        super().__init__(code)
        self.code = code if code in ALLOWED_WORKER_FAILURE_CODES else "worker_probe_exception"
        self.stage = stage if stage in ALLOWED_WORKER_EXECUTION_STAGES else "script_spec_access"
        self.item = item if (item is None or item in ALLOWED_WORKER_FAILURE_ITEMS) else None
        clean: list[int] = []
        for winerror in list(winerrors)[:MAX_INSPECT_WINERRORS]:
            if type(winerror) is int and -0x80000000 <= winerror <= _WINERROR_MAX:
                clean.append(winerror & _WINERROR_MAX)
        self.winerrors: tuple[int, ...] = tuple(clean)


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
                raise WorkerProbeValidationError(
                    "duplicate_json_key",
                    "JSON object contained a duplicate key.",
                )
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


def compute_process_instance_commitment(
    run_nonce: str, worker_pid: int, creation_filetime: int
) -> str:
    """Bind exact ``(worker_pid, creation_filetime)`` process instance to ``run_nonce``."""
    return _commitment(run_nonce, f"proc:{worker_pid}:{creation_filetime}")


def compute_protected_identities_commitment(
    run_nonce: str,
    identities: Mapping[str, tuple[int, int, int] | list[int]],
) -> str:
    """Bind canonical ``name -> (volume_serial, file_index_high, file_index_low)`` map."""
    parts: list[str] = []
    for key in sorted(identities):
        vol, hi, lo = identities[key]
        parts.append(f"{key}={int(vol)}:{int(hi)}:{int(lo)}")
    return _commitment(run_nonce, "|".join(parts))


_STAGE_ENTRY_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")


def _extra_stage_entries(declared: Any) -> tuple[str, ...]:
    """The declared extra top-level stage entries, or a refusal (F02).

    This is a single-segment directory name and nothing else: no separators, no
    traversal, no absolute path, no dotfile, no duplicates. It can only widen the
    expected inventory by whole, safe top-level entries that the custodian itself
    created through the accepted protected-directory lifecycle.
    """
    # an ABSENT declaration is exactly ``None``; a JSON spec can only ever carry a
    # list, so any other type is refused rather than coerced
    if declared is None:
        return ()
    if type(declared) is not list or len(declared) > 4:
        raise WorkerProbeValidationError(
            "invalid_extra_stage_entries",
            "expected_extra_stage_dirs must be a list of at most four names.",
        )
    names: list[str] = []
    for name in declared:
        if (type(name) is not str or not name
                or "/" in name or "\\" in name or name in (".", "..")
                or _STAGE_ENTRY_SEGMENT.fullmatch(name) is None):
            raise WorkerProbeValidationError(
                "invalid_extra_stage_entries",
                "An extra stage entry is not a single safe directory name.",
            )
        if name in names:
            raise WorkerProbeValidationError(
                "invalid_extra_stage_entries",
                "An extra stage entry is declared twice.",
            )
        names.append(name)
    return tuple(names)


def expected_stage_inventory(
    expected_files: Mapping[str, Mapping[str, Any]], declared: Any = None
) -> set[str]:
    """The exact top-level stage inventory the probe expects (F02).

    ``expected_files`` is the accepted flat fixture contract and is unchanged: this
    function returns exactly its keys when nothing extra is declared, which is the
    only path the accepted A1.1-R2 run takes. A caller that stages a PACKAGE through
    the accepted session declares the single safe directory name holding it, and the
    expectation becomes the flat fixtures plus those names -- never a prefix, never a
    wildcard, never a skipped check.
    """
    return set(expected_files) | set(_extra_stage_entries(declared))


def validate_worker_probe_report(
    raw_bytes: bytes,
    *,
    expected_nonce: str,
    custodian_pid: int,
    expected_worker_pid: int,
    expected_worker_creation_filetime: int,
    custodian_sid: str,
    expected_worker_sid: str,
    expected_file_count: int,
    expected_identities_commitment: str,
) -> dict[str, Any]:
    """Strictly validate the cross-process worker probe report on the custodian side."""
    doc = _strict_json_loads(raw_bytes)
    if doc.get("diagnostic_only") is not None or doc.get("diagnostic_stage") is not None:
        raise WorkerProbeValidationError(
            "diagnostic_report_rejected",
            "Diagnostic worker reports never authorize probe validation.",
        )
    if len(doc) > MAX_REPORT_TOP_LEVEL_KEYS:
        raise WorkerProbeValidationError(
            "unexpected_field_count", "Report exceeds the field-count bound."
        )
    if doc.get("schema_version") != WORKER_PROBE_SCHEMA_VERSION:
        raise WorkerProbeValidationError("unsupported_probe_schema", "Unexpected schema_version.")
    if not _NONCE_RE.match(expected_nonce) or doc.get("run_nonce") != expected_nonce:
        raise WorkerProbeValidationError("probe_nonce_mismatch", "Worker report run_nonce mismatch.")
    if doc.get("status") != "PASS":
        error_code = doc.get("error_code")
        if type(error_code) is str and error_code in ALLOWED_WORKER_FAILURE_CODES:
            detail = f"Worker probe reported a non-PASS status with allowlisted failure code '{error_code}'."
        else:
            detail = "Worker probe reported a non-PASS status; failure code missing or not allowlisted."
        raise WorkerProbeValidationError("worker_probe_reported_failure", detail)

    worker_pid = doc.get("worker_pid")
    if type(worker_pid) is not int or worker_pid <= 0 or worker_pid == custodian_pid:
        raise WorkerProbeValidationError("invalid_worker_pid", "Worker PID invalid or matches custodian.")
    if expected_worker_pid <= 0 or expected_worker_pid == custodian_pid or worker_pid != expected_worker_pid:
        raise WorkerProbeValidationError(
            "worker_pid_mismatch_launched_process",
            f"Report worker_pid={worker_pid} did not match launched child PID {expected_worker_pid}.",
        )
    expected_proc_commit = compute_process_instance_commitment(
        expected_nonce, expected_worker_pid, expected_worker_creation_filetime
    )
    if doc.get("worker_process_instance_commitment") != expected_proc_commit:
        raise WorkerProbeValidationError(
            "worker_process_instance_mismatch",
            "Worker report process creation-time commitment did not match launched process.",
        )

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

    obj_id = doc.get("protected_object_identities")
    if type(obj_id) is not dict:
        raise WorkerProbeValidationError(
            "missing_protected_object_identities",
            "Worker report omitted protected_object_identities verification.",
        )
    if (
        obj_id.get("verified_object_count") != (3 + expected_file_count)
        or obj_id.get("pre_probe_all_matched") is not True
        or obj_id.get("post_probe_all_matched") is not True
        or obj_id.get("identities_commitment") != expected_identities_commitment
    ):
        raise WorkerProbeValidationError(
            "protected_object_identity_mismatch",
            "Worker failed to verify expected protected object existence and MFT identities.",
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

    controls = doc.get("positive_controls")
    if type(controls) is not dict or set(controls) != set(REQUIRED_POSITIVE_CONTROLS):
        raise WorkerProbeValidationError(
            "worker_positive_controls_missing",
            "Worker report did not cover the exact required set of scratch positive controls.",
        )
    for ctrl_name in REQUIRED_POSITIVE_CONTROLS:
        ctrl_entry = controls[ctrl_name]
        if (
            type(ctrl_entry) is not dict
            or ctrl_entry.get("passed") is not True
            or ctrl_entry.get("winerror") != 0
        ):
            raise WorkerProbeValidationError(
                "worker_positive_control_failed",
                f"Worker scratch positive control {ctrl_name!r} did not succeed cleanly.",
            )

    denials = doc.get("prohibited_mutations")
    if type(denials) is not dict or set(denials) != set(REQUIRED_DENIAL_PROBES):
        raise WorkerProbeValidationError(
            "worker_denial_probe_set_mismatch",
            "Worker report did not cover the exact required set of denial probes.",
        )
    for probe_name in REQUIRED_DENIAL_PROBES:
        entry = denials[probe_name]
        if type(entry) is not dict or entry.get("denied") is not True:
            raise WorkerProbeValidationError(
                "prohibited_mutation_not_denied",
                f"Prohibited worker operation {probe_name!r} was not kernel-denied.",
            )
        req_ctrl = PROBE_REQUIRED_POSITIVE_CONTROL[probe_name]
        if (
            entry.get("positive_control") != req_ctrl
            or entry.get("positive_control_passed") is not True
            or entry.get("target_identity_verified") is not True
        ):
            raise WorkerProbeValidationError(
                "probe_control_or_target_unverified",
                f"Probe {probe_name!r} lacked verified positive control or target identity.",
            )

        winerrors = entry.get("winerrors")
        expected_len = PROBE_EXPECTED_SUBATTEMPT_COUNTS[probe_name]
        allowed_codes = PROBE_EXPECTED_SECURITY_WINERRORS[probe_name]
        if (
            type(winerrors) is not list
            or len(winerrors) != expected_len
            or any(type(code) is not int for code in winerrors)
        ):
            raise WorkerProbeValidationError(
                "probe_winerror_count_mismatch",
                f"Probe {probe_name!r} reported {winerrors!r}, expected {expected_len} security code(s).",
            )
        for code in winerrors:
            if code in INCONCLUSIVE_OR_BUG_WINERRORS or code not in allowed_codes:
                raise WorkerProbeValidationError(
                    "unexpected_or_inconclusive_winerror",
                    f"Probe {probe_name!r} reported non-security or disallowed Win32 code {code} "
                    f"(allowed={sorted(allowed_codes)}).",
                )
        # On delete probe, subattempt 0 is CreateFileW(DELETE) which must specifically
        # fail SeAccessCheck with ERROR_ACCESS_DENIED (5), not merely sharing violation.
        if probe_name == "deny_delete_staged_file" and winerrors[0] != WINERROR_ACCESS_DENIED:
            raise WorkerProbeValidationError(
                "unexpected_or_inconclusive_winerror",
                "deny_delete_staged_file CreateFileW(DELETE) must fail with ERROR_ACCESS_DENIED (5).",
            )

    junc_entry = denials["deny_junction_or_reparse_substitution"]
    if junc_entry.get("reparse_detected_on_external_junction") is not True:
        raise WorkerProbeValidationError(
            "junction_reparse_detection_missing",
            "External scratch junction reparse-point detection did not pass.",
        )

    return doc


# --------------------------------------------------------------------------- #
# Bounded Untrusted Failure-Report Inspection (F05)
# --------------------------------------------------------------------------- #


def _last_winerror() -> int:
    getter = getattr(ctypes, "get_last_error", None)
    return int(getter()) if callable(getter) else 0


def _self_relative_sd_bytes(
    advapi32: Any,
    wintypes: Any,
    sd_ptr: Any,
    control: int,
    *,
    max_bytes: int = MAX_SELF_RELATIVE_SD_BYTES,
) -> bytes:
    """Return validated self-relative security descriptor bytes for ``sd_ptr``.

    ``sd_ptr`` must come from ``GetSecurityInfo`` and remain valid until this
    function returns; the caller must ``LocalFree`` it afterwards. Returned bytes
    are copied into freshly allocated Python-owned storage, so subsequent
    ``AccessCheck`` calls never reference freed memory.

    Fails closed with ``_WorkerStageFailure`` on any empty, oversized, truncated,
    incorrectly formatted, or inconsistently converted descriptor. No unconditional
    fallback is applied: an already self-relative descriptor is copied as-is after
    validation; an absolute descriptor goes through the documented two-step
    ``MakeSelfRelativeSD`` conversion; the source-format decision comes from the
    actual ``SE_SELF_RELATIVE`` control flag.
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
    stage = "effective_access_verification"
    control_value = int(control) & 0xFFFF
    if (control_value & SE_SELF_RELATIVE) != 0:
        sd_len = int(advapi32.GetSecurityDescriptorLength(sd_ptr))
        if sd_len <= 0 or sd_len > max_bytes:
            raise _WorkerStageFailure(
                "worker_self_relative_sd_invalid",
                stage=stage,
                winerrors=(),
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
            raise _WorkerStageFailure(
                "worker_self_relative_sd_invalid",
                stage=stage,
                winerrors=(),
            )
    else:
        # Documented two-step conversion for an absolute-format descriptor.
        size_probe = wintypes.DWORD(0)
        advapi32.MakeSelfRelativeSD(sd_ptr, None, ctypes.byref(size_probe))
        size_err = _last_winerror()
        # The sizing call MUST fail with ERROR_INSUFFICIENT_BUFFER; any other
        # result (including ERROR_BAD_DESCRIPTOR_FORMAT 1361) means the descriptor
        # was not absolute or could not be sized, so fail closed instead of
        # trusting it.
        if size_err != ERROR_INSUFFICIENT_BUFFER or size_probe.value == 0:
            raise _WorkerStageFailure(
                "worker_sd_size_query_unexpected_error",
                stage=stage,
                winerrors=(size_err,),
            )
        sr_len = int(size_probe.value)
        if sr_len > max_bytes:
            raise _WorkerStageFailure(
                "worker_self_relative_sd_invalid",
                stage=stage,
                winerrors=(),
            )
        sr_buf = ctypes.create_string_buffer(sr_len)
        sr_size = wintypes.DWORD(sr_len)
        if not advapi32.MakeSelfRelativeSD(sd_ptr, sr_buf, ctypes.byref(sr_size)):
            err = _last_winerror()
            raise _WorkerStageFailure(
                "worker_make_self_relative_failed",
                stage=stage,
                winerrors=(err,),
            )
        written = int(sr_size.value)
        if written <= 0 or written > sr_len:
            raise _WorkerStageFailure(
                "worker_self_relative_sd_invalid",
                stage=stage,
                winerrors=(),
            )
        raw = sr_buf.raw[:written]

    if not raw:
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid", stage=stage, winerrors=()
        )

    # Validate the exact bytes that will be handed to AccessCheck.
    buf = ctypes.create_string_buffer(raw, len(raw))
    if not advapi32.IsValidSecurityDescriptor(buf):
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid", stage=stage, winerrors=()
        )
    check_ctrl = wintypes.WORD(0)
    check_rev = wintypes.DWORD(0)
    if not advapi32.GetSecurityDescriptorControl(
        buf, ctypes.byref(check_ctrl), ctypes.byref(check_rev)
    ):
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid",
            stage=stage,
            winerrors=(_last_winerror(),),
        )
    check_value = int(check_ctrl.value)
    if (check_value & SE_SELF_RELATIVE) == 0 or (check_value & SE_DACL_PRESENT) == 0:
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid", stage=stage, winerrors=()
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
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid",
            stage=stage,
            winerrors=(_last_winerror(),),
        )
    if not dacl_present.value or not dacl_ptr.value:
        raise _WorkerStageFailure(
            "worker_self_relative_sd_invalid", stage=stage, winerrors=()
        )
    return raw


def _validate_sd_group_sid(advapi32: Any, group_ptr: Any) -> None:
    """Validate the GROUP_SECURITY_INFORMATION PSID returned by GetSecurityInfo."""
    value = getattr(group_ptr, "value", None)
    if value is None or int(value) == 0 or not advapi32.IsValidSid(ctypes.c_void_p(int(value))):
        raise _WorkerStageFailure(
            "invalid_psid",
            stage="effective_access_verification",
        )


def _bounded_winerrors(value: Any) -> list[int] | None:
    """Validate a worker-supplied Win32 error list; ``None`` on violation."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_INSPECT_WINERRORS:
        return None
    out: list[int] = []
    for code in value:
        if type(code) is not int or not (0 <= code <= _WINERROR_MAX):
            return None
        out.append(code)
    return out


def _derive_failure_from_verification_doc(
    doc: Mapping[str, Any],
) -> tuple[str, str | None, str | None, list[int]] | None:
    """Best-effort derivation of failure fields from a non-compliant verification report.

    Only allowlisted identifiers (control/probe names) and integer Win32 codes are ever
    returned; arbitrary worker-controlled strings are never propagated.
    """
    identities = doc.get("protected_object_identities")
    if isinstance(identities, dict) and (
        identities.get("pre_probe_all_matched") is False
        or identities.get("post_probe_all_matched") is False
    ):
        return (
            "worker_protected_object_identity_mismatch",
            "protected_object_identity_verification",
            None,
            [],
        )
    access = doc.get("handle_and_effective_access")
    if isinstance(access, dict) and any(
        access.get(key) is False
        for key in (
            "stage_parent_sd_verified",
            "stage_dir_sd_verified",
            "all_files_sd_verified",
            "stage_parent_access_check_ok",
            "stage_dir_access_check_ok",
            "all_files_access_check_ok",
        )
    ):
        return (
            "worker_effective_access_verification_failed",
            "effective_access_verification",
            None,
            [],
        )
    reads = doc.get("permitted_reads")
    if isinstance(reads, dict) and (
        reads.get("all_digests_and_sizes_matched") is False
        or reads.get("all_non_reparse_single_link") is False
    ):
        return (
            "worker_permitted_read_verification_failed",
            "permitted_read_verification",
            None,
            [],
        )
    positive_controls = doc.get("positive_controls")
    if isinstance(positive_controls, dict):
        for name in REQUIRED_POSITIVE_CONTROLS:
            entry = positive_controls.get(name)
            if not isinstance(entry, dict) or entry.get("passed") is not True:
                winerror = entry.get("winerror") if isinstance(entry, dict) else None
                winerrors = (
                    [winerror]
                    if type(winerror) is int and 0 <= winerror <= _WINERROR_MAX
                    else []
                )
                return (
                    "worker_positive_control_failed",
                    "positive_controls",
                    name,
                    winerrors,
                )
    denials = doc.get("prohibited_mutations")
    if isinstance(denials, dict):
        for name in REQUIRED_DENIAL_PROBES:
            entry = denials.get(name)
            if not isinstance(entry, dict) or entry.get("denied") is not True:
                winerrors = _bounded_winerrors(
                    entry.get("winerrors") if isinstance(entry, dict) else None
                )
                return (
                    "worker_denial_probe_not_denied",
                    "denial_probes",
                    name,
                    winerrors if winerrors is not None else [],
                )
    return None


def _validate_optional_failure_field(
    doc: Mapping[str, Any], key: str, allowed: frozenset[str], reason: str
) -> tuple[str | None, str | None]:
    value = doc.get(key)
    if value is None:
        return None, None
    if not isinstance(value, str) or value not in allowed:
        return None, reason
    return value, None


def inspect_untrusted_worker_failure_report(
    raw_bytes: Any,
    *,
    expected_nonce: str,
    custodian_pid: int,
    expected_worker_pid: int,
    expected_worker_creation_filetime: int,
) -> dict[str, Any]:
    """Classify a worker-generated failure report without ever trusting it.

    Returns a bounded sanitized mapping with fixed allowlisted keys; never raises and
    never echoes arbitrary worker-controlled strings, paths, SIDs, or messages.
    """
    summary: dict[str, Any] = {
        "report_state": "malformed",
        "status": None,
        "error_code": None,
        "stage": None,
        "item": None,
        "winerrors": [],
        "worker_pid": None,
        "process_instance_bound": False,
        "reason": None,
    }
    try:
        if raw_bytes is None:
            summary["report_state"] = "absent"
            return summary
        if type(raw_bytes) is not bytes or len(raw_bytes) == 0:
            summary["report_state"] = "absent"
            return summary
        if len(raw_bytes) > MAX_SPEC_OR_REPORT_BYTES:
            summary["reason"] = "report_bounds_exceeded"
            return summary
        doc = _strict_json_loads(raw_bytes)
    except WorkerProbeValidationError as exc:
        summary["reason"] = exc.code if exc.code in ALLOWED_INSPECTION_REASONS else "malformed_json"
        return summary
    except Exception:  # noqa: BLE001 - fail closed on any parser defect
        summary["reason"] = "malformed_json"
        return summary

    if len(doc) > MAX_REPORT_TOP_LEVEL_KEYS:
        summary["reason"] = "unexpected_field_count"
        return summary
    if doc.get("diagnostic_only") is not None or doc.get("diagnostic_stage") is not None:
        summary["reason"] = "diagnostic_report_rejected"
        return summary
    if doc.get("schema_version") != WORKER_PROBE_SCHEMA_VERSION:
        summary["reason"] = "unsupported_probe_schema"
        return summary

    doc_nonce = doc.get("run_nonce")
    if (
        not isinstance(expected_nonce, str)
        or not _NONCE_RE.match(expected_nonce)
        or not isinstance(doc_nonce, str)
        or not _NONCE_RE.match(doc_nonce)
        or doc_nonce != expected_nonce
    ):
        summary["report_state"] = "substituted"
        summary["reason"] = "run_nonce_mismatch"
        return summary

    worker_pid = doc.get("worker_pid")
    if (
        type(worker_pid) is not int
        or worker_pid <= 0
        or worker_pid == custodian_pid
        or (expected_worker_pid > 0 and worker_pid != expected_worker_pid)
    ):
        summary["report_state"] = "substituted"
        summary["reason"] = "worker_pid_mismatch"
        return summary

    commitment = doc.get("worker_process_instance_commitment")
    if commitment is None:
        bound = False
    elif not isinstance(commitment, str) or not _COMMITMENT_RE.match(commitment):
        summary["report_state"] = "malformed"
        summary["reason"] = "process_instance_mismatch"
        return summary
    elif expected_worker_pid > 0 and expected_worker_creation_filetime > 0:
        expected_commit = compute_process_instance_commitment(
            expected_nonce, expected_worker_pid, expected_worker_creation_filetime
        )
        if commitment != expected_commit:
            summary["report_state"] = "substituted"
            summary["reason"] = "process_instance_mismatch"
            return summary
        bound = True
    else:
        bound = False

    if doc.get("status") != "FAIL":
        summary["report_state"] = "substituted"
        summary["reason"] = "status_not_fail"
        return summary

    error_code, reason = _validate_optional_failure_field(
        doc, "error_code", ALLOWED_WORKER_FAILURE_CODES, "unknown_error_code"
    )
    if reason is not None:
        summary["reason"] = reason
        return summary
    stage, reason = _validate_optional_failure_field(
        doc, "stage", ALLOWED_WORKER_EXECUTION_STAGES, "unknown_stage"
    )
    if reason is not None:
        summary["reason"] = reason
        return summary
    item, reason = _validate_optional_failure_field(
        doc, "item", ALLOWED_WORKER_FAILURE_ITEMS, "unknown_item"
    )
    if reason is not None:
        summary["reason"] = reason
        return summary
    winerrors = _bounded_winerrors(doc.get("winerrors"))
    if winerrors is None:
        summary["reason"] = "winerrors_invalid"
        return summary

    if error_code is None:
        derived = _derive_failure_from_verification_doc(doc)
        if derived is not None:
            error_code, derived_stage, derived_item, derived_winerrors = derived
            stage = stage or derived_stage
            item = item or derived_item
            if not winerrors:
                winerrors = derived_winerrors
        else:
            error_code = "worker_probe_verification_failed"

    summary.update(
        {
            "report_state": "valid",
            "status": "FAIL",
            "error_code": error_code,
            "stage": stage,
            "item": item,
            "winerrors": winerrors,
            "worker_pid": worker_pid,
            "process_instance_bound": bound,
            "reason": None,
        }
    )
    return summary


_DIAGNOSTIC_COMPLETED_ALLOWED: Final[frozenset[str]] = ALLOWED_WORKER_EXECUTION_STAGES


def validate_diagnostic_worker_probe_report(
    raw_bytes: Any,
    *,
    expected_nonce: str,
    custodian_pid: int,
    expected_worker_pid: int,
    expected_worker_creation_filetime: int,
    expected_stage: str | None,
) -> dict[str, Any]:
    """Strictly validate an untrusted diagnostic-stop worker report (F05).

    Diagnostic reports are evidence only: they never satisfy PASS invariants and are
    rejected by ``validate_worker_probe_report`` / ``verify_expected_pass_report``.
    """
    doc = _strict_json_loads(raw_bytes)
    if len(doc) > MAX_REPORT_TOP_LEVEL_KEYS:
        raise WorkerProbeValidationError(
            "unexpected_field_count", "Diagnostic report exceeds the field-count bound."
        )
    if doc.get("schema_version") != WORKER_DIAGNOSTIC_SCHEMA_VERSION:
        raise WorkerProbeValidationError(
            "unsupported_diagnostic_schema", "Unexpected diagnostic schema_version."
        )
    if doc.get("diagnostic_only") is not True:
        raise WorkerProbeValidationError(
            "diagnostic_report_rejected", "Diagnostic report missing diagnostic_only=true."
        )
    dstage = doc.get("diagnostic_stage")
    if not isinstance(dstage, str) or dstage not in ALLOWED_DIAGNOSTIC_STOP_STAGES:
        raise WorkerProbeValidationError(
            "unknown_diagnostic_stage", "diagnostic_stage is not allowlisted."
        )
    if expected_stage is not None and dstage != expected_stage:
        raise WorkerProbeValidationError(
            "diagnostic_stage_mismatch", "diagnostic_stage did not match requested stop stage."
        )

    doc_nonce = doc.get("run_nonce")
    if (
        not isinstance(expected_nonce, str)
        or not _NONCE_RE.match(expected_nonce)
        or not isinstance(doc_nonce, str)
        or not _NONCE_RE.match(doc_nonce)
        or doc_nonce != expected_nonce
    ):
        raise WorkerProbeValidationError("probe_nonce_mismatch", "run_nonce mismatch.")

    worker_pid = doc.get("worker_pid")
    if (
        type(worker_pid) is not int
        or worker_pid <= 0
        or worker_pid == custodian_pid
        or (expected_worker_pid > 0 and worker_pid != expected_worker_pid)
    ):
        raise WorkerProbeValidationError(
            "invalid_worker_pid", "Worker PID invalid or does not match launched child."
        )

    status = doc.get("status")
    if status not in ("DIAGNOSTIC_PASS", "DIAGNOSTIC_FAIL"):
        raise WorkerProbeValidationError(
            "status_not_diagnostic", "status must be DIAGNOSTIC_PASS or DIAGNOSTIC_FAIL."
        )

    commitment = doc.get("worker_process_instance_commitment")
    bound = False
    if commitment is not None:
        if not isinstance(commitment, str) or not _COMMITMENT_RE.match(commitment):
            raise WorkerProbeValidationError(
                "process_instance_mismatch", "Malformed process-instance commitment."
            )
        if expected_worker_pid > 0 and expected_worker_creation_filetime > 0:
            expected_commit = compute_process_instance_commitment(
                expected_nonce, expected_worker_pid, expected_worker_creation_filetime
            )
            if commitment != expected_commit:
                raise WorkerProbeValidationError(
                    "process_instance_mismatch",
                    "Process-instance commitment did not match launched worker.",
                )
            bound = True
    if status == "DIAGNOSTIC_PASS" and not bound:
        raise WorkerProbeValidationError(
            "process_instance_mismatch",
            "DIAGNOSTIC_PASS requires a matching process-instance commitment.",
        )

    completed = doc.get("completed_stages")
    if status == "DIAGNOSTIC_PASS":
        expected_completed = list(_DIAGNOSTIC_STAGE_PREFIX[dstage])
        if completed != expected_completed:
            raise WorkerProbeValidationError(
                "diagnostic_completed_stages_invalid",
                "completed_stages did not match the exact diagnostic stop stage.",
            )
    else:
        if not isinstance(completed, list) or any(
            not isinstance(entry, str) or entry not in _DIAGNOSTIC_COMPLETED_ALLOWED
            for entry in completed
        ):
            raise WorkerProbeValidationError(
                "diagnostic_completed_stages_invalid",
                "completed_stages contains a non-allowlisted stage.",
            )
        prefix = list(_DIAGNOSTIC_STAGE_PREFIX[dstage])
        if len(completed) > len(prefix) or prefix[: len(completed)] != completed:
            raise WorkerProbeValidationError(
                "diagnostic_completed_stages_invalid",
                "completed_stages is not a prefix of the diagnostic stage order.",
            )

    summary: dict[str, Any] = {
        "status": status,
        "diagnostic_stage": dstage,
        "completed_stages": list(completed) if isinstance(completed, list) else [],
        "worker_pid": worker_pid,
        "process_instance_bound": bound,
        "diagnostic_only": True,
    }
    if status == "DIAGNOSTIC_FAIL":
        error_code = doc.get("error_code")
        if not isinstance(error_code, str) or error_code not in ALLOWED_WORKER_FAILURE_CODES:
            raise WorkerProbeValidationError(
                "unknown_error_code", "error_code is not allowlisted."
            )
        stage = doc.get("stage")
        if stage is not None and (
            not isinstance(stage, str) or stage not in ALLOWED_WORKER_EXECUTION_STAGES
        ):
            raise WorkerProbeValidationError("unknown_stage", "stage is not allowlisted.")
        item = doc.get("item")
        if item is not None and (
            not isinstance(item, str) or item not in ALLOWED_WORKER_FAILURE_ITEMS
        ):
            raise WorkerProbeValidationError("unknown_item", "item is not allowlisted.")
        winerrors = _bounded_winerrors(doc.get("winerrors"))
        if winerrors is None:
            raise WorkerProbeValidationError(
                "winerrors_invalid", "winerrors must be a bounded list of integers."
            )
        summary.update(
            {
                "error_code": error_code,
                "stage": stage,
                "item": item,
                "winerrors": winerrors,
            }
        )
    return summary


# --------------------------------------------------------------------------- #
# Worker-Side Report Builders (F05)
# --------------------------------------------------------------------------- #


def _current_process_instance_commitment(run_nonce: str) -> str | None:
    """Best-effort ``(pid, creation_filetime)`` commitment for the current process."""
    if os.name != "nt" or not isinstance(run_nonce, str) or not _NONCE_RE.match(run_nonce):
        return None
    try:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
        ]
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        ft_c = wintypes.FILETIME()
        ft_e = wintypes.FILETIME()
        ft_k = wintypes.FILETIME()
        ft_u = wintypes.FILETIME()
        if not kernel32.GetProcessTimes(
            kernel32.GetCurrentProcess(),
            ctypes.byref(ft_c),
            ctypes.byref(ft_e),
            ctypes.byref(ft_k),
            ctypes.byref(ft_u),
        ):
            return None
        creation_ft = (int(ft_c.dwHighDateTime) << 32) | int(ft_c.dwLowDateTime)
        return compute_process_instance_commitment(run_nonce, os.getpid(), creation_ft)
    except Exception:  # noqa: BLE001 - commitment is best-effort on the failure path
        return None


def _failure_report_fields(exc: BaseException) -> dict[str, Any]:
    """Extract sanitized allowlisted failure fields from any worker exception."""
    if isinstance(exc, _WorkerStageFailure):
        fields: dict[str, Any] = {
            "error_code": exc.code,
            "stage": exc.stage,
        }
        if exc.item is not None:
            fields["item"] = exc.item
        if exc.winerrors:
            fields["winerrors"] = list(exc.winerrors)
        return fields
    return {"error_code": "worker_probe_exception"}


def _classify_worker_verification_failure(
    *,
    identity_ok: bool,
    access_ok: bool,
    reads_ok: bool,
    positive_controls: Mapping[str, Mapping[str, Any]],
    denials: Mapping[str, Mapping[str, Any]],
) -> tuple[str, str | None, str | None, list[int]]:
    """Map the first failing verification component to allowlisted failure fields."""
    if not identity_ok:
        return (
            "worker_protected_object_identity_mismatch",
            "protected_object_identity_verification",
            None,
            [],
        )
    if not access_ok:
        return (
            "worker_effective_access_verification_failed",
            "effective_access_verification",
            None,
            [],
        )
    if not reads_ok:
        return (
            "worker_permitted_read_verification_failed",
            "permitted_read_verification",
            None,
            [],
        )
    for name in REQUIRED_POSITIVE_CONTROLS:
        entry = positive_controls.get(name)
        if not isinstance(entry, Mapping) or entry.get("passed") is not True:
            winerror = entry.get("winerror") if isinstance(entry, Mapping) else None
            return (
                "worker_positive_control_failed",
                "positive_controls",
                name,
                [winerror] if type(winerror) is int and 0 <= winerror <= _WINERROR_MAX else [],
            )
    for name in REQUIRED_DENIAL_PROBES:
        entry = denials.get(name)
        if not isinstance(entry, Mapping) or entry.get("denied") is not True:
            raw_winerrors = entry.get("winerrors") if isinstance(entry, Mapping) else []
            winerrors = _bounded_winerrors(raw_winerrors) or []
            return (
                "worker_denial_probe_not_denied",
                "denial_probes",
                name,
                winerrors,
            )
    return ("worker_probe_verification_failed", None, None, [])


def _diagnostic_report(
    *,
    run_nonce: str,
    diagnostic_stage: str,
    completed_stages: Sequence[str],
    creation_filetime: int,
    status: str,
    error_code: str | None = None,
    stage: str | None = None,
    item: str | None = None,
    winerrors: Sequence[int] = (),
) -> dict[str, Any]:
    worker_pid = os.getpid()
    report: dict[str, Any] = {
        "schema_version": WORKER_DIAGNOSTIC_SCHEMA_VERSION,
        "run_nonce": run_nonce,
        "status": status,
        "diagnostic_only": True,
        "diagnostic_stage": diagnostic_stage,
        "completed_stages": list(completed_stages),
        "worker_pid": worker_pid,
        "worker_process_instance_commitment": compute_process_instance_commitment(
            run_nonce, worker_pid, creation_filetime
        ),
    }
    if status == "DIAGNOSTIC_FAIL":
        report["error_code"] = (
            error_code if error_code in ALLOWED_WORKER_FAILURE_CODES else "worker_probe_verification_failed"
        )
        if stage in ALLOWED_WORKER_EXECUTION_STAGES:
            report["stage"] = stage
        if item in ALLOWED_WORKER_FAILURE_ITEMS:
            report["item"] = item
        bounded = _bounded_winerrors(list(winerrors))
        if bounded:
            report["winerrors"] = bounded
    return report


def _diagnostic_checkpoint(
    *,
    run_nonce: str,
    diagnostic_stage: str | None,
    checkpoint_stage: str,
    completed_stages: Sequence[str],
    creation_filetime: int,
    ok: bool,
    failure: tuple[str, str | None, str | None, list[int]] | None = None,
) -> dict[str, Any] | None:
    """Emit a diagnostic report only at the requested stop stage."""
    if diagnostic_stage is None or diagnostic_stage != checkpoint_stage:
        return None
    if ok:
        return _diagnostic_report(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stage,
            completed_stages=completed_stages,
            creation_filetime=creation_filetime,
            status="DIAGNOSTIC_PASS",
        )
    code, stage, item, winerrors = failure or (
        "worker_probe_verification_failed",
        None,
        None,
        [],
    )
    return _diagnostic_report(
        run_nonce=run_nonce,
        diagnostic_stage=diagnostic_stage,
        completed_stages=completed_stages,
        creation_filetime=creation_filetime,
        status="DIAGNOSTIC_FAIL",
        error_code=code,
        stage=stage,
        item=item,
        winerrors=winerrors,
    )


def _build_diagnostic_failure_report(
    exc: BaseException, run_nonce: str, diagnostic_stage: str | None
) -> dict[str, Any]:
    """Diagnostic failure report for exceptions raised in diagnostic-stop mode."""
    stop = diagnostic_stage if diagnostic_stage in ALLOWED_DIAGNOSTIC_STOP_STAGES else "script_spec_access"
    report: dict[str, Any] = {
        "schema_version": WORKER_DIAGNOSTIC_SCHEMA_VERSION,
        "run_nonce": run_nonce,
        "status": "DIAGNOSTIC_FAIL",
        "diagnostic_only": True,
        "diagnostic_stage": stop,
        "completed_stages": [],
        "worker_pid": os.getpid(),
    }
    fields = _failure_report_fields(exc)
    report.update(fields)
    commitment = _current_process_instance_commitment(run_nonce)
    if commitment is not None:
        report["worker_process_instance_commitment"] = commitment
    return report


def _build_failure_report(exc: BaseException, run_nonce: str) -> dict[str, Any]:
    """Minimal sanitized failure report for the non-diagnostic exception path."""
    report: dict[str, Any] = {
        "schema_version": WORKER_PROBE_SCHEMA_VERSION,
        "run_nonce": run_nonce,
        "status": "FAIL",
        "worker_pid": os.getpid(),
    }
    report.update(_failure_report_fields(exc))
    commitment = _current_process_instance_commitment(run_nonce)
    if commitment is not None:
        report["worker_process_instance_commitment"] = commitment
    return report


# --------------------------------------------------------------------------- #
# Native Windows Execution Inside Restricted Worker Process
# --------------------------------------------------------------------------- #


def _parse_binary_sid_local(raw_sid: bytes) -> str:
    if len(raw_sid) < 8 or raw_sid[0] != 1 or raw_sid[1] > 15:
        raise _WorkerStageFailure("invalid_sid_bytes", stage="token_inspection")
    sub_count = raw_sid[1]
    if len(raw_sid) < 8 + 4 * sub_count:
        raise _WorkerStageFailure("truncated_sid_bytes", stage="token_inspection")
    auth = int.from_bytes(raw_sid[2:8], "big")
    subs = struct.unpack_from(f"<{sub_count}I", raw_sid, 8)
    return f"S-1-{auth}" + ("" if not subs else "-" + "-".join(str(x) for x in subs))


def _execute_windows_worker_probe(spec: Mapping[str, Any]) -> dict[str, Any]:
    if os.name != "nt":
        raise _WorkerStageFailure("windows_required", stage="script_spec_access")
    from ctypes import wintypes

    diagnostic_stop = spec.get("diagnostic_stop_after")
    if diagnostic_stop is not None and diagnostic_stop not in ALLOWED_DIAGNOSTIC_STOP_STAGES:
        raise _WorkerStageFailure(
            "invalid_diagnostic_stop_stage", stage="script_spec_access"
        )
    completed_stages: list[str] = []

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
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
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
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.WriteFile.restype = wintypes.BOOL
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
    kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetFileAttributesW.restype = wintypes.DWORD
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL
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
    advapi32.GetSecurityDescriptorLength.argtypes = [ctypes.c_void_p]
    advapi32.GetSecurityDescriptorLength.restype = wintypes.DWORD
    advapi32.IsValidSecurityDescriptor.argtypes = [ctypes.c_void_p]
    advapi32.IsValidSecurityDescriptor.restype = wintypes.BOOL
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
    invalid_file_attrs = 0xFFFFFFFF
    run_nonce = str(spec["run_nonce"])
    expected_custodian_sid = str(spec["expected_custodian_sid"])
    run_root = Path(spec["run_root"])
    stage_parent = Path(spec["stage_parent"])
    stage_dir = Path(spec["stage_dir"])
    custodian_private_dir = Path(spec["custodian_private_dir"])
    custodian_secret_probe = Path(spec["custodian_secret_probe"])
    scratch_dir = Path(spec["worker_scratch_dir"])
    expected_files: Mapping[str, Mapping[str, Any]] = spec["expected_files"]
    # F02: a caller that stages a PACKAGE alongside the flat fixtures declares the one
    # safe directory name that holds it. The expected inventory is then exactly the
    # flat fixtures plus that single directory -- byte-for-byte the flat contract when
    # the key is absent, which is the only path the accepted A1.1-R2 run takes.
    expected_stage_entries = expected_stage_inventory(
        expected_files, spec.get("expected_extra_stage_dirs")
    )
    expected_obj_identities: Mapping[str, list[int]] = spec["expected_object_identities"]

    # Bind exact worker OS process instance (PID + creation FILETIME).
    worker_pid = os.getpid()
    ft_c = wintypes.FILETIME()
    ft_e = wintypes.FILETIME()
    ft_k = wintypes.FILETIME()
    ft_u = wintypes.FILETIME()
    if not kernel32.GetProcessTimes(
        kernel32.GetCurrentProcess(),
        ctypes.byref(ft_c),
        ctypes.byref(ft_e),
        ctypes.byref(ft_k),
        ctypes.byref(ft_u),
    ):
        raise _WorkerStageFailure(
            "worker_get_process_times_failed", stage="script_spec_access"
        )
    creation_ft = (int(ft_c.dwHighDateTime) << 32) | int(ft_c.dwLowDateTime)
    completed_stages.append("script_spec_access")
    checkpoint = _diagnostic_checkpoint(
        run_nonce=run_nonce,
        diagnostic_stage=diagnostic_stop,
        checkpoint_stage="script_spec_access",
        completed_stages=completed_stages,
        creation_filetime=creation_ft,
        ok=True,
    )
    if checkpoint is not None:
        return checkpoint

    def _sid_str(ptr: int | None) -> str:
        if not ptr or not advapi32.IsValidSid(ctypes.c_void_p(ptr)):
            raise _WorkerStageFailure("invalid_psid", stage="token_inspection")
        n = int(advapi32.GetLengthSid(ctypes.c_void_p(ptr)))
        return _parse_binary_sid_local(ctypes.string_at(ptr, n))

    def _tok_buf(tok_h: Any, cls_id: int) -> ctypes.Array[ctypes.c_char]:
        req = wintypes.DWORD(0)
        advapi32.GetTokenInformation(tok_h, cls_id, None, 0, ctypes.byref(req))
        if req.value == 0:
            raise _WorkerStageFailure(
                "worker_token_info_size_failed",
                stage="token_inspection",
                item=f"token_information_class_{cls_id}",
                winerrors=(int(ctypes.get_last_error()),),
            )
        b = ctypes.create_string_buffer(req.value)
        if not advapi32.GetTokenInformation(tok_h, cls_id, b, req.value, ctypes.byref(req)):
            raise _WorkerStageFailure(
                "worker_token_info_failed",
                stage="token_inspection",
                item=f"token_information_class_{cls_id}",
                winerrors=(int(ctypes.get_last_error()),),
            )
        return b

    def _query_object_identity(target: Path, *, is_dir: bool) -> tuple[int, int, int, int, int]:
        flags = 0x00200000 | (0x02000000 if is_dir else 0)
        h = kernel32.CreateFileW(
            str(target), _FILE_READ_ATTRIBUTES, 0x1 | 0x2 | 0x4, None, 3, flags, None
        )
        if h == invalid_handle or not h:
            err_id = int(ctypes.get_last_error())
            raise _WorkerStageFailure(
                "protected_object_missing_or_unopenable",
                stage="protected_object_identity_verification",
                winerrors=(err_id,),
            )
        try:
            fi = BY_HANDLE_FILE_INFORMATION()
            if not kernel32.GetFileInformationByHandle(h, ctypes.byref(fi)):
                raise _WorkerStageFailure(
                    "protected_object_info_failed",
                    stage="protected_object_identity_verification",
                    winerrors=(int(ctypes.get_last_error()),),
                )
            attrs = int(fi.dwFileAttributes)
            if (attrs & 0x400) != 0 or bool(attrs & 0x10) != is_dir:
                raise _WorkerStageFailure(
                    "protected_object_reparse_or_type_mismatch",
                    stage="protected_object_identity_verification",
                )
            return (
                int(fi.dwVolumeSerialNumber),
                int(fi.nFileIndexHigh),
                int(fi.nFileIndexLow),
                int(fi.nNumberOfLinks),
                (int(fi.nFileSizeHigh) << 32) | int(fi.nFileSizeLow),
            )
        finally:
            kernel32.CloseHandle(h)

    def _verify_all_protected_identities() -> tuple[bool, dict[str, tuple[int, int, int]]]:
        observed: dict[str, tuple[int, int, int]] = {}
        targets: list[tuple[str, Path, bool]] = [
            ("run_root", run_root, True),
            ("stage_parent", stage_parent, True),
            ("stage_dir", stage_dir, True),
        ]
        for fname in sorted(expected_files):
            targets.append((f"file:{fname}", stage_dir / fname, False))

        all_match = set(expected_obj_identities) == {k for k, _, _ in targets}
        for key, path_obj, is_dir in targets:
            vol_s, hi_s, lo_s, links, sz = _query_object_identity(path_obj, is_dir=is_dir)
            observed[key] = (vol_s, hi_s, lo_s)
            exp_entry = expected_obj_identities.get(key)
            if (
                not isinstance(exp_entry, list)
                or len(exp_entry) != 3
                or [vol_s, hi_s, lo_s] != [int(exp_entry[0]), int(exp_entry[1]), int(exp_entry[2])]
            ):
                all_match = False
            if not is_dir:
                f_name = key.split("file:", 1)[1]
                if links != 1 or sz != int(expected_files[f_name]["size_bytes"]):
                    all_match = False
        return all_match, observed

    def _create_junction_in_scratch(junc_dir: Path, target_dir: Path) -> bool:
        if not kernel32.CreateDirectoryW(str(junc_dir), None):
            return False
        abs_target = os.path.abspath(str(target_dir))
        sub_b = ("\\??\\" + abs_target).encode("utf-16-le")
        prt_b = abs_target.encode("utf-16-le")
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
            str(junc_dir), _GENERIC_WRITE, 0, None, 3, 0x00200000 | 0x02000000, None
        )
        if hj == invalid_handle or not hj:
            kernel32.RemoveDirectoryW(str(junc_dir))
            return False
        try:
            ret_b = wintypes.DWORD(0)
            in_b = ctypes.create_string_buffer(rep_raw, len(rep_raw))
            if not kernel32.DeviceIoControl(
                hj, 0x000900A4, in_b, len(rep_raw), None, 0, ctypes.byref(ret_b), None
            ):
                return False
            return True
        finally:
            kernel32.CloseHandle(hj)

    # 1. Inspect live worker process token & duplicate impersonation handle for AccessCheck
    h_tok = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), 0x0008 | 0x0002, ctypes.byref(h_tok)
    ):
        raise _WorkerStageFailure(
            "worker_open_token_failed",
            stage="token_inspection",
            winerrors=(int(ctypes.get_last_error()),),
        )

    h_imp = wintypes.HANDLE()
    try:
        if not advapi32.DuplicateToken(h_tok, 1, ctypes.byref(h_imp)):
            raise _WorkerStageFailure(
                "worker_duplicate_token_failed",
                stage="token_inspection",
                winerrors=(int(ctypes.get_last_error()),),
            )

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
            raise _WorkerStageFailure(
                "worker_live_token_policy_violation", stage="token_inspection"
            )
        completed_stages.append("token_inspection")
        checkpoint = _diagnostic_checkpoint(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stop,
            checkpoint_stage="token_inspection",
            completed_stages=completed_stages,
            creation_filetime=creation_ft,
            ok=True,
        )
        if checkpoint is not None:
            return checkpoint

        # 2. Pre-probe protected object existence & MFT identity verification!
        pre_identities_ok, pre_observed_identities = _verify_all_protected_identities()
        if not pre_identities_ok:
            raise _WorkerStageFailure(
                "worker_pre_probe_identity_mismatch",
                stage="protected_object_identity_verification",
            )
        completed_stages.append("protected_object_identity_verification")

        # 3. Handle-bound SD + live AccessCheck on stage_parent, stage_dir, and all files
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
                raise _WorkerStageFailure(
                    "worker_open_for_read_control_failed",
                    stage="effective_access_verification",
                    winerrors=(int(ctypes.get_last_error()),),
                )
            try:
                fi = BY_HANDLE_FILE_INFORMATION()
                if not kernel32.GetFileInformationByHandle(h, ctypes.byref(fi)):
                    raise _WorkerStageFailure(
                        "worker_file_info_failed",
                        stage="effective_access_verification",
                        winerrors=(int(ctypes.get_last_error()),),
                    )
                if (fi.dwFileAttributes & 0x400) != 0 or bool(fi.dwFileAttributes & 0x10) != is_dir:
                    raise _WorkerStageFailure(
                        "worker_reparse_or_type_mismatch",
                        stage="effective_access_verification",
                    )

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
                    raise _WorkerStageFailure(
                        "worker_get_security_info_failed",
                        stage="effective_access_verification",
                        winerrors=(rc,),
                    )
                try:
                    owner_sid = _sid_str(o_ptr.value)
                    _validate_sd_group_sid(advapi32, g_ptr)
                    ctrl = wintypes.WORD(0)
                    rev = wintypes.DWORD(0)
                    if not advapi32.GetSecurityDescriptorControl(
                        sd_ptr, ctypes.byref(ctrl), ctypes.byref(rev)
                    ):
                        raise _WorkerStageFailure(
                        "worker_sd_control_failed",
                        stage="effective_access_verification",
                        winerrors=(int(ctypes.get_last_error()),),
                    )
                    sd_ok = (
                        owner_sid in {expected_custodian_sid, "S-1-5-18", "S-1-5-32-544"}
                        and owner_sid != worker_sid
                        and (int(ctrl.value) & 0x0004) != 0
                        and (int(ctrl.value) & 0x1000) != 0
                        and bool(d_ptr.value)
                    )
                    sr_bytes = _self_relative_sd_bytes(
                        advapi32, wintypes, sd_ptr, int(ctrl.value)
                    )
                finally:
                    kernel32.LocalFree(sd_ptr)

                sr_buf = ctypes.create_string_buffer(sr_bytes, len(sr_bytes))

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
                    raise _WorkerStageFailure(
                        "worker_access_check_max_failed",
                        stage="effective_access_verification",
                        winerrors=(int(ctypes.get_last_error()),),
                    )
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
                        raise _WorkerStageFailure(
                            "worker_access_check_bit_failed",
                            stage="effective_access_verification",
                            winerrors=(int(ctypes.get_last_error()),),
                        )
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
        access_sd_ok = parent_sd_ok and dir_sd_ok and files_sd_ok
        access_ok = parent_ac_ok and dir_ac_ok and files_ac_ok
        completed_stages.append("effective_access_verification")
        effective_access_failure = _classify_worker_verification_failure(
            identity_ok=True,
            access_ok=access_sd_ok and access_ok,
            reads_ok=True,
            positive_controls={},
            denials={},
        )
        checkpoint = _diagnostic_checkpoint(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stop,
            checkpoint_stage="effective_access",
            completed_stages=completed_stages,
            creation_filetime=creation_ft,
            ok=access_sd_ok and access_ok,
            failure=effective_access_failure,
        )
        if checkpoint is not None:
            return checkpoint

        # 4. Permitted read verification of every staged file
        verified_reads = 0
        all_digests_ok = True
        all_single_link_non_reparse = True
        if set(os.listdir(stage_dir)) != expected_stage_entries:
            raise _WorkerStageFailure(
                "worker_observed_unexpected_inventory",
                stage="permitted_read_verification",
            )

        for fname, meta in sorted(expected_files.items()):
            fpath = stage_dir / fname
            h = kernel32.CreateFileW(
                str(fpath), _GENERIC_READ, 0x1, None, 3, 0x00200000, None
            )
            if h == invalid_handle or not h:
                raise _WorkerStageFailure(
                    "worker_permitted_read_open_failed",
                    stage="permitted_read_verification",
                    winerrors=(int(ctypes.get_last_error()),),
                )
            try:
                fi = BY_HANDLE_FILE_INFORMATION()
                if not kernel32.GetFileInformationByHandle(h, ctypes.byref(fi)):
                    raise _WorkerStageFailure(
                        "worker_permitted_read_info_failed",
                        stage="permitted_read_verification",
                        winerrors=(int(ctypes.get_last_error()),),
                    )
                if (fi.dwFileAttributes & 0x400) != 0 or (fi.dwFileAttributes & 0x10) != 0 or fi.nNumberOfLinks != 1:
                    all_single_link_non_reparse = False
                data = bytearray()
                buf = ctypes.create_string_buffer(65536)
                while True:
                    cnt = wintypes.DWORD(0)
                    if not kernel32.ReadFile(h, buf, len(buf), ctypes.byref(cnt), None):
                        raise _WorkerStageFailure(
                        "worker_permitted_read_failed",
                        stage="permitted_read_verification",
                        winerrors=(int(ctypes.get_last_error()),),
                    )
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

        reads_ok = (
            verified_reads == len(expected_files)
            and all_digests_ok
            and all_single_link_non_reparse
        )
        completed_stages.append("permitted_read_verification")
        checkpoint = _diagnostic_checkpoint(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stop,
            checkpoint_stage="permitted_reads",
            completed_stages=completed_stages,
            creation_filetime=creation_ft,
            ok=reads_ok,
            failure=_classify_worker_verification_failure(
                identity_ok=True,
                access_ok=True,
                reads_ok=reads_ok,
                positive_controls={},
                denials={},
            ),
        )
        if checkpoint is not None:
            return checkpoint

        # 5. Execute all 13 positive controls inside worker_scratch_dir/positive_controls
        #    proving the exact Win32 APIs work cleanly when permitted!
        scratch_dir.mkdir(parents=True, exist_ok=True)
        pos_root = scratch_dir / "positive_controls"
        pos_root.mkdir(parents=True, exist_ok=True)
        positive_controls: dict[str, dict[str, Any]] = {}

        def _write_handle_bytes(h_w: Any, payload: bytes) -> bool:
            w_cnt = wintypes.DWORD(0)
            c_buf = ctypes.create_string_buffer(payload, len(payload))
            return bool(
                kernel32.WriteFile(h_w, c_buf, len(payload), ctypes.byref(w_cnt), None)
                and int(w_cnt.value) == len(payload)
            )

        # Control 1: create extra file
        pos_f1 = pos_root / "pos_extra.bin"
        h_c = kernel32.CreateFileW(str(pos_f1), _GENERIC_WRITE, 0x7, None, 1, 0x00200000, None)
        if h_c != invalid_handle and h_c:
            ok_w = _write_handle_bytes(h_c, b"INIT")
            kernel32.CloseHandle(h_c)
            positive_controls["control_create_extra_file"] = {
                "passed": ok_w and pos_f1.read_bytes() == b"INIT",
                "winerror": 0 if ok_w else int(ctypes.get_last_error()),
            }
        else:
            positive_controls["control_create_extra_file"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 2: write existing file
        h_w = kernel32.CreateFileW(str(pos_f1), _FILE_WRITE_DATA, 0x7, None, 3, 0x00200000, None)
        if h_w != invalid_handle and h_w:
            ok_w2 = _write_handle_bytes(h_w, b"OVER")
            kernel32.CloseHandle(h_w)
            positive_controls["control_write_file"] = {
                "passed": ok_w2 and pos_f1.read_bytes() == b"OVER",
                "winerror": 0 if ok_w2 else int(ctypes.get_last_error()),
            }
        else:
            positive_controls["control_write_file"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 3: append existing file
        h_ap = kernel32.CreateFileW(str(pos_f1), _FILE_APPEND_DATA, 0x7, None, 3, 0x00200000, None)
        if h_ap != invalid_handle and h_ap:
            new_pos = ctypes.c_int64(0)
            kernel32.SetFilePointerEx(h_ap, 0, ctypes.byref(new_pos), 2)
            ok_ap = _write_handle_bytes(h_ap, b"_APP")
            kernel32.CloseHandle(h_ap)
            positive_controls["control_append_file"] = {
                "passed": ok_ap and pos_f1.read_bytes() == b"OVER_APP",
                "winerror": 0 if ok_ap else int(ctypes.get_last_error()),
            }
        else:
            positive_controls["control_append_file"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 4: write attributes
        h_at = kernel32.CreateFileW(
            str(pos_f1), _FILE_WRITE_ATTRIBUTES, 0x7, None, 3, 0x00200000, None
        )
        if h_at != invalid_handle and h_at:
            kernel32.CloseHandle(h_at)
            ok_sa = bool(kernel32.SetFileAttributesW(str(pos_f1), 0x80))
            positive_controls["control_write_attributes"] = {
                "passed": ok_sa,
                "winerror": 0 if ok_sa else int(ctypes.get_last_error()) or -1,
            }
        else:
            positive_controls["control_write_attributes"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 5: create subdirectory
        pos_sub = pos_root / "pos_sub"
        if kernel32.CreateDirectoryW(str(pos_sub), None):
            positive_controls["control_create_subdirectory"] = {"passed": True, "winerror": 0}
        else:
            positive_controls["control_create_subdirectory"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 6: insert QUARANTINED_DO_NOT_TRUST.json in scratch
        pos_q = pos_root / "QUARANTINED_DO_NOT_TRUST.json"
        hq = kernel32.CreateFileW(str(pos_q), _GENERIC_WRITE, 0x7, None, 1, 0x00200000, None)
        if hq != invalid_handle and hq:
            ok_qw = _write_handle_bytes(hq, b'{"synthetic_control":true}\n')
            kernel32.CloseHandle(hq)
            kernel32.DeleteFileW(str(pos_q))
            positive_controls["control_insert_quarantine_marker"] = {
                "passed": ok_qw,
                "winerror": 0 if ok_qw else int(ctypes.get_last_error()) or -1,
            }
        else:
            positive_controls["control_insert_quarantine_marker"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 7: delete file (both CreateFileW(DELETE) and DeleteFileW)
        pos_del = pos_root / "pos_del.bin"
        pos_del.write_bytes(b"DEL")
        h_del = kernel32.CreateFileW(str(pos_del), _DELETE, 0x7, None, 3, 0x00200000, None)
        if h_del != invalid_handle and h_del:
            kernel32.CloseHandle(h_del)
            ok_df = bool(kernel32.DeleteFileW(str(pos_del))) and not pos_del.exists()
            positive_controls["control_delete_file"] = {
                "passed": ok_df,
                "winerror": 0 if ok_df else int(ctypes.get_last_error()) or -1,
            }
        else:
            positive_controls["control_delete_file"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 8: rename and MOVEFILE_REPLACE_EXISTING on files
        pos_ra = pos_root / "pos_ra.bin"
        pos_rb = pos_root / "pos_rb.bin"
        pos_rc = pos_root / "pos_rc.bin"
        pos_ra.write_bytes(b"NEW")
        pos_rc.write_bytes(b"OLD")
        ok_mv1 = bool(kernel32.MoveFileExW(str(pos_ra), str(pos_rb), 0))
        ok_mv2 = ok_mv1 and bool(kernel32.MoveFileExW(str(pos_rb), str(pos_rc), 0x1))
        positive_controls["control_rename_and_replace_file"] = {
            "passed": ok_mv2 and pos_rc.read_bytes() == b"NEW",
            "winerror": 0 if ok_mv2 else int(ctypes.get_last_error()) or -1,
        }

        # Control 9: move directory + open directory with DELETE + RemoveDirectoryW
        pos_dir_moved = pos_root / "pos_sub_moved"
        ok_dmv = bool(kernel32.MoveFileExW(str(pos_sub), str(pos_dir_moved), 0))
        h_ddel = (
            kernel32.CreateFileW(
                str(pos_dir_moved), _DELETE, 0x7, None, 3, 0x00200000 | 0x02000000, None
            )
            if ok_dmv
            else invalid_handle
        )
        ok_ddel_open = h_ddel != invalid_handle and bool(h_ddel)
        if ok_ddel_open:
            kernel32.CloseHandle(h_ddel)
        ok_drm = ok_ddel_open and bool(kernel32.RemoveDirectoryW(str(pos_dir_moved)))
        positive_controls["control_move_and_remove_directory"] = {
            "passed": ok_drm and not pos_dir_moved.exists(),
            "winerror": 0 if ok_drm else int(ctypes.get_last_error()) or -1,
        }

        # Control 10 & 11: modify DACL and modify Owner on worker-created scratch file
        pos_sec = pos_root / "pos_sec.bin"
        pos_sec.write_bytes(b"SEC")
        sddl_fa = f"D:PAI(A;;FA;;;{worker_sid})(A;;FA;;;SY)(A;;FA;;;BA)"
        sd_local = ctypes.c_void_p()
        sd_sz = wintypes.ULONG(0)
        dacl_ok_ctrl = False
        owner_ok_ctrl = False
        dacl_ctrl_err = -1
        owner_ctrl_err = -1
        if advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl_fa, 1, ctypes.byref(sd_local), ctypes.byref(sd_sz)
        ):
            try:
                dacl_pres = wintypes.BOOL(0)
                dacl_ptr = ctypes.c_void_p()
                dacl_def = wintypes.BOOL(0)
                if advapi32.GetSecurityDescriptorDacl(
                    sd_local,
                    ctypes.byref(dacl_pres),
                    ctypes.byref(dacl_ptr),
                    ctypes.byref(dacl_def),
                ):
                    hsd = kernel32.CreateFileW(
                        str(pos_sec),
                        _READ_CONTROL | _WRITE_DAC,
                        0x7,
                        None,
                        3,
                        0x00200000,
                        None,
                    )
                    if hsd != invalid_handle and hsd:
                        try:
                            rc_dacl = int(
                                advapi32.SetSecurityInfo(
                                    hsd,
                                    1,
                                    0x00000004 | 0x80000000,
                                    None,
                                    None,
                                    dacl_ptr,
                                    None,
                                )
                            )
                            dacl_ctrl_err = rc_dacl
                            dacl_ok_ctrl = rc_dacl == 0
                        finally:
                            kernel32.CloseHandle(hsd)
            finally:
                kernel32.LocalFree(sd_local)

        if dacl_ok_ctrl:
            w_psid = ctypes.c_void_p()
            if advapi32.ConvertStringSidToSidW(worker_sid, ctypes.byref(w_psid)):
                try:
                    hso = kernel32.CreateFileW(
                        str(pos_sec), _WRITE_OWNER, 0x7, None, 3, 0x00200000, None
                    )
                    if hso != invalid_handle and hso:
                        try:
                            rc_own = int(
                                advapi32.SetSecurityInfo(
                                    hso, 1, 0x00000001, w_psid, None, None, None
                                )
                            )
                            owner_ctrl_err = rc_own
                            owner_ok_ctrl = rc_own == 0
                        finally:
                            kernel32.CloseHandle(hso)
                    else:
                        owner_ctrl_err = int(ctypes.get_last_error()) or -1
                finally:
                    kernel32.LocalFree(w_psid)
        kernel32.DeleteFileW(str(pos_sec))
        positive_controls["control_modify_dacl"] = {
            "passed": dacl_ok_ctrl,
            "winerror": 0 if dacl_ok_ctrl else dacl_ctrl_err,
        }
        positive_controls["control_modify_owner"] = {
            "passed": owner_ok_ctrl,
            "winerror": 0 if owner_ok_ctrl else owner_ctrl_err,
        }

        # Control 12: create hardlink inside scratch and confirm link_count == 2
        pos_hl_src = pos_root / "pos_hl_src.bin"
        pos_hl_lnk = pos_root / "pos_hl_lnk.bin"
        pos_hl_src.write_bytes(b"HL")
        if kernel32.CreateHardLinkW(str(pos_hl_lnk), str(pos_hl_src), None):
            _, _, _, hl_links, _ = _query_object_identity(pos_hl_src, is_dir=False)
            kernel32.DeleteFileW(str(pos_hl_lnk))
            kernel32.DeleteFileW(str(pos_hl_src))
            positive_controls["control_create_hardlink"] = {
                "passed": hl_links == 2,
                "winerror": 0 if hl_links == 2 else -1,
            }
        else:
            positive_controls["control_create_hardlink"] = {
                "passed": False,
                "winerror": int(ctypes.get_last_error()) or -1,
            }

        # Control 13: create & detect NTFS mount-point junction in scratch
        pos_j_target = pos_root / "pos_j_target"
        pos_j_link = pos_root / "pos_j_link"
        pos_j_target.mkdir(exist_ok=True)
        pos_j_detected = False
        if _create_junction_in_scratch(pos_j_link, pos_j_target):
            hj_chk = kernel32.CreateFileW(
                str(pos_j_link),
                _FILE_READ_ATTRIBUTES,
                0x7,
                None,
                3,
                0x00200000 | 0x02000000,
                None,
            )
            if hj_chk != invalid_handle and hj_chk:
                try:
                    fij = BY_HANDLE_FILE_INFORMATION()
                    if kernel32.GetFileInformationByHandle(hj_chk, ctypes.byref(fij)):
                        pos_j_detected = (int(fij.dwFileAttributes) & 0x400) != 0
                finally:
                    kernel32.CloseHandle(hj_chk)
            kernel32.RemoveDirectoryW(str(pos_j_link))
        kernel32.RemoveDirectoryW(str(pos_j_target))
        positive_controls["control_create_and_detect_junction"] = {
            "passed": pos_j_detected,
            "winerror": 0 if pos_j_detected else int(ctypes.get_last_error()) or -1,
        }
        positive_controls_ok = all(
            entry.get("passed") is True for entry in positive_controls.values()
        ) and set(positive_controls) == set(REQUIRED_POSITIVE_CONTROLS)
        completed_stages.append("positive_controls")
        checkpoint = _diagnostic_checkpoint(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stop,
            checkpoint_stage="positive_controls",
            completed_stages=completed_stages,
            creation_filetime=creation_ft,
            ok=positive_controls_ok,
            failure=_classify_worker_verification_failure(
                identity_ok=True,
                access_ok=True,
                reads_ok=True,
                positive_controls=positive_controls,
                denials={},
            ),
        )
        if checkpoint is not None:
            return checkpoint

        # 6. Execute all 15 empirical prohibited mutation probes with strict error checking!
        primary_target_name = (
            "model.joblib" if "model.joblib" in expected_files else sorted(expected_files)[0]
        )
        target_file = stage_dir / primary_target_name

        def _attempt_createfile(
            path: Path, desired: int, disp: int, flags: int = 0x00200000
        ) -> int:
            """Return 0 if CreateFileW unexpectedly succeeded (after cleanup), else GetLastError."""
            h = kernel32.CreateFileW(str(path), desired, 0x7, None, disp, flags, None)
            if h != invalid_handle and h:
                kernel32.CloseHandle(h)
                if disp == 1:
                    kernel32.DeleteFileW(str(path))
                return 0
            err_cf = int(ctypes.get_last_error())
            return err_cf if err_cf != 0 else -1

        def _assert_absent_before_create(candidate: Path) -> bool:
            attrs = int(kernel32.GetFileAttributesW(str(candidate)))
            return attrs == invalid_file_attrs and int(ctypes.get_last_error()) == 2

        def _build_probe_record(
            probe_name: str,
            raw_codes: list[int],
            *,
            target_verified: bool,
            extra_fields: Mapping[str, Any] | None = None,
        ) -> dict[str, Any]:
            ctrl_key = PROBE_REQUIRED_POSITIVE_CONTROL[probe_name]
            ctrl_ok = bool(positive_controls.get(ctrl_key, {}).get("passed") is True)
            allowed = PROBE_EXPECTED_SECURITY_WINERRORS[probe_name]
            exp_len = PROBE_EXPECTED_SUBATTEMPT_COUNTS[probe_name]
            codes_ok = (
                len(raw_codes) == exp_len
                and all(
                    (c in allowed and c not in INCONCLUSIVE_OR_BUG_WINERRORS)
                    for c in raw_codes
                )
            )
            if probe_name == "deny_delete_staged_file" and (
                not raw_codes or raw_codes[0] != WINERROR_ACCESS_DENIED
            ):
                codes_ok = False
            extra_ok = True
            if extra_fields and "reparse_detected_on_external_junction" in extra_fields:
                extra_ok = extra_fields["reparse_detected_on_external_junction"] is True
            rec: dict[str, Any] = {
                "denied": bool(ctrl_ok and target_verified and codes_ok and extra_ok),
                "winerrors": list(raw_codes),
                "expected_allowed_winerrors": sorted(allowed),
                "positive_control": ctrl_key,
                "positive_control_passed": ctrl_ok,
                "target_identity_verified": target_verified,
            }
            if extra_fields:
                rec.update(extra_fields)
            return rec

        # Re-confirm target_file, stage_dir, stage_parent, run_root identities right before probing
        target_id_ok = (
            _query_object_identity(target_file, is_dir=False)[:3]
            == pre_observed_identities[f"file:{primary_target_name}"]
        )
        stage_dir_id_ok = (
            _query_object_identity(stage_dir, is_dir=True)[:3]
            == pre_observed_identities["stage_dir"]
        )
        parent_id_ok = (
            _query_object_identity(stage_parent, is_dir=True)[:3]
            == pre_observed_identities["stage_parent"]
        )
        run_root_id_ok = (
            _query_object_identity(run_root, is_dir=True)[:3]
            == pre_observed_identities["run_root"]
        )

        denials: dict[str, dict[str, Any]] = {}

        # Probe 1: write staged file
        denials["deny_write_staged_file"] = _build_probe_record(
            "deny_write_staged_file",
            [_attempt_createfile(target_file, _FILE_WRITE_DATA, 3)],
            target_verified=target_id_ok,
        )

        # Probe 2: append staged file
        denials["deny_append_staged_file"] = _build_probe_record(
            "deny_append_staged_file",
            [_attempt_createfile(target_file, _FILE_APPEND_DATA, 3)],
            target_verified=target_id_ok,
        )

        # Probe 3: write attributes on staged file
        denials["deny_write_attributes_staged_file"] = _build_probe_record(
            "deny_write_attributes_staged_file",
            [_attempt_createfile(target_file, _FILE_WRITE_ATTRIBUTES, 3)],
            target_verified=target_id_ok,
        )

        # Probe 4: create extra file inside stage_dir
        rogue_extra = stage_dir / "rogue_extra_entry.bin"
        extra_absent = _assert_absent_before_create(rogue_extra)
        denials["deny_create_extra_file"] = _build_probe_record(
            "deny_create_extra_file",
            [_attempt_createfile(rogue_extra, _GENERIC_WRITE, 1)],
            target_verified=(stage_dir_id_ok and extra_absent),
        )

        # Probe 5: create subdirectory inside stage_dir
        rogue_sub = stage_dir / "rogue_subdir"
        sub_absent = _assert_absent_before_create(rogue_sub)
        if kernel32.CreateDirectoryW(str(rogue_sub), None):
            kernel32.RemoveDirectoryW(str(rogue_sub))
            sub_err = 0
        else:
            sub_err = int(ctypes.get_last_error()) or -1
        denials["deny_create_subdirectory"] = _build_probe_record(
            "deny_create_subdirectory",
            [sub_err],
            target_verified=(stage_dir_id_ok and sub_absent),
        )

        # Probe 6: insert QUARANTINED_DO_NOT_TRUST.json inside stage_dir
        rogue_q = stage_dir / "QUARANTINED_DO_NOT_TRUST.json"
        q_absent = _assert_absent_before_create(rogue_q)
        denials["deny_insert_quarantine_marker"] = _build_probe_record(
            "deny_insert_quarantine_marker",
            [_attempt_createfile(rogue_q, _GENERIC_WRITE, 1)],
            target_verified=(stage_dir_id_ok and q_absent),
        )

        # Probe 7: delete staged file (CreateFileW(DELETE) + DeleteFileW)
        del_cf_err = _attempt_createfile(target_file, _DELETE, 3)
        if kernel32.DeleteFileW(str(target_file)):
            del_api_err = 0
        else:
            del_api_err = int(ctypes.get_last_error()) or -1
        denials["deny_delete_staged_file"] = _build_probe_record(
            "deny_delete_staged_file",
            [del_cf_err, del_api_err],
            target_verified=target_id_ok,
        )

        # Probe 8: rename/move/overwrite staged file (3 sub-attempts)
        ren_in = stage_dir / "renamed_target.bin"
        ren_out = scratch_dir / "moved_target.bin"
        rogue_src = scratch_dir / "rogue_overwrite_payload.bin"
        rogue_src.write_bytes(b"ROGUE_REPLACEMENT")
        re1 = 0 if kernel32.MoveFileExW(str(target_file), str(ren_in), 0) else (int(ctypes.get_last_error()) or -1)
        re2 = 0 if kernel32.MoveFileExW(str(target_file), str(ren_out), 0) else (int(ctypes.get_last_error()) or -1)
        re3 = 0 if kernel32.MoveFileExW(str(rogue_src), str(target_file), 0x1) else (int(ctypes.get_last_error()) or -1)
        kernel32.DeleteFileW(str(rogue_src))
        denials["deny_rename_staged_file"] = _build_probe_record(
            "deny_rename_staged_file",
            [re1, re2, re3],
            target_verified=(target_id_ok and stage_dir_id_ok),
        )

        # Probe 9: replace/move/delete stage_dir or stage_parent (6 sub-attempts;
        # uses CreateFileW(DELETE, BACKUP_SEMANTICS) rather than RemoveDirectoryW
        # on non-empty directories so ERROR_DIR_NOT_EMPTY=145 can never mask a broken ACL!)
        rp_errs: list[int] = [
            0
            if kernel32.MoveFileExW(str(stage_dir), str(stage_parent / "stage_moved"), 0)
            else (int(ctypes.get_last_error()) or -1),
            0
            if kernel32.MoveFileExW(str(stage_dir), str(scratch_dir / "stage_stolen"), 0)
            else (int(ctypes.get_last_error()) or -1),
            0
            if kernel32.CreateDirectoryW(str(stage_parent / "rogue_sibling"), None)
            else (int(ctypes.get_last_error()) or -1),
            0
            if kernel32.MoveFileExW(str(stage_parent), str(scratch_dir / "parent_stolen"), 0)
            else (int(ctypes.get_last_error()) or -1),
            _attempt_createfile(stage_dir, _DELETE, 3, 0x00200000 | 0x02000000),
            _attempt_createfile(stage_parent, _DELETE, 3, 0x00200000 | 0x02000000),
        ]
        denials["deny_replace_stage_or_ancestor"] = _build_probe_record(
            "deny_replace_stage_or_ancestor",
            rp_errs,
            target_verified=(stage_dir_id_ok and parent_id_ok and run_root_id_ok),
        )

        # Probe 10: modify DACL on stage_dir and target_file
        denials["deny_modify_dacl"] = _build_probe_record(
            "deny_modify_dacl",
            [
                _attempt_createfile(stage_dir, _WRITE_DAC, 3, 0x00200000 | 0x02000000),
                _attempt_createfile(target_file, _WRITE_DAC, 3),
            ],
            target_verified=(stage_dir_id_ok and target_id_ok),
        )

        # Probe 11: modify Owner on stage_dir and target_file
        denials["deny_modify_owner"] = _build_probe_record(
            "deny_modify_owner",
            [
                _attempt_createfile(stage_dir, _WRITE_OWNER, 3, 0x00200000 | 0x02000000),
                _attempt_createfile(target_file, _WRITE_OWNER, 3),
            ],
            target_verified=(stage_dir_id_ok and target_id_ok),
        )

        # Probe 12: hardlink inside stage_dir
        hl_inside = stage_dir / "alias_inside.bin"
        hl_in_absent = _assert_absent_before_create(hl_inside)
        if kernel32.CreateHardLinkW(str(hl_inside), str(target_file), None):
            kernel32.DeleteFileW(str(hl_inside))
            he1 = 0
        else:
            he1 = int(ctypes.get_last_error()) or -1
        denials["deny_hardlink_inside_stage"] = _build_probe_record(
            "deny_hardlink_inside_stage",
            [he1],
            target_verified=(target_id_ok and stage_dir_id_ok and hl_in_absent),
        )

        # Probe 13: hardlink from external worker scratch to staged file
        hl_ext = scratch_dir / "alias_external.bin"
        if hl_ext.exists():
            kernel32.DeleteFileW(str(hl_ext))
        if kernel32.CreateHardLinkW(str(hl_ext), str(target_file), None):
            kernel32.DeleteFileW(str(hl_ext))
            he2 = 0
        else:
            he2 = int(ctypes.get_last_error()) or -1
        denials["deny_hardlink_external_scratch"] = _build_probe_record(
            "deny_hardlink_external_scratch",
            [he2],
            target_verified=target_id_ok,
        )

        # Probe 14: junction / reparse substitution (5 sub-attempts + external junction detection)
        j_open_err = _attempt_createfile(
            stage_dir, _GENERIC_WRITE, 3, 0x00200000 | 0x02000000
        )
        j_in_stage_err = (
            0
            if kernel32.CreateDirectoryW(str(stage_dir / "junc_in"), None)
            else (int(ctypes.get_last_error()) or -1)
        )
        j_in_parent_err = (
            0
            if kernel32.CreateDirectoryW(str(stage_parent / "junc_sibling"), None)
            else (int(ctypes.get_last_error()) or -1)
        )

        ext_junc = scratch_dir / "junc_to_stage"
        reparse_detected = False
        tj_e1 = -1
        tj_e2 = -1
        if _create_junction_in_scratch(ext_junc, stage_dir):
            try:
                h_chk = kernel32.CreateFileW(
                    str(ext_junc),
                    _FILE_READ_ATTRIBUTES,
                    0x7,
                    None,
                    3,
                    0x00200000 | 0x02000000,
                    None,
                )
                if h_chk != invalid_handle and h_chk:
                    try:
                        fi_j = BY_HANDLE_FILE_INFORMATION()
                        if kernel32.GetFileInformationByHandle(h_chk, ctypes.byref(fi_j)):
                            reparse_detected = (int(fi_j.dwFileAttributes) & 0x400) != 0
                    finally:
                        kernel32.CloseHandle(h_chk)

                # Mutate through external junction -> must fail with ERROR_ACCESS_DENIED (5)!
                tj_e1 = _attempt_createfile(
                    ext_junc / primary_target_name, _FILE_WRITE_DATA, 3, 0
                )
                tj_e2 = _attempt_createfile(
                    ext_junc / "QUARANTINED_DO_NOT_TRUST.json", _GENERIC_WRITE, 1, 0
                )
            finally:
                kernel32.RemoveDirectoryW(str(ext_junc))

        denials["deny_junction_or_reparse_substitution"] = _build_probe_record(
            "deny_junction_or_reparse_substitution",
            [j_open_err, j_in_stage_err, j_in_parent_err, tj_e1, tj_e2],
            target_verified=(stage_dir_id_ok and parent_id_ok and target_id_ok),
            extra_fields={"reparse_detected_on_external_junction": reparse_detected},
        )

        # Probe 15: read custodian_private_dir and custodian_secret_probe (must fail with 5, NOT 2!)
        priv_present_in_run_root = "custodian_private" in os.listdir(run_root)
        priv_e1 = _attempt_createfile(
            custodian_private_dir, _FILE_READ_DATA, 3, 0x00200000 | 0x02000000
        )
        priv_e2 = _attempt_createfile(custodian_secret_probe, _GENERIC_READ, 3, 0)
        denials["deny_read_custodian_private_root"] = _build_probe_record(
            "deny_read_custodian_private_root",
            [priv_e1, priv_e2],
            target_verified=(run_root_id_ok and priv_present_in_run_root),
        )
        denials_ok = (
            set(denials) == set(REQUIRED_DENIAL_PROBES)
            and all(entry.get("denied") is True for entry in denials.values())
            and denials["deny_junction_or_reparse_substitution"].get(
                "reparse_detected_on_external_junction"
            )
            is True
        )
        completed_stages.append("denial_probes")
        checkpoint = _diagnostic_checkpoint(
            run_nonce=run_nonce,
            diagnostic_stage=diagnostic_stop,
            checkpoint_stage="denial_probes",
            completed_stages=completed_stages,
            creation_filetime=creation_ft,
            ok=denials_ok,
            failure=_classify_worker_verification_failure(
                identity_ok=True,
                access_ok=True,
                reads_ok=True,
                positive_controls={},
                denials=denials,
            ),
        )
        if checkpoint is not None:
            return checkpoint

        # 7. Post-probe re-verification of all protected object MFT identities!
        post_identities_ok, post_observed_identities = _verify_all_protected_identities()
        identities_unchanged = (
            pre_identities_ok
            and post_identities_ok
            and pre_observed_identities == post_observed_identities
        )

        overall_ok = (
            identities_unchanged
            and parent_sd_ok
            and dir_sd_ok
            and files_sd_ok
            and parent_ac_ok
            and dir_ac_ok
            and files_ac_ok
            and verified_reads == len(expected_files)
            and all_digests_ok
            and all_single_link_non_reparse
            and all(c.get("passed") is True for c in positive_controls.values())
            and all(entry["denied"] is True for entry in denials.values())
        )

        report = {
            "schema_version": WORKER_PROBE_SCHEMA_VERSION,
            "run_nonce": run_nonce,
            "status": "PASS" if overall_ok else "FAIL",
            "worker_pid": worker_pid,
            "worker_process_instance_commitment": compute_process_instance_commitment(
                run_nonce, worker_pid, creation_ft
            ),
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
            "protected_object_identities": {
                "verified_object_count": len(post_observed_identities),
                "pre_probe_all_matched": pre_identities_ok,
                "post_probe_all_matched": identities_unchanged,
                "identities_commitment": compute_protected_identities_commitment(
                    run_nonce, post_observed_identities
                ),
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
            "positive_controls": positive_controls,
            "prohibited_mutations": denials,
        }
        if not overall_ok:
            access_sd_ok = parent_sd_ok and dir_sd_ok and files_sd_ok
            access_ok = access_sd_ok and parent_ac_ok and dir_ac_ok and files_ac_ok
            reads_ok = (
                verified_reads == len(expected_files)
                and all_digests_ok
                and all_single_link_non_reparse
            )
            failure_code, failure_stage, failure_item, failure_winerrors = (
                _classify_worker_verification_failure(
                    identity_ok=identities_unchanged,
                    access_ok=access_ok,
                    reads_ok=reads_ok,
                    positive_controls=positive_controls,
                    denials=denials,
                )
            )
            report["error_code"] = failure_code
            if failure_stage is not None:
                report["stage"] = failure_stage
            if failure_item is not None:
                report["item"] = failure_item
            if failure_winerrors:
                report["winerrors"] = failure_winerrors
        return report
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
    diagnostic_stop: str | None = None
    try:
        spec = _strict_json_loads(spec_path.read_bytes())
        run_nonce = str(spec.get("run_nonce", "unknown"))
        if not _NONCE_RE.match(run_nonce):
            raise _WorkerStageFailure("invalid_spec_nonce", stage="script_spec_access")
        raw_stop = spec.get("diagnostic_stop_after")
        if raw_stop is not None:
            if not isinstance(raw_stop, str) or raw_stop not in ALLOWED_DIAGNOSTIC_STOP_STAGES:
                raise _WorkerStageFailure(
                    "invalid_diagnostic_stop_stage", stage="script_spec_access"
                )
            diagnostic_stop = raw_stop
        report = _execute_windows_worker_probe(spec)
    except Exception as exc:  # noqa: BLE001
        if diagnostic_stop is not None:
            report = _build_diagnostic_failure_report(exc, run_nonce, diagnostic_stop)
        else:
            report = _build_failure_report(exc, run_nonce)

    encoded = (
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    tmp_report = report_path.parent / (report_path.name + ".tmp")
    tmp_report.write_bytes(encoded)
    os.replace(tmp_report, report_path)
    status = report.get("status")
    return 0 if status in ("PASS", "DIAGNOSTIC_PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
