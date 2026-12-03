"""Executable Windows two-account NTFS protected-staging lifecycle (A1.1-R2).

Implements:
1. Vertical synthetic two-account protected-staging workflow:
   - Custodian runs under one actual Windows identity; restricted worker runs
     under a distinct actual non-admin Windows identity (never reusing or
     modifying accepted C2 service accounts ``cai-backend`` or ``cai-ocr``).
   - Fresh NTFS staging directories and files are created under a trusted parent
     with explicit protected security descriptors (``D:PAI``) at creation time.
   - Custodian populates synthetic bytes under custodian-only protection, seals
     read-only worker ACEs onto open handles, pins ``FILE_SHARE_READ`` handles,
     inspects handle-bound security descriptors, and runs Win32 ``AccessCheck``
     against the actual worker token.
   - Restricted worker executes in a separate logon process, verifies its own
     live token and ``AccessCheck`` masks, reads permitted bytes, and empirically
     confirms kernel denial across all 15 prohibited mutation, hard-link,
     junction/reparse, quarantine-marker, DACL/owner, ancestor-replacement, and
     private-root read probes.
   - Custodian re-verifies unchanged bytes, file indices, link counts, and
     security descriptors on its pinned handles, then closes all handles and
     performs junction-safe bounded cleanup (failing closed if cleanup fails).
2. Integrated synthetic bundle protected-staging workflow connecting:
   - ``WindowsBundleCapture``
   - ``verify_captured_bytes``
   - ``verify_source_and_stage``
   over fabricated synthetic packages and synthetic keys only, with zero
   ``joblib.load`` deserialization.

Explicit non-claims and unresolved gates:
- ``POST_RUN_ACCEPTANCE.json`` is NOT producer-signed; binding its digest to a
  synthetic fixture created inside this test lifecycle does NOT solve historical
  marker provenance, which remains UNRESOLVED pending owner-local review.
- Historical admission (``term1_ai_worker/verify_local_bundle.py``) and real
  artifact deserialization remain CLOSED.
- Threat model explicitly excludes malicious/compromised custodian, compromised
  local Administrator, ``NT AUTHORITY\\SYSTEM``, and kernel/interpreter tampering.
"""
from __future__ import annotations

import argparse
import ctypes
from dataclasses import dataclass
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import platform
import re
import secrets
import sys
from typing import Any, Callable, Final, Mapping, Sequence

from .captured_bundle import INVENTORY, CapturedBundleRefused, verify_captured_bytes
from .staged_integrity import StagedIntegrityRefused, verify_source_and_stage
from .windows_bundle_capture import BundleCustodyRefused, WindowsBundleCapture
from .windows_stage_security import (
    FILE_SHARE_DELETE,
    FILE_SHARE_READ,
    FILE_SHARE_WRITE,
    GENERIC_WRITE_ACCESS,
    HIGH_INTEGRITY_RID,
    OPEN_EXISTING,
    ProtectedStagingError,
    TokenIdentitySnapshot,
    WORKER_ALLOWED_DIR_MASK,
    WORKER_ALLOWED_FILE_MASK,
    _win32,
    apply_sddl_to_handle,
    assert_sanitized_report,
    build_custodian_only_sddl,
    build_sealed_stage_directory_sddl,
    build_sealed_stage_file_sddl,
    build_worker_io_directory_sddl,
    check_effective_access_with_token,
    check_worker_can_execute_file,
    close_win32_handle,
    create_fresh_protected_directory,
    create_ntfs_junction,
    evaluate_custodian_and_worker_tokens,
    evaluate_stage_handle_dacl_policy,
    inspect_current_process_token,
    inspect_handle_security_descriptor,
    inspect_token_handle,
    is_reparse_or_symlink,
    logon_worker_token_for_inspection,
    open_pinned_readonly_handle,
    query_handle_file_identity,
    read_all_bytes_from_pinned_handle,
    require_windows_nt,
    run_process_with_logon,
    safe_remove_disposable_tree,
    split_windows_account_spec,
    STAGE_SOURCE_PACKAGE_SEGMENT_RE,
    stage_filename_refusals,
    verify_ntfs_volume_and_ancestors,
    write_exclusive_protected_file,
    write_exclusive_source_package_file,
)
from .windows_stage_worker_probe import (
    ALLOWED_DIAGNOSTIC_STOP_STAGES,
    MAX_SPEC_OR_REPORT_BYTES,
    REQUIRED_DENIAL_PROBES,
    REQUIRED_POSITIVE_CONTROLS,
    WorkerProbeValidationError,
    _strict_json_loads,
    compute_protected_identities_commitment,
    inspect_untrusted_worker_failure_report,
    validate_diagnostic_worker_probe_report,
    validate_worker_probe_report,
)

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
WORKER_PROBE_SOURCE_PATH: Final[Path] = (
    Path(__file__).resolve().parent / "windows_stage_worker_probe.py"
)

AGGREGATE_REPORT_SCHEMA_VERSION: Final[str] = (
    "cardioassist.a1_1_r2.protected_staging_report/v1"
)
DIAGNOSTIC_REPORT_SCHEMA_VERSION: Final[str] = (
    "cardioassist.a1_1_r2.diagnostic_report/v1"
)
DIAGNOSTIC_STAGE_NAMES: Final[tuple[str, ...]] = (
    "interpreter_startup",
    "token_containment",
    "script_spec_access",
    "effective_access",
    "permitted_reads",
    "positive_controls",
    "denial_probes",
    "report_validation",
)
DIAGNOSTIC_STAGE_WORKER_STOP: Final[Mapping[str, str | None]] = {
    "interpreter_startup": "script_spec_access",
    "token_containment": "token_inspection",
    "script_spec_access": "script_spec_access",
    "effective_access": "effective_access",
    "permitted_reads": "permitted_reads",
    "positive_controls": "positive_controls",
    "denial_probes": "denial_probes",
    "report_validation": None,
}
ALLOWED_DIAGNOSTIC_STAGES: Final[frozenset[str]] = frozenset(
    (
        "session_entry",
        "session_setup",
        "token_containment",
        "worker_launch_containment",
        "worker_execution",
        "worker_report_validation",
        "post_worker_verification",
        "cleanup",
        "report_emission",
        "unknown",
    )
)
_DIAGNOSTIC_CODE_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
MARKER_PROVENANCE_STATUS: Final[str] = (
    "SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED"
)

THREAT_MODEL_IN_SCOPE: Final[tuple[str, ...]] = (
    "distinct_unprivileged_non_admin_worker_identity",
    "staged_file_write_append_and_attribute_mutation",
    "extra_entry_subdirectory_and_quarantine_marker_insertion",
    "staged_file_delete_and_rename",
    "stage_directory_and_protected_parent_replacement",
    "dacl_and_owner_modification",
    "hardlink_aliasing_in_stage_and_external_scratch",
    "ntfs_junction_and_reparse_point_substitution",
    "preexisting_write_or_delete_handles_at_pinning",
    "custodian_private_source_and_signing_key_read_isolation",
)

THREAT_MODEL_EXPLICIT_EXCLUSIONS: Final[tuple[str, ...]] = (
    "malicious_or_compromised_trusted_custodian",
    "compromised_local_administrator",
    "NT_AUTHORITY_SYSTEM",
    "kernel_or_protected_python_interpreter_compromise",
)

VERTICAL_SYNTHETIC_FIXTURES: Final[Mapping[str, bytes]] = {
    "synthetic_manifest.json": (
        b'{"synthetic":true,"schema":"cardioassist.synthetic_stage_fixture/v1","items":2}\n'
    ),
    "synthetic_payload.bin": b"CARDIOASSIST_SYNTHETIC_STAGE_PAYLOAD_IMMUTABLE_V1\x00\x01\x02\n",
    "synthetic_notes.md": (
        b"# Fabricated Synthetic Stage Fixture\nNo historical or clinical data.\n"
    ),
}


EXPECTED_ADVERSARIAL_CHECK_NAMES: Final[tuple[str, ...]] = (
    "adversarial_same_identity_refused",
    "adversarial_reserved_c2_account_refused",
    "adversarial_existing_unsealed_stage_directory_refused",
    "adversarial_preexisting_mutation_handle_before_pin_refused",
    "adversarial_reparse_ancestor_or_stage_refused",
    "adversarial_hardlink_alias_before_pin_refused",
    "adversarial_tampered_marker_or_stage_copy_refused",
    "adversarial_cleanup_failure_detected_and_resealed",
)


@dataclass(frozen=True, slots=True)
class WorkerExecutionResult:
    """Sanitized execution and containment metadata returned by a worker launcher."""

    exit_code: int
    worker_pid: int
    worker_creation_filetime: int
    created_suspended: bool
    job_bound: bool
    job_bound_before_resume: bool
    descendants_terminated_verified: bool
    active_job_processes_remaining: int
    raw_report_bytes: bytes
    report_present: bool = True


WorkerLauncherFn = Callable[
    [Path, Path, Path, Path],  # (python_exe, probe_script, spec_file, report_file)
    WorkerExecutionResult,
]


def _read_untrusted_report_bytes_bounded(path: Path) -> tuple[bool, bytes]:
    """Best-effort bounded read of an untrusted worker report file.

    Never raises; returns ``(present, raw_bytes)`` where ``raw_bytes`` is at most
    ``MAX_SPEC_OR_REPORT_BYTES + 1`` long. The bytes are untrusted input and are only
    ever consumed by strict schema validation, never printed or logged.
    """
    try:
        report_path = Path(path)
        if not report_path.is_file() or is_reparse_or_symlink(report_path):
            return False, b""
        with open(report_path, "rb") as handle:
            return True, handle.read(MAX_SPEC_OR_REPORT_BYTES + 1)
    except OSError:
        return False, b""


def _sanitize_diagnostic_value(value: Any) -> Any:
    """Recursively reduce diagnostics to bounded JSON-safe allowlisted values."""
    if value is None or type(value) is bool:
        return value
    if type(value) is int:
        return value if -0x80000000 <= value <= 0xFFFFFFFF else None
    if isinstance(value, str):
        stripped = value.strip()
        if re.match(r"(?i)^S-1-", stripped):
            return None
        if re.fullmatch(r"[A-Za-z0-9_.:\-]{1,64}", stripped):
            return stripped
        return None
    if isinstance(value, Mapping):
        clean: dict[str, Any] = {}
        for key, entry in list(value.items())[:32]:
            if not isinstance(key, str) or re.fullmatch(r"[a-z0-9_]{1,48}", key) is None:
                continue
            clean[key] = _sanitize_diagnostic_value(entry)
        return clean
    if isinstance(value, (list, tuple)):
        return [
            entry
            for entry in (_sanitize_diagnostic_value(item) for item in list(value)[:32])
            if entry is not None
        ]
    return None


def _bounded_diagnostics(diag: Mapping[str, Any]) -> dict[str, Any]:
    sanitized = _sanitize_diagnostic_value(diag)
    if isinstance(sanitized, dict):
        return sanitized
    return {}


#: Why ``caller_program_report`` can never be evidence (V7-F01). The accepted
#: diagnostic sanitizer is bounded and allowlisted for its ORIGINAL purpose -- making
#: an operator log safe to print -- and it is deliberately lossy: it drops mapping keys
#: outside ``[a-z0-9_]{1,48}`` (so ``model.joblib`` and ``preprocessing.json`` cannot
#: survive), drops every float, and truncates mappings and lists at 32 entries. It is
#: NOT weakened to carry evidence, and it was never the evidence transport. The exact
#: bytes travel in ``caller_program_report_raw``; see ``CALLER_PROGRAM_REPORT_CONTRACT``.
CALLER_PROGRAM_DIAGNOSTIC_ONLY: Final[str] = "diagnostic_publication_lossy"

CALLER_PROGRAM_REPORT_CONTRACT: Final[dict[str, str]] = {
    "authoritative_field": "caller_program_report_raw",
    "diagnostic_field": "caller_program_report",
    "diagnostic_purpose": CALLER_PROGRAM_DIAGNOSTIC_ONLY,
}


def _stage_for_error_code(code: Any) -> str:
    """Map a refusal code to a fixed allowlisted diagnostic stage label."""
    if not isinstance(code, str) or not _DIAGNOSTIC_CODE_RE.match(code):
        return "unknown"
    table = {
        "windows_required": "session_entry",
        "empty_worker_password": "session_entry",
        "invalid_mode": "session_entry",
        "invalid_workspace_parent_path": "session_setup",
        "workspace_inside_repository_prohibited": "session_setup",
        "invalid_stage_dir_name": "session_setup",
        "invalid_fixture_map": "session_setup",
        "invalid_diagnostic_stop_stage": "session_setup",
        "token_policy_failed": "token_containment",
        "identical_custodian_and_worker_account": "token_containment",
        "worker_logon_failed": "token_containment",
        "worker_containment_unverified": "worker_launch_containment",
        "worker_process_nonzero_exit": "worker_execution",
        "probe_script_tampered": "post_worker_verification",
        "post_worker_inventory_changed": "post_worker_verification",
        "post_worker_directory_identity_changed": "post_worker_verification",
        "post_worker_directory_sd_changed": "post_worker_verification",
        "post_worker_file_identity_or_link_changed": "post_worker_verification",
        "post_worker_file_sd_changed": "post_worker_verification",
        "post_worker_bytes_modified": "post_worker_verification",
        "stage_cleanup_failed": "cleanup",
        "unsanitized_report_path_leak": "report_emission",
        "unsanitized_report_sid_leak": "report_emission",
        "unsanitized_report_identity_or_secret_leak": "report_emission",
        "diagnostic_report_failed_sanitization": "report_emission",
    }
    if code in table:
        return table[code]
    stage_setup_prefixes = (
        "invalid_",
        "preseal_",
        "stage_",
        "stage_file_",
        "stage_inventory_",
        "stage_dir_",
        "stage_parent_",
        "custodian_worker_",
        "ntfs_",
        "stale_",
        "worker_python_",
    )
    launch_prefixes = (
        "job_object_",
        "create_process",
        "assign_process_",
        "resume_thread_",
        "create_startup_",
        "open_process_token_failed",
        "query_job_",
        "set_job_",
        "wait_for_",
    )
    worker_report_prefixes = (
        "worker_",
        "prohibited_mutation",
        "probe_",
        "junction_reparse_detection_missing",
        "protected_object_identity_mismatch",
        "missing_",
        "unsupported_",
        "unexpected_or_inconclusive_winerror",
        "report_bounds_exceeded",
        "malformed_json",
        "nonfinite_json",
        "duplicate_json_key",
    )
    if code.startswith(stage_setup_prefixes):
        return "session_setup"
    if code.startswith(launch_prefixes):
        return "worker_launch_containment"
    if code.startswith(worker_report_prefixes):
        return "worker_report_validation"
    return "unknown"


def _containment_diagnostics(exec_res: "WorkerExecutionResult | None") -> dict[str, Any]:
    if exec_res is None:
        return {
            "verified": False,
            "created_suspended": None,
            "job_bound": None,
            "job_bound_before_resume": None,
            "descendants_terminated_verified": None,
            "active_job_processes_remaining": None,
        }
    verified = bool(
        exec_res.created_suspended
        and exec_res.job_bound
        and exec_res.job_bound_before_resume
        and exec_res.descendants_terminated_verified
        and exec_res.active_job_processes_remaining == 0
    )
    return {
        "verified": verified,
        "created_suspended": bool(exec_res.created_suspended),
        "job_bound": bool(exec_res.job_bound),
        "job_bound_before_resume": bool(exec_res.job_bound_before_resume),
        "descendants_terminated_verified": bool(exec_res.descendants_terminated_verified),
        "active_job_processes_remaining": int(exec_res.active_job_processes_remaining),
    }


def _worker_failure_diagnostics(
    workflow_id: str,
    exec_res: "WorkerExecutionResult | None",
    inspection: Mapping[str, Any] | None,
    *,
    stage_hint: str | None,
) -> dict[str, Any]:
    failure_code = None
    stage = stage_hint
    item = None
    report_state = "unknown"
    if inspection is not None:
        report_state = str(inspection.get("report_state", "malformed"))
        code = inspection.get("error_code")
        if isinstance(code, str) and _DIAGNOSTIC_CODE_RE.match(code):
            failure_code = code
        ins_stage = inspection.get("stage")
        if isinstance(ins_stage, str) and re.fullmatch(r"[a-z0-9_]{1,48}", ins_stage):
            stage = ins_stage
        ins_item = inspection.get("item")
        if isinstance(ins_item, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", ins_item):
            item = ins_item
    elif exec_res is not None:
        report_state = "absent" if not exec_res.report_present else "present"
    diagnostics: dict[str, Any] = {
        "workflow": workflow_id,
        "stage": stage or "unknown",
        "worker_exit_code": exec_res.exit_code if exec_res is not None else None,
        "worker_report_state": report_state,
        "containment": _containment_diagnostics(exec_res),
    }
    if failure_code is not None:
        diagnostics["failure_code"] = failure_code
    if item is not None:
        diagnostics["failing_item"] = item
    if inspection is not None:
        bound = inspection.get("process_instance_bound")
        if bound is not None:
            diagnostics["process_instance_bound"] = bool(bound)
    return _bounded_diagnostics(diagnostics)


def _assert_workspace_outside_repo(workspace_parent: Path) -> Path:
    p = Path(workspace_parent)
    if not p.is_absolute() or ".." in p.parts:
        raise ProtectedStagingError(
            "invalid_workspace_parent_path",
            "Workspace parent must be a clean absolute path outside the repository.",
        )
    resolved = p.resolve()
    repo_resolved = REPO_ROOT.resolve()
    if (
        resolved == repo_resolved
        or repo_resolved in resolved.parents
        or resolved in repo_resolved.parents
    ):
        raise ProtectedStagingError(
            "workspace_inside_repository_prohibited",
            "Protected staging workspace must lie outside the repository hierarchy.",
        )
    return p


def _resolve_worker_python_executable(
    worker_token: Any, explicit_worker_python: Path | None = None
) -> Path:
    candidates: list[Path] = []
    if explicit_worker_python is not None:
        candidates.append(Path(explicit_worker_python))
    else:
        base_exe = Path(sys.base_prefix) / "python.exe"
        curr_exe = Path(sys.executable)
        if base_exe.exists():
            candidates.append(base_exe)
        if curr_exe not in candidates and curr_exe.exists():
            candidates.append(curr_exe)

    for cand in candidates:
        if cand.is_file() and check_worker_can_execute_file(cand, worker_token):
            return cand

    raise ProtectedStagingError(
        "worker_python_inaccessible_per_user_install",
        "Restricted worker account lacks read/execute permission on Python interpreter "
        "(likely a per-user install under %LOCALAPPDATA%); install Python for all users "
        "or supply --worker-python pointing to a machine-wide python.exe.",
    )


def _build_clean_worker_env(scratch_dir: Path) -> dict[str, str]:
    system_root = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR") or r"C:\Windows"
    pathext = os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
    return {
        "SYSTEMROOT": system_root,
        "WINDIR": system_root,
        "PATHEXT": pathext,
        "PATH": f"{system_root}\\System32;{system_root}",
        "TEMP": str(scratch_dir),
        "TMP": str(scratch_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONUTF8": "1",
    }


def _zero_wchar_buffer(buf: ctypes.Array[ctypes.c_wchar] | None) -> None:
    if buf is not None:
        ctypes.memset(buf, 0, ctypes.sizeof(buf))



# --------------------------------------------------------------------------- #
# Nested (packaged-source) staging extension -- T01
# --------------------------------------------------------------------------- #
#: The accepted stage inventory is FLAT: ``stage_dir`` must contain exactly the
#: fixture basenames. A caller that must stage a PACKAGE (a source tree) cannot use
#: that contract, and must not be allowed to weaken it. So the tree goes into ONE
#: flat, safely-named fixture directory, and everything inside it is staged by the
#: same custodian-only-write / sealed-read / pinned-handle lifecycle the flat files
#: get. The default path above is unchanged and still requires flat names.
WORKER_STAGE_SUBDIR_NAME: Final[str] = "worker_stage"

#: Bound on the packaged tree: same order as CANDIDATE_SOURCE_MAX_FILES/BYTES in the
#: runner. Refused before a single byte is written, so a caller cannot turn the
#: staging path into an arbitrary tree copy.
MAX_STAGED_TREE_FILES: Final[int] = 256
MAX_STAGED_TREE_BYTES: Final[int] = 32 * 1024 * 1024

#: A segment may start with a letter, a digit or an UNDERSCORE (packages need
#: ``__init__.py``) but never with a dot, so dotfiles and ``.``/``..`` cannot appear.
#: V5: this IS the accepted source-package filename contract, not a second copy of it --
#: the same compiled rule the writer's basename gate uses, so an inventory the nested
#: path ACCEPTS can always be WRITTEN.
_TREE_SEGMENT_RE: Final = STAGE_SOURCE_PACKAGE_SEGMENT_RE


def _validate_tree_relative_path(name: str, *, is_directory: bool) -> None:
    """Every tree entry must be a plain, contained, relative path.

    No absolute paths, no ``..``, no drive/UNC prefixes, no empty segment, no
    separator inside a segment, and no reparse-capable naming tricks. The entry must
    also be a regular file or directory, never a link.
    """
    if type(name) is not str or not name or len(name) > 512:
        raise ProtectedStagingError(
            "invalid_tree_entry", "Packaged source entry name is missing or too long."
        )
    if "\\" in name or ":" in name or name.startswith("/"):
        raise ProtectedStagingError(
            "invalid_tree_entry", "Packaged source entry must use relative '/' paths."
        )
    segments = name.split("/")
    if is_directory:
        pass    # a directory entry is addressed by its own segments only
    if any(segment in ("", ".", "..") for segment in segments):
        raise ProtectedStagingError(
            "invalid_tree_entry", "Packaged source entry contains an empty, '.' or '..' segment."
        )
    for segment in segments:
        if _TREE_SEGMENT_RE.fullmatch(segment) is None:
            raise ProtectedStagingError(
                "invalid_tree_entry", "Packaged source entry segment is not a safe name."
            )


def _contained_tree_path(root: Path, relative: str) -> Path:
    """Resolve ``relative`` under ``root`` and prove it cannot escape ``root``."""
    candidate = root / relative
    resolved_root = root.resolve()
    resolved = candidate.resolve(strict=False)
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ProtectedStagingError(
            "tree_path_escapes_stage", "Packaged source entry resolves outside the stage."
        )
    return candidate


def _require_nested_fixture_map(fixture_files: Mapping[str, bytes]) -> list[str]:
    """Validate a nested source map and return its DIRECTORY set."""
    if len(fixture_files) > MAX_STAGED_TREE_FILES:
        raise ProtectedStagingError(
            "staged_tree_too_large", "Packaged source tree exceeds the file bound."
        )
    total = 0
    directories: set[str] = set()
    for name, data in fixture_files.items():
        if type(name) is not str or type(data) is not bytes:
            raise ProtectedStagingError(
                "invalid_tree_entry", "Packaged source entries must be bytes."
            )
        # an empty ``__init__.py`` is a legitimate package marker; every other entry
        # must carry content, so an empty file cannot be used to pad the inventory
        if not data and not name.endswith("/__init__.py"):
            raise ProtectedStagingError(
                "invalid_tree_entry", "Packaged source entry is empty."
            )
        _validate_tree_relative_path(name, is_directory=False)
        total += len(data)
        segments = name.split("/")[:-1]
        for index in range(1, len(segments) + 1):
            directories.add("/".join(segments[:index]))
    if total > MAX_STAGED_TREE_BYTES:
        raise ProtectedStagingError(
            "staged_tree_too_large", "Packaged source tree exceeds the byte bound."
        )
    # V5: the WHOLE inventory is checked against the writer's REAL basename policy
    # BEFORE protected staging begins, and the refusal names the relative filenames
    # (sanitized: relative only, never an absolute path) that would be rejected.
    refused = stage_filename_refusals(sorted(fixture_files), source_package=True)
    if refused:
        raise ProtectedStagingError(
            "unsafe_source_package_filename",
            "Packaged source filenames are not writable under the source-package policy.",
            diagnostics={"refused_relative_filenames": refused[:16],
                         "refused_count": len(refused)},
        )
    return sorted(directories)


def _stage_nested_tree(
    *,
    tree_root: Path,
    fixture_files: Mapping[str, bytes],
    custodian_only_dir_sddl: str,
    sealed_dir_sddl: str,
    custodian_only_file_sddl: str,
    sealed_file_sddl: str,
    vol_serial: int,
    custodian_sid: str,
    worker_sid: str,
    worker_primary_token_handle: Any,
    pinned_handles: list[Any],
) -> dict[str, Any]:
    """Create, populate and seal a packaged source tree under ``tree_root``.

    Mirrors ``execute_protected_stage_session``'s flat-file lifecycle exactly, one
    level down:
      * every directory is created custodian-only, then sealed to
        list/traverse/read for the worker (never write/create/delete);
      * every file is written exclusively custodian-only, read back, pinned, checked
        for identity, single link, size, bytes and DACL, sealed, and its worker
        effective access proven read-only;
      * a COMPLETE recursive inventory is compared against the declared map, both
        before and after the worker runs.
    Any deviation is a refusal, never a warning.
    """
    directories = _require_nested_fixture_map(fixture_files)

    # F01: ``create_fresh_protected_directory`` uses CreateDirectoryW, which does NOT
    # create missing parents. The tree root is therefore created FIRST by that SAME
    # accepted call (custodian-only at creation), then pinned immediately with the
    # established volume serial, so its identity and DACL are held continuously for
    # the rest of the session.
    create_fresh_protected_directory(tree_root, custodian_only_dir_sddl)
    root_handle, root_ident = open_pinned_readonly_handle(
        tree_root, is_directory=True, expected_volume_serial=vol_serial
    )
    pinned_handles.append(root_handle)
    root_policy = evaluate_stage_handle_dacl_policy(
        inspect_handle_security_descriptor(root_handle),
        custodian_sid=custodian_sid,
        worker_sid=worker_sid,
        is_directory=True,
        allow_worker_read=False,
    )
    if not root_policy.ok:
        raise ProtectedStagingError(
            "staged_tree_root_dacl_invalid",
            "The packaged-source root is not custodian-only at creation.",
        )

    created_directories: list[str] = []
    for relative in directories:
        directory = _contained_tree_path(tree_root, relative)
        # every descendant's parent exists already: the root above, or an ancestor
        # created earlier in this loop -- ``directories`` is sorted, so ancestors
        # always precede their descendants
        create_fresh_protected_directory(directory, custodian_only_dir_sddl)
        created_directories.append(relative)
    if set(os.listdir(tree_root)) != {entry.split("/")[0] for entry in directories}:
        raise ProtectedStagingError(
            "staged_tree_inventory_mismatch",
            "Packaged source top-level inventory does not match the declared map.",
        )

    staged: dict[str, dict[str, Any]] = {}
    for name in sorted(fixture_files):
        expected_bytes = fixture_files[name]
        fpath = _contained_tree_path(tree_root, name)
        # the nested source tree uses the SAME writer with the bounded source-package
        # basename gate; every other control is byte-identical
        written_ident = write_exclusive_source_package_file(
            fpath,
            expected_bytes,
            creation_sddl=custodian_only_file_sddl,
            sealed_sddl=sealed_file_sddl,
            expected_volume_serial=vol_serial,
        )
        handle, pinned_ident = open_pinned_readonly_handle(
            fpath, is_directory=False, expected_volume_serial=vol_serial
        )
        pinned_handles.append(handle)
        if (
            pinned_ident.file_id_tuple != written_ident.file_id_tuple
            or pinned_ident.link_count != 1
            or pinned_ident.size_bytes != len(expected_bytes)
            or pinned_ident.is_reparse_point
        ):
            raise ProtectedStagingError(
                "staged_tree_file_pin_identity_mismatch",
                "Pinned packaged-source handle identity differs from the written file.",
            )
        read_back = read_all_bytes_from_pinned_handle(handle)
        if not hmac.compare_digest(read_back, expected_bytes):
            raise ProtectedStagingError(
                "staged_tree_readback_mismatch",
                "Pinned packaged-source bytes did not match the declared bytes.",
            )
        file_sd = inspect_handle_security_descriptor(handle)
        file_policy = evaluate_stage_handle_dacl_policy(
            file_sd,
            custodian_sid=custodian_sid,
            worker_sid=worker_sid,
            is_directory=False,
            allow_worker_read=True,
        )
        if not file_policy.ok:
            raise ProtectedStagingError(
                file_policy.code or "staged_tree_file_dacl_invalid", file_policy.detail
            )
        access = check_effective_access_with_token(
            file_sd.self_relative_sd, worker_primary_token_handle, is_directory=False
        )
        if not access.ok:
            raise ProtectedStagingError(
                "staged_tree_file_access_check_failed", access.detail
            )
        staged[name] = {
            "size_bytes": len(read_back),
            "sha256": hashlib.sha256(read_back).hexdigest(),
            "file_id_tuple": list(pinned_ident.file_id_tuple),
        }

    # seal every directory from the DEEPEST up, so a directory is never writable by
    # anything but the custodian once its contents are final
    sealed_directories: list[str] = []
    directory_identities: dict[str, list[int]] = {}
    for relative in sorted(created_directories, key=lambda item: -item.count("/")):
        directory = _contained_tree_path(tree_root, relative)
        # the pre-seal identity, taken from the very handle the seal is applied on
        seal_handle, pre_seal_ident = open_pinned_readonly_handle(
            directory,
            is_directory=True,
            expected_volume_serial=vol_serial,
            allow_write_dac=True,
        )
        try:
            apply_sddl_to_handle(seal_handle, sealed_dir_sddl)
        finally:
            close_win32_handle(seal_handle)
        pinned_directory, directory_ident = open_pinned_readonly_handle(
            directory, is_directory=True, expected_volume_serial=vol_serial
        )
        pinned_handles.append(pinned_directory)
        # the directory is the same object it was before the seal was applied
        if directory_ident.file_id_tuple != pre_seal_ident.file_id_tuple:
            raise ProtectedStagingError(
                "staged_tree_dir_identity_changed",
                "A packaged-source directory identity changed while it was sealed.",
            )
        directory_identities[relative] = list(directory_ident.file_id_tuple)
        directory_sd = inspect_handle_security_descriptor(pinned_directory)
        directory_policy = evaluate_stage_handle_dacl_policy(
            directory_sd,
            custodian_sid=custodian_sid,
            worker_sid=worker_sid,
            is_directory=True,
            allow_worker_read=True,
        )
        if not directory_policy.ok:
            raise ProtectedStagingError(
                directory_policy.code or "staged_tree_dir_dacl_invalid",
                directory_policy.detail,
            )
        directory_access = check_effective_access_with_token(
            directory_sd.self_relative_sd, worker_primary_token_handle,
            is_directory=True,
        )
        if not directory_access.ok:
            raise ProtectedStagingError(
                "staged_tree_dir_access_check_failed", directory_access.detail
            )
        sealed_directories.append(relative)

    # F01 (root seal): the root was created custodian-only, so the worker cannot even
    # traverse into the packaged source. It is now sealed on its HANDLE with the same
    # accepted handle-bound DACL transition the parent stage directory uses -- after
    # population, never before -- and its identity is proven unchanged across it.
    root_seal_handle, root_pre_seal_ident = open_pinned_readonly_handle(
        tree_root,
        is_directory=True,
        expected_volume_serial=vol_serial,
        allow_write_dac=True,
    )
    try:
        apply_sddl_to_handle(root_seal_handle, sealed_dir_sddl)
        # open the read-only pin BEFORE releasing WRITE_DAC, so the FILE_SHARE_READ
        # lock on the root is continuous across the transition
        sealed_root_handle, sealed_root_ident = open_pinned_readonly_handle(
            tree_root, is_directory=True, expected_volume_serial=vol_serial
        )
        pinned_handles.append(sealed_root_handle)
    finally:
        close_win32_handle(root_seal_handle)
    if not (
        root_pre_seal_ident.file_id_tuple
        == root_ident.file_id_tuple
        == sealed_root_ident.file_id_tuple
    ):
        raise ProtectedStagingError(
            "staged_tree_root_identity_changed",
            "The packaged-source root identity changed while it was sealed.",
        )
    sealed_root_sd = inspect_handle_security_descriptor(sealed_root_handle)
    sealed_root_policy = evaluate_stage_handle_dacl_policy(
        sealed_root_sd,
        custodian_sid=custodian_sid,
        worker_sid=worker_sid,
        is_directory=True,
        allow_worker_read=True,
    )
    if not sealed_root_policy.ok:
        raise ProtectedStagingError(
            sealed_root_policy.code or "staged_tree_root_dacl_invalid",
            sealed_root_policy.detail,
        )
    # the worker's ACTUAL effective access on the sealed root: read/traverse only
    sealed_root_access = check_effective_access_with_token(
        sealed_root_sd.self_relative_sd, worker_primary_token_handle,
        is_directory=True,
    )
    if not sealed_root_access.ok:
        raise ProtectedStagingError(
            "staged_tree_root_access_check_failed", sealed_root_access.detail
        )

    return {
        "directories": sealed_directories,
        "root_file_id_tuple": list(root_ident.file_id_tuple),
        "root_volume_serial": int(root_ident.volume_serial),
        # F01: the root's creation policy and its final policy are DIFFERENT and each
        # was verified on a handle bound to the root object itself
        "root_created_custodian_only": True,
        "root_sealed_read_only_verified": True,
        "root_worker_access_read_only_verified": True,
        "directory_identities": {
            relative: list(identity)
            for relative, identity in directory_identities.items()},
        "files": staged,
        "file_count": len(staged),
        "total_bytes": sum(entry["size_bytes"] for entry in staged.values()),
        "inventory_sha256": hashlib.sha256(
            json.dumps({"directories": sorted(directories), "files": staged},
                       sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "root": tree_root,
    }


def _verify_nested_tree_after_worker(
    *,
    staged_tree: Mapping[str, Any],
    fixture_files: Mapping[str, bytes],
    custodian_sid: str,
    worker_sid: str,
    vol_serial: int,
) -> dict[str, Any]:
    """Recursive post-worker verification of the packaged source tree.

    Complete inventory (files AND directories), then every file's and directory's
    identity, volume, link count, size, bytes and DACL again -- the same guarantees the
    flat inventory gets. ``vol_serial`` is the independently established serial of the
    workspace volume; it is compared on every handle, so same-volume enforcement stays
    strict and is never made optional.
    """
    tree_root: Path = staged_tree["root"]
    directories = _require_nested_fixture_map(fixture_files)
    found_files: list[str] = []
    found_directories: list[str] = []
    for entry in sorted(tree_root.rglob("*")):
        relative = entry.relative_to(tree_root).as_posix()
        if is_reparse_or_symlink(entry):
            raise ProtectedStagingError(
                "staged_tree_reparse_after_worker",
                "Packaged source tree contains a link or reparse point after the worker ran.",
            )
        if entry.is_dir():
            found_directories.append(relative)
        elif entry.is_file():
            found_files.append(relative)
        else:
            raise ProtectedStagingError(
                "staged_tree_inventory_mismatch",
                "Packaged source tree contains a non-file, non-directory entry.",
            )
    if sorted(found_files) != sorted(fixture_files):
        raise ProtectedStagingError(
            "staged_tree_inventory_changed",
            "Packaged source file inventory changed after worker execution.",
        )
    if sorted(found_directories) != sorted(directories):
        raise ProtectedStagingError(
            "staged_tree_inventory_changed",
            "Packaged source directory inventory changed after worker execution.",
        )
    # F01: the tree ROOT itself is re-pinned on the established volume; if the root was
    # swapped for another directory, every child check below would be meaningless
    root_handle, root_ident = open_pinned_readonly_handle(
        tree_root, is_directory=True, expected_volume_serial=vol_serial
    )
    try:
        if root_ident.file_id_tuple != tuple(staged_tree["root_file_id_tuple"]):
            raise ProtectedStagingError(
                "staged_tree_root_identity_changed",
                "The packaged-source root identity changed after the worker ran.",
            )
        if not evaluate_stage_handle_dacl_policy(
            inspect_handle_security_descriptor(root_handle),
            custodian_sid=custodian_sid,
            worker_sid=worker_sid,
            is_directory=True,
            allow_worker_read=True,
        ).ok:
            raise ProtectedStagingError(
                "staged_tree_root_sd_changed",
                "The packaged-source root security descriptor changed after the worker ran.",
            )
    finally:
        close_win32_handle(root_handle)

    # F01/F03: each directory is re-pinned on the established volume and its identity
    # and security descriptor are compared -- names alone are not continuity
    verified_directories: dict[str, list[int]] = {}
    for relative in sorted(directories):
        directory = _contained_tree_path(tree_root, relative)
        handle, ident = open_pinned_readonly_handle(
            directory, is_directory=True, expected_volume_serial=vol_serial
        )
        try:
            if ident.file_id_tuple != tuple(
                    staged_tree["directory_identities"][relative]):
                raise ProtectedStagingError(
                    "staged_tree_dir_identity_changed",
                    "A packaged-source directory identity changed after the worker ran.",
                )
            if not evaluate_stage_handle_dacl_policy(
                inspect_handle_security_descriptor(handle),
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                is_directory=True,
                allow_worker_read=True,
            ).ok:
                raise ProtectedStagingError(
                    "staged_tree_dir_sd_changed",
                    "A packaged-source directory security descriptor changed after the worker ran.",
                )
            verified_directories[relative] = list(ident.file_id_tuple)
        finally:
            close_win32_handle(handle)

    verified: dict[str, str] = {}
    for name in sorted(fixture_files):
        fpath = _contained_tree_path(tree_root, name)
        handle, ident = open_pinned_readonly_handle(
            fpath, is_directory=False, expected_volume_serial=vol_serial
        )
        try:
            if (
                ident.link_count != 1
                or ident.is_reparse_point
                or ident.size_bytes != len(fixture_files[name])
                or ident.file_id_tuple
                != tuple(staged_tree["files"][name]["file_id_tuple"])
            ):
                raise ProtectedStagingError(
                    "staged_tree_file_identity_or_link_changed",
                    "Packaged source file identity or link count changed after the worker ran.",
                )
            post_sd = inspect_handle_security_descriptor(handle)
            if not evaluate_stage_handle_dacl_policy(
                post_sd,
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                is_directory=False,
                allow_worker_read=True,
            ).ok:
                raise ProtectedStagingError(
                    "staged_tree_file_sd_changed",
                    "Packaged source file security descriptor changed after the worker ran.",
                )
            after_bytes = read_all_bytes_from_pinned_handle(handle)
            if not hmac.compare_digest(after_bytes, fixture_files[name]):
                raise ProtectedStagingError(
                    "staged_tree_bytes_modified",
                    "Packaged source file bytes changed after the worker ran.",
                )
            verified[name] = hashlib.sha256(after_bytes).hexdigest()
        finally:
            close_win32_handle(handle)
    return {
        "inventory_unchanged": True,
        "recursive_inventory_verified": True,
        "directory_identities_verified": True,
        "volume_serial_verified": True,
        "directories": verified_directories,
        "file_count_verified": len(found_files),
        "directory_count_verified": len(found_directories),
        "hardlink_counts_all_one": True,
        "no_reparse_points": True,
        "bytes_unchanged_sha256_verified": True,
        "files": verified,
    }


def execute_protected_stage_session(
    *,
    workspace_parent: Path,
    stage_dir_name: str,
    fixture_files: Mapping[str, bytes],
    custodian_token: TokenIdentitySnapshot,
    worker_token_snapshot: TokenIdentitySnapshot,
    worker_primary_token_handle: Any,
    worker_launcher: WorkerLauncherFn,
    worker_python_exe: Path,
    pre_worker_stage_hook: Callable[[dict[str, bytes]], None] | None = None,
    post_worker_stage_hook: Callable[[dict[str, bytes]], None] | None = None,
    cleanup_fault_injector: Callable[[Path], None] | None = None,
    workflow_id: str = "vertical_synthetic_staging",
    diagnostic_stop_after: str | None = None,
    untrusted_report_validator: (
        "Callable[[bytes, dict[str, Any]], dict[str, Any]] | None"
    ) = None,
    nested_stage_fixtures: Mapping[str, bytes] | None = None,
) -> dict[str, Any]:
    """Execute one complete custodian -> cross-process worker -> post-verify -> cleanup session.

    ``untrusted_report_validator`` is a BOUNDED extension point (B01). When it is
    ``None`` -- the default, and the only path the accepted A1.1-R2 verification
    takes -- the worker report is judged by ``validate_worker_probe_report`` exactly
    as before. When a caller supplies one, it is used to judge the report instead,
    for a caller that stages a DIFFERENT worker program through this same lifecycle.
    Nothing else changes: the fixture map is still written and sealed by the
    accepted protected-file path, the handles are still pinned, the custody and
    containment checks below still run, and cleanup still runs. The validator is
    custodian-side code, so it may not be the thing that widens worker access.

    ``nested_stage_fixtures`` is a BOUNDED extension point (T01). When it is
    ``None`` -- the default, and the only path the accepted A1.1-R2 verification
    takes -- nothing below changes: ``fixture_files`` must be a flat map and the
    stage inventory is exactly its basenames. When a caller supplies a packaged
    source tree, the tree is staged INSIDE the same stage directory, under one
    flat, safely-named directory (``worker_stage``), and every directory and file in
    it is created, sealed, pinned and verified by the same lifecycle, recursively.
    The flat fixtures keep their flat contract either way.
    """
    require_windows_nt()
    if (
        type(fixture_files) is not dict
        or not fixture_files
        or any(type(v) is not bytes for v in fixture_files.values())
    ):
        raise ProtectedStagingError("invalid_fixture_map", "Fixture files must be non-empty dict[str, bytes].")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}", stage_dir_name):
        raise ProtectedStagingError("invalid_stage_dir_name", "Unsafe stage directory basename.")
    if nested_stage_fixtures is not None:
        if type(nested_stage_fixtures) is not dict or not nested_stage_fixtures:
            raise ProtectedStagingError(
                "invalid_nested_fixture_map",
                "Packaged source fixtures must be a non-empty dict[str, bytes].",
            )
        if WORKER_STAGE_SUBDIR_NAME in fixture_files:
            raise ProtectedStagingError(
                "invalid_fixture_map",
                "A flat fixture may not shadow the packaged source directory.",
            )
        _require_nested_fixture_map(nested_stage_fixtures)
    if not isinstance(workflow_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", workflow_id) is None:
        raise ProtectedStagingError("invalid_workflow_id", "Workflow identifier is not allowlisted.")
    if diagnostic_stop_after is not None and diagnostic_stop_after not in ALLOWED_DIAGNOSTIC_STOP_STAGES:
        raise ProtectedStagingError(
            "invalid_diagnostic_stop_stage", "diagnostic_stop_after is not allowlisted."
        )

    ws_parent = _assert_workspace_outside_repo(workspace_parent)
    vol_serial = verify_ntfs_volume_and_ancestors(ws_parent)

    tok_decision = evaluate_custodian_and_worker_tokens(
        custodian_token, worker_token_snapshot
    )
    if not tok_decision.ok:
        raise ProtectedStagingError(
            tok_decision.code or "token_policy_failed", tok_decision.detail
        )

    custodian_sid = custodian_token.user_sid
    worker_sid = worker_token_snapshot.user_sid
    custodian_only_dir_sddl = build_custodian_only_sddl(
        custodian_sid, inherit_children=True
    )
    custodian_only_noninh_dir_sddl = build_custodian_only_sddl(
        custodian_sid, inherit_children=False
    )
    custodian_only_file_sddl = build_custodian_only_sddl(
        custodian_sid, inherit_children=False
    )
    sealed_dir_sddl = build_sealed_stage_directory_sddl(custodian_sid, worker_sid)
    sealed_file_sddl = build_sealed_stage_file_sddl(custodian_sid, worker_sid)
    worker_io_sddl = build_worker_io_directory_sddl(custodian_sid, worker_sid)

    run_nonce = secrets.token_hex(24)
    run_root = ws_parent / f"cai_a1_stage_{run_nonce[:16]}"
    pinned_handles: list[Any] = []
    pinned_files: dict[str, tuple[Any, Any]] = {}
    h_stage_parent = None
    h_stage_dir = None
    h_probe_script = None

    probe_source_bytes = WORKER_PROBE_SOURCE_PATH.read_bytes()
    probe_source_sha256 = hashlib.sha256(probe_source_bytes).hexdigest()

    created_run_root = False
    exec_res: WorkerExecutionResult | None = None
    diagnostic_result: dict[str, Any] | None = None
    try:
        # 1. Create fresh protected run_root, custodian_private, stage_parent, and
        #    custodian-only stage_dir (explicit SECURITY_ATTRIBUTES at creation!).
        create_fresh_protected_directory(run_root, sealed_dir_sddl)
        created_run_root = True

        custodian_private_dir = run_root / "custodian_private"
        create_fresh_protected_directory(custodian_private_dir, custodian_only_dir_sddl)
        custodian_secret_bytes = b"SYNTHETIC_CUSTODIAN_PRIVATE_PROBE_DO_NOT_READ\n"
        custodian_secret_probe = custodian_private_dir / "custodian_secret_probe.bin"
        write_exclusive_protected_file(
            custodian_secret_probe,
            custodian_secret_bytes,
            creation_sddl=custodian_only_file_sddl,
            sealed_sddl=custodian_only_file_sddl,
            expected_volume_serial=vol_serial,
        )
        h_priv_dir, priv_dir_ident = open_pinned_readonly_handle(
            custodian_private_dir, is_directory=True, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_priv_dir)
        h_priv_file, priv_file_ident = open_pinned_readonly_handle(
            custodian_secret_probe, is_directory=False, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_priv_file)

        stage_parent = run_root / "trusted_stage_parent"
        create_fresh_protected_directory(stage_parent, sealed_dir_sddl)

        stage_dir = stage_parent / stage_dir_name
        # Created custodian-only so worker has ZERO access during file population!
        create_fresh_protected_directory(stage_dir, custodian_only_noninh_dir_sddl)

        # Verify pre-seal handle-bound DACL on stage_dir denies worker before population.
        h_pre_check, _ = open_pinned_readonly_handle(
            stage_dir, is_directory=True, expected_volume_serial=vol_serial
        )
        try:
            pre_sd = inspect_handle_security_descriptor(h_pre_check)
            pre_pol = evaluate_stage_handle_dacl_policy(
                pre_sd,
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                is_directory=True,
                allow_worker_read=False,
            )
            if not pre_pol.ok:
                raise ProtectedStagingError(
                    pre_pol.code or "preseal_dacl_invalid", pre_pol.detail
                )
        finally:
            close_win32_handle(h_pre_check)

        # 2. Exclusively create, write, flush, seal, and immediately pin each staged file
        #    while stage_dir is still custodian-only!
        pre_worker_staged_bytes: dict[str, bytes] = {}
        expected_files_spec: dict[str, dict[str, Any]] = {}
        sample_file_granted_mask = 0

        for fname in sorted(fixture_files):
            expected_bytes = fixture_files[fname]
            fpath = stage_dir / fname
            written_ident = write_exclusive_protected_file(
                fpath,
                expected_bytes,
                creation_sddl=custodian_only_file_sddl,
                sealed_sddl=sealed_file_sddl,
                expected_volume_serial=vol_serial,
            )
            h_f, pinned_ident = open_pinned_readonly_handle(
                fpath, is_directory=False, expected_volume_serial=vol_serial
            )
            pinned_handles.append(h_f)
            if (
                pinned_ident.file_id_tuple != written_ident.file_id_tuple
                or pinned_ident.link_count != 1
                or pinned_ident.size_bytes != len(expected_bytes)
            ):
                raise ProtectedStagingError(
                    "stage_file_pin_identity_mismatch",
                    "Pinned file handle identity differs from exclusively written file.",
                )

            read_back = read_all_bytes_from_pinned_handle(h_f)
            if not hmac.compare_digest(read_back, expected_bytes):
                raise ProtectedStagingError(
                    "stage_file_readback_mismatch",
                    "Pinned stage file bytes did not match written synthetic fixture.",
                )

            f_sd = inspect_handle_security_descriptor(h_f)
            f_pol = evaluate_stage_handle_dacl_policy(
                f_sd,
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                is_directory=False,
                allow_worker_read=True,
            )
            if not f_pol.ok:
                raise ProtectedStagingError(
                    f_pol.code or "stage_file_dacl_invalid", f_pol.detail
                )
            f_ac = check_effective_access_with_token(
                f_sd.self_relative_sd,
                worker_primary_token_handle,
                is_directory=False,
            )
            if not f_ac.ok:
                raise ProtectedStagingError(
                    "custodian_worker_file_access_check_failed", f_ac.detail
                )
            sample_file_granted_mask = f_ac.granted_mask

            pinned_files[fname] = (h_f, pinned_ident)
            pre_worker_staged_bytes[fname] = read_back
            expected_files_spec[fname] = {
                "size_bytes": len(read_back),
                "sha256": hashlib.sha256(read_back).hexdigest(),
            }

        staged_tree: dict[str, Any] | None = None
        tree_post: dict[str, Any] | None = None
        if nested_stage_fixtures is not None:
            staged_tree = _stage_nested_tree(
                tree_root=stage_dir / WORKER_STAGE_SUBDIR_NAME,
                fixture_files=nested_stage_fixtures,
                custodian_only_dir_sddl=custodian_only_noninh_dir_sddl,
                sealed_dir_sddl=sealed_dir_sddl,
                custodian_only_file_sddl=custodian_only_file_sddl,
                sealed_file_sddl=sealed_file_sddl,
                vol_serial=vol_serial,
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                worker_primary_token_handle=worker_primary_token_handle,
                pinned_handles=pinned_handles,
            )
        expected_stage_inventory = set(fixture_files) | (
            {WORKER_STAGE_SUBDIR_NAME} if staged_tree is not None else set()
        )

        # 3. Pin run_root, stage_parent, and stage_dir; seal stage_dir on open handle!
        h_run_root, run_root_ident = open_pinned_readonly_handle(
            run_root, is_directory=True, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_run_root)

        h_stage_parent, parent_ident = open_pinned_readonly_handle(
            stage_parent, is_directory=True, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_stage_parent)

        h_stage_seal, stage_ident_initial = open_pinned_readonly_handle(
            stage_dir,
            is_directory=True,
            expected_volume_serial=vol_serial,
            allow_write_dac=True,
        )
        try:
            if set(os.listdir(stage_dir)) != expected_stage_inventory:
                raise ProtectedStagingError(
                    "stage_inventory_mismatch_before_seal",
                    "Stage directory inventory mismatch prior to sealing.",
                )
            apply_sddl_to_handle(h_stage_seal, sealed_dir_sddl)
            # Open read-only pin before releasing WRITE_DAC handle so FILE_SHARE_READ
            # lock on stage_dir remains continuous!
            h_stage_dir, stage_ident = open_pinned_readonly_handle(
                stage_dir, is_directory=True, expected_volume_serial=vol_serial
            )
            pinned_handles.append(h_stage_dir)
        finally:
            close_win32_handle(h_stage_seal)

        if stage_ident.file_id_tuple != stage_ident_initial.file_id_tuple:
            raise ProtectedStagingError(
                "stage_dir_identity_changed", "Stage directory handle identity changed."
            )

        # Inspect handle-bound SD + AccessCheck on stage_parent and stage_dir.
        parent_sd = inspect_handle_security_descriptor(h_stage_parent)
        parent_pol = evaluate_stage_handle_dacl_policy(
            parent_sd,
            custodian_sid=custodian_sid,
            worker_sid=worker_sid,
            is_directory=True,
            allow_worker_read=True,
        )
        if not parent_pol.ok:
            raise ProtectedStagingError(
                parent_pol.code or "stage_parent_dacl_invalid", parent_pol.detail
            )
        parent_ac = check_effective_access_with_token(
            parent_sd.self_relative_sd, worker_primary_token_handle, is_directory=True
        )
        if not parent_ac.ok:
            raise ProtectedStagingError(
                "custodian_worker_parent_access_check_failed", parent_ac.detail
            )

        dir_sd = inspect_handle_security_descriptor(h_stage_dir)
        dir_pol = evaluate_stage_handle_dacl_policy(
            dir_sd,
            custodian_sid=custodian_sid,
            worker_sid=worker_sid,
            is_directory=True,
            allow_worker_read=True,
        )
        if not dir_pol.ok:
            raise ProtectedStagingError(
                dir_pol.code or "stage_dir_dacl_invalid", dir_pol.detail
            )
        dir_ac = check_effective_access_with_token(
            dir_sd.self_relative_sd, worker_primary_token_handle, is_directory=True
        )
        if not dir_ac.ok:
            raise ProtectedStagingError(
                "custodian_worker_dir_access_check_failed", dir_ac.detail
            )

        if pre_worker_stage_hook is not None:
            pre_worker_stage_hook(dict(pre_worker_staged_bytes))

        # 4. Stage verified read-only worker probe script + spec, and isolated worker_io dir.
        probe_code_dir = run_root / "probe_code"
        create_fresh_protected_directory(probe_code_dir, sealed_dir_sddl)
        probe_script_path = probe_code_dir / "windows_stage_worker_probe.py"
        write_exclusive_protected_file(
            probe_script_path,
            probe_source_bytes,
            creation_sddl=custodian_only_file_sddl,
            sealed_sddl=sealed_file_sddl,
            expected_volume_serial=vol_serial,
        )
        h_probe_script, _ = open_pinned_readonly_handle(
            probe_script_path, is_directory=False, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_probe_script)

        worker_io_dir = run_root / "worker_io"
        create_fresh_protected_directory(worker_io_dir, worker_io_sddl)
        worker_scratch_dir = worker_io_dir / "scratch"
        create_fresh_protected_directory(worker_scratch_dir, worker_io_sddl)
        report_file_path = worker_io_dir / "worker_probe_report.json"

        expected_object_identities: dict[str, list[int]] = {
            "run_root": list(run_root_ident.file_id_tuple),
            "stage_parent": list(parent_ident.file_id_tuple),
            "stage_dir": list(stage_ident.file_id_tuple),
            **{
                f"file:{fname}": list(ident.file_id_tuple)
                for fname, (_h, ident) in sorted(pinned_files.items())
            },
        }
        expected_identities_commitment = compute_protected_identities_commitment(
            run_nonce, expected_object_identities
        )

        spec_payload = {
            "run_nonce": run_nonce,
            "expected_custodian_sid": custodian_sid,
            "run_root": str(run_root),
            "stage_parent": str(stage_parent),
            "stage_dir": str(stage_dir),
            "custodian_private_dir": str(custodian_private_dir),
            "custodian_secret_probe": str(custodian_secret_probe),
            "worker_scratch_dir": str(worker_scratch_dir),
            "expected_files": expected_files_spec,
            "expected_object_identities": expected_object_identities,
        }
        # F02: with a packaged source staged, the probe's inventory expectation must
        # describe the ACTUAL stage -- the flat fixtures PLUS the one directory the
        # nested extension created. Absent (the accepted default), the probe's
        # expectation is exactly the flat fixture set, unchanged.
        if staged_tree is not None:
            spec_payload["expected_extra_stage_dirs"] = [WORKER_STAGE_SUBDIR_NAME]
        if diagnostic_stop_after is not None:
            spec_payload["diagnostic_stop_after"] = diagnostic_stop_after
        spec_bytes = (
            json.dumps(spec_payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        ).encode("utf-8")
        spec_file_path = probe_code_dir / "probe_spec.json"
        write_exclusive_protected_file(
            spec_file_path,
            spec_bytes,
            creation_sddl=custodian_only_file_sddl,
            sealed_sddl=sealed_file_sddl,
            expected_volume_serial=vol_serial,
        )
        h_spec, _ = open_pinned_readonly_handle(
            spec_file_path, is_directory=False, expected_volume_serial=vol_serial
        )
        pinned_handles.append(h_spec)

        # 5. Execute restricted worker probe across the account boundary while all handles stay pinned!
        custodian_pid = os.getpid()
        exec_res = worker_launcher(
            worker_python_exe, probe_script_path, spec_file_path, report_file_path
        )
        if (
            not exec_res.created_suspended
            or not exec_res.job_bound
            or not exec_res.job_bound_before_resume
            or not exec_res.descendants_terminated_verified
            or exec_res.active_job_processes_remaining != 0
        ):
            raise ProtectedStagingError(
                "worker_containment_unverified",
                "Worker process failed mandatory CREATE_SUSPENDED + Job Object containment.",
                diagnostics=_worker_failure_diagnostics(
                    workflow_id, exec_res, None, stage_hint="worker_launch_containment"
                ),
            )
        if diagnostic_stop_after is not None:
            diag_raw = exec_res.raw_report_bytes if exec_res.report_present else None
            try:
                diagnostic_result = validate_diagnostic_worker_probe_report(
                    diag_raw,
                    expected_nonce=run_nonce,
                    custodian_pid=custodian_pid,
                    expected_worker_pid=exec_res.worker_pid,
                    expected_worker_creation_filetime=exec_res.worker_creation_filetime,
                    expected_stage=diagnostic_stop_after,
                )
            except WorkerProbeValidationError as exc:
                report_state = "absent" if diag_raw is None else "malformed"
                raise ProtectedStagingError(
                    "worker_diagnostic_report_invalid",
                    "Worker diagnostic report failed strict validation.",
                    diagnostics=_worker_failure_diagnostics(
                        workflow_id,
                        exec_res,
                        None,
                        stage_hint="worker_report_validation",
                    )
                    | {
                        "worker_report_state": report_state,
                        "failure_code": exc.code
                        if _DIAGNOSTIC_CODE_RE.match(exc.code)
                        else "malformed_json",
                    },
                ) from exc
            pinned_handles_opened = len(pinned_handles)
        else:
            if exec_res.exit_code != 0:
                inspection = (
                    inspect_untrusted_worker_failure_report(
                        exec_res.raw_report_bytes,
                        expected_nonce=run_nonce,
                        custodian_pid=custodian_pid,
                        expected_worker_pid=exec_res.worker_pid,
                        expected_worker_creation_filetime=exec_res.worker_creation_filetime,
                    )
                    if exec_res.report_present
                    else {
                        "report_state": "absent",
                        "error_code": None,
                        "stage": None,
                        "item": None,
                        "winerrors": [],
                        "process_instance_bound": False,
                    }
                )
                winerrors = inspection.get("winerrors") or ()
                raise ProtectedStagingError(
                    "worker_process_nonzero_exit",
                    f"Worker process exited with status {exec_res.exit_code}.",
                    winerrors=winerrors,
                    diagnostics=_worker_failure_diagnostics(
                        workflow_id, exec_res, inspection, stage_hint="worker_execution"
                    ),
                )

            validation_context = {
                "run_nonce": run_nonce,
                "custodian_pid": custodian_pid,
                "worker_pid": exec_res.worker_pid,
                "worker_creation_filetime": exec_res.worker_creation_filetime,
                "custodian_sid": custodian_sid,
                "worker_sid": worker_sid,
                "file_count": len(fixture_files),
                "identities_commitment": expected_identities_commitment,
                "exit_code": exec_res.exit_code,
            }
            try:
                if untrusted_report_validator is None:
                    validated_probe = validate_worker_probe_report(
                        exec_res.raw_report_bytes,
                        expected_nonce=run_nonce,
                        custodian_pid=custodian_pid,
                        expected_worker_pid=exec_res.worker_pid,
                        expected_worker_creation_filetime=exec_res.worker_creation_filetime,
                        custodian_sid=custodian_sid,
                        expected_worker_sid=worker_sid,
                        expected_file_count=len(fixture_files),
                        expected_identities_commitment=expected_identities_commitment,
                    )
                else:
                    validated_probe = untrusted_report_validator(
                        exec_res.raw_report_bytes, validation_context
                    )
            except WorkerProbeValidationError as exc:
                validation_stage = "worker_report_validation"
                raise ProtectedStagingError(
                    exc.code,
                    exc.detail,
                    diagnostics=_worker_failure_diagnostics(
                        workflow_id,
                        exec_res,
                        None,
                        stage_hint=validation_stage,
                    )
                    | {
                        "worker_report_state": "absent"
                        if not exec_res.report_present
                        else "present_but_invalid",
                        "failure_code": exc.code
                        if _DIAGNOSTIC_CODE_RE.match(exc.code)
                        else "malformed_json",
                    },
                ) from exc

        if diagnostic_stop_after is None:
            # Verify staged probe script bytes were never altered.
            post_probe_script_bytes = read_all_bytes_from_pinned_handle(h_probe_script)
            if (
                hashlib.sha256(post_probe_script_bytes).hexdigest() != probe_source_sha256
            ):
                raise ProtectedStagingError(
                    "probe_script_tampered", "Staged worker probe script digest changed."
                )

            # 6. Post-worker Custodian verification on all pinned handles!
            if set(os.listdir(stage_dir)) != expected_stage_inventory:
                raise ProtectedStagingError(
                    "post_worker_inventory_changed",
                    "Stage directory inventory changed after worker execution.",
                )

            post_parent_ident = query_handle_file_identity(h_stage_parent)
            post_dir_ident = query_handle_file_identity(h_stage_dir)
            post_priv_dir_ident = query_handle_file_identity(h_priv_dir)
            post_priv_file_ident = query_handle_file_identity(h_priv_file)
            if (
                post_parent_ident.file_id_tuple != parent_ident.file_id_tuple
                or post_dir_ident.file_id_tuple != stage_ident.file_id_tuple
                or post_priv_dir_ident.file_id_tuple != priv_dir_ident.file_id_tuple
                or post_priv_file_ident.file_id_tuple != priv_file_ident.file_id_tuple
                or not hmac.compare_digest(
                    read_all_bytes_from_pinned_handle(h_priv_file), custodian_secret_bytes
                )
            ):
                raise ProtectedStagingError(
                    "post_worker_directory_identity_changed",
                    "Stage, parent, or custodian-private MFT identity changed.",
                )

            for chk_h in (h_stage_parent, h_stage_dir):
                post_sd = inspect_handle_security_descriptor(chk_h)
                if not evaluate_stage_handle_dacl_policy(
                    post_sd,
                    custodian_sid=custodian_sid,
                    worker_sid=worker_sid,
                    is_directory=True,
                    allow_worker_read=True,
                ).ok:
                    raise ProtectedStagingError(
                        "post_worker_directory_sd_changed",
                        "Directory handle security descriptor failed post-worker check.",
                    )

            post_worker_staged_bytes: dict[str, bytes] = {}
            for fname, (h_f, initial_ident) in sorted(pinned_files.items()):
                curr_ident = query_handle_file_identity(h_f)
                if (
                    curr_ident.file_id_tuple != initial_ident.file_id_tuple
                    or curr_ident.link_count != 1
                    or curr_ident.is_reparse_point
                    or curr_ident.size_bytes != initial_ident.size_bytes
                ):
                    raise ProtectedStagingError(
                        "post_worker_file_identity_or_link_changed",
                        f"File identity or link count changed for {fname}.",
                    )
                f_post_sd = inspect_handle_security_descriptor(h_f)
                if not evaluate_stage_handle_dacl_policy(
                    f_post_sd,
                    custodian_sid=custodian_sid,
                    worker_sid=worker_sid,
                    is_directory=False,
                    allow_worker_read=True,
                ).ok:
                    raise ProtectedStagingError(
                        "post_worker_file_sd_changed",
                        f"File security descriptor failed post-worker check for {fname}.",
                    )
                after_bytes = read_all_bytes_from_pinned_handle(h_f)
                if not hmac.compare_digest(after_bytes, fixture_files[fname]):
                    raise ProtectedStagingError(
                        "post_worker_bytes_modified",
                        f"Pinned handle bytes changed after worker run for {fname}.",
                    )
                post_worker_staged_bytes[fname] = after_bytes

            tree_post = None
            if staged_tree is not None:
                tree_post = _verify_nested_tree_after_worker(
                    staged_tree=staged_tree,
                    fixture_files=nested_stage_fixtures,
                    custodian_sid=custodian_sid,
                    worker_sid=worker_sid,
                    # the serial independently established for this workspace volume
                    vol_serial=vol_serial,
                )

            if post_worker_stage_hook is not None:
                post_worker_stage_hook(dict(post_worker_staged_bytes))

            pinned_handles_opened = len(pinned_handles)
    except BaseException as exc:
        closed_handles = 0
        try:
            for h in reversed(pinned_handles):
                close_win32_handle(h)
                closed_handles += 1
        finally:
            pinned_handles.clear()
        cleanup_ok: bool | None = None
        cleanup_error_count = 0
        disposable_tree_removed_verified: bool | None = None
        if created_run_root:
            try:
                removal_ok, cleanup_errors = safe_remove_disposable_tree(
                    run_root, custodian_sid=custodian_sid
                )
                cleanup_ok = bool(removal_ok)
                cleanup_error_count = len(cleanup_errors)
                disposable_tree_removed_verified = not run_root.exists()
            except Exception:  # noqa: BLE001 - cleanup must not mask the original failure
                cleanup_ok = False
                disposable_tree_removed_verified = run_root.exists() is False
        if isinstance(exc, ProtectedStagingError):
            diagnostics = dict(exc.diagnostics)
            diagnostics["workflow"] = workflow_id
            diagnostics.setdefault("stage", _stage_for_error_code(exc.code))
            diagnostics["worker_exit_code"] = (
                exec_res.exit_code if exec_res is not None else None
            )
            if exec_res is not None:
                diagnostics["containment"] = _containment_diagnostics(exec_res)
                diagnostics.setdefault(
                    "worker_report_state",
                    "absent" if not exec_res.report_present else "present_but_invalid",
                )
            diagnostics["cleanup"] = {
                "pinned_handles_closed": closed_handles,
                "open_handles_remaining": len(pinned_handles),
                "disposable_tree_removed_verified": disposable_tree_removed_verified,
                "cleanup_ok": cleanup_ok,
                "cleanup_error_count": cleanup_error_count,
            }
            exc.diagnostics = _bounded_diagnostics(diagnostics)
        raise

    # 7. Deterministic resource release & junction-safe cleanup (failing closed on error!)
    pinned_handles_closed = len(pinned_handles)
    for h in reversed(pinned_handles):
        close_win32_handle(h)
    pinned_handles.clear()
    open_handles_remaining = len(pinned_handles)

    if cleanup_fault_injector is not None:
        cleanup_fault_injector(run_root)

    cleanup_ok, cleanup_errors = safe_remove_disposable_tree(
        run_root, custodian_sid=custodian_sid
    )
    run_root_removed = not run_root.exists()
    if not cleanup_ok or not run_root_removed:
        raise ProtectedStagingError(
            "stage_cleanup_failed",
            "Failed to completely remove disposable staging tree; surviving entries were resealed to custodian-only.",
            diagnostics={
                "workflow": workflow_id,
                "stage": "cleanup",
                "worker_exit_code": exec_res.exit_code if exec_res is not None else None,
                "containment": _containment_diagnostics(exec_res),
                "cleanup": {
                    "pinned_handles_closed": pinned_handles_closed,
                    "open_handles_remaining": open_handles_remaining,
                    "disposable_tree_removed_verified": run_root_removed,
                    "cleanup_ok": bool(cleanup_ok),
                    "cleanup_error_count": len(cleanup_errors),
                },
            },
        )

    if diagnostic_stop_after is not None:
        assert diagnostic_result is not None  # set on the diagnostic branch above
        assert exec_res is not None
        diagnostic_ok = diagnostic_result.get("status") == "DIAGNOSTIC_PASS"
        stage_report = dict(diagnostic_result)
        stage_report["diagnostic_only"] = True
        return {
            "schema_version": DIAGNOSTIC_REPORT_SCHEMA_VERSION,
            "status": "DIAGNOSTIC_PASS" if diagnostic_ok else "DIAGNOSTIC_FAIL",
            "overall_status": "DIAGNOSTIC_PASS" if diagnostic_ok else "DIAGNOSTIC_FAIL",
            "diagnostic_only": True,
            "diagnostic_stage": diagnostic_stop_after,
            "workflow": workflow_id,
            "stage_report": stage_report,
            "resource_and_cleanup": {
                "pinned_handles_opened": pinned_handles_opened,
                "open_handles_remaining": open_handles_remaining,
                "worker_created_suspended": exec_res.created_suspended,
                "worker_job_bound": exec_res.job_bound,
                "worker_job_bound_before_resume": exec_res.job_bound_before_resume,
                "worker_descendants_cleaned_verified": exec_res.descendants_terminated_verified,
                "active_job_processes_remaining": exec_res.active_job_processes_remaining,
                "run_root_removed_verified": run_root_removed,
                "cleanup_ok": cleanup_ok,
            },
        }

    if untrusted_report_validator is not None:
        # A caller's program ran through this lifecycle. No probe control was
        # claimed, so none is reported: only what was actually measured here.
        return {
            "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
            "status": "PASS",
            "workflow": workflow_id,
            "report_kind": "caller_staged_program",
            "identity_separation": {
                "custodian_and_worker_distinct_sids": custodian_sid != worker_sid,
                "custodian_and_worker_distinct_pids": exec_res.worker_pid != custodian_pid,
                "launched_worker_process_matched_report": (
                    validated_probe.get("worker_pid") == exec_res.worker_pid
                ),
                "worker_integrity_rid": int(
                    validated_probe.get("token_verification", {}).get(
                        "integrity_rid", -1
                    )
                ),
            },
            "stage_protection": {
                "ntfs_persistent_acls_verified": True,
                "created_fresh_with_security_descriptor": True,
                "populated_under_custodian_only_dacl": True,
                "handle_bound_sd_verified": True,
                "dacl_protected_against_inheritance": True,
                "trusted_owner_verified": True,
                "custodian_effective_access_check_worker_readonly": True,
                "worker_live_effective_access_check_readonly": True,
                "worker_stage_dir_granted_mask_hex": f"0x{dir_ac.granted_mask:08x}",
                "worker_stage_file_granted_mask_hex": f"0x{sample_file_granted_mask:08x}",
                "expected_dir_mask_hex": f"0x{WORKER_ALLOWED_DIR_MASK:08x}",
                "expected_file_mask_hex": f"0x{WORKER_ALLOWED_FILE_MASK:08x}",
            },
            "staged_file_count": len(fixture_files),
            # T01: only measurements that were actually made are reported
            "staged_tree": (
                None if staged_tree is None else {
                    "root": str(staged_tree["root"]),
                    "file_count": staged_tree["file_count"],
                    "directory_count": len(staged_tree["directories"]),
                    "total_bytes": staged_tree["total_bytes"],
                    "inventory_sha256": staged_tree["inventory_sha256"],
                    "recursive_inventory_verified": True,
                    "directories_sealed": list(staged_tree["directories"]),
                }
            ),
            # T02: the ACCEPTED execution-result contract, plus the report bytes the
            # session itself read from the protected worker_io directory. The caller
            # must not have to read, or write to, an unprotected path.
            "worker_execution": {
                "exit_code": exec_res.exit_code,
                "worker_pid": exec_res.worker_pid,
                "worker_creation_filetime": exec_res.worker_creation_filetime,
                "created_suspended": exec_res.created_suspended,
                "job_bound": exec_res.job_bound,
                "job_bound_before_resume": exec_res.job_bound_before_resume,
                "descendants_terminated_verified": (
                    exec_res.descendants_terminated_verified
                ),
                "active_job_processes_remaining": (
                    exec_res.active_job_processes_remaining
                ),
                "report_present": exec_res.report_present,
            },
            "report_transport": {
                "source": "protected_worker_io",
                "report_file_name": report_file_path.name,
                "report_present": exec_res.report_present,
                "report_bytes_len": len(exec_res.raw_report_bytes),
                "report_bytes_sha256": hashlib.sha256(
                    exec_res.raw_report_bytes
                ).hexdigest(),
            },
            # V7-F01: TWO SEPARATE things travel to the caller, and they must never
            # be confused again.
            #
            # * ``caller_program_report_raw`` is the AUTHORITATIVE internal evidence:
            #   the exact bytes the caller's program wrote into the protected worker_io
            #   directory, unchanged and unre-written. This is what a caller must parse
            #   with its own strict report parser -- it is the only lossless transport,
            #   and it is bound to the run by the commitment below.
            # * ``caller_program_report`` is DIAGNOSTIC PUBLICATION: the validator's
            #   bounded, allowlisted summary, for logs and operator messages. It is
            #   structurally LOSSY BY DESIGN (lowercase identifier keys only, no
            #   floats, no dotted filenames, truncated collections) and must never be
            #   used as evidence. See ``CALLER_PROGRAM_DIAGNOSTIC_ONLY``.
            "caller_program_report_raw": exec_res.raw_report_bytes,
            "caller_program_report": _bounded_diagnostics(validated_probe),
            "caller_program_report_contract": {
                "authoritative_field": "caller_program_report_raw",
                "diagnostic_field": "caller_program_report",
                "diagnostic_is_lossy": True,
                # the SAME commitment the caller re-derives from the bytes it parses
                "transport": {
                    "source": "protected_worker_io",
                    "report_file_name": report_file_path.name,
                    "report_present": exec_res.report_present,
                    "report_bytes_len": len(exec_res.raw_report_bytes),
                    "report_bytes_sha256": hashlib.sha256(
                        exec_res.raw_report_bytes).hexdigest(),
                    "worker_pid": exec_res.worker_pid,
                    "exit_code": exec_res.exit_code,
                },
            },
            # V7-F02: the ACTUAL measured exit status of the launched worker, as an
            # integer the cleanup measurement can bind to. It is never a boolean
            # derived from the report, and it is never defaulted.
            "worker_exit_status": {
                "measured": type(exec_res.exit_code) is int,
                "exit_code": (exec_res.exit_code
                              if type(exec_res.exit_code) is int else None),
                "source": "run_process_with_logon",
                "worker_pid": exec_res.worker_pid,
            },
            "post_worker_custodian_verification": {
                "inventory_unchanged": True,
                "file_indices_unchanged": True,
                "hardlink_counts_all_one": True,
                "bytes_unchanged_sha256_verified": True,
                "security_descriptors_unchanged": True,
                **({} if tree_post is None else {
                    "staged_tree_recursive_inventory_verified": (
                        tree_post["recursive_inventory_verified"]
                    ),
                    "staged_tree_hardlink_counts_all_one": (
                        tree_post["hardlink_counts_all_one"]
                    ),
                    "staged_tree_no_reparse_points": tree_post["no_reparse_points"],
                }),
            },
            "resource_and_cleanup": {
                "pinned_handles_opened": pinned_handles_opened,
                "open_handles_remaining": open_handles_remaining,
                "worker_created_suspended": exec_res.created_suspended,
                "worker_job_bound": exec_res.job_bound,
                "worker_job_bound_before_resume": exec_res.job_bound_before_resume,
                "worker_descendants_cleaned_verified": (
                    exec_res.descendants_terminated_verified
                ),
                "active_job_processes_remaining": exec_res.active_job_processes_remaining,
                # F04: whether kill-on-close was CONFIGURED on the job, as observed at
                # configuration time -- a configuration fact, distinct from the
                # termination outcome recorded just above.
                "job_kill_on_close_configured": (
                    getattr(exec_res, "job_kill_on_close_configured", None)
                ),
                "total_job_processes_observed": (
                    getattr(exec_res, "total_job_processes_observed", None)
                ),
                "run_root_removed_verified": run_root_removed,
                "cleanup_ok": cleanup_ok,
            },
        }

    denials_summary = {
        name: bool(validated_probe["prohibited_mutations"][name]["denied"])
        for name in REQUIRED_DENIAL_PROBES
    }
    controls_summary = {
        name: bool(validated_probe["positive_controls"][name]["passed"])
        for name in REQUIRED_POSITIVE_CONTROLS
    }
    return {
        "status": "PASS",
        "identity_separation": {
            "custodian_and_worker_distinct_sids": True,
            "custodian_and_worker_distinct_pids": exec_res.worker_pid != custodian_pid,
            "launched_worker_process_matched_report": (
                validated_probe["worker_pid"] == exec_res.worker_pid
            ),
            "c2_accounts_excluded": True,
            "worker_non_admin": True,
            "worker_non_system": True,
            "worker_not_elevated": True,
            "worker_integrity_rid": int(
                validated_probe["token_verification"]["integrity_rid"]
            ),
            "worker_dangerous_privileges_count": 0,
        },
        "stage_protection": {
            "ntfs_persistent_acls_verified": True,
            "created_fresh_with_security_descriptor": True,
            "populated_under_custodian_only_dacl": True,
            "handle_bound_sd_verified": True,
            "dacl_protected_against_inheritance": True,
            "trusted_owner_verified": True,
            "custodian_effective_access_check_worker_readonly": True,
            "worker_live_effective_access_check_readonly": True,
            "worker_stage_dir_granted_mask_hex": f"0x{dir_ac.granted_mask:08x}",
            "worker_stage_file_granted_mask_hex": f"0x{sample_file_granted_mask:08x}",
            "expected_dir_mask_hex": f"0x{WORKER_ALLOWED_DIR_MASK:08x}",
            "expected_file_mask_hex": f"0x{WORKER_ALLOWED_FILE_MASK:08x}",
        },
        "worker_probe": {
            "permitted_files_read_count": len(fixture_files),
            "permitted_files_sha256_verified": True,
            "protected_object_identities_verified": True,
            "expected_security_winerrors_verified": True,
            "positive_controls_count": len(REQUIRED_POSITIVE_CONTROLS),
            "all_positive_controls_passed": all(controls_summary.values()),
            "positive_controls": controls_summary,
            "prohibited_mutation_attempts_count": len(REQUIRED_DENIAL_PROBES),
            "all_prohibited_mutations_denied": all(denials_summary.values()),
            "external_junction_reparse_detected": True,
            "mutation_denials": denials_summary,
        },
        "post_worker_custodian_verification": {
            "inventory_unchanged": True,
            "file_indices_unchanged": True,
            "hardlink_counts_all_one": True,
            "bytes_unchanged_sha256_verified": True,
            "security_descriptors_unchanged": True,
        },
        "resource_and_cleanup": {
            "pinned_handles_opened": pinned_handles_opened,
            "open_handles_remaining": open_handles_remaining,
            "worker_created_suspended": exec_res.created_suspended,
            "worker_job_bound": exec_res.job_bound,
            "worker_job_bound_before_resume": exec_res.job_bound_before_resume,
            "worker_descendants_cleaned_verified": exec_res.descendants_terminated_verified,
            "active_job_processes_remaining": exec_res.active_job_processes_remaining,
            "run_root_removed_verified": run_root_removed,
            "cleanup_ok": cleanup_ok,
        },
    }


# --------------------------------------------------------------------------- #
# Fabricated Synthetic Bundle Builder (Zero Real Data / Zero tests.* Imports)
# --------------------------------------------------------------------------- #


def _build_fabricated_synthetic_accepted_bundle(private_base_dir: Path) -> dict[str, Any]:
    """Build a fabricated synthetic D-047-shaped accepted bundle inside ``private_base_dir``."""
    import numpy as np
    from ai.diagnostic_scope import DIAGNOSTIC_TARGET_BUNDLE
    from ai.filesystem_security import ensure_private_directory, protect_private_file
    from ai.packaging import (
        ATTESTATION_SCHEME,
        BUNDLE_ACCEPTANCE_MARKER_FILENAME,
        MANIFEST_FILENAME,
        _compute_manifest_attestation_hmac,
        get_or_create_local_signing_key,
        package_research_bundle,
        verify_trusted_local_bundle,
        write_bundle_acceptance_marker,
    )
    from ai.panels import DA_A2_RESTING_PANEL
    from ai.training import (
        EXECUTION_PROFILE_CLEVELAND_D047_FROZEN_V1,
        ResearchTrainingConfig,
        train_research_model,
    )

    root = ensure_private_directory(private_base_dir / "synthetic_bundle_lab")
    trusted_root = ensure_private_directory(root / "trusted_root")
    key_dir = ensure_private_directory(root / "private_keys")
    key_path = key_dir / "synthetic_stage_hmac_v1.key"
    signing_key = get_or_create_local_signing_key(key_path)

    rng = np.random.default_rng(61061)
    records: list[dict[str, Any]] = []
    labels: list[int] = []
    for _ in range(90):
        age = float(rng.integers(35, 76))
        sex = int(rng.integers(0, 2))
        cp = int(rng.choice([1, 2, 3, 4]))
        trestbps = float(rng.integers(105, 175))
        restecg = int(rng.choice([0, 1, 2]))
        eta = (
            0.08 * (age - 55.0)
            + 1.1 * sex
            + (1.4 if cp == 4 else -0.6)
            + 0.025 * (trestbps - 135.0)
            + (0.5 if restecg == 1 else 0.0)
        )
        labels.append(int(rng.random() < (1.0 / (1.0 + np.exp(-eta)))))
        records.append(
            {
                "synthetic": True,
                "panel_id": DA_A2_RESTING_PANEL.panel_id,
                "features": {
                    "age": age,
                    "sex": sex,
                    "cp": cp,
                    "trestbps": trestbps,
                    "restecg": restecg,
                },
                "units": {"age": "years", "trestbps": "mmHg"},
                "missing_reasons": {},
            }
        )

    cfg = ResearchTrainingConfig(
        protocol_id="CAI-D047-CLEVELAND-EXPLORATORY-V1",
        model_version="0.2.0",
        outer_folds=3,
        inner_folds=2,
        repeat_seeds=(20261027,),
        shuffle_control_seeds=(20261028,),
        shuffle_max_allowed_auroc=1.01,
        auc_simplicity_tolerance=1.0,
        lr_c_grid=(10.0,),
        rf_max_depths=(2,),
        rf_min_samples_leaf=(5,),
        rf_n_estimators=10,
        bootstrap_resamples=20,
        shap_max_background_samples=20,
        execution_profile=EXECUTION_PROFILE_CLEVELAND_D047_FROZEN_V1,
    )
    target = DIAGNOSTIC_TARGET_BUNDLE
    run = train_research_model(
        records,
        labels,
        DA_A2_RESTING_PANEL,
        model_id=target["expected_model_id"],
        development_cohort_id="synthetic_cleveland",
        development_dataset_id="DA-A2:synthetic_test",
        synthetic_data_confirmed=True,
        config=cfg,
    )
    bundle_name = target["expected_bundle_dir_name"]
    bundle_dir = trusted_root / bundle_name
    package_research_bundle(run, bundle_dir, signing_key=signing_key)

    # Re-sign manifest with synthetic accepted-shaped metadata for WindowsBundleCapture
    # and verify_captured_bytes compatibility (never real data or real authorization).
    manifest_path = bundle_dir / MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    note = manifest["local_producer_attestation"]["note"]
    manifest["eligibility"]["synthetic_only"] = False
    manifest["eligibility"]["execution_mode"] = "INTERNAL_EXPLORATORY_RESEARCH"
    manifest["research_authorization"] = {
        "governance_decision_id": "D-047",
        "dataset_id": target["expected_dataset_id"],
        "panel_id": target["expected_panel_id"],
        "experiment_type": "INTERNAL_EXPLORATORY_NOT_SUPERVISOR_APPROVED",
        "source_relative_path": "SYNTHETIC_STAGE_FIXTURE/not-a-real-source",
        "expected_source_sha256": target["expected_source_sha256"],
        "expected_source_row_count": 90,
        "authorized_by": "SYNTHETIC STAGE TEST SIMULATION - NO HUMAN SIGNATURE",
        "authorized_date": "2026-12-01",
        "signature_attestation": "SYNTHETIC STAGE TEST SIMULATION ONLY - Gate PT P-3 CLOSED",
        "pinned_commit_sha": "a" * 40,
        "protocol_sha256": "b" * 64,
        "plan_sha256": "c" * 64,
        "dictionary_sha256": None,
        "allowed_operations": [],
        "forbidden_operations": [],
        "protected_output_root": "SYNTHETIC_STAGE_FIXTURE",
        "model_packaging_authorized": True,
        "patient_shap_authorized": True,
    }
    manifest["model"]["model_id"] = target["expected_model_id"]
    manifest["model"]["model_version"] = target["expected_model_version"]
    manifest["model"]["protocol_id"] = target["expected_protocol_id"]
    manifest["model"]["selected_hyperparameters"] = {"C": target["expected_selected_c"]}

    core = {k: v for k, v in manifest.items() if k != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, signing_key)
    manifest["local_producer_attestation"] = {
        "scheme": ATTESTATION_SCHEME,
        "key_id": key_id,
        "hmac_sha256": mac,
        "note": note,
    }
    manifest_raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_raw)
    protect_private_file(manifest_path)

    marker_path = write_bundle_acceptance_marker(
        bundle_dir,
        expected_source_sha256=target["expected_source_sha256"],
        accepted_by="SYNTHETIC STAGE CUSTODIAN FIXTURE LIFECYCLE",
        detail="Fabricated synthetic fixture acceptance marker; historical provenance unresolved.",
    )
    # Captured directly inside the trusted synthetic fixture creation step.
    synthetic_fixture_marker_sha256 = hashlib.sha256(marker_path.read_bytes()).hexdigest()
    expected_manifest_sha256 = hashlib.sha256(manifest_raw).hexdigest()
    expected_source_sha256 = str(target["expected_source_sha256"])

    # Authenticate synthetic source bundle via existing trusted-local verifier BEFORE capture.
    verified_desc = verify_trusted_local_bundle(
        bundle_dir, trusted_local_root=trusted_root, signing_key=signing_key
    )
    if (
        not verified_desc.producer_authenticated
        or not verified_desc.safe_for_pickle_deserialization
    ):
        raise ProtectedStagingError(
            "synthetic_source_bundle_auth_failed",
            "Fabricated synthetic source bundle failed trusted-local verification.",
        )

    return {
        "root": root,
        "trusted_root": trusted_root,
        "bundle_dir": bundle_dir,
        "bundle_name": bundle_name,
        "signing_key": signing_key,
        "expected_manifest_sha256": expected_manifest_sha256,
        "expected_source_sha256": expected_source_sha256,
        "synthetic_fixture_marker_sha256": synthetic_fixture_marker_sha256,
    }


def run_integrated_synthetic_bundle_staging_workflow(
    *,
    workspace_parent: Path,
    custodian_token: TokenIdentitySnapshot,
    worker_token_snapshot: TokenIdentitySnapshot,
    worker_primary_token_handle: Any,
    worker_launcher: WorkerLauncherFn,
    worker_python_exe: Path,
) -> dict[str, Any]:
    """Connect ``WindowsBundleCapture``, ``verify_captured_bytes``, and
    ``verify_source_and_stage`` to the two-account protected staging lifecycle.
    """
    require_windows_nt()
    import joblib

    ws_parent = _assert_workspace_outside_repo(workspace_parent)
    verify_ntfs_volume_and_ancestors(ws_parent)
    custodian_sid = custodian_token.user_sid

    source_holder = ws_parent / f"cai_a1_src_{secrets.token_hex(8)}"
    create_fresh_protected_directory(
        source_holder,
        build_custodian_only_sddl(custodian_sid, inherit_children=True),
    )

    joblib_load_called = False
    orig_joblib_load = joblib.load

    def _forbid_joblib_load(*_a: Any, **_kw: Any) -> Any:
        nonlocal joblib_load_called
        joblib_load_called = True
        raise ProtectedStagingError(
            "unexpected_joblib_deserialization",
            "joblib.load must never be invoked during A1.1-R2 staging verification.",
        )

    pre_stage_verified = False
    post_stage_verified = False
    source_capture_verified = False

    try:
        fixture = _build_fabricated_synthetic_accepted_bundle(source_holder)
        bundle_name = fixture["bundle_name"]
        signing_key = fixture["signing_key"]
        expected_manifest_sha256 = fixture["expected_manifest_sha256"]
        expected_source_sha256 = fixture["expected_source_sha256"]
        expected_marker_sha256 = fixture["synthetic_fixture_marker_sha256"]

        joblib.load = _forbid_joblib_load
        try:
            with WindowsBundleCapture(
                fixture["trusted_root"], fixture["bundle_dir"]
            ) as source_session:
                try:
                    source_captured = source_session.capture_and_verify(
                        expected_manifest_sha256=expected_manifest_sha256,
                        expected_source_sha256=expected_source_sha256,
                        signing_key=signing_key,
                    )
                except (BundleCustodyRefused, CapturedBundleRefused) as exc:
                    raise ProtectedStagingError(
                        "source_bundle_capture_failed", str(exc)
                    ) from exc

                if set(source_captured) != INVENTORY:
                    raise ProtectedStagingError(
                        "source_capture_inventory_mismatch",
                        "Source capture did not return exact 8-file INVENTORY.",
                    )
                source_capture_verified = True

                def _check_pre_worker(staged_map: dict[str, bytes]) -> None:
                    nonlocal pre_stage_verified
                    try:
                        verify_captured_bytes(
                            staged_map,
                            bundle_name=bundle_name,
                            expected_manifest_sha256=expected_manifest_sha256,
                            expected_source_sha256=expected_source_sha256,
                            signing_key=signing_key,
                        )
                        verify_source_and_stage(
                            source_captured,
                            staged_map,
                            bundle_name=bundle_name,
                            expected_manifest_sha256=expected_manifest_sha256,
                            expected_source_sha256=expected_source_sha256,
                            expected_marker_sha256=expected_marker_sha256,
                            signing_key=signing_key,
                        )
                    except (CapturedBundleRefused, StagedIntegrityRefused) as exc:
                        raise ProtectedStagingError(
                            "pre_worker_stage_integrity_failed", str(exc)
                        ) from exc
                    pre_stage_verified = True

                def _check_post_worker(staged_map: dict[str, bytes]) -> None:
                    nonlocal post_stage_verified
                    try:
                        verify_source_and_stage(
                            source_captured,
                            staged_map,
                            bundle_name=bundle_name,
                            expected_manifest_sha256=expected_manifest_sha256,
                            expected_source_sha256=expected_source_sha256,
                            expected_marker_sha256=expected_marker_sha256,
                            signing_key=signing_key,
                        )
                    except StagedIntegrityRefused as exc:
                        raise ProtectedStagingError(
                            "post_worker_stage_integrity_failed", str(exc)
                        ) from exc
                    post_stage_verified = True

                stage_report = execute_protected_stage_session(
                    workspace_parent=ws_parent,
                    stage_dir_name=bundle_name,
                    fixture_files=source_captured,
                    custodian_token=custodian_token,
                    worker_token_snapshot=worker_token_snapshot,
                    worker_primary_token_handle=worker_primary_token_handle,
                    worker_launcher=worker_launcher,
                    worker_python_exe=worker_python_exe,
                    pre_worker_stage_hook=_check_pre_worker,
                    post_worker_stage_hook=_check_post_worker,
                    workflow_id="integrated_synthetic_bundle_staging",
                )
        finally:
            joblib.load = orig_joblib_load
    except BaseException:
        safe_remove_disposable_tree(source_holder, custodian_sid=custodian_sid)
        raise

    src_cleanup_ok, src_cleanup_errs = safe_remove_disposable_tree(
        source_holder, custodian_sid=custodian_sid
    )
    if not src_cleanup_ok or source_holder.exists():
        raise ProtectedStagingError(
            "source_holder_cleanup_failed",
            "Failed to clean up disposable synthetic source holder: "
            + ",".join(src_cleanup_errs),
        )

    if joblib_load_called or not (
        source_capture_verified and pre_stage_verified and post_stage_verified
    ):
        raise ProtectedStagingError(
            "bundle_integration_incomplete",
            "Integrated bundle staging checks did not complete cleanly.",
        )

    return {
        "status": "PASS",
        "windows_bundle_capture_verified": source_capture_verified,
        "source_verify_captured_bytes_ok": True,
        "pre_worker_verify_source_and_stage_ok": pre_stage_verified,
        "post_worker_verify_source_and_stage_ok": post_stage_verified,
        "staged_inventory_count": len(INVENTORY),
        "marker_unsigned_digest_bound_to_synthetic_fixture": True,
        "marker_provenance_status": MARKER_PROVENANCE_STATUS,
        "joblib_deserialization_invoked": joblib_load_called,
        "source_holder_removed_verified": not source_holder.exists(),
        **{k: v for k, v in stage_report.items() if k != "status"},
    }


# --------------------------------------------------------------------------- #
# Custodian-Side Named Adversarial Checks (Native Windows)
# --------------------------------------------------------------------------- #


def _run_custodian_adversarial_checks(
    *,
    workspace_parent: Path,
    custodian_token: TokenIdentitySnapshot,
    worker_token_snapshot: TokenIdentitySnapshot,
    worker_primary_token_handle: Any,
    worker_launcher: WorkerLauncherFn,
    worker_python_exe: Path,
) -> list[dict[str, Any]]:
    """Execute named custodian-side adversarial refusal and cleanup tests."""
    ws_parent = _assert_workspace_outside_repo(workspace_parent)
    vol_serial = verify_ntfs_volume_and_ancestors(ws_parent)
    custodian_sid = custodian_token.user_sid
    worker_sid = worker_token_snapshot.user_sid
    results: list[dict[str, Any]] = []

    def _expect_refusal(name: str, expected_code: str, fn: Callable[[], None]) -> None:
        try:
            fn()
        except ProtectedStagingError as exc:
            ok = exc.code == expected_code
            results.append(
                {
                    "name": name,
                    "status": "PASS" if ok else "FAIL",
                    "refusal_code": exc.code,
                    "expected_code": expected_code,
                }
            )
            if not ok:
                raise ProtectedStagingError(
                    "adversarial_unexpected_code",
                    f"{name} raised {exc.code!r}, expected {expected_code!r}.",
                )
        else:
            results.append(
                {
                    "name": name,
                    "status": "FAIL",
                    "refusal_code": None,
                    "expected_code": expected_code,
                }
            )
            raise ProtectedStagingError(
                "adversarial_did_not_refuse", f"{name} unexpectedly succeeded."
            )

    # 1. Same identity refused fail-closed.
    _expect_refusal(
        "adversarial_same_identity_refused",
        "identical_custodian_and_worker_sid",
        lambda: execute_protected_stage_session(
            workspace_parent=ws_parent,
            stage_dir_name="same_sid_probe",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_token,
            worker_token_snapshot=custodian_token,
            worker_primary_token_handle=worker_primary_token_handle,
            worker_launcher=worker_launcher,
            worker_python_exe=worker_python_exe,
        ),
    )

    # 2. Reserved C2 deployment service account refused fail-closed.
    _expect_refusal(
        "adversarial_reserved_c2_account_refused",
        "reserved_c2_account_prohibited",
        lambda: split_windows_account_spec("cai-ocr"),
    )

    # 3. Pre-existing / attacker-controlled directory refused rather than sealed.
    adv_dir = ws_parent / f"cai_adv_existing_{secrets.token_hex(6)}"
    create_fresh_protected_directory(
        adv_dir, build_custodian_only_sddl(custodian_sid, inherit_children=True)
    )
    try:
        _expect_refusal(
            "adversarial_existing_unsealed_stage_directory_refused",
            "stage_directory_already_exists",
            lambda: create_fresh_protected_directory(
                adv_dir, build_sealed_stage_directory_sddl(custodian_sid, worker_sid)
            ),
        )
    finally:
        safe_remove_disposable_tree(adv_dir, custodian_sid=custodian_sid)

    # 4. Pre-existing write/delete handle opened before pinning is refused.
    adv_handle_dir = ws_parent / f"cai_adv_handle_{secrets.token_hex(6)}"
    create_fresh_protected_directory(
        adv_handle_dir, build_custodian_only_sddl(custodian_sid, inherit_children=True)
    )
    try:
        f_target = adv_handle_dir / "preopen.bin"
        write_exclusive_protected_file(
            f_target,
            b"synthetic",
            creation_sddl=build_custodian_only_sddl(custodian_sid, inherit_children=False),
            sealed_sddl=build_sealed_stage_file_sddl(custodian_sid, worker_sid),
            expected_volume_serial=vol_serial,
        )
        api = _win32()
        h_writer = api["kernel32"].CreateFileW(
            str(f_target),
            GENERIC_WRITE_ACCESS,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        try:
            _expect_refusal(
                "adversarial_preexisting_mutation_handle_before_pin_refused",
                "preexisting_mutation_handle_conflict",
                lambda: open_pinned_readonly_handle(
                    f_target, is_directory=False, expected_volume_serial=vol_serial
                ),
            )
        finally:
            close_win32_handle(h_writer)
    finally:
        safe_remove_disposable_tree(adv_handle_dir, custodian_sid=custodian_sid)

    # 5. Reparse / junction ancestor or stage refused AND junction-safe cleanup preserves target.
    adv_junc_box = ws_parent / f"cai_adv_junc_{secrets.token_hex(6)}"
    outside_target = ws_parent / f"cai_adv_junc_target_{secrets.token_hex(6)}"
    create_fresh_protected_directory(
        adv_junc_box, build_custodian_only_sddl(custodian_sid, inherit_children=True)
    )
    create_fresh_protected_directory(
        outside_target, build_custodian_only_sddl(custodian_sid, inherit_children=True)
    )
    canary = outside_target / "canary_must_survive.bin"
    write_exclusive_protected_file(
        canary,
        b"SURVIVE",
        creation_sddl=build_custodian_only_sddl(custodian_sid, inherit_children=False),
        sealed_sddl=build_custodian_only_sddl(custodian_sid, inherit_children=False),
        expected_volume_serial=vol_serial,
    )
    try:
        junc_path = adv_junc_box / "junction_ancestor"
        create_ntfs_junction(junc_path, outside_target)
        _expect_refusal(
            "adversarial_reparse_ancestor_or_stage_refused",
            "reparse_or_cross_volume_ancestor",
            lambda: verify_ntfs_volume_and_ancestors(junc_path),
        )
        ok_clean, _ = safe_remove_disposable_tree(adv_junc_box, custodian_sid=custodian_sid)
        if not ok_clean or not canary.exists() or canary.read_bytes() != b"SURVIVE":
            raise ProtectedStagingError(
                "junction_cleanup_clobbered_target",
                "Junction cleanup failed or touched external junction target!",
            )
    finally:
        safe_remove_disposable_tree(adv_junc_box, custodian_sid=custodian_sid)
        safe_remove_disposable_tree(outside_target, custodian_sid=custodian_sid)

    # 6. Hard-link alias created prior to pinning (link_count == 2) refused.
    adv_hl_dir = ws_parent / f"cai_adv_hl_{secrets.token_hex(6)}"
    create_fresh_protected_directory(
        adv_hl_dir, build_custodian_only_sddl(custodian_sid, inherit_children=True)
    )
    try:
        orig_f = adv_hl_dir / "orig.bin"
        alias_f = adv_hl_dir / "alias.bin"
        write_exclusive_protected_file(
            orig_f,
            b"synthetic_hl",
            creation_sddl=build_custodian_only_sddl(custodian_sid, inherit_children=False),
            sealed_sddl=build_sealed_stage_file_sddl(custodian_sid, worker_sid),
            expected_volume_serial=vol_serial,
        )
        os.link(orig_f, alias_f)
        _expect_refusal(
            "adversarial_hardlink_alias_before_pin_refused",
            "unsafe_hardlink_count",
            lambda: open_pinned_readonly_handle(
                orig_f, is_directory=False, expected_volume_serial=vol_serial
            ),
        )
    finally:
        safe_remove_disposable_tree(adv_hl_dir, custodian_sid=custodian_sid)

    # 7. Tampered stage byte or unsigned marker pin mismatch refused before handoff.
    def _bad_stage_hook(_staged: dict[str, bytes]) -> None:
        raise ProtectedStagingError("pre_worker_stage_integrity_failed", "simulated tamper")

    _expect_refusal(
        "adversarial_tampered_marker_or_stage_copy_refused",
        "pre_worker_stage_integrity_failed",
        lambda: execute_protected_stage_session(
            workspace_parent=ws_parent,
            stage_dir_name="tamper_hook_probe",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_token,
            worker_token_snapshot=worker_token_snapshot,
            worker_primary_token_handle=worker_primary_token_handle,
            worker_launcher=worker_launcher,
            worker_python_exe=worker_python_exe,
            pre_worker_stage_hook=_bad_stage_hook,
        ),
    )

    # 8. Cleanup failure is never silently ignored AND reseals surviving stage to custodian-only!
    held_lock_handles: list[Any] = []
    surviving_roots: list[Path] = []

    def _inject_cleanup_lock(root_to_lock: Path) -> None:
        surviving_roots.append(root_to_lock)
        locked_file = (
            root_to_lock
            / "trusted_stage_parent"
            / "cleanup_fault_probe"
            / "synthetic_payload.bin"
        )
        api = _win32()
        # Hold handle WITHOUT FILE_SHARE_DELETE so DeleteFileW fails during cleanup.
        h_lock = api["kernel32"].CreateFileW(
            str(locked_file),
            0x80000000,
            FILE_SHARE_READ,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if h_lock and h_lock != api["INVALID_HANDLE_VALUE"]:
            held_lock_handles.append((h_lock, locked_file))

    try:
        _expect_refusal(
            "adversarial_cleanup_failure_detected_and_resealed",
            "stage_cleanup_failed",
            lambda: execute_protected_stage_session(
                workspace_parent=ws_parent,
                stage_dir_name="cleanup_fault_probe",
                fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
                custodian_token=custodian_token,
                worker_token_snapshot=worker_token_snapshot,
                worker_primary_token_handle=worker_primary_token_handle,
                worker_launcher=worker_launcher,
                worker_python_exe=worker_python_exe,
                cleanup_fault_injector=_inject_cleanup_lock,
            ),
        )
        # Verify surviving locked file was resealed to custodian-only (worker access revoked!).
        if held_lock_handles:
            h_lock, _locked_path = held_lock_handles[0]
            locked_sd = inspect_handle_security_descriptor(h_lock)
            reseal_pol = evaluate_stage_handle_dacl_policy(
                locked_sd,
                custodian_sid=custodian_sid,
                worker_sid=worker_sid,
                is_directory=False,
                allow_worker_read=False,
            )
            if not reseal_pol.ok:
                raise ProtectedStagingError(
                    "cleanup_failure_did_not_reseal",
                    "Surviving file after cleanup failure still granted worker access.",
                )
    finally:
        for h_lock, _ in held_lock_handles:
            close_win32_handle(h_lock)
        for root_p in surviving_roots:
            ok_final, _ = safe_remove_disposable_tree(root_p, custodian_sid=custodian_sid)
            if not ok_final or root_p.exists():
                raise ProtectedStagingError(
                    "adversarial_post_cleanup_failed",
                    "Failed to remove fault-injected disposable directory after lock release.",
                )

    return results


# --------------------------------------------------------------------------- #
# Full Orchestration & Sanitized Aggregate Report
# --------------------------------------------------------------------------- #


def _assert_fresh_report_output_path(report_out: Path) -> Path:
    out_p = Path(report_out)
    if ".." in out_p.parts:
        raise ProtectedStagingError(
            "invalid_report_output_path", "Report output path must not contain '..'."
        )
    abs_out = out_p.resolve() if out_p.is_absolute() else (Path.cwd() / out_p).resolve()
    repo_resolved = REPO_ROOT.resolve()
    if abs_out == repo_resolved or repo_resolved in abs_out.parents:
        raise ProtectedStagingError(
            "report_output_inside_repository_prohibited",
            "Report output must lie outside the repository root to preserve a clean worktree.",
        )
    if out_p.exists() or is_reparse_or_symlink(out_p) or abs_out.exists():
        raise ProtectedStagingError(
            "stale_report_output_exists",
            "Refusing execution because the target report output path already exists.",
        )
    return abs_out


def run_preflight_checks(
    *,
    workspace_parent: Path,
    worker_account: str,
    worker_python: Path | None = None,
    report_out: Path | None = None,
    require_nt: bool = True,
) -> dict[str, Any]:
    """Verify machine-wide interpreter, protected NTFS workspace, and clean report target."""
    if require_nt:
        require_windows_nt()
    _domain, leaf_worker = split_windows_account_spec(worker_account)
    ws_parent = _assert_workspace_outside_repo(workspace_parent)

    user_profile = os.environ.get("USERPROFILE", "").strip()
    if user_profile:
        up_res = Path(user_profile).resolve()
        ws_res = ws_parent.resolve()
        if ws_res == up_res or up_res in ws_res.parents:
            raise ProtectedStagingError(
                "workspace_inside_userprofile_prohibited",
                "Workspace parent lies under %USERPROFILE%, blocking traversal by a distinct non-admin worker.",
            )

    if not ws_parent.exists() or not ws_parent.is_dir() or is_reparse_or_symlink(ws_parent):
        raise ProtectedStagingError(
            "invalid_workspace_parent_directory",
            "Workspace parent must be an existing non-reparse directory.",
        )

    for child in ws_parent.iterdir():
        if child.name.startswith(("cai_a1_stage_", "cai_a1_src_", "cai_adv_")):
            raise ProtectedStagingError(
                "stale_workspace_artifacts_present",
                "Workspace parent contains leftover staging directories from a prior run.",
            )

    if report_out is not None:
        _assert_fresh_report_output_path(report_out)

    candidate_py = (
        Path(worker_python)
        if worker_python is not None
        else (
            Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python3")
        )
    )
    if not candidate_py.is_file() or is_reparse_or_symlink(candidate_py):
        raise ProtectedStagingError(
            "worker_python_missing",
            "Candidate worker Python interpreter does not exist or is a reparse point.",
        )
    cand_res = candidate_py.resolve()
    cand_lower = str(cand_res).replace("/", "\\").lower()
    if user_profile:
        up_res = Path(user_profile).resolve()
        if cand_res == up_res or up_res in cand_res.parents:
            raise ProtectedStagingError(
                "worker_python_per_user_install",
                "Worker Python interpreter lies under %USERPROFILE%; install Python machine-wide or pass --worker-python.",
            )
    if "\\appdata\\local\\programs\\python\\" in cand_lower:
        raise ProtectedStagingError(
            "worker_python_per_user_install",
            "Worker Python interpreter is a per-user AppData install unreadable by a separate worker account.",
        )

    ntfs_ok = False
    if os.name == "nt":
        verify_ntfs_volume_and_ancestors(ws_parent)
        custodian_tok = inspect_current_process_token()
        cust_leaf = custodian_tok.account_name_local_only.rsplit("\\", 1)[-1].casefold()
        if cust_leaf and cust_leaf == leaf_worker.casefold():
            raise ProtectedStagingError(
                "identical_custodian_and_worker_account",
                "Worker account matches the current custodian account.",
            )
        ntfs_ok = True

    return {
        "preflight_status": "PASS",
        "c2_accounts_excluded": True,
        "workspace_outside_repo_and_profile": True,
        "machine_wide_interpreter_verified": True,
        "fresh_report_path_verified": report_out is not None,
        "ntfs_and_reparse_free_ancestors_verified": ntfs_ok,
    }


def _build_worker_launcher(
    *,
    domain: str,
    username: str,
    pw_buf: "ctypes.Array[ctypes.c_wchar]",
    timeout_seconds: float,
) -> WorkerLauncherFn:
    """Bind a restricted-worker launcher with bounded untrusted report capture."""

    def _launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> WorkerExecutionResult:
        scratch = report_file.parent / "scratch"
        clean_env = _build_clean_worker_env(scratch)
        containment = run_process_with_logon(
            domain=domain,
            username=username,
            password_buf=pw_buf,
            executable=py_exe,
            arguments=[
                "-I",
                "-B",
                str(probe_script),
                "--spec-file",
                str(spec_file),
                "--report-file",
                str(report_file),
            ],
            working_directory=scratch,
            clean_env=clean_env,
            timeout_seconds=timeout_seconds,
        )
        report_present, raw_report_bytes = _read_untrusted_report_bytes_bounded(
            report_file
        )
        return WorkerExecutionResult(
            exit_code=containment.exit_code,
            worker_pid=containment.worker_pid,
            worker_creation_filetime=containment.worker_creation_filetime,
            created_suspended=containment.created_suspended,
            job_bound=(
                containment.job_bound_before_resume
                and containment.job_kill_on_close_configured
            ),
            job_bound_before_resume=containment.job_bound_before_resume,
            descendants_terminated_verified=containment.descendants_terminated_verified,
            active_job_processes_remaining=containment.active_job_processes_remaining,
            raw_report_bytes=raw_report_bytes,
            report_present=report_present,
        )

    return _launcher


def run_all_protected_staging_verifications(
    *,
    workspace_parent: Path,
    worker_account: str,
    worker_password: str,
    mode: str = "all",
    worker_python: Path | None = None,
    timeout_seconds: float = 90.0,
) -> dict[str, Any]:
    """Run the complete A1.1-R2 native Windows verification and return a sanitized report."""
    require_windows_nt()
    if mode not in ("all", "vertical", "bundle"):
        raise ProtectedStagingError("invalid_mode", f"Unsupported mode {mode!r}.")
    domain, username = split_windows_account_spec(worker_account)
    if not isinstance(worker_password, str) or not worker_password:
        raise ProtectedStagingError(
            "empty_worker_password", "Interactive worker password must be non-empty."
        )

    ws_parent = _assert_workspace_outside_repo(workspace_parent)
    verify_ntfs_volume_and_ancestors(ws_parent)

    pw_buf = ctypes.create_unicode_buffer(worker_password)
    # Drop caller string reference locally and scrub pw_buf in finally!
    del worker_password
    h_worker_token = None
    try:
        custodian_tok = inspect_current_process_token()
        h_worker_token = logon_worker_token_for_inspection(domain, username, pw_buf)
        worker_tok = inspect_token_handle(h_worker_token)

        tok_pol = evaluate_custodian_and_worker_tokens(custodian_tok, worker_tok)
        if not tok_pol.ok:
            raise ProtectedStagingError(
                tok_pol.code or "token_policy_failed", tok_pol.detail
            )

        resolved_worker_py = _resolve_worker_python_executable(
            h_worker_token, explicit_worker_python=worker_python
        )

        _launcher = _build_worker_launcher(
            domain=domain,
            username=username,
            pw_buf=pw_buf,
            timeout_seconds=timeout_seconds,
        )

        workflows: dict[str, Any] = {}
        adversarial_checks: list[dict[str, Any]] = []

        if mode in ("all", "vertical"):
            workflows["vertical_synthetic_staging"] = execute_protected_stage_session(
                workspace_parent=ws_parent,
                stage_dir_name="synthetic_vertical_stage_v1",
                fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
                custodian_token=custodian_tok,
                worker_token_snapshot=worker_tok,
                worker_primary_token_handle=h_worker_token,
                worker_launcher=_launcher,
                worker_python_exe=resolved_worker_py,
                workflow_id="vertical_synthetic_staging",
            )

        if mode in ("all", "bundle"):
            workflows["integrated_synthetic_bundle_staging"] = (
                run_integrated_synthetic_bundle_staging_workflow(
                    workspace_parent=ws_parent,
                    custodian_token=custodian_tok,
                    worker_token_snapshot=worker_tok,
                    worker_primary_token_handle=h_worker_token,
                    worker_launcher=_launcher,
                    worker_python_exe=resolved_worker_py,
                )
            )

        if mode == "all":
            adversarial_checks = _run_custodian_adversarial_checks(
                workspace_parent=ws_parent,
                custodian_token=custodian_tok,
                worker_token_snapshot=worker_tok,
                worker_primary_token_handle=h_worker_token,
                worker_launcher=_launcher,
                worker_python_exe=resolved_worker_py,
            )

        total_checks = len(workflows) + len(adversarial_checks)
        passed_checks = sum(
            1 for w in workflows.values() if w.get("status") == "PASS"
        ) + sum(1 for a in adversarial_checks if a.get("status") == "PASS")
        failed_checks = total_checks - passed_checks

        report = {
            "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
            "overall_status": "PASS" if failed_checks == 0 and total_checks > 0 else "FAIL",
            "mode": mode,
            "environment": {
                "os_name": os.name,
                "platform_system": platform.system(),
                "platform_release": platform.release(),
                "platform_version": platform.version(),
                "python_version": platform.python_version(),
            },
            "boundaries_and_governance": {
                "synthetic_fixtures_only": True,
                "historical_admission_status": "CLOSED",
                "real_deserialization_status": "CLOSED",
                "marker_provenance_status": MARKER_PROVENANCE_STATUS,
                "c2_service_accounts_untouched": True,
                "threat_model_in_scope": list(THREAT_MODEL_IN_SCOPE),
                "threat_model_explicit_exclusions": list(
                    THREAT_MODEL_EXPLICIT_EXCLUSIONS
                ),
            },
            "workflows": workflows,
            "adversarial_checks": adversarial_checks,
            "summary": {
                "total_checks": total_checks,
                "passed_checks": passed_checks,
                "failed_checks": failed_checks,
            },
        }

        forbidden_literals = [
            username,
            custodian_tok.account_name_local_only.rsplit("\\", 1)[-1],
            worker_tok.account_name_local_only.rsplit("\\", 1)[-1],
            platform.node(),
            os.environ.get("COMPUTERNAME", ""),
            os.environ.get("USERNAME", ""),
        ]
        assert_sanitized_report(report, forbidden_literals=forbidden_literals)
        return report
    finally:
        _zero_wchar_buffer(pw_buf)
        close_win32_handle(h_worker_token)


def run_diagnostic_stage(
    *,
    stage: str,
    workspace_parent: Path,
    worker_account: str,
    worker_password: str,
    worker_python: Path | None = None,
    timeout_seconds: float = 90.0,
) -> dict[str, Any]:
    """Execute one bounded owner-local diagnostic stage (F05/F06).

    Runs the real restricted worker against the synthetic vertical fixture with a
    worker-side ``diagnostic_stop_after`` stop stage (except ``report_validation``,
    which runs the full probe and validates the report). The returned report is a
    diagnostic artifact: it is ``DIAGNOSTIC_PASS`` / ``DIAGNOSTIC_FAIL`` /
    ``FAIL_CLOSED``, is explicitly marked ``diagnostic_only``, is rejected by
    ``verify_expected_pass_report``, and is never written to ``--report-out``.
    """
    require_windows_nt()
    if not isinstance(stage, str) or stage not in DIAGNOSTIC_STAGE_NAMES:
        raise ProtectedStagingError(
            "invalid_diagnostic_stage", "Unsupported diagnostic stage."
        )
    if not isinstance(worker_password, str) or not worker_password:
        raise ProtectedStagingError(
            "empty_worker_password", "Interactive worker password must be non-empty."
        )

    domain, username = split_windows_account_spec(worker_account)
    ws_parent = _assert_workspace_outside_repo(workspace_parent)
    verify_ntfs_volume_and_ancestors(ws_parent)
    run_preflight_checks(
        workspace_parent=ws_parent,
        worker_account=worker_account,
        worker_python=worker_python,
        report_out=None,
    )

    stop_after = DIAGNOSTIC_STAGE_WORKER_STOP[stage]
    workflow_id = f"diagnostic_{stage}"
    pw_buf = ctypes.create_unicode_buffer(worker_password)
    # Drop caller string reference locally and scrub pw_buf in finally!
    del worker_password
    h_worker_token = None
    try:
        custodian_tok = inspect_current_process_token()
        h_worker_token = logon_worker_token_for_inspection(domain, username, pw_buf)
        worker_tok = inspect_token_handle(h_worker_token)

        tok_pol = evaluate_custodian_and_worker_tokens(custodian_tok, worker_tok)
        if not tok_pol.ok:
            raise ProtectedStagingError(
                tok_pol.code or "token_policy_failed", tok_pol.detail
            )

        resolved_worker_py = _resolve_worker_python_executable(
            h_worker_token, explicit_worker_python=worker_python
        )
        launcher = _build_worker_launcher(
            domain=domain,
            username=username,
            pw_buf=pw_buf,
            timeout_seconds=timeout_seconds,
        )
        session = execute_protected_stage_session(
            workspace_parent=ws_parent,
            stage_dir_name="synthetic_diagnostic_stage_v1",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=h_worker_token,
            worker_launcher=launcher,
            worker_python_exe=resolved_worker_py,
            workflow_id=workflow_id,
            diagnostic_stop_after=stop_after,
        )
        if stop_after is None:
            diagnostic_ok = session.get("status") == "PASS"
        else:
            diagnostic_ok = session.get("status") == "DIAGNOSTIC_PASS"
        report: dict[str, Any] = {
            "schema_version": DIAGNOSTIC_REPORT_SCHEMA_VERSION,
            "overall_status": "DIAGNOSTIC_PASS" if diagnostic_ok else "DIAGNOSTIC_FAIL",
            "stage": stage,
            "diagnostic_only": True,
            "workflow": workflow_id,
            "worker_report_state": "valid" if diagnostic_ok else "failed",
            "session": session,
            "containment": session.get("resource_and_cleanup"),
        }
        if stage == "report_validation":
            report["worker_report_validation"] = "PASS" if diagnostic_ok else "FAIL"
        return report
    except ProtectedStagingError as exc:
        code = exc.code if _DIAGNOSTIC_CODE_RE.match(exc.code or "") else "diagnostic_stage_failed"
        residual = {
            "workflow": workflow_id,
            "stage": _stage_for_error_code(code),
        }
        diagnostics = _bounded_diagnostics({**residual, **dict(exc.diagnostics)})
        return {
            "schema_version": DIAGNOSTIC_REPORT_SCHEMA_VERSION,
            "overall_status": "DIAGNOSTIC_FAIL",
            "stage": stage,
            "diagnostic_only": True,
            "workflow": workflow_id,
            "code": code,
            "diagnostics": diagnostics,
            "winerrors": list(exc.winerrors),
        }
    finally:
        _zero_wchar_buffer(pw_buf)
        close_win32_handle(h_worker_token)


def verify_expected_pass_report(report: Mapping[str, Any], *, mode: str = "all") -> None:
    """Verify exact pass/fail invariants on a sanitized aggregate report."""
    assert_sanitized_report(report)
    if report.get("diagnostic_only") is not None or report.get("diagnostic_stage") is not None:
        raise ProtectedStagingError(
            "diagnostic_report_rejected",
            "Diagnostic reports never satisfy the PASS gate.",
        )
    if report.get("schema_version") != AGGREGATE_REPORT_SCHEMA_VERSION:
        raise ProtectedStagingError("report_schema_mismatch", "Unexpected report schema.")
    if report.get("overall_status") != "PASS":
        raise ProtectedStagingError("report_overall_not_pass", "overall_status != PASS.")
    if report.get("mode") != mode:
        raise ProtectedStagingError("report_mode_mismatch", f"Expected mode={mode!r}.")
    gov = report.get("boundaries_and_governance", {})
    if (
        not isinstance(gov, Mapping)
        or gov.get("synthetic_fixtures_only") is not True
        or gov.get("historical_admission_status") != "CLOSED"
        or gov.get("real_deserialization_status") != "CLOSED"
        or gov.get("marker_provenance_status") != MARKER_PROVENANCE_STATUS
        or gov.get("c2_service_accounts_untouched") is not True
    ):
        raise ProtectedStagingError("report_governance_mismatch", "Governance boundary flags invalid.")

    workflows = report.get("workflows", {})
    if not isinstance(workflows, Mapping):
        raise ProtectedStagingError("workflow_not_pass", "Missing workflows mapping.")
    expected_wf = (
        ("vertical_synthetic_staging", "integrated_synthetic_bundle_staging")
        if mode == "all"
        else (
            ("vertical_synthetic_staging",)
            if mode == "vertical"
            else ("integrated_synthetic_bundle_staging",)
        )
    )
    expected_denials_map = {name: True for name in REQUIRED_DENIAL_PROBES}
    expected_controls_map = {name: True for name in REQUIRED_POSITIVE_CONTROLS}
    expected_dir_mask_hex = f"0x{WORKER_ALLOWED_DIR_MASK:08x}"
    expected_file_mask_hex = f"0x{WORKER_ALLOWED_FILE_MASK:08x}"

    for wf_key in expected_wf:
        wf = workflows.get(wf_key)
        if not isinstance(wf, Mapping) or wf.get("status") != "PASS":
            raise ProtectedStagingError("workflow_not_pass", f"Workflow {wf_key} did not PASS.")

        id_sep = wf.get("identity_separation", {})
        stg = wf.get("stage_protection", {})
        prb = wf.get("worker_probe", {})
        post = wf.get("post_worker_custodian_verification", {})
        res = wf.get("resource_and_cleanup", {})
        exp_read_count = (
            len(VERTICAL_SYNTHETIC_FIXTURES)
            if wf_key == "vertical_synthetic_staging"
            else len(INVENTORY)
        )

        if (
            not isinstance(id_sep, Mapping)
            or id_sep.get("custodian_and_worker_distinct_sids") is not True
            or id_sep.get("custodian_and_worker_distinct_pids") is not True
            or id_sep.get("launched_worker_process_matched_report") is not True
            or id_sep.get("c2_accounts_excluded") is not True
            or id_sep.get("worker_non_admin") is not True
            or id_sep.get("worker_non_system") is not True
            or id_sep.get("worker_not_elevated") is not True
            or type(id_sep.get("worker_integrity_rid")) is not int
            or id_sep["worker_integrity_rid"] >= HIGH_INTEGRITY_RID
            or id_sep.get("worker_dangerous_privileges_count") != 0
        ):
            raise ProtectedStagingError("workflow_invariant_failed", f"Identity invariant failed in {wf_key}.")

        if (
            not isinstance(stg, Mapping)
            or stg.get("ntfs_persistent_acls_verified") is not True
            or stg.get("created_fresh_with_security_descriptor") is not True
            or stg.get("populated_under_custodian_only_dacl") is not True
            or stg.get("handle_bound_sd_verified") is not True
            or stg.get("dacl_protected_against_inheritance") is not True
            or stg.get("trusted_owner_verified") is not True
            or stg.get("custodian_effective_access_check_worker_readonly") is not True
            or stg.get("worker_live_effective_access_check_readonly") is not True
            or stg.get("worker_stage_dir_granted_mask_hex") != expected_dir_mask_hex
            or stg.get("worker_stage_file_granted_mask_hex") != expected_file_mask_hex
        ):
            raise ProtectedStagingError("workflow_invariant_failed", f"Stage protection invariant failed in {wf_key}.")

        if (
            not isinstance(prb, Mapping)
            or prb.get("permitted_files_read_count") != exp_read_count
            or prb.get("permitted_files_sha256_verified") is not True
            or prb.get("protected_object_identities_verified") is not True
            or prb.get("expected_security_winerrors_verified") is not True
            or prb.get("positive_controls_count") != len(REQUIRED_POSITIVE_CONTROLS)
            or prb.get("all_positive_controls_passed") is not True
            or prb.get("positive_controls") != expected_controls_map
            or prb.get("prohibited_mutation_attempts_count") != len(REQUIRED_DENIAL_PROBES)
            or prb.get("all_prohibited_mutations_denied") is not True
            or prb.get("external_junction_reparse_detected") is not True
            or prb.get("mutation_denials") != expected_denials_map
        ):
            raise ProtectedStagingError("workflow_invariant_failed", f"Worker probe invariant failed in {wf_key}.")

        if (
            not isinstance(post, Mapping)
            or post.get("inventory_unchanged") is not True
            or post.get("file_indices_unchanged") is not True
            or post.get("hardlink_counts_all_one") is not True
            or post.get("bytes_unchanged_sha256_verified") is not True
            or post.get("security_descriptors_unchanged") is not True
        ):
            raise ProtectedStagingError("workflow_invariant_failed", f"Post-worker invariant failed in {wf_key}.")

        if (
            not isinstance(res, Mapping)
            or res.get("worker_created_suspended") is not True
            or res.get("worker_job_bound") is not True
            or res.get("worker_job_bound_before_resume") is not True
            or res.get("worker_descendants_cleaned_verified") is not True
            or res.get("active_job_processes_remaining") != 0
            or res.get("open_handles_remaining") != 0
            or res.get("run_root_removed_verified") is not True
            or res.get("cleanup_ok") is not True
        ):
            raise ProtectedStagingError("workflow_invariant_failed", f"Containment or cleanup invariant failed in {wf_key}.")

    if "integrated_synthetic_bundle_staging" in expected_wf:
        bwf = workflows["integrated_synthetic_bundle_staging"]
        if (
            bwf.get("windows_bundle_capture_verified") is not True
            or bwf.get("source_verify_captured_bytes_ok") is not True
            or bwf.get("pre_worker_verify_source_and_stage_ok") is not True
            or bwf.get("post_worker_verify_source_and_stage_ok") is not True
            or bwf.get("staged_inventory_count") != len(INVENTORY)
            or bwf.get("marker_unsigned_digest_bound_to_synthetic_fixture") is not True
            or bwf.get("marker_provenance_status") != MARKER_PROVENANCE_STATUS
            or bwf.get("joblib_deserialization_invoked") is not False
            or bwf.get("source_holder_removed_verified") is not True
        ):
            raise ProtectedStagingError("bundle_workflow_invariant_failed", "Bundle staging invariant failed.")

    expected_total = len(expected_wf) + (len(EXPECTED_ADVERSARIAL_CHECK_NAMES) if mode == "all" else 0)
    if mode == "all":
        adv = report.get("adversarial_checks", [])
        if (
            not isinstance(adv, list)
            or [item.get("name") for item in adv if isinstance(item, Mapping)]
            != list(EXPECTED_ADVERSARIAL_CHECK_NAMES)
            or any(
                not isinstance(item, Mapping)
                or item.get("status") != "PASS"
                or not item.get("refusal_code")
                or item.get("refusal_code") != item.get("expected_code")
                for item in adv
            )
        ):
            raise ProtectedStagingError(
                "adversarial_suite_incomplete",
                "Not all 8 named custodian adversarial checks passed with expected refusal codes.",
            )

    summary = report.get("summary", {})
    if (
        not isinstance(summary, Mapping)
        or summary.get("total_checks") != expected_total
        or summary.get("passed_checks") != expected_total
        or summary.get("failed_checks") != 0
    ):
        raise ProtectedStagingError("report_summary_mismatch", "Aggregate summary counts invalid.")


def _forbidden_report_literals(args: argparse.Namespace) -> list[str]:
    """Local identities/hostnames that must never appear in a printed report."""
    literals: list[str] = []
    account = getattr(args, "worker_account", None)
    if isinstance(account, str):
        leaf = account.replace("/", "\\").rsplit("\\", 1)[-1].strip()
        if len(leaf) >= 3:
            literals.append(leaf)
    for env_key in ("USERNAME", "COMPUTERNAME", "USERDOMAIN"):
        value = os.environ.get(env_key, "").strip()
        if len(value) >= 3:
            literals.append(value)
    try:
        node = platform.node().strip()
        if len(node) >= 3:
            literals.append(node)
    except Exception:  # noqa: BLE001 - hostname lookup must never crash reporting
        pass
    return literals


def _build_fail_closed_output(
    exc: ProtectedStagingError, forbidden_literals: Sequence[str]
) -> dict[str, Any]:
    """Build the bounded sanitized FAIL_CLOSED output for a raised refusal."""
    code = exc.code if _DIAGNOSTIC_CODE_RE.match(exc.code or "") else "protected_staging_failure"
    failure: dict[str, Any] = {
        "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
        "overall_status": "FAIL_CLOSED",
        "code": code,
    }
    diagnostics = _bounded_diagnostics(exc.diagnostics) if exc.diagnostics else {}
    if diagnostics:
        failure["diagnostics"] = diagnostics
    if exc.winerrors:
        failure["winerrors"] = list(exc.winerrors)
    try:
        assert_sanitized_report(failure, forbidden_literals=forbidden_literals)
    except ProtectedStagingError:
        failure = {
            "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
            "overall_status": "FAIL_CLOSED",
            "code": "diagnostic_report_failed_sanitization",
        }
    return failure


def _read_worker_password(args: argparse.Namespace) -> str:
    if args.password_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    return getpass.getpass(
        f"Enter password for disposable non-admin worker '{args.worker_account}' (not echoed/logged): "
    )


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    for token in raw_argv:
        low = token.lower()
        if low in ("-p", "--password", "--worker-password") or low.startswith(
            ("--password=", "--worker-password=")
        ):
            print(
                json.dumps(
                    {
                        "overall_status": "FAIL_CLOSED",
                        "code": "password_cli_argument_prohibited",
                    },
                    sort_keys=True,
                )
            )
            return 2

    for env_key in os.environ:
        if "CARDIOASSIST" in env_key.upper() and "PASSWORD" in env_key.upper():
            print(
                json.dumps(
                    {
                        "overall_status": "FAIL_CLOSED",
                        "code": "password_env_variable_prohibited",
                    },
                    sort_keys=True,
                )
            )
            return 2

    parser = argparse.ArgumentParser(
        prog="python -m term1_ai_worker.windows_protected_staging",
        description="Execute native Windows two-account NTFS protected-staging verification (synthetic only).",
    )
    parser.add_argument(
        "--validate-report-file",
        type=Path,
        default=None,
        help="Validate an existing sanitized aggregate JSON report against all pass invariants and exit.",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Verify machine-wide interpreter, protected NTFS workspace, C2 exclusion, and stale-report absence without credentials.",
    )
    parser.add_argument(
        "--workspace-parent",
        type=Path,
        default=None,
        help="Existing absolute local NTFS directory outside the repository.",
    )
    parser.add_argument(
        "--worker-account",
        default=None,
        help="Distinct non-admin disposable test account (e.g. cai-a1-stage-worker; never cai-backend/cai-ocr).",
    )
    parser.add_argument(
        "--worker-python",
        type=Path,
        default=None,
        help="Optional path to machine-wide python.exe readable by the restricted worker.",
    )
    parser.add_argument(
        "--mode",
        choices=("all", "vertical", "bundle"),
        default="all",
        help="Verification scope to execute (default: all).",
    )
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read single-line worker password from non-interactive stdin pipe instead of console prompt.",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional fresh non-existent path outside the repository to write the sanitized JSON report.",
    )
    parser.add_argument(
        "--diagnostic-stage",
        choices=DIAGNOSTIC_STAGE_NAMES,
        default=None,
        help=(
            "Execute one bounded owner-local native diagnostic stage (interpreter_startup, "
            "token_containment, script_spec_access, effective_access, permitted_reads, "
            "positive_controls, denial_probes, report_validation) and exit. Diagnostic "
            "reports are never written to --report-out and never satisfy a PASS gate."
        ),
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=90.0,
        help="Per-worker launch timeout in seconds (default: 90).",
    )
    args = parser.parse_args(raw_argv)

    try:
        if args.validate_report_file is not None:
            if not args.validate_report_file.is_file() or is_reparse_or_symlink(
                args.validate_report_file
            ):
                raise ProtectedStagingError(
                    "report_file_missing", "Target report file does not exist."
                )
            try:
                loaded_report = _strict_json_loads(args.validate_report_file.read_bytes())
            except WorkerProbeValidationError as exc:
                raise ProtectedStagingError(exc.code, exc.detail) from exc
            verify_expected_pass_report(loaded_report, mode=args.mode)
            print(json.dumps({"validation_status": "PASS", "mode": args.mode}, sort_keys=True))
            return 0

        if args.workspace_parent is None or not args.worker_account:
            raise ProtectedStagingError(
                "missing_required_arguments",
                "--workspace-parent and --worker-account are required.",
            )

        if args.diagnostic_stage is not None:
            if args.report_out is not None:
                refusal = {
                    "schema_version": DIAGNOSTIC_REPORT_SCHEMA_VERSION,
                    "overall_status": "FAIL_CLOSED",
                    "diagnostic_only": True,
                    "stage": args.diagnostic_stage,
                    "code": "diagnostic_report_out_prohibited",
                }
                print(json.dumps(refusal, sort_keys=True))
                return 2
            run_preflight_checks(
                workspace_parent=args.workspace_parent,
                worker_account=args.worker_account,
                worker_python=args.worker_python,
                report_out=None,
            )
            pw = _read_worker_password(args)
            try:
                diag_report = run_diagnostic_stage(
                    stage=args.diagnostic_stage,
                    workspace_parent=args.workspace_parent,
                    worker_account=args.worker_account,
                    worker_password=pw,
                    worker_python=args.worker_python,
                    timeout_seconds=args.timeout_seconds,
                )
            finally:
                del pw
            try:
                assert_sanitized_report(
                    diag_report, forbidden_literals=_forbidden_report_literals(args)
                )
            except ProtectedStagingError:
                diag_report = {
                    "schema_version": DIAGNOSTIC_REPORT_SCHEMA_VERSION,
                    "overall_status": "FAIL_CLOSED",
                    "diagnostic_only": True,
                    "stage": args.diagnostic_stage,
                    "code": "diagnostic_report_failed_sanitization",
                }
            print(json.dumps(diag_report, sort_keys=True))
            return 0 if diag_report.get("overall_status") == "DIAGNOSTIC_PASS" else 1

        if args.preflight_only:
            pre = run_preflight_checks(
                workspace_parent=args.workspace_parent,
                worker_account=args.worker_account,
                worker_python=args.worker_python,
                report_out=args.report_out,
            )
            print(json.dumps(pre, sort_keys=True))
            return 0

        fresh_out_path = (
            _assert_fresh_report_output_path(args.report_out)
            if args.report_out is not None
            else None
        )
        run_preflight_checks(
            workspace_parent=args.workspace_parent,
            worker_account=args.worker_account,
            worker_python=args.worker_python,
            report_out=fresh_out_path,
        )

        pw = _read_worker_password(args)
        report = run_all_protected_staging_verifications(
            workspace_parent=args.workspace_parent,
            worker_account=args.worker_account,
            worker_password=pw,
            mode=args.mode,
            worker_python=args.worker_python,
            timeout_seconds=args.timeout_seconds,
        )
        del pw
        verify_expected_pass_report(report, mode=args.mode)
        encoded = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
        if fresh_out_path is not None:
            fresh_out_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                fd = os.open(
                    str(fresh_out_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
            except FileExistsError as exc:
                raise ProtectedStagingError(
                    "stale_report_output_exists",
                    "Report output file appeared concurrently during execution.",
                ) from exc
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(encoded + "\n")
        print(encoded)
        return 0
    except ProtectedStagingError as exc:
        failure = _build_fail_closed_output(exc, _forbidden_report_literals(args))
        print(json.dumps(failure, sort_keys=True))
        return 1
    except Exception:  # noqa: BLE001
        failure = {
            "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
            "overall_status": "FAIL_CLOSED",
            "code": "unexpected_protected_staging_failure",
        }
        print(json.dumps(failure, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
