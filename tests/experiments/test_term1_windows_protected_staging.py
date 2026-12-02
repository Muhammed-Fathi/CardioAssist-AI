"""Tests for A1.1-R2 Windows two-account NTFS protected-staging lifecycle.

Covers:
- F01: Race-free ``CREATE_SUSPENDED`` -> ``CreateJobObjectW`` -> ``SetInformationJobObject``
  -> ``AssignProcessToJobObject`` -> ``QueryInformationJobObject`` -> ``ResumeThread``
  containment transitions, fail-closed termination & cleanup verification of
  suspended/timed-out workers, descendant reaping, and aggregate PASS validator
  enforcement.
- F02: Operation-specific security Win32 error allowlists (rejecting inconclusive
  errors such as ``ERROR_FILE_NOT_FOUND``, ``ERROR_PATH_NOT_FOUND``,
  ``ERROR_INVALID_PARAMETER``, ``ERROR_NOT_SUPPORTED``, ``ERROR_DIR_NOT_EMPTY``),
  all 13 worker-scratch positive controls, protected-object MFT identity
  commitments, and exact launched ``(worker_pid, creation_filetime)`` binding.
- F03: Preflight validation (machine-wide interpreter, workspace outside repo
  and ``%USERPROFILE%``, leftover staging refusal), stale pre-existing report
  refusal, ``--validate-report-file``, and full aggregate report invariants.
- Native Windows NTFS kernel tests (``@native_win``, marked ``NOT_RUN`` in the
  Linux sandbox and executed with 0 skips under the Windows PowerShell gate).
"""
from __future__ import annotations

import copy
import ctypes
import io
import json
import os
import struct
from pathlib import Path
from typing import Any, Mapping
from unittest.mock import patch

import pytest

from ai.filesystem_security import (
    ACCESS_ALLOWED_ACE_TYPE,
    ParsedWindowsAce,
    SID_BUILTIN_ADMINS,
    SID_BUILTIN_USERS,
    SID_LOCAL_SYSTEM,
    build_windows_acl_bytes,
    parse_windows_acl_bytes,
)
from term1_ai_worker.captured_bundle import INVENTORY, verify_captured_bytes
from term1_ai_worker.staged_integrity import verify_source_and_stage
from term1_ai_worker.verify_local_bundle import (
    Refusal,
    _producer_evidence,
    _require_deserialization_custody,
)
from term1_ai_worker.windows_protected_staging import (
    AGGREGATE_REPORT_SCHEMA_VERSION,
    DIAGNOSTIC_REPORT_SCHEMA_VERSION,
    DIAGNOSTIC_STAGE_NAMES,
    DIAGNOSTIC_STAGE_WORKER_STOP,
    EXPECTED_ADVERSARIAL_CHECK_NAMES,
    MARKER_PROVENANCE_STATUS,
    REPO_ROOT,
    VERTICAL_SYNTHETIC_FIXTURES,
    _assert_workspace_outside_repo,
    _build_fabricated_synthetic_accepted_bundle,
    execute_protected_stage_session,
    main as staging_cli_main,
    run_all_protected_staging_verifications,
    run_diagnostic_stage,
    run_integrated_synthetic_bundle_staging_workflow,
    run_preflight_checks,
    verify_expected_pass_report,
)
from term1_ai_worker.windows_stage_security import (
    CREATE_SUSPENDED,
    DANGEROUS_WORKER_PRIVILEGES,
    DELETE_ACCESS,
    FILE_APPEND_DATA,
    FILE_DELETE_CHILD,
    FILE_WRITE_ATTRIBUTES,
    FILE_WRITE_DATA,
    FILE_WRITE_EA,
    GENERIC_ALL_ACCESS,
    GENERIC_WRITE_ACCESS,
    HIGH_INTEGRITY_RID,
    HandleSecuritySnapshot,
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    MEDIUM_INTEGRITY_RID,
    ProtectedStagingError,
    RESUME_THREAD_FAILED_DWORD,
    TokenIdentitySnapshot,
    WAIT_OBJECT_0,
    WAIT_TIMEOUT,
    WORKER_ALLOWED_DIR_MASK,
    WORKER_ALLOWED_FILE_MASK,
    WRITE_DAC_ACCESS,
    WRITE_OWNER_ACCESS,
    assert_sanitized_report,
    build_custodian_only_sddl,
    build_sealed_stage_directory_sddl,
    build_sealed_stage_file_sddl,
    build_worker_io_directory_sddl,
    commitment_hex,
    evaluate_custodian_and_worker_tokens,
    evaluate_effective_worker_mask,
    evaluate_stage_handle_dacl_policy,
    require_windows_nt,
    run_process_with_logon,
    safe_remove_disposable_tree,
    split_windows_account_spec,
)
from term1_ai_worker.windows_stage_worker_probe import (
    PROBE_EXPECTED_SECURITY_WINERRORS,
    PROBE_EXPECTED_SUBATTEMPT_COUNTS,
    PROBE_REQUIRED_POSITIVE_CONTROL,
    REQUIRED_DENIAL_PROBES,
    REQUIRED_POSITIVE_CONTROLS,
    WINERROR_ACCESS_DENIED,
    WINERROR_SHARING_VIOLATION,
    WORKER_DIAGNOSTIC_SCHEMA_VERSION,
    WORKER_PROBE_SCHEMA_VERSION,
    WorkerProbeValidationError,
    compute_process_instance_commitment,
    compute_protected_identities_commitment,
    inspect_untrusted_worker_failure_report,
    main as worker_probe_main,
    validate_diagnostic_worker_probe_report,
    validate_worker_probe_report,
)

CUSTODIAN_SID = "S-1-5-21-100000001-200000002-300000003-1001"
WORKER_SID = "S-1-5-21-100000001-200000002-300000003-1002"
OTHER_SID = "S-1-5-21-100000001-200000002-300000003-1999"
DEFAULT_WORKER_PID = 42424
DEFAULT_CREATION_FT = 133770000000000000


def _make_token(
    *,
    sid: str = WORKER_SID,
    account: str = "LABHOST\\cai-a1-stage-worker",
    enabled_groups: tuple[str, ...] = ("S-1-5-32-545",),
    integrity_rid: int = MEDIUM_INTEGRITY_RID,
    is_elevated: bool = False,
    is_admin: bool = False,
    is_system: bool = False,
    privileges: tuple[tuple[str, bool], ...] = (("SeChangeNotifyPrivilege", True),),
) -> TokenIdentitySnapshot:
    return TokenIdentitySnapshot(
        user_sid=sid,
        account_name_local_only=account,
        group_sids=enabled_groups,
        enabled_group_sids=enabled_groups,
        integrity_rid=integrity_rid,
        is_elevated=is_elevated,
        is_admin=is_admin,
        is_system=is_system,
        privileges=privileges,
    )


def _make_sealed_sd(
    *,
    owner_sid: str = CUSTODIAN_SID,
    dacl_present: bool = True,
    dacl_protected: bool = True,
    dacl_is_null: bool = False,
    is_directory: bool = True,
    include_worker: bool = True,
    worker_mask: int | None = None,
    extra_aces: tuple[ParsedWindowsAce, ...] = (),
) -> HandleSecuritySnapshot:
    w_mask = (
        (WORKER_ALLOWED_DIR_MASK if is_directory else WORKER_ALLOWED_FILE_MASK)
        if worker_mask is None
        else worker_mask
    )
    aces = [
        ParsedWindowsAce(ACCESS_ALLOWED_ACE_TYPE, 0, GENERIC_ALL_ACCESS, CUSTODIAN_SID),
        ParsedWindowsAce(ACCESS_ALLOWED_ACE_TYPE, 0, GENERIC_ALL_ACCESS, SID_LOCAL_SYSTEM),
        ParsedWindowsAce(ACCESS_ALLOWED_ACE_TYPE, 0, GENERIC_ALL_ACCESS, SID_BUILTIN_ADMINS),
    ]
    if include_worker:
        aces.append(ParsedWindowsAce(ACCESS_ALLOWED_ACE_TYPE, 0, w_mask, WORKER_SID))
    aces.extend(extra_aces)
    raw_acl = build_windows_acl_bytes(aces)
    decoded = parse_windows_acl_bytes(raw_acl)
    return HandleSecuritySnapshot(
        owner_sid=owner_sid,
        group_sid=CUSTODIAN_SID,
        dacl_present=dacl_present,
        dacl_protected=dacl_protected,
        dacl_is_null=dacl_is_null,
        aces=decoded,
        self_relative_sd=raw_acl,
    )


def _default_identities(file_count: int = 3) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {
        "run_root": [0xCAFE1234, 0, 10],
        "stage_parent": [0xCAFE1234, 0, 11],
        "stage_dir": [0xCAFE1234, 0, 12],
    }
    for idx in range(file_count):
        out[f"file:f{idx}.bin"] = [0xCAFE1234, 0, 100 + idx]
    return out


def _make_valid_worker_probe_doc(
    run_nonce: str = "ab" * 24,
    *,
    file_count: int = 3,
    worker_pid: int = DEFAULT_WORKER_PID,
    creation_ft: int = DEFAULT_CREATION_FT,
    identities: Mapping[str, list[int]] | None = None,
) -> tuple[dict[str, Any], str]:
    obj_ids = dict(_default_identities(file_count) if identities is None else identities)
    id_commit = compute_protected_identities_commitment(run_nonce, obj_ids)
    prohibited: dict[str, dict[str, Any]] = {}
    for name in REQUIRED_DENIAL_PROBES:
        n_sub = PROBE_EXPECTED_SUBATTEMPT_COUNTS[name]
        entry: dict[str, Any] = {
            "denied": True,
            "winerrors": [WINERROR_ACCESS_DENIED] * n_sub,
            "expected_allowed_winerrors": sorted(PROBE_EXPECTED_SECURITY_WINERRORS[name]),
            "positive_control": PROBE_REQUIRED_POSITIVE_CONTROL[name],
            "positive_control_passed": True,
            "target_identity_verified": True,
        }
        if name == "deny_junction_or_reparse_substitution":
            entry["reparse_detected_on_external_junction"] = True
        prohibited[name] = entry

    doc = {
        "schema_version": WORKER_PROBE_SCHEMA_VERSION,
        "run_nonce": run_nonce,
        "status": "PASS",
        "worker_pid": worker_pid,
        "worker_process_instance_commitment": compute_process_instance_commitment(
            run_nonce, worker_pid, creation_ft
        ),
        "token_verification": {
            "worker_sid_commitment": commitment_hex(run_nonce, WORKER_SID),
            "expected_custodian_sid_commitment": commitment_hex(run_nonce, CUSTODIAN_SID),
            "distinct_from_custodian_sid": True,
            "c2_service_accounts_excluded": True,
            "is_admin": False,
            "is_system": False,
            "is_elevated": False,
            "integrity_rid": MEDIUM_INTEGRITY_RID,
            "dangerous_privileges_present": [],
        },
        "protected_object_identities": {
            "verified_object_count": 3 + file_count,
            "pre_probe_all_matched": True,
            "post_probe_all_matched": True,
            "identities_commitment": id_commit,
        },
        "handle_and_effective_access": {
            "stage_parent_sd_verified": True,
            "stage_dir_sd_verified": True,
            "all_files_sd_verified": True,
            "stage_parent_access_check_ok": True,
            "stage_dir_access_check_ok": True,
            "all_files_access_check_ok": True,
            "stage_dir_granted_mask_hex": f"0x{WORKER_ALLOWED_DIR_MASK:08x}",
            "stage_file_granted_mask_hex": f"0x{WORKER_ALLOWED_FILE_MASK:08x}",
        },
        "permitted_reads": {
            "verified_file_count": file_count,
            "all_digests_and_sizes_matched": True,
            "all_non_reparse_single_link": True,
        },
        "positive_controls": {
            ctrl: {"passed": True, "winerror": 0} for ctrl in REQUIRED_POSITIVE_CONTROLS
        },
        "prohibited_mutations": prohibited,
    }
    return doc, id_commit


def _make_valid_aggregate_report() -> dict[str, Any]:
    def _wf(file_count: int) -> dict[str, Any]:
        return {
            "status": "PASS",
            "identity_separation": {
                "custodian_and_worker_distinct_sids": True,
                "custodian_and_worker_distinct_pids": True,
                "launched_worker_process_matched_report": True,
                "c2_accounts_excluded": True,
                "worker_non_admin": True,
                "worker_non_system": True,
                "worker_not_elevated": True,
                "worker_integrity_rid": MEDIUM_INTEGRITY_RID,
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
                "worker_stage_dir_granted_mask_hex": f"0x{WORKER_ALLOWED_DIR_MASK:08x}",
                "worker_stage_file_granted_mask_hex": f"0x{WORKER_ALLOWED_FILE_MASK:08x}",
            },
            "worker_probe": {
                "permitted_files_read_count": file_count,
                "permitted_files_sha256_verified": True,
                "protected_object_identities_verified": True,
                "expected_security_winerrors_verified": True,
                "positive_controls_count": len(REQUIRED_POSITIVE_CONTROLS),
                "all_positive_controls_passed": True,
                "positive_controls": {name: True for name in REQUIRED_POSITIVE_CONTROLS},
                "prohibited_mutation_attempts_count": len(REQUIRED_DENIAL_PROBES),
                "all_prohibited_mutations_denied": True,
                "external_junction_reparse_detected": True,
                "mutation_denials": {name: True for name in REQUIRED_DENIAL_PROBES},
            },
            "post_worker_custodian_verification": {
                "inventory_unchanged": True,
                "file_indices_unchanged": True,
                "hardlink_counts_all_one": True,
                "bytes_unchanged_sha256_verified": True,
                "security_descriptors_unchanged": True,
            },
            "resource_and_cleanup": {
                "pinned_handles_opened": 9,
                "open_handles_remaining": 0,
                "worker_created_suspended": True,
                "worker_job_bound": True,
                "worker_job_bound_before_resume": True,
                "worker_descendants_cleaned_verified": True,
                "active_job_processes_remaining": 0,
                "run_root_removed_verified": True,
                "cleanup_ok": True,
            },
        }

    bundle_wf = {
        **_wf(len(INVENTORY)),
        "windows_bundle_capture_verified": True,
        "source_verify_captured_bytes_ok": True,
        "pre_worker_verify_source_and_stage_ok": True,
        "post_worker_verify_source_and_stage_ok": True,
        "staged_inventory_count": len(INVENTORY),
        "marker_unsigned_digest_bound_to_synthetic_fixture": True,
        "marker_provenance_status": MARKER_PROVENANCE_STATUS,
        "joblib_deserialization_invoked": False,
        "source_holder_removed_verified": True,
    }
    return {
        "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
        "overall_status": "PASS",
        "mode": "all",
        "environment": {"os_name": "nt", "python_version": "3.12.9"},
        "boundaries_and_governance": {
            "synthetic_fixtures_only": True,
            "historical_admission_status": "CLOSED",
            "real_deserialization_status": "CLOSED",
            "marker_provenance_status": MARKER_PROVENANCE_STATUS,
            "c2_service_accounts_untouched": True,
            "threat_model_in_scope": ["distinct_worker"],
            "threat_model_explicit_exclusions": ["malicious_custodian"],
        },
        "workflows": {
            "vertical_synthetic_staging": _wf(len(VERTICAL_SYNTHETIC_FIXTURES)),
            "integrated_synthetic_bundle_staging": bundle_wf,
        },
        "adversarial_checks": [
            {"name": name, "status": "PASS", "refusal_code": "expected_refusal", "expected_code": "expected_refusal"}
            for name in EXPECTED_ADVERSARIAL_CHECK_NAMES
        ],
        "summary": {"total_checks": 10, "passed_checks": 10, "failed_checks": 0},
    }


def test_non_windows_entrypoints_fail_closed(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("non-Windows refusal check only")
    with pytest.raises(ProtectedStagingError, match="windows_required"):
        require_windows_nt()
    with pytest.raises(ProtectedStagingError, match="windows_required"):
        run_all_protected_staging_verifications(
            workspace_parent=tmp_path,
            worker_account="cai-a1-stage-worker",
            worker_password="unused-on-linux",
        )
    spec_file = tmp_path / "spec.json"
    rep_file = tmp_path / "rep.json"
    spec_file.write_text(json.dumps({"run_nonce": "aa" * 24}), encoding="utf-8")
    assert worker_probe_main(["--spec-file", str(spec_file), "--report-file", str(rep_file)]) == 1
    rep = json.loads(rep_file.read_text(encoding="utf-8"))
    assert rep["status"] == "FAIL"
    assert rep["error_code"] == "windows_required"


# --------------------------------------------------------------------------- #
# F01: Process Containment Race & Job Object Transition / Failure Tests
# --------------------------------------------------------------------------- #


def _build_mock_win32_for_process_launch(
    *,
    job_create_ok: bool = True,
    job_config_ok: bool = True,
    assign_job_ok: bool = True,
    init_active_procs: int = 1,
    resume_return: int = 1,
    wait_return: int = WAIT_OBJECT_0,
    post_exit_active_procs: int = 0,
    drain_after_terminate: bool = True,
    terminate_process_waits_ok: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    events: list[str] = []

    class _FakeFiletime(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class _FakeWintypes:
        DWORD = ctypes.c_uint32
        FILETIME = _FakeFiletime

    class _FakeBasicLimit(ctypes.Structure):
        _fields_ = [("LimitFlags", ctypes.c_uint32)]

    class _FakeExtLimit(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _FakeBasicLimit)]

    class _FakeAccounting(ctypes.Structure):
        _fields_ = [
            ("TotalProcesses", ctypes.c_uint32),
            ("ActiveProcesses", ctypes.c_uint32),
        ]

    class _FakeStartupInfo(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32)]

    class _FakeProcInfo(ctypes.Structure):
        _fields_ = [
            ("hProcess", ctypes.c_size_t),
            ("hThread", ctypes.c_size_t),
            ("dwProcessId", ctypes.c_uint32),
            ("dwThreadId", ctypes.c_uint32),
        ]

    state = {"terminated": False, "job_terminated": False, "query_calls": 0}

    class _Kernel32:
        def CreateJobObjectW(self, _sa: Any, _name: Any) -> int:
            events.append("CreateJobObjectW")
            return 700 if job_create_ok else 0

        def SetInformationJobObject(
            self, _h: int, _cls: int, info_ptr: Any, _sz: int
        ) -> int:
            ext = ctypes.cast(info_ptr, ctypes.POINTER(_FakeExtLimit)).contents
            assert ext.BasicLimitInformation.LimitFlags == JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            events.append("SetInformationJobObject")
            return 1 if job_config_ok else 0

        def GetProcessTimes(
            self, _h: int, c_ptr: Any, _e: Any, _k: Any, _u: Any
        ) -> int:
            events.append("GetProcessTimes")
            ft = ctypes.cast(c_ptr, ctypes.POINTER(_FakeFiletime)).contents
            ft.dwHighDateTime = (DEFAULT_CREATION_FT >> 32) & 0xFFFFFFFF
            ft.dwLowDateTime = DEFAULT_CREATION_FT & 0xFFFFFFFF
            return 1

        def AssignProcessToJobObject(self, _jh: int, _ph: int) -> int:
            events.append("AssignProcessToJobObject")
            return 1 if assign_job_ok else 0

        def QueryInformationJobObject(
            self, _jh: int, _cls: int, out_ptr: Any, _sz: int, _ret: Any
        ) -> int:
            state["query_calls"] += 1
            events.append("QueryInformationJobObject")
            acct = ctypes.cast(out_ptr, ctypes.POINTER(_FakeAccounting)).contents
            if state["query_calls"] == 1 and not state["job_terminated"]:
                acct.TotalProcesses = max(1, init_active_procs)
                acct.ActiveProcesses = init_active_procs
            elif state["job_terminated"]:
                acct.TotalProcesses = 2
                acct.ActiveProcesses = 0 if drain_after_terminate else 2
            else:
                acct.TotalProcesses = 1 + post_exit_active_procs
                acct.ActiveProcesses = post_exit_active_procs
            return 1

        def ResumeThread(self, _th: int) -> int:
            events.append("ResumeThread")
            return resume_return

        def WaitForSingleObject(self, _ph: int, timeout_ms: int) -> int:
            events.append(f"WaitForSingleObject({timeout_ms})")
            if state["terminated"]:
                return WAIT_OBJECT_0 if terminate_process_waits_ok else WAIT_TIMEOUT
            if timeout_ms == 0:
                return WAIT_OBJECT_0 if wait_return == WAIT_OBJECT_0 and "ResumeThread" in events else WAIT_TIMEOUT
            return wait_return

        def TerminateProcess(self, _ph: int, code: int) -> int:
            events.append(f"TerminateProcess({code})")
            state["terminated"] = True
            return 1

        def TerminateJobObject(self, _jh: int, code: int) -> int:
            events.append(f"TerminateJobObject({code})")
            state["job_terminated"] = True
            return 1

        def GetExitCodeProcess(self, _ph: int, out_code: Any) -> int:
            events.append("GetExitCodeProcess")
            ctypes.cast(out_code, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0
            return 1

        def CloseHandle(self, h: int) -> int:
            events.append(f"CloseHandle({h})")
            return 1

    class _Advapi32:
        def CreateProcessWithLogonW(
            self,
            _user: str,
            _dom: str,
            _pw: Any,
            _lflags: int,
            _exe: str,
            _cmd: Any,
            creation_flags: int,
            _env: Any,
            _cwd: str,
            _si: Any,
            pi_ptr: Any,
        ) -> int:
            assert (creation_flags & CREATE_SUSPENDED) != 0, "Worker MUST launch suspended!"
            events.append("CreateProcessWithLogonW(CREATE_SUSPENDED)")
            pi = ctypes.cast(pi_ptr, ctypes.POINTER(_FakeProcInfo)).contents
            pi.hProcess = 801
            pi.hThread = 802
            pi.dwProcessId = DEFAULT_WORKER_PID
            pi.dwThreadId = 42425
            return 1

    fake_api = {
        "wintypes": _FakeWintypes,
        "kernel32": _Kernel32(),
        "advapi32": _Advapi32(),
        "STARTUPINFOW": _FakeStartupInfo,
        "PROCESS_INFORMATION": _FakeProcInfo,
        "JOBOBJECT_EXTENDED_LIMIT_INFORMATION": _FakeExtLimit,
        "JOBOBJECT_BASIC_ACCOUNTING_INFORMATION": _FakeAccounting,
        "INVALID_HANDLE_VALUE": -1,
    }
    return fake_api, events


def test_f01_job_containment_happy_path_enforces_suspended_assign_before_resume(
    monkeypatch, tmp_path: Path
) -> None:
    import term1_ai_worker.windows_stage_security as wss

    fake_api, events = _build_mock_win32_for_process_launch()
    monkeypatch.setattr(wss, "_win32", lambda: fake_api)
    monkeypatch.setattr(wss, "close_win32_handle", lambda h: events.append(f"close({h})"))

    pw = ctypes.create_unicode_buffer("disposable")
    res = run_process_with_logon(
        domain=".",
        username="cai-a1-stage-worker",
        password_buf=pw,
        executable=Path("C:/Program Files/Python312/python.exe"),
        arguments=["-I", "-B", "probe.py"],
        working_directory=tmp_path,
        clean_env={"SYSTEMROOT": "C:\\Windows"},
        timeout_seconds=5.0,
    )
    assert res.exit_code == 0
    assert res.worker_pid == DEFAULT_WORKER_PID
    assert res.worker_creation_filetime == DEFAULT_CREATION_FT
    assert res.created_suspended is True
    assert res.job_bound_before_resume is True
    assert res.job_kill_on_close_configured is True
    assert res.descendants_terminated_verified is True
    assert res.active_job_processes_remaining == 0

    assert events.index("CreateJobObjectW") < events.index("CreateProcessWithLogonW(CREATE_SUSPENDED)")
    assert events.index("SetInformationJobObject") < events.index("CreateProcessWithLogonW(CREATE_SUSPENDED)")
    assert events.index("CreateProcessWithLogonW(CREATE_SUSPENDED)") < events.index("AssignProcessToJobObject")
    assert events.index("AssignProcessToJobObject") < events.index("ResumeThread")


@pytest.mark.parametrize(
    ("kwargs", "expected_code", "must_not_contain", "must_contain"),
    [
        (
            {"job_create_ok": False},
            "job_object_create_failed",
            "CreateProcessWithLogonW(CREATE_SUSPENDED)",
            "CreateJobObjectW",
        ),
        (
            {"job_config_ok": False},
            "job_object_config_failed",
            "CreateProcessWithLogonW(CREATE_SUSPENDED)",
            "SetInformationJobObject",
        ),
        (
            {"assign_job_ok": False},
            "job_object_assign_failed",
            "ResumeThread",
            "TerminateProcess(126)",
        ),
        (
            {"assign_job_ok": False, "terminate_process_waits_ok": False},
            "worker_suspended_cleanup_unverified",
            "ResumeThread",
            "TerminateProcess(126)",
        ),
        (
            {"init_active_procs": 0},
            "job_accounting_verification_failed",
            "ResumeThread",
            "TerminateJobObject(126)",
        ),
        (
            {"resume_return": RESUME_THREAD_FAILED_DWORD},
            "worker_thread_resume_failed",
            "GetExitCodeProcess",
            "TerminateJobObject(126)",
        ),
        (
            {"resume_return": 2},
            "worker_unexpected_suspend_count",
            "GetExitCodeProcess",
            "TerminateJobObject(126)",
        ),
        (
            {"wait_return": WAIT_TIMEOUT},
            "worker_process_timeout",
            "GetExitCodeProcess",
            "TerminateJobObject(124)",
        ),
        (
            {"post_exit_active_procs": 2, "drain_after_terminate": False},
            "job_descendant_cleanup_unverified",
            "never_present",
            "TerminateJobObject(125)",
        ),
    ],
)
def test_f01_every_containment_and_cleanup_failure_refuses_closed(
    monkeypatch,
    tmp_path: Path,
    kwargs: dict[str, Any],
    expected_code: str,
    must_not_contain: str,
    must_contain: str,
) -> None:
    import term1_ai_worker.windows_stage_security as wss

    fake_api, events = _build_mock_win32_for_process_launch(**kwargs)
    monkeypatch.setattr(wss, "_win32", lambda: fake_api)
    monkeypatch.setattr(wss, "close_win32_handle", lambda h: events.append(f"close({h})"))

    pw = ctypes.create_unicode_buffer("disposable")
    with pytest.raises(ProtectedStagingError, match=expected_code):
        run_process_with_logon(
            domain=".",
            username="cai-a1-stage-worker",
            password_buf=pw,
            executable=Path("C:/Program Files/Python312/python.exe"),
            arguments=["-I", "-B", "probe.py"],
            working_directory=tmp_path,
            clean_env={"SYSTEMROOT": "C:\\Windows"},
            timeout_seconds=1.0,
            cleanup_wait_ms=200,
        )
    assert must_contain in events
    assert must_not_contain not in events


def test_f01_lingering_descendant_reaped_and_verified_before_return(
    monkeypatch, tmp_path: Path
) -> None:
    import term1_ai_worker.windows_stage_security as wss

    fake_api, events = _build_mock_win32_for_process_launch(
        post_exit_active_procs=2, drain_after_terminate=True
    )
    monkeypatch.setattr(wss, "_win32", lambda: fake_api)
    monkeypatch.setattr(wss, "close_win32_handle", lambda h: events.append(f"close({h})"))

    pw = ctypes.create_unicode_buffer("disposable")
    res = run_process_with_logon(
        domain=".",
        username="cai-a1-stage-worker",
        password_buf=pw,
        executable=Path("C:/Program Files/Python312/python.exe"),
        arguments=["-I", "-B", "probe.py"],
        working_directory=tmp_path,
        clean_env={"SYSTEMROOT": "C:\\Windows"},
    )
    assert "TerminateJobObject(125)" in events
    assert res.descendants_terminated_verified is True
    assert res.active_job_processes_remaining == 0


# --------------------------------------------------------------------------- #
# F02: False-Positive Denial Evidence, Positive Controls, & Process Binding
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("probe_name", REQUIRED_DENIAL_PROBES)
def test_worker_probe_validator_requires_all_15_denials(probe_name: str) -> None:
    nonce = "cd" * 24
    valid, id_commit = _make_valid_worker_probe_doc(nonce)
    parsed = validate_worker_probe_report(
        json.dumps(valid).encode("utf-8"),
        expected_nonce=nonce,
        custodian_pid=1111,
        expected_worker_pid=DEFAULT_WORKER_PID,
        expected_worker_creation_filetime=DEFAULT_CREATION_FT,
        custodian_sid=CUSTODIAN_SID,
        expected_worker_sid=WORKER_SID,
        expected_file_count=3,
        expected_identities_commitment=id_commit,
    )
    assert parsed["status"] == "PASS"

    broken = copy.deepcopy(valid)
    broken["prohibited_mutations"][probe_name]["denied"] = False
    with pytest.raises(WorkerProbeValidationError, match="prohibited_mutation_not_denied"):
        validate_worker_probe_report(
            json.dumps(broken).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )


@pytest.mark.parametrize(
    "inconclusive_winerror",
    [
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
        9999,  # Unrelated arbitrary Win32 error
    ],
)
def test_f02_rejects_inconclusive_and_non_security_winerrors(
    inconclusive_winerror: int,
) -> None:
    nonce = "12" * 24
    valid, id_commit = _make_valid_worker_probe_doc(nonce)
    for probe_name in ("deny_write_staged_file", "deny_replace_stage_or_ancestor", "deny_read_custodian_private_root"):
        bad = copy.deepcopy(valid)
        bad["prohibited_mutations"][probe_name]["winerrors"][0] = inconclusive_winerror
        with pytest.raises(
            WorkerProbeValidationError, match="unexpected_or_inconclusive_winerror"
        ):
            validate_worker_probe_report(
                json.dumps(bad).encode("utf-8"),
                expected_nonce=nonce,
                custodian_pid=1111,
                expected_worker_pid=DEFAULT_WORKER_PID,
                expected_worker_creation_filetime=DEFAULT_CREATION_FT,
                custodian_sid=CUSTODIAN_SID,
                expected_worker_sid=WORKER_SID,
                expected_file_count=3,
                expected_identities_commitment=id_commit,
            )


def test_f02_distinguishes_dacl_denial_from_sharing_violation_and_enforces_subattempt_count() -> None:
    nonce = "34" * 24
    valid, id_commit = _make_valid_worker_probe_doc(nonce)

    # Sharing violation (32) is accepted on DeleteFileW (index 1) when CreateFileW(DELETE) (index 0) is 5:
    ok_del = copy.deepcopy(valid)
    ok_del["prohibited_mutations"]["deny_delete_staged_file"]["winerrors"] = [
        WINERROR_ACCESS_DENIED,
        WINERROR_SHARING_VIOLATION,
    ]
    validate_worker_probe_report(
        json.dumps(ok_del).encode("utf-8"),
        expected_nonce=nonce,
        custodian_pid=1111,
        expected_worker_pid=DEFAULT_WORKER_PID,
        expected_worker_creation_filetime=DEFAULT_CREATION_FT,
        custodian_sid=CUSTODIAN_SID,
        expected_worker_sid=WORKER_SID,
        expected_file_count=3,
        expected_identities_commitment=id_commit,
    )

    # Sharing violation (32) on CreateFileW(DELETE) (index 0) or on write/DACL probes is REJECTED:
    for probe_name in ("deny_write_staged_file", "deny_delete_staged_file", "deny_modify_dacl"):
        bad_share = copy.deepcopy(valid)
        bad_share["prohibited_mutations"][probe_name]["winerrors"][0] = WINERROR_SHARING_VIOLATION
        with pytest.raises(
            WorkerProbeValidationError, match="unexpected_or_inconclusive_winerror"
        ):
            validate_worker_probe_report(
                json.dumps(bad_share).encode("utf-8"),
                expected_nonce=nonce,
                custodian_pid=1111,
                expected_worker_pid=DEFAULT_WORKER_PID,
                expected_worker_creation_filetime=DEFAULT_CREATION_FT,
                custodian_sid=CUSTODIAN_SID,
                expected_worker_sid=WORKER_SID,
                expected_file_count=3,
                expected_identities_commitment=id_commit,
            )

    # Truncated sub-attempt list is REJECTED:
    bad_count = copy.deepcopy(valid)
    bad_count["prohibited_mutations"]["deny_modify_dacl"]["winerrors"] = [WINERROR_ACCESS_DENIED]
    with pytest.raises(WorkerProbeValidationError, match="probe_winerror_count_mismatch"):
        validate_worker_probe_report(
            json.dumps(bad_count).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )


@pytest.mark.parametrize("ctrl_name", REQUIRED_POSITIVE_CONTROLS)
def test_f02_requires_all_13_positive_controls_in_worker_scratch(ctrl_name: str) -> None:
    nonce = "56" * 24
    valid, id_commit = _make_valid_worker_probe_doc(nonce)
    bad = copy.deepcopy(valid)
    bad["positive_controls"][ctrl_name] = {"passed": False, "winerror": 87}
    with pytest.raises(WorkerProbeValidationError, match="worker_positive_control_failed"):
        validate_worker_probe_report(
            json.dumps(bad).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )


def test_f02_rejects_mismatched_launched_pid_creation_time_and_object_identities() -> None:
    nonce = "78" * 24
    valid, id_commit = _make_valid_worker_probe_doc(nonce)

    # Wrong launched worker PID rejected
    with pytest.raises(WorkerProbeValidationError, match="worker_pid_mismatch_launched_process"):
        validate_worker_probe_report(
            json.dumps(valid).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID + 1,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )

    # Same PID but mismatched creation FILETIME (PID reuse / stale report) rejected
    with pytest.raises(WorkerProbeValidationError, match="worker_process_instance_mismatch"):
        validate_worker_probe_report(
            json.dumps(valid).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT + 99,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )

    # Mismatched protected object MFT identities commitment rejected
    with pytest.raises(WorkerProbeValidationError, match="protected_object_identity_mismatch"):
        validate_worker_probe_report(
            json.dumps(valid).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment="00" * 12,
        )

    # Missing target_identity_verified on individual probe rejected
    unverified_target = copy.deepcopy(valid)
    unverified_target["prohibited_mutations"]["deny_write_staged_file"][
        "target_identity_verified"
    ] = False
    with pytest.raises(WorkerProbeValidationError, match="probe_control_or_target_unverified"):
        validate_worker_probe_report(
            json.dumps(unverified_target).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )

    # Duplicate JSON key rejected
    with pytest.raises(WorkerProbeValidationError, match="duplicate_json_key"):
        validate_worker_probe_report(
            b'{"schema_version":"x","schema_version":"y"}',
            expected_nonce=nonce,
            custodian_pid=1111,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment=id_commit,
        )


# --------------------------------------------------------------------------- #
# Token, DACL, Effective Mask, Preflight, Stale Report, & Sanitizer Tests
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "bad_flag",
    [
        ["--password", "secret"],
        ["--password=secret"],
        ["--worker-password", "secret"],
        ["--worker-password=secret"],
        ["-p", "secret"],
    ],
)
def test_cli_refuses_password_arguments(bad_flag: list[str], capsys) -> None:
    rc = staging_cli_main(
        ["--workspace-parent", "/tmp/unused", "--worker-account", "cai-a1-worker", *bad_flag]
    )
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["code"] == "password_cli_argument_prohibited"


def test_cli_refuses_password_environment_variable(monkeypatch, capsys) -> None:
    monkeypatch.setenv("CARDIOASSIST_WORKER_PASSWORD", "never-permit")
    rc = staging_cli_main(
        ["--workspace-parent", "/tmp/unused", "--worker-account", "cai-a1-worker"]
    )
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["code"] == "password_env_variable_prohibited"


def test_f03_preflight_stale_report_and_validate_report_cli(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    # Isolate USERPROFILE to a synthetic directory outside `ws` and `fake_machine_py`
    # before the first assertion so Windows %TEMP% (`%USERPROFILE%\AppData\Local\Temp`)
    # enclosing pytest's `tmp_path` does not trigger workspace-inside-profile first.
    fake_profile = tmp_path / "fake_userprofile"
    fake_profile.mkdir()
    monkeypatch.setenv("USERPROFILE", str(fake_profile))

    ws = tmp_path / "clean_ws"
    ws.mkdir()
    fake_machine_py = tmp_path / "machine_py" / "python.exe"
    fake_machine_py.parent.mkdir()
    fake_machine_py.write_bytes(b"MZ_FAKE")

    # 1. Stale pre-existing output report is refused BEFORE execution or password prompt!
    stale_rep = tmp_path / "stale_report.json"
    stale_rep.write_text("{}", encoding="utf-8")
    with pytest.raises(ProtectedStagingError, match="stale_report_output_exists"):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            report_out=stale_rep,
            require_nt=False,
        )

    # 2. Report path inside repo is refused!
    with pytest.raises(
        ProtectedStagingError, match="report_output_inside_repository_prohibited"
    ):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            report_out=REPO_ROOT / "should_never_write.json",
            require_nt=False,
        )

    # 3. Per-user Python install under %USERPROFILE% is refused!
    per_user_py = fake_profile / "AppData" / "Local" / "Programs" / "Python" / "python.exe"
    per_user_py.parent.mkdir(parents=True)
    per_user_py.write_bytes(b"MZ")
    with pytest.raises(ProtectedStagingError, match="worker_python_per_user_install"):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=per_user_py,
            require_nt=False,
        )

    # 4. Workspace inside %USERPROFILE% is refused!
    ws_in_profile = fake_profile / "lab"
    ws_in_profile.mkdir()
    with pytest.raises(ProtectedStagingError, match="workspace_inside_userprofile_prohibited"):
        run_preflight_checks(
            workspace_parent=ws_in_profile,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            require_nt=False,
        )

    # 5. Clean preflight succeeds!
    fresh_rep = tmp_path / "fresh_report.json"
    pre_ok = run_preflight_checks(
        workspace_parent=ws,
        worker_account="cai-a1-stage-worker",
        worker_python=fake_machine_py,
        report_out=fresh_rep,
        require_nt=False,
    )
    assert pre_ok["preflight_status"] == "PASS"

    # 6. --validate-report-file CLI verifies full aggregate report invariants & rejects uncontained job!
    valid_agg = _make_valid_aggregate_report()
    valid_file = tmp_path / "valid_agg.json"
    valid_file.write_text(json.dumps(valid_agg), encoding="utf-8")
    assert staging_cli_main(["--validate-report-file", str(valid_file), "--mode", "all"]) == 0
    capsys.readouterr()

    bad_job = copy.deepcopy(valid_agg)
    bad_job["workflows"]["vertical_synthetic_staging"]["resource_and_cleanup"][
        "worker_job_bound_before_resume"
    ] = False
    bad_file = tmp_path / "bad_job.json"
    bad_file.write_text(json.dumps(bad_job), encoding="utf-8")
    assert staging_cli_main(["--validate-report-file", str(bad_file), "--mode", "all"]) == 1
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["overall_status"] == "FAIL_CLOSED"
    assert err_out["code"] == "workflow_invariant_failed"


def test_f04_preflight_regression_for_pytest_tmp_under_windows_userprofile(
    tmp_path: Path, monkeypatch
) -> None:
    """Regression for F04: pytest tmp_path located under %USERPROFILE%\\AppData\\Local\\Temp."""
    host_profile = tmp_path / "Users" / "CustodianHost"
    pytest_temp_under_profile = (
        host_profile / "AppData" / "Local" / "Temp" / "pytest-of-custodian" / "pytest-0" / "case0"
    )
    ws = pytest_temp_under_profile / "clean_ws"
    ws.mkdir(parents=True)
    fake_machine_py = pytest_temp_under_profile / "machine_py" / "python.exe"
    fake_machine_py.parent.mkdir(parents=True)
    fake_machine_py.write_bytes(b"MZ_FAKE")
    stale_rep = pytest_temp_under_profile / "stale_report.json"
    stale_rep.write_text("{}", encoding="utf-8")

    # Un-isolated USERPROFILE enclosing pytest temp directory MUST trigger production
    # workspace_inside_userprofile_prohibited first (preserving security check ordering).
    monkeypatch.setenv("USERPROFILE", str(host_profile))
    with pytest.raises(ProtectedStagingError, match="workspace_inside_userprofile_prohibited"):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            report_out=stale_rep,
            require_nt=False,
        )

    # Once isolated to a synthetic USERPROFILE outside `ws` and `fake_machine_py`,
    # downstream stale-report, leftover-artifact, per-user-Python, and workspace-in-profile
    # checks each fire deterministically even though `pytest_temp_under_profile` sits under
    # `Users/CustodianHost/AppData/Local/Temp`.
    isolated_profile = pytest_temp_under_profile / "synthetic_userprofile"
    isolated_profile.mkdir()
    monkeypatch.setenv("USERPROFILE", str(isolated_profile))

    with pytest.raises(ProtectedStagingError, match="stale_report_output_exists"):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            report_out=stale_rep,
            require_nt=False,
        )

    leftover_dir = ws / "cai_a1_stage_leftover"
    leftover_dir.mkdir()
    try:
        with pytest.raises(ProtectedStagingError, match="stale_workspace_artifacts_present"):
            run_preflight_checks(
                workspace_parent=ws,
                worker_account="cai-a1-stage-worker",
                worker_python=fake_machine_py,
                report_out=pytest_temp_under_profile / "fresh_report.json",
                require_nt=False,
            )
    finally:
        leftover_dir.rmdir()

    per_user_py = isolated_profile / "AppData" / "Local" / "Programs" / "Python" / "python.exe"
    per_user_py.parent.mkdir(parents=True)
    per_user_py.write_bytes(b"MZ")
    with pytest.raises(ProtectedStagingError, match="worker_python_per_user_install"):
        run_preflight_checks(
            workspace_parent=ws,
            worker_account="cai-a1-stage-worker",
            worker_python=per_user_py,
            require_nt=False,
        )

    ws_inside_isolated = isolated_profile / "lab"
    ws_inside_isolated.mkdir()
    with pytest.raises(ProtectedStagingError, match="workspace_inside_userprofile_prohibited"):
        run_preflight_checks(
            workspace_parent=ws_inside_isolated,
            worker_account="cai-a1-stage-worker",
            worker_python=fake_machine_py,
            require_nt=False,
        )

    ok = run_preflight_checks(
        workspace_parent=ws,
        worker_account="cai-a1-stage-worker",
        worker_python=fake_machine_py,
        report_out=pytest_temp_under_profile / "fresh_report.json",
        require_nt=False,
    )
    assert ok["preflight_status"] == "PASS"


@pytest.mark.parametrize(
    "c2_or_builtin",
    [
        "cai-backend",
        "cai-ocr",
        ".\\cai-ocr",
        "LAB\\CAI-BACKEND",
        "Administrator",
        "SYSTEM",
        "Guest",
        "LocalService",
        "NetworkService",
    ],
)
def test_reserved_c2_and_privileged_account_specs_refused(c2_or_builtin: str) -> None:
    with pytest.raises(ProtectedStagingError):
        split_windows_account_spec(c2_or_builtin)


def test_token_separation_and_least_privilege_policy() -> None:
    custodian = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner")
    worker = _make_token(sid=WORKER_SID, account="LABHOST\\cai-a1-stage-worker")
    assert evaluate_custodian_and_worker_tokens(custodian, worker).ok is True

    same_sid = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\different-label")
    res = evaluate_custodian_and_worker_tokens(custodian, same_sid)
    assert not res.ok and res.code == "identical_custodian_and_worker_sid"

    for bad_acct in ("LABHOST\\cai-ocr", "LABHOST\\cai-backend"):
        bad_w = _make_token(sid=WORKER_SID, account=bad_acct)
        assert (
            evaluate_custodian_and_worker_tokens(custodian, bad_w).code
            == "reserved_c2_account_prohibited"
        )
        bad_c = _make_token(sid=CUSTODIAN_SID, account=bad_acct)
        assert (
            evaluate_custodian_and_worker_tokens(bad_c, worker).code
            == "reserved_c2_account_prohibited"
        )

    assert (
        evaluate_custodian_and_worker_tokens(
            custodian, _make_token(enabled_groups=(SID_BUILTIN_ADMINS,))
        ).code
        == "worker_is_administrator"
    )
    assert (
        evaluate_custodian_and_worker_tokens(custodian, _make_token(is_elevated=True)).code
        == "worker_token_elevated"
    )
    assert (
        evaluate_custodian_and_worker_tokens(
            custodian, _make_token(integrity_rid=HIGH_INTEGRITY_RID)
        ).code
        == "worker_high_or_system_integrity"
    )
    assert (
        evaluate_custodian_and_worker_tokens(
            custodian, _make_token(sid=SID_LOCAL_SYSTEM, is_system=True)
        ).code
        == "worker_broad_or_service_sid"
    )


@pytest.mark.parametrize("priv_name", sorted(DANGEROUS_WORKER_PRIVILEGES))
@pytest.mark.parametrize("enabled_state", [True, False])
def test_dangerous_worker_privileges_refused_even_when_disabled(
    priv_name: str, enabled_state: bool
) -> None:
    custodian = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner")
    worker = _make_token(
        sid=WORKER_SID,
        privileges=(("SeChangeNotifyPrivilege", True), (priv_name, enabled_state)),
    )
    decision = evaluate_custodian_and_worker_tokens(custodian, worker)
    assert not decision.ok
    assert decision.code == "worker_holds_dangerous_privileges"


def test_sddl_builders_and_handle_dacl_policy() -> None:
    assert build_custodian_only_sddl(CUSTODIAN_SID, inherit_children=True).startswith("D:PAI")
    assert build_sealed_stage_directory_sddl(CUSTODIAN_SID, WORKER_SID).startswith("D:PAI")
    assert build_sealed_stage_file_sddl(CUSTODIAN_SID, WORKER_SID).startswith("D:PAI")
    assert build_worker_io_directory_sddl(CUSTODIAN_SID, WORKER_SID).startswith("D:PAI")

    with pytest.raises(ProtectedStagingError, match="identical_custodian_and_worker_sid"):
        build_sealed_stage_directory_sddl(CUSTODIAN_SID, CUSTODIAN_SID)

    pre_sd = _make_sealed_sd(include_worker=False, is_directory=True)
    assert (
        evaluate_stage_handle_dacl_policy(
            pre_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=False,
        ).ok
        is True
    )
    sealed_dir_sd = _make_sealed_sd(include_worker=True, is_directory=True)
    assert (
        evaluate_stage_handle_dacl_policy(
            sealed_dir_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=False,
        ).code
        == "unauthorized_stage_principal"
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            sealed_dir_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).ok
        is True
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            _make_sealed_sd(dacl_protected=False),
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).code
        == "unprotected_stage_dacl_inheritance"
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            _make_sealed_sd(dacl_is_null=True),
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).code
        == "null_or_missing_stage_dacl"
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            _make_sealed_sd(owner_sid=WORKER_SID),
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).code
        == "untrusted_stage_owner"
    )
    broad_sd = _make_sealed_sd(
        extra_aces=(
            ParsedWindowsAce(
                ACCESS_ALLOWED_ACE_TYPE, 0, WORKER_ALLOWED_FILE_MASK, SID_BUILTIN_USERS
            ),
        )
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            broad_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).code
        == "unauthorized_stage_principal"
    )
    third_party_sd = _make_sealed_sd(
        extra_aces=(
            ParsedWindowsAce(ACCESS_ALLOWED_ACE_TYPE, 0, WORKER_ALLOWED_FILE_MASK, OTHER_SID),
        )
    )
    assert (
        evaluate_stage_handle_dacl_policy(
            third_party_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=True,
            allow_worker_read=True,
        ).code
        == "unauthorized_stage_principal"
    )


@pytest.mark.parametrize(
    "forbidden_bit",
    [
        FILE_WRITE_DATA,
        FILE_APPEND_DATA,
        FILE_WRITE_EA,
        FILE_DELETE_CHILD,
        FILE_WRITE_ATTRIBUTES,
        DELETE_ACCESS,
        WRITE_DAC_ACCESS,
        WRITE_OWNER_ACCESS,
        GENERIC_WRITE_ACCESS,
        GENERIC_ALL_ACCESS,
    ],
)
def test_every_forbidden_worker_bit_refused_in_dacl_and_access_check(
    forbidden_bit: int,
) -> None:
    bad_sd = _make_sealed_sd(
        is_directory=False, worker_mask=WORKER_ALLOWED_FILE_MASK | forbidden_bit
    )
    pol = evaluate_stage_handle_dacl_policy(
        bad_sd,
        custodian_sid=CUSTODIAN_SID,
        worker_sid=WORKER_SID,
        is_directory=False,
        allow_worker_read=True,
    )
    assert not pol.ok and pol.code == "worker_holds_forbidden_stage_mask"

    eff = evaluate_effective_worker_mask(
        WORKER_ALLOWED_FILE_MASK | forbidden_bit, is_directory=False
    )
    assert not eff.ok and eff.code == "effective_access_grants_mutation"


def test_report_sanitizer_and_expected_pass_verifier() -> None:
    full_report = _make_valid_aggregate_report()
    verify_expected_pass_report(full_report, mode="all")

    for leaked_value, expected_err in (
        ("D:\\cai-a1-synth-lab\\stage", "unsanitized_report_path_leak"),
        ("/home/user/secret", "unsanitized_report_path_leak"),
        (CUSTODIAN_SID, "unsanitized_report_sid_leak"),
    ):
        bad = copy.deepcopy(full_report)
        bad["note"] = leaked_value
        with pytest.raises(ProtectedStagingError, match=expected_err):
            assert_sanitized_report(bad)

    with pytest.raises(ProtectedStagingError, match="unsanitized_report_identity_or_secret_leak"):
        assert_sanitized_report(full_report, forbidden_literals=["3.12.9"])

    for field_name, bad_val in (
        ("open_handles_remaining", 1),
        ("worker_job_bound", False),
        ("worker_created_suspended", False),
        ("worker_job_bound_before_resume", False),
        ("worker_descendants_cleaned_verified", False),
        ("active_job_processes_remaining", 1),
    ):
        bad_r = copy.deepcopy(full_report)
        bad_r["workflows"]["vertical_synthetic_staging"]["resource_and_cleanup"][
            field_name
        ] = bad_val
        with pytest.raises(ProtectedStagingError, match="workflow_invariant_failed"):
            verify_expected_pass_report(bad_r, mode="all")

    bad_adv = copy.deepcopy(full_report)
    bad_adv["adversarial_checks"][0]["refusal_code"] = "wrong_code"
    with pytest.raises(ProtectedStagingError, match="adversarial_suite_incomplete"):
        verify_expected_pass_report(bad_adv, mode="all")


def test_safe_remove_disposable_tree_never_follows_reparse_or_symlink_to_external_target(
    tmp_path: Path,
) -> None:
    external_dir = tmp_path / "external_canary_dir"
    external_dir.mkdir()
    canary = external_dir / "must_survive.txt"
    canary.write_bytes(b"INTACT")

    run_root = tmp_path / "disposable_run"
    nested = run_root / "stage" / "inner"
    nested.mkdir(parents=True)
    (nested / "payload.bin").write_bytes(b"synthetic")

    link_to_external = run_root / "stage" / "reparse_escape"
    if os.name == "nt":
        from term1_ai_worker.windows_stage_security import create_ntfs_junction

        create_ntfs_junction(link_to_external, external_dir)
    else:
        link_to_external.symlink_to(external_dir, target_is_directory=True)

    ok, errs = safe_remove_disposable_tree(run_root)
    assert ok is True and errs == []
    assert not run_root.exists()
    assert canary.exists() and canary.read_bytes() == b"INTACT"


def test_fabricated_synthetic_bundle_connects_to_captured_and_staged_integrity(
    tmp_path: Path,
) -> None:
    fixture = _build_fabricated_synthetic_accepted_bundle(tmp_path)
    source_bytes = {
        name: (fixture["bundle_dir"] / name).read_bytes() for name in INVENTORY
    }
    staged_copy = dict(source_bytes)

    with patch("joblib.load", side_effect=AssertionError("no deserialization")) as spy:
        verify_captured_bytes(
            source_bytes,
            bundle_name=fixture["bundle_name"],
            expected_manifest_sha256=fixture["expected_manifest_sha256"],
            expected_source_sha256=fixture["expected_source_sha256"],
            signing_key=fixture["signing_key"],
        )
        verify_source_and_stage(
            source_bytes,
            staged_copy,
            bundle_name=fixture["bundle_name"],
            expected_manifest_sha256=fixture["expected_manifest_sha256"],
            expected_source_sha256=fixture["expected_source_sha256"],
            expected_marker_sha256=fixture["synthetic_fixture_marker_sha256"],
            signing_key=fixture["signing_key"],
        )
        spy.assert_not_called()

    with pytest.raises(Refusal) as exc_prod:
        _producer_evidence(None)
    assert exc_prod.value.code == "producer_compatibility_unproven"

    with pytest.raises(Refusal) as exc_cust:
        _require_deserialization_custody()
    assert exc_cust.value.code == "deserialization_custody_unproven"


def test_workspace_inside_repo_is_refused() -> None:
    with pytest.raises(ProtectedStagingError, match="workspace_inside_repository"):
        _assert_workspace_outside_repo(REPO_ROOT / "term1_ai_worker")


def test_session_orchestration_and_post_worker_tamper_detection_via_simulated_ntfs(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps
    from term1_ai_worker.windows_stage_security import (
        EffectiveAccessCheckResult,
        HandleFileIdentity,
    )

    path_sddls: dict[Path, str] = {}
    open_handles: dict[int, tuple[Path, bool]] = {}
    next_handle = 100
    corrupt_dacl_after_worker = False

    def _sddl_to_snapshot(sddl: str, is_dir: bool) -> HandleSecuritySnapshot:
        has_worker = WORKER_SID in sddl
        w_mask = WORKER_ALLOWED_DIR_MASK if is_dir else WORKER_ALLOWED_FILE_MASK
        return _make_sealed_sd(
            is_directory=is_dir,
            include_worker=has_worker,
            worker_mask=w_mask,
            dacl_protected=not corrupt_dacl_after_worker,
        )

    def _ident(p: Path, is_dir: bool) -> HandleFileIdentity:
        st = p.lstat()
        return HandleFileIdentity(
            attributes=0x10 if is_dir else 0x01,
            volume_serial=0xCAFE1234,
            size_bytes=0 if is_dir else int(st.st_size),
            link_count=int(st.st_nlink),
            file_index_high=0,
            file_index_low=int(st.st_ino),
        )

    monkeypatch.setattr(wps, "require_windows_nt", lambda: None)
    monkeypatch.setattr(wps, "verify_ntfs_volume_and_ancestors", lambda p: 0xCAFE1234)

    def fake_mkdir(p: Path, sddl: str) -> None:
        p.mkdir(parents=False, exist_ok=False)
        path_sddls[p.resolve()] = sddl

    def fake_write_file(
        p: Path,
        data: bytes,
        *,
        creation_sddl: str,
        sealed_sddl: str,
        expected_volume_serial: int,
    ) -> HandleFileIdentity:
        assert not p.exists()
        p.write_bytes(data)
        path_sddls[p.resolve()] = sealed_sddl
        return _ident(p, False)

    def fake_open_pin(
        p: Path,
        *,
        is_directory: bool,
        expected_volume_serial: int | None = None,
        allow_write_dac: bool = False,
    ) -> tuple[int, HandleFileIdentity]:
        nonlocal next_handle
        next_handle += 1
        open_handles[next_handle] = (p.resolve(), is_directory)
        return next_handle, _ident(p, is_directory)

    def fake_close(h: Any) -> None:
        if isinstance(h, int):
            open_handles.pop(h, None)

    def fake_inspect_sd(h: int) -> HandleSecuritySnapshot:
        p, is_dir = open_handles[h]
        return _sddl_to_snapshot(path_sddls[p], is_dir)

    def fake_apply_sddl(h: int, sddl: str) -> None:
        p, _ = open_handles[h]
        path_sddls[p] = sddl

    def fake_query_ident(h: int) -> HandleFileIdentity:
        p, is_dir = open_handles[h]
        return _ident(p, is_dir)

    def fake_read_bytes(h: int) -> bytes:
        p, _ = open_handles[h]
        return p.read_bytes()

    def fake_access_check(
        raw_sd: bytes, worker_tok: Any, *, is_directory: bool
    ) -> EffectiveAccessCheckResult:
        m = WORKER_ALLOWED_DIR_MASK if is_directory else WORKER_ALLOWED_FILE_MASK
        return EffectiveAccessCheckResult(
            ok=True, granted_mask=m, denied_rights_verified=("all_forbidden_bits",)
        )

    def fake_junction(junc: Path, target: Path) -> None:
        junc.symlink_to(target, target_is_directory=True)

    monkeypatch.setattr(wps, "create_fresh_protected_directory", fake_mkdir)
    monkeypatch.setattr(wps, "write_exclusive_protected_file", fake_write_file)
    monkeypatch.setattr(wps, "open_pinned_readonly_handle", fake_open_pin)
    monkeypatch.setattr(wps, "close_win32_handle", fake_close)
    monkeypatch.setattr(wps, "inspect_handle_security_descriptor", fake_inspect_sd)
    monkeypatch.setattr(wps, "apply_sddl_to_handle", fake_apply_sddl)
    monkeypatch.setattr(wps, "query_handle_file_identity", fake_query_ident)
    monkeypatch.setattr(wps, "read_all_bytes_from_pinned_handle", fake_read_bytes)
    monkeypatch.setattr(wps, "check_effective_access_with_token", fake_access_check)
    monkeypatch.setattr(wps, "create_ntfs_junction", fake_junction)

    custodian_tok = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner")
    worker_tok = _make_token(sid=WORKER_SID, account="LABHOST\\cai-a1-stage-worker")

    def clean_launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> wps.WorkerExecutionResult:
        spec = json.loads(spec_file.read_text("utf-8"))
        doc, _ = _make_valid_worker_probe_doc(
            spec["run_nonce"],
            file_count=len(spec["expected_files"]),
            identities=spec["expected_object_identities"],
        )
        raw = json.dumps(doc).encode("utf-8")
        report_file.write_bytes(raw)
        return wps.WorkerExecutionResult(
            exit_code=0,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=True,
            job_bound_before_resume=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=raw,
        )

    # 1. Clean end-to-end session succeeds and closes every handle & removes run_root.
    res = execute_protected_stage_session(
        workspace_parent=tmp_path,
        stage_dir_name="sim_stage_ok",
        fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
        custodian_token=custodian_tok,
        worker_token_snapshot=worker_tok,
        worker_primary_token_handle=999,
        worker_launcher=clean_launcher,
        worker_python_exe=Path("/usr/bin/python3"),
    )
    assert res["status"] == "PASS"
    assert res["resource_and_cleanup"]["open_handles_remaining"] == 0
    assert res["resource_and_cleanup"]["worker_job_bound_before_resume"] is True
    assert res["resource_and_cleanup"]["run_root_removed_verified"] is True
    assert open_handles == {}
    assert_sanitized_report(res, forbidden_literals=["custodian-owner", "cai-a1-stage-worker"])

    # 2. Unverified Job Object containment is refused fail-closed even when probe exits 0!
    def uncontained_launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> wps.WorkerExecutionResult:
        good = clean_launcher(py_exe, probe_script, spec_file, report_file)
        return wps.WorkerExecutionResult(
            exit_code=good.exit_code,
            worker_pid=good.worker_pid,
            worker_creation_filetime=good.worker_creation_filetime,
            created_suspended=True,
            job_bound=False,
            job_bound_before_resume=False,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=good.raw_report_bytes,
        )

    with pytest.raises(ProtectedStagingError, match="worker_containment_unverified"):
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_uncontained",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=uncontained_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    assert open_handles == {}

    # 3. Simulated post-worker byte mutation is caught and cleaned up safely.
    def mutating_launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> wps.WorkerExecutionResult:
        spec = json.loads(spec_file.read_text("utf-8"))
        victim = Path(spec["stage_dir"]) / "synthetic_payload.bin"
        orig_len = len(VERTICAL_SYNTHETIC_FIXTURES["synthetic_payload.bin"])
        victim.write_bytes(b"X" * orig_len)
        return clean_launcher(py_exe, probe_script, spec_file, report_file)

    with pytest.raises(ProtectedStagingError, match="post_worker_bytes_modified"):
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_mut",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=mutating_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    assert open_handles == {}

    # 4. Simulated post-worker DACL drift is caught and cleaned up safely.
    def dacl_drift_launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> wps.WorkerExecutionResult:
        nonlocal corrupt_dacl_after_worker
        corrupt_dacl_after_worker = True
        return clean_launcher(py_exe, probe_script, spec_file, report_file)

    with pytest.raises(ProtectedStagingError, match="post_worker_directory_sd_changed"):
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_dacl_drift",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=dacl_drift_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    assert open_handles == {}

    # 5. Integrated 8-file synthetic bundle workflow runs WindowsBundleCapture +
    #    verify_captured_bytes + verify_source_and_stage without deserialization.
    corrupt_dacl_after_worker = False

    class _FakeBundleCapture:
        def __init__(self, trusted_root: Path, bundle_dir: Path) -> None:
            self._bundle_dir = bundle_dir

        def __enter__(self) -> _FakeBundleCapture:
            return self

        def __exit__(self, *exc: Any) -> None:
            return None

        def capture_and_verify(
            self,
            *,
            expected_manifest_sha256: str,
            expected_source_sha256: str,
            signing_key: bytes,
        ) -> dict[str, bytes]:
            captured = {
                name: (self._bundle_dir / name).read_bytes() for name in INVENTORY
            }
            verify_captured_bytes(
                captured,
                bundle_name=self._bundle_dir.name,
                expected_manifest_sha256=expected_manifest_sha256,
                expected_source_sha256=expected_source_sha256,
                signing_key=signing_key,
            )
            return captured

    monkeypatch.setattr(wps, "WindowsBundleCapture", _FakeBundleCapture)
    bundle_res = run_integrated_synthetic_bundle_staging_workflow(
        workspace_parent=tmp_path,
        custodian_token=custodian_tok,
        worker_token_snapshot=worker_tok,
        worker_primary_token_handle=999,
        worker_launcher=clean_launcher,
        worker_python_exe=Path("/usr/bin/python3"),
    )
    assert bundle_res["status"] == "PASS"
    assert bundle_res["windows_bundle_capture_verified"] is True
    assert bundle_res["pre_worker_verify_source_and_stage_ok"] is True
    assert bundle_res["post_worker_verify_source_and_stage_ok"] is True
    assert bundle_res["joblib_deserialization_invoked"] is False
    assert bundle_res["source_holder_removed_verified"] is True
    assert open_handles == {}
    assert_sanitized_report(
        bundle_res, forbidden_literals=["custodian-owner", "cai-a1-stage-worker"]
    )


def test_f03_powershell_wrapper_enforces_full_preflight_zero_skips_and_invariants() -> None:
    ps1_path = REPO_ROOT / "scripts" / "verify_a1_1_windows_protected_staging.ps1"
    ps1 = ps1_path.read_text(encoding="utf-8")

    # Exact commit/tree, ancestry, clean worktree, and stale-report refusal:
    assert "git rev-parse HEAD" in ps1
    assert "git rev-parse 'HEAD^{tree}'" in ps1
    assert "070aff26aaadf58757c10b2902f655d8feae26b7" in ps1
    assert "Assert-CleanWorktree" in ps1
    assert "Stale pre-existing output report exists" in ps1

    # Preflight, 0-skip native pytest JUnit gate, and full aggregate validator:
    assert "--preflight-only" in ps1
    assert "--junitxml=" in ps1
    assert "$TotalSkipped -eq 0" in ps1
    assert "--validate-report-file" in ps1
    assert "worker_job_bound_before_resume" in ps1
    assert "worker_descendants_cleaned_verified" in ps1

    # Exactly the four intentionally deselected POSIX-only non-Windows refusal tests:
    for non_windows_test in (
        "test_non_windows_entrypoints_fail_closed",
        "test_non_windows_session_refuses_without_opening_paths",
        "test_non_windows_refuses",
        "test_f05_diagnostic_cli_fails_closed_without_windows",
    ):
        assert non_windows_test in ps1
    assert "or test_f05_diagnostic_cli_fails_closed_without_windows)" in ps1

    for probe_name in REQUIRED_DENIAL_PROBES:
        assert f"'{probe_name}'" in ps1
    for ctrl_name in REQUIRED_POSITIVE_CONTROLS:
        assert f"'{ctrl_name}'" in ps1
    for adv_name in EXPECTED_ADVERSARIAL_CHECK_NAMES:
        assert f"'{adv_name}'" in ps1
    for forbidden_pw_flag in ("--password", "--worker-password", "-Password"):
        assert forbidden_pw_flag not in ps1


# --------------------------------------------------------------------------- #
# Native Windows NTFS & Job Containment Kernel Tests (NOT_RUN in Arena Linux)
# --------------------------------------------------------------------------- #

native_win = pytest.mark.skipif(
    os.name != "nt",
    reason="NOT_RUN: native Windows NTFS handles, Job Objects, security descriptors, and AccessCheck required",
)


@native_win
def test_native_windows_live_token_and_handle_sd_inspection(tmp_path: Path) -> None:
    from term1_ai_worker.windows_stage_security import (
        close_win32_handle,
        create_fresh_protected_directory,
        inspect_current_process_token,
        inspect_handle_security_descriptor,
        open_pinned_readonly_handle,
        read_all_bytes_from_pinned_handle,
        verify_ntfs_volume_and_ancestors,
        write_exclusive_protected_file,
    )

    tok = inspect_current_process_token()
    assert tok.user_sid.startswith("S-1-")
    vol = verify_ntfs_volume_and_ancestors(tmp_path)

    stage = tmp_path / "native_stage"
    sddl_dir = build_custodian_only_sddl(tok.user_sid, inherit_children=False)
    sddl_file = build_custodian_only_sddl(tok.user_sid, inherit_children=False)
    create_fresh_protected_directory(stage, sddl_dir)
    try:
        fpath = stage / "fixture.bin"
        write_exclusive_protected_file(
            fpath,
            b"native_synthetic_fixture",
            creation_sddl=sddl_file,
            sealed_sddl=sddl_file,
            expected_volume_serial=vol,
        )
        h_dir, _ = open_pinned_readonly_handle(
            stage, is_directory=True, expected_volume_serial=vol
        )
        h_file, _ = open_pinned_readonly_handle(
            fpath, is_directory=False, expected_volume_serial=vol
        )
        try:
            dir_sd = inspect_handle_security_descriptor(h_dir)
            file_sd = inspect_handle_security_descriptor(h_file)
            assert dir_sd.dacl_protected and file_sd.dacl_protected
            assert read_all_bytes_from_pinned_handle(h_file) == b"native_synthetic_fixture"
        finally:
            close_win32_handle(h_file)
            close_win32_handle(h_dir)
    finally:
        ok, errs = safe_remove_disposable_tree(stage, custodian_sid=tok.user_sid)
        assert ok and not errs and not stage.exists()


@native_win
def test_native_windows_job_object_suspended_assignment_and_descendant_cleanup() -> None:
    import sys
    import time
    from term1_ai_worker.windows_stage_security import (
        CREATE_NO_WINDOW,
        JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
        JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
        _quote_win32_arg,
        _win32,
        close_win32_handle,
    )

    api = _win32()
    kernel32 = api["kernel32"]
    wintypes = api["wintypes"]
    kernel32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.POINTER(api["STARTUPINFOW"]),
        ctypes.POINTER(api["PROCESS_INFORMATION"]),
    ]
    kernel32.CreateProcessW.restype = wintypes.BOOL

    job_h = kernel32.CreateJobObjectW(None, None)
    assert job_h and job_h != api["INVALID_HANDLE_VALUE"]
    pi = api["PROCESS_INFORMATION"]()
    try:
        ext = api["JOBOBJECT_EXTENDED_LIMIT_INFORMATION"]()
        ext.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        assert kernel32.SetInformationJobObject(
            job_h,
            JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
            ctypes.byref(ext),
            ctypes.sizeof(ext),
        )
        child_code = (
            "import subprocess, sys, time; "
            "subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(30)']); "
            "time.sleep(0.2)"
        )
        cmd = " ".join(
            _quote_win32_arg(x) for x in [sys.executable, "-I", "-c", child_code]
        )
        cmd_buf = ctypes.create_unicode_buffer(cmd)
        si = api["STARTUPINFOW"]()
        si.cb = ctypes.sizeof(api["STARTUPINFOW"])
        assert kernel32.CreateProcessW(
            sys.executable,
            cmd_buf,
            None,
            None,
            False,
            CREATE_SUSPENDED | CREATE_NO_WINDOW,
            None,
            None,
            ctypes.byref(si),
            ctypes.byref(pi),
        )
        assert kernel32.AssignProcessToJobObject(job_h, pi.hProcess)
        acct = api["JOBOBJECT_BASIC_ACCOUNTING_INFORMATION"]()
        ret = wintypes.DWORD(0)
        assert kernel32.QueryInformationJobObject(
            job_h,
            JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
            ctypes.byref(acct),
            ctypes.sizeof(acct),
            ctypes.byref(ret),
        )
        assert int(acct.ActiveProcesses) == 1

        prev_susp = int(kernel32.ResumeThread(pi.hThread))
        assert prev_susp == 1
        assert int(kernel32.WaitForSingleObject(pi.hProcess, 10000)) == WAIT_OBJECT_0

        # Parent exited after spawning sleeping descendant -> TotalProcesses >= 2
        assert kernel32.QueryInformationJobObject(
            job_h,
            JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
            ctypes.byref(acct),
            ctypes.sizeof(acct),
            ctypes.byref(ret),
        )
        assert int(acct.TotalProcesses) >= 2

        assert kernel32.TerminateJobObject(job_h, 124)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            assert kernel32.QueryInformationJobObject(
                job_h,
                JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION_CLASS,
                ctypes.byref(acct),
                ctypes.sizeof(acct),
                ctypes.byref(ret),
            )
            if int(acct.ActiveProcesses) == 0:
                break
            time.sleep(0.02)
        assert int(acct.ActiveProcesses) == 0
    finally:
        if pi.hThread:
            close_win32_handle(pi.hThread)
        if pi.hProcess:
            close_win32_handle(pi.hProcess)
        close_win32_handle(job_h)


@native_win
def test_native_windows_preexisting_handle_hardlink_junction_and_cleanup_reseal(
    tmp_path: Path,
) -> None:
    from term1_ai_worker.windows_stage_security import (
        FILE_SHARE_DELETE,
        FILE_SHARE_READ,
        FILE_SHARE_WRITE,
        OPEN_EXISTING,
        _win32,
        close_win32_handle,
        create_fresh_protected_directory,
        create_ntfs_junction,
        inspect_current_process_token,
        inspect_handle_security_descriptor,
        open_pinned_readonly_handle,
        verify_ntfs_volume_and_ancestors,
        write_exclusive_protected_file,
    )

    tok = inspect_current_process_token()
    vol = verify_ntfs_volume_and_ancestors(tmp_path)
    box = tmp_path / "native_adv_box"
    sddl_c = build_custodian_only_sddl(tok.user_sid, inherit_children=True)
    create_fresh_protected_directory(box, sddl_c)
    try:
        f1 = box / "writer_open.bin"
        write_exclusive_protected_file(
            f1,
            b"abc",
            creation_sddl=build_custodian_only_sddl(tok.user_sid, inherit_children=False),
            sealed_sddl=build_custodian_only_sddl(tok.user_sid, inherit_children=False),
            expected_volume_serial=vol,
        )
        api = _win32()
        h_w = api["kernel32"].CreateFileW(
            str(f1),
            GENERIC_WRITE_ACCESS,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        try:
            with pytest.raises(
                ProtectedStagingError, match="Sharing violation|preexisting_mutation"
            ):
                open_pinned_readonly_handle(f1, is_directory=False, expected_volume_serial=vol)
        finally:
            close_win32_handle(h_w)

        alias = box / "alias.bin"
        os.link(f1, alias)
        with pytest.raises(ProtectedStagingError, match="link_count=2"):
            open_pinned_readonly_handle(f1, is_directory=False, expected_volume_serial=vol)
        alias.unlink()

        target_outside = tmp_path / "junction_target_outside"
        create_fresh_protected_directory(target_outside, sddl_c)
        canary = target_outside / "canary.bin"
        write_exclusive_protected_file(
            canary,
            b"KEEP",
            creation_sddl=build_custodian_only_sddl(tok.user_sid, inherit_children=False),
            sealed_sddl=build_custodian_only_sddl(tok.user_sid, inherit_children=False),
            expected_volume_serial=vol,
        )
        junc = box / "junc_dir"
        create_ntfs_junction(junc, target_outside)
        with pytest.raises(ProtectedStagingError):
            verify_ntfs_volume_and_ancestors(junc)

        sealed_w = build_sealed_stage_file_sddl(tok.user_sid, WORKER_SID)
        f_lock = box / "locked.bin"
        write_exclusive_protected_file(
            f_lock,
            b"locked",
            creation_sddl=build_custodian_only_sddl(tok.user_sid, inherit_children=False),
            sealed_sddl=sealed_w,
            expected_volume_serial=vol,
        )
        h_hold = api["kernel32"].CreateFileW(
            str(f_lock), 0x80000000, FILE_SHARE_READ, None, OPEN_EXISTING, 0, None
        )
        try:
            ok_fail, errs_fail = safe_remove_disposable_tree(
                box, custodian_sid=tok.user_sid, retries=1
            )
            assert ok_fail is False and errs_fail
            sd_after = inspect_handle_security_descriptor(h_hold)
            assert evaluate_stage_handle_dacl_policy(
                sd_after,
                custodian_sid=tok.user_sid,
                worker_sid=WORKER_SID,
                is_directory=False,
                allow_worker_read=False,
            ).ok
        finally:
            close_win32_handle(h_hold)

        assert canary.exists() and canary.read_bytes() == b"KEEP"
        safe_remove_disposable_tree(target_outside, custodian_sid=tok.user_sid)
    finally:
        ok_end, _ = safe_remove_disposable_tree(box, custodian_sid=tok.user_sid)
        assert ok_end and not box.exists()


@native_win
def test_native_windows_bundle_capture_and_protected_stage_copy(tmp_path: Path) -> None:
    from term1_ai_worker.windows_bundle_capture import WindowsBundleCapture
    from term1_ai_worker.windows_stage_security import (
        close_win32_handle,
        create_fresh_protected_directory,
        inspect_current_process_token,
        open_pinned_readonly_handle,
        read_all_bytes_from_pinned_handle,
        verify_ntfs_volume_and_ancestors,
        write_exclusive_protected_file,
    )

    tok = inspect_current_process_token()
    vol = verify_ntfs_volume_and_ancestors(tmp_path)
    fixture = _build_fabricated_synthetic_accepted_bundle(tmp_path)
    stage_dir = tmp_path / "native_bundle_stage"
    sddl_c = build_custodian_only_sddl(tok.user_sid, inherit_children=False)
    create_fresh_protected_directory(stage_dir, sddl_c)
    handles = []
    try:
        with patch("joblib.load", side_effect=AssertionError("no deserialization")):
            with WindowsBundleCapture(
                fixture["trusted_root"], fixture["bundle_dir"]
            ) as cap:
                src_map = cap.capture_and_verify(
                    expected_manifest_sha256=fixture["expected_manifest_sha256"],
                    expected_source_sha256=fixture["expected_source_sha256"],
                    signing_key=fixture["signing_key"],
                )
                staged_map = {}
                for fname, raw in sorted(src_map.items()):
                    fp = stage_dir / fname
                    write_exclusive_protected_file(
                        fp,
                        raw,
                        creation_sddl=sddl_c,
                        sealed_sddl=sddl_c,
                        expected_volume_serial=vol,
                    )
                    h_f, _ = open_pinned_readonly_handle(
                        fp, is_directory=False, expected_volume_serial=vol
                    )
                    handles.append(h_f)
                    staged_map[fname] = read_all_bytes_from_pinned_handle(h_f)

                verify_captured_bytes(
                    staged_map,
                    bundle_name=fixture["bundle_name"],
                    expected_manifest_sha256=fixture["expected_manifest_sha256"],
                    expected_source_sha256=fixture["expected_source_sha256"],
                    signing_key=fixture["signing_key"],
                )
                verify_source_and_stage(
                    src_map,
                    staged_map,
                    bundle_name=fixture["bundle_name"],
                    expected_manifest_sha256=fixture["expected_manifest_sha256"],
                    expected_source_sha256=fixture["expected_source_sha256"],
                    expected_marker_sha256=fixture["synthetic_fixture_marker_sha256"],
                    signing_key=fixture["signing_key"],
                )
    finally:
        for h in reversed(handles):
            close_win32_handle(h)
        safe_remove_disposable_tree(stage_dir, custodian_sid=tok.user_sid)
        safe_remove_disposable_tree(fixture["root"], custodian_sid=tok.user_sid)


# --------------------------------------------------------------------------- #
# F05: Bounded Untrusted Worker Failure Diagnostics (absent/malformed/
#      substituted/valid) & Owner-Local Diagnostic Staging Isolation
# --------------------------------------------------------------------------- #


def _install_simulated_ntfs_fakes(monkeypatch):
    """Install cross-platform fakes emulating the simulated NTFS boundary."""
    import term1_ai_worker.windows_protected_staging as wps
    from term1_ai_worker.windows_stage_security import (
        EffectiveAccessCheckResult,
        HandleFileIdentity,
    )

    path_sddls: dict[Path, str] = {}
    open_handles: dict[int, tuple[Path, bool]] = {}
    state = {"next_handle": 100}

    def _sddl_to_snapshot(sddl: str, is_dir: bool) -> HandleSecuritySnapshot:
        has_worker = WORKER_SID in sddl
        w_mask = WORKER_ALLOWED_DIR_MASK if is_dir else WORKER_ALLOWED_FILE_MASK
        return _make_sealed_sd(
            is_directory=is_dir,
            include_worker=has_worker,
            worker_mask=w_mask,
        )

    def _ident(p: Path, is_dir: bool) -> HandleFileIdentity:
        st = p.lstat()
        return HandleFileIdentity(
            attributes=0x10 if is_dir else 0x01,
            volume_serial=0xCAFE1234,
            size_bytes=0 if is_dir else int(st.st_size),
            link_count=int(st.st_nlink),
            file_index_high=0,
            file_index_low=int(st.st_ino),
        )

    def fake_mkdir(p: Path, sddl: str) -> None:
        p.mkdir(parents=False, exist_ok=False)
        path_sddls[p.resolve()] = sddl

    def fake_write_file(
        p: Path,
        data: bytes,
        *,
        creation_sddl: str,
        sealed_sddl: str,
        expected_volume_serial: int,
    ) -> HandleFileIdentity:
        assert not p.exists()
        p.write_bytes(data)
        path_sddls[p.resolve()] = sealed_sddl
        return _ident(p, False)

    def fake_open_pin(
        p: Path,
        *,
        is_directory: bool,
        expected_volume_serial: int | None = None,
        allow_write_dac: bool = False,
    ) -> tuple[int, HandleFileIdentity]:
        state["next_handle"] += 1
        handle = state["next_handle"]
        open_handles[handle] = (p.resolve(), is_directory)
        return handle, _ident(p, is_directory)

    def fake_close(h: Any) -> None:
        if isinstance(h, int):
            open_handles.pop(h, None)

    def fake_inspect_sd(h: int) -> HandleSecuritySnapshot:
        p, is_dir = open_handles[h]
        return _sddl_to_snapshot(path_sddls[p], is_dir)

    def fake_apply_sddl(h: int, sddl: str) -> None:
        p, _ = open_handles[h]
        path_sddls[p] = sddl

    def fake_query_ident(h: int) -> HandleFileIdentity:
        p, is_dir = open_handles[h]
        return _ident(p, is_dir)

    def fake_read_bytes(h: int) -> bytes:
        p, _ = open_handles[h]
        return p.read_bytes()

    def fake_access_check(
        raw_sd: bytes, worker_tok: Any, *, is_directory: bool
    ) -> EffectiveAccessCheckResult:
        m = WORKER_ALLOWED_DIR_MASK if is_directory else WORKER_ALLOWED_FILE_MASK
        return EffectiveAccessCheckResult(
            ok=True, granted_mask=m, denied_rights_verified=("all_forbidden_bits",)
        )

    def fake_junction(junc: Path, target: Path) -> None:
        junc.symlink_to(target, target_is_directory=True)

    monkeypatch.setattr(wps, "require_windows_nt", lambda: None)
    monkeypatch.setattr(wps, "verify_ntfs_volume_and_ancestors", lambda p: 0xCAFE1234)
    monkeypatch.setattr(wps, "create_fresh_protected_directory", fake_mkdir)
    monkeypatch.setattr(wps, "write_exclusive_protected_file", fake_write_file)
    monkeypatch.setattr(wps, "open_pinned_readonly_handle", fake_open_pin)
    monkeypatch.setattr(wps, "close_win32_handle", fake_close)
    monkeypatch.setattr(wps, "inspect_handle_security_descriptor", fake_inspect_sd)
    monkeypatch.setattr(wps, "apply_sddl_to_handle", fake_apply_sddl)
    monkeypatch.setattr(wps, "query_handle_file_identity", fake_query_ident)
    monkeypatch.setattr(wps, "read_all_bytes_from_pinned_handle", fake_read_bytes)
    monkeypatch.setattr(wps, "check_effective_access_with_token", fake_access_check)
    monkeypatch.setattr(wps, "create_ntfs_junction", fake_junction)
    return open_handles


def _simulated_tokens() -> tuple[TokenIdentitySnapshot, TokenIdentitySnapshot]:
    custodian_tok = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner")
    worker_tok = _make_token(sid=WORKER_SID, account="LABHOST\\cai-a1-stage-worker")
    return custodian_tok, worker_tok


def _failure_report_doc(
    nonce: str,
    *,
    pid: int = DEFAULT_WORKER_PID,
    creation_ft: int = DEFAULT_CREATION_FT,
    error_code: str = "worker_live_token_policy_violation",
    stage: str | None = "token_inspection",
    item: str | None = None,
    winerrors: tuple[int, ...] = (5,),
    status: str = "FAIL",
    commitment: str | None = None,
) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema_version": WORKER_PROBE_SCHEMA_VERSION,
        "run_nonce": nonce,
        "status": status,
        "error_code": error_code,
        "worker_pid": pid,
        "winerrors": list(winerrors),
        "worker_process_instance_commitment": (
            commitment
            if commitment is not None
            else compute_process_instance_commitment(nonce, pid, creation_ft)
        ),
    }
    if stage is not None:
        doc["stage"] = stage
    if item is not None:
        doc["item"] = item
    return doc


def test_f05_untrusted_failure_report_classification() -> None:
    nonce = "ab" * 24
    base = dict(
        expected_nonce=nonce,
        custodian_pid=999,
        expected_worker_pid=DEFAULT_WORKER_PID,
        expected_worker_creation_filetime=DEFAULT_CREATION_FT,
    )
    # Absent report is explicit, never silently ignored.
    for raw in (None, b""):
        summary = inspect_untrusted_worker_failure_report(raw, **base)
        assert summary["report_state"] == "absent"
    # Bounded size enforcement.
    summary = inspect_untrusted_worker_failure_report(
        b" " * 262_145, **base
    )
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "report_bounds_exceeded"
    # Garbage and non-object JSON.
    for raw in (b"\x00\x01not-json", b"[1,2,3]", b'"string"'):
        summary = inspect_untrusted_worker_failure_report(raw, **base)
        assert summary["report_state"] == "malformed"
    # Oversized nested payload with duplicate keys is rejected as malformed.
    summary = inspect_untrusted_worker_failure_report(b'{"a":1,' + b'"b":2' * 20000 + b"}", **base)
    assert summary["report_state"] in ("malformed",)
    # Substituted: wrong nonce.
    doc = _failure_report_doc(nonce)
    doc["run_nonce"] = "cd" * 24
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "substituted"
    assert summary["reason"] == "run_nonce_mismatch"
    # Substituted: wrong launched PID binding.
    doc = _failure_report_doc(nonce, pid=DEFAULT_WORKER_PID + 1, commitment=None)
    doc["worker_process_instance_commitment"] = compute_process_instance_commitment(
        nonce, DEFAULT_WORKER_PID + 1, DEFAULT_CREATION_FT
    )
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "substituted"
    # Substituted: wrong commitment for right PID.
    doc = _failure_report_doc(nonce, commitment="0" * 24)
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "substituted"
    assert summary["reason"] == "process_instance_mismatch"
    # Substituted: PASS status under nonzero exit.
    doc = _failure_report_doc(nonce, status="PASS")
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "substituted"
    # Valid failure report with full process-instance binding.
    doc = _failure_report_doc(nonce, winerrors=(5, 32))
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "valid"
    assert summary["error_code"] == "worker_live_token_policy_violation"
    assert summary["stage"] == "token_inspection"
    assert summary["winerrors"] == [5, 32]
    assert summary["process_instance_bound"] is True
    # Commitment absent (worker could not compute it) still yields a valid but unbound report.
    doc = _failure_report_doc(nonce)
    del doc["worker_process_instance_commitment"]
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "valid"
    assert summary["process_instance_bound"] is False
    # Unknown allowlist violations are malformed, never echoed.
    doc = _failure_report_doc(nonce, error_code="totally_made_up")
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "unknown_error_code"
    doc = _failure_report_doc(nonce, stage="untrusted_stage")
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "unknown_stage"
    doc = _failure_report_doc(nonce, item="not_an_allowed_item")
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "unknown_item"
    # Win32 errors out of range are malformed.
    doc = _failure_report_doc(nonce, winerrors=(-1,))
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "winerrors_invalid"
    # Diagnostic markers are never accepted as probe failure reports.
    doc = _failure_report_doc(nonce)
    doc["diagnostic_only"] = True
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "malformed"
    assert summary["reason"] == "diagnostic_report_rejected"


def test_f05_failure_report_derives_failing_control_and_probe() -> None:
    nonce = "cd" * 24
    base = dict(
        expected_nonce=nonce,
        custodian_pid=999,
        expected_worker_pid=DEFAULT_WORKER_PID,
        expected_worker_creation_filetime=DEFAULT_CREATION_FT,
    )
    doc, _ = _make_valid_worker_probe_doc(
        nonce, worker_pid=DEFAULT_WORKER_PID, creation_ft=DEFAULT_CREATION_FT
    )
    doc["status"] = "FAIL"
    doc["positive_controls"]["control_write_file"] = {"passed": False, "winerror": 87}
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "valid"
    assert summary["error_code"] == "worker_positive_control_failed"
    assert summary["stage"] == "positive_controls"
    assert summary["item"] == "control_write_file"
    assert summary["winerrors"] == [87]

    doc, _ = _make_valid_worker_probe_doc(
        nonce, worker_pid=DEFAULT_WORKER_PID, creation_ft=DEFAULT_CREATION_FT
    )
    doc["status"] = "FAIL"
    doc["prohibited_mutations"]["deny_delete_staged_file"] = {
        **doc["prohibited_mutations"]["deny_delete_staged_file"],
        "denied": False,
        "winerrors": [WINERROR_SHARING_VIOLATION, WINERROR_SHARING_VIOLATION],
    }
    summary = inspect_untrusted_worker_failure_report(json.dumps(doc).encode(), **base)
    assert summary["report_state"] == "valid"
    assert summary["error_code"] == "worker_denial_probe_not_denied"
    assert summary["stage"] == "denial_probes"
    assert summary["item"] == "deny_delete_staged_file"
    assert summary["winerrors"] == [WINERROR_SHARING_VIOLATION, WINERROR_SHARING_VIOLATION]


def test_f05_worker_probe_main_failure_reports_are_bounded_and_sanitized(
    tmp_path: Path,
) -> None:
    nonce = "ef" * 24
    spec_file = tmp_path / "spec.json"
    rep_file = tmp_path / "rep.json"
    spec_file.write_text(json.dumps({"run_nonce": nonce}), encoding="utf-8")
    assert worker_probe_main(["--spec-file", str(spec_file), "--report-file", str(rep_file)]) == 1
    normal = json.loads(rep_file.read_text(encoding="utf-8"))
    assert normal["status"] == "FAIL"
    assert str(tmp_path) not in rep_file.read_text(encoding="utf-8")
    assert "\\" not in rep_file.read_text(encoding="utf-8")

    diagnostic_spec = {"run_nonce": nonce, "diagnostic_stop_after": "denial_probes"}
    spec_file.write_text(json.dumps(diagnostic_spec), encoding="utf-8")
    assert worker_probe_main(["--spec-file", str(spec_file), "--report-file", str(rep_file)]) == 1
    diag = json.loads(rep_file.read_text(encoding="utf-8"))
    assert diag["schema_version"] == WORKER_DIAGNOSTIC_SCHEMA_VERSION
    assert diag["diagnostic_only"] is True
    assert diag["diagnostic_stage"] == "denial_probes"
    assert diag["status"] == "DIAGNOSTIC_FAIL"
    assert str(tmp_path) not in rep_file.read_text(encoding="utf-8")


def test_f05_diagnostic_worker_report_validation_is_strict() -> None:
    nonce = "12" * 24
    prefix = ["script_spec_access", "token_inspection"]
    good = {
        "schema_version": WORKER_DIAGNOSTIC_SCHEMA_VERSION,
        "run_nonce": nonce,
        "status": "DIAGNOSTIC_PASS",
        "diagnostic_only": True,
        "diagnostic_stage": "token_inspection",
        "completed_stages": prefix,
        "worker_pid": DEFAULT_WORKER_PID,
        "worker_process_instance_commitment": compute_process_instance_commitment(
            nonce, DEFAULT_WORKER_PID, DEFAULT_CREATION_FT
        ),
    }
    base = dict(
        expected_nonce=nonce,
        custodian_pid=999,
        expected_worker_pid=DEFAULT_WORKER_PID,
        expected_worker_creation_filetime=DEFAULT_CREATION_FT,
        expected_stage="token_inspection",
    )
    summary = validate_diagnostic_worker_probe_report(json.dumps(good).encode(), **base)
    assert summary["status"] == "DIAGNOSTIC_PASS"
    assert summary["process_instance_bound"] is True

    with pytest.raises(WorkerProbeValidationError, match="diagnostic_stage_mismatch"):
        validate_diagnostic_worker_probe_report(
            json.dumps(good).encode(), **{**base, "expected_stage": "denial_probes"}
        )
    bad_completed = copy.deepcopy(good)
    bad_completed["completed_stages"] = ["script_spec_access"]
    with pytest.raises(WorkerProbeValidationError, match="diagnostic_completed_stages_invalid"):
        validate_diagnostic_worker_probe_report(json.dumps(bad_completed).encode(), **base)
    bad_commit = copy.deepcopy(good)
    bad_commit["worker_process_instance_commitment"] = "0" * 24
    with pytest.raises(WorkerProbeValidationError, match="process_instance_mismatch"):
        validate_diagnostic_worker_probe_report(json.dumps(bad_commit).encode(), **base)
    missing_commit = copy.deepcopy(good)
    del missing_commit["worker_process_instance_commitment"]
    with pytest.raises(WorkerProbeValidationError, match="process_instance_mismatch"):
        validate_diagnostic_worker_probe_report(json.dumps(missing_commit).encode(), **base)
    bad_code = {
        **good,
        "status": "DIAGNOSTIC_FAIL",
        "completed_stages": [],
        "error_code": "made_up_code",
    }
    with pytest.raises(WorkerProbeValidationError, match="unknown_error_code"):
        validate_diagnostic_worker_probe_report(json.dumps(bad_code).encode(), **base)
    bad_winerrors = {
        **good,
        "status": "DIAGNOSTIC_FAIL",
        "completed_stages": [],
        "error_code": "worker_denial_probe_not_denied",
        "winerrors": [2**40],
    }
    with pytest.raises(WorkerProbeValidationError, match="winerrors_invalid"):
        validate_diagnostic_worker_probe_report(json.dumps(bad_winerrors).encode(), **base)

    # A diagnostic report is never a PASS probe report.
    with pytest.raises(WorkerProbeValidationError, match="diagnostic_report_rejected"):
        validate_worker_probe_report(
            json.dumps(good).encode(),
            expected_nonce=nonce,
            custodian_pid=999,
            expected_worker_pid=DEFAULT_WORKER_PID,
            expected_worker_creation_filetime=DEFAULT_CREATION_FT,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
            expected_identities_commitment="0" * 24,
        )


def test_f05_diagnostic_aggregate_never_satisfies_pass_gate() -> None:
    agg = _make_valid_aggregate_report()
    agg["diagnostic_only"] = True
    with pytest.raises(ProtectedStagingError, match="diagnostic_report_rejected"):
        verify_expected_pass_report(agg, mode="all")
    agg2 = _make_valid_aggregate_report()
    agg2["diagnostic_stage"] = "denial_probes"
    with pytest.raises(ProtectedStagingError, match="diagnostic_report_rejected"):
        verify_expected_pass_report(agg2, mode="all")


def test_f05_diagnostic_stage_map_covers_required_protocol() -> None:
    assert DIAGNOSTIC_STAGE_NAMES == (
        "interpreter_startup",
        "token_containment",
        "script_spec_access",
        "effective_access",
        "permitted_reads",
        "positive_controls",
        "denial_probes",
        "report_validation",
    )
    assert set(DIAGNOSTIC_STAGE_WORKER_STOP) == set(DIAGNOSTIC_STAGE_NAMES)
    assert DIAGNOSTIC_STAGE_WORKER_STOP["report_validation"] is None
    assert DIAGNOSTIC_STAGE_WORKER_STOP["interpreter_startup"] == "script_spec_access"
    for stage, stop in DIAGNOSTIC_STAGE_WORKER_STOP.items():
        assert stop is None or stop in {
            "script_spec_access",
            "token_inspection",
            "effective_access",
            "permitted_reads",
            "positive_controls",
            "denial_probes",
        }


def test_f05_session_nonzero_exit_produces_sanitized_diagnostics_and_cleanup(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    open_handles = _install_simulated_ntfs_fakes(monkeypatch)
    custodian_tok, worker_tok = _simulated_tokens()

    def failing_launcher(py_exe, probe_script, spec_file, report_file):
        spec = json.loads(spec_file.read_text("utf-8"))
        nonce = spec["run_nonce"]
        raw = json.dumps(
            _failure_report_doc(nonce, winerrors=(5,))
        ).encode("utf-8")
        report_file.write_bytes(raw)
        return wps.WorkerExecutionResult(
            exit_code=3,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=True,
            job_bound_before_resume=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=raw,
        )

    with pytest.raises(ProtectedStagingError) as exc_info:
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_f05",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=failing_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    exc = exc_info.value
    assert exc.code == "worker_process_nonzero_exit"
    assert exc.winerrors == (5,)
    diag = exc.diagnostics
    assert diag["workflow"] == "vertical_synthetic_staging"
    assert diag["stage"] == "token_inspection"
    assert diag["failure_code"] == "worker_live_token_policy_violation"
    assert diag["worker_exit_code"] == 3
    assert diag["worker_report_state"] == "valid"
    assert diag["process_instance_bound"] is True
    assert diag["containment"]["verified"] is True
    assert diag["cleanup"]["open_handles_remaining"] == 0
    assert diag["cleanup"]["pinned_handles_closed"] >= 1
    assert diag["cleanup"]["disposable_tree_removed_verified"] is True
    assert diag["cleanup"]["cleanup_ok"] is True
    assert diag["cleanup"]["cleanup_error_count"] == 0
    assert open_handles == {}
    assert not list(tmp_path.glob("cai_a1_stage_*"))
    serialized = json.dumps(diag, sort_keys=True)
    assert str(tmp_path) not in serialized
    assert "S-1-5-21" not in serialized


def test_f05_session_missing_and_substituted_report_diagnostics(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    open_handles = _install_simulated_ntfs_fakes(monkeypatch)
    custodian_tok, worker_tok = _simulated_tokens()

    def missing_report_launcher(py_exe, probe_script, spec_file, report_file):
        return wps.WorkerExecutionResult(
            exit_code=1,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=True,
            job_bound_before_resume=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=b"",
            report_present=False,
        )

    with pytest.raises(ProtectedStagingError) as exc_info:
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_f05_missing",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=missing_report_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    diag = exc_info.value.diagnostics
    assert exc_info.value.code == "worker_process_nonzero_exit"
    assert diag["worker_report_state"] == "absent"
    assert "failure_code" not in diag
    assert diag["cleanup"]["disposable_tree_removed_verified"] is True
    assert open_handles == {}

    def substituted_launcher(py_exe, probe_script, spec_file, report_file):
        spec = json.loads(spec_file.read_text("utf-8"))
        raw = json.dumps(_failure_report_doc("ff" * 24)).encode("utf-8")
        report_file.write_bytes(raw)
        return wps.WorkerExecutionResult(
            exit_code=1,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=True,
            job_bound_before_resume=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=raw,
        )

    with pytest.raises(ProtectedStagingError) as exc_info:
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_f05_subst",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=substituted_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    diag = exc_info.value.diagnostics
    assert diag["worker_report_state"] == "substituted"
    assert "failure_code" not in diag
    assert diag["cleanup"]["disposable_tree_removed_verified"] is True
    assert open_handles == {}


def test_f05_diagnostic_session_pass_fail_and_garbage(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    open_handles = _install_simulated_ntfs_fakes(monkeypatch)
    custodian_tok, worker_tok = _simulated_tokens()
    stop = "script_spec_access"

    def make_diag_launcher(status: str, fields: Mapping[str, Any]):
        def _launcher(py_exe, probe_script, spec_file, report_file):
            spec = json.loads(spec_file.read_text("utf-8"))
            nonce = spec["run_nonce"]
            assert spec.get("diagnostic_stop_after") == stop
            doc = {
                "schema_version": WORKER_DIAGNOSTIC_SCHEMA_VERSION,
                "run_nonce": nonce,
                "status": status,
                "diagnostic_only": True,
                "diagnostic_stage": stop,
                "completed_stages": (
                    ["script_spec_access"] if status == "DIAGNOSTIC_PASS" else []
                ),
                "worker_pid": DEFAULT_WORKER_PID,
                "worker_process_instance_commitment": compute_process_instance_commitment(
                    nonce, DEFAULT_WORKER_PID, DEFAULT_CREATION_FT
                ),
            }
            doc.update(fields)
            raw = json.dumps(doc).encode("utf-8")
            report_file.write_bytes(raw)
            return wps.WorkerExecutionResult(
                exit_code=0 if status == "DIAGNOSTIC_PASS" else 1,
                worker_pid=DEFAULT_WORKER_PID,
                worker_creation_filetime=DEFAULT_CREATION_FT,
                created_suspended=True,
                job_bound=True,
                job_bound_before_resume=True,
                descendants_terminated_verified=True,
                active_job_processes_remaining=0,
                raw_report_bytes=raw,
            )

        return _launcher

    res = execute_protected_stage_session(
        workspace_parent=tmp_path,
        stage_dir_name="sim_stage_f05_diag_ok",
        fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
        custodian_token=custodian_tok,
        worker_token_snapshot=worker_tok,
        worker_primary_token_handle=999,
        worker_launcher=make_diag_launcher("DIAGNOSTIC_PASS", {}),
        worker_python_exe=Path("/usr/bin/python3"),
        workflow_id="diagnostic_script_spec_access",
        diagnostic_stop_after=stop,
    )
    assert res["status"] == "DIAGNOSTIC_PASS"
    assert res["diagnostic_only"] is True
    assert res["diagnostic_stage"] == stop
    assert res["resource_and_cleanup"]["cleanup_ok"] is True
    assert res["resource_and_cleanup"]["open_handles_remaining"] == 0
    assert "prohibited_mutations" not in json.dumps(res)
    with pytest.raises(ProtectedStagingError, match="diagnostic_report_rejected"):
        verify_expected_pass_report(res, mode="all")

    res2 = execute_protected_stage_session(
        workspace_parent=tmp_path,
        stage_dir_name="sim_stage_f05_diag_fail",
        fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
        custodian_token=custodian_tok,
        worker_token_snapshot=worker_tok,
        worker_primary_token_handle=999,
        worker_launcher=make_diag_launcher(
            "DIAGNOSTIC_FAIL",
            {
                "error_code": "worker_denial_probe_not_denied",
                "stage": "denial_probes",
                "item": "deny_delete_staged_file",
                "winerrors": [WINERROR_ACCESS_DENIED, WINERROR_SHARING_VIOLATION],
            },
        ),
        worker_python_exe=Path("/usr/bin/python3"),
        workflow_id="diagnostic_script_spec_access",
        diagnostic_stop_after=stop,
    )
    assert res2["status"] == "DIAGNOSTIC_FAIL"
    assert res2["diagnostic_only"] is True
    assert res2["stage_report"]["error_code"] == "worker_denial_probe_not_denied"
    assert res2["stage_report"]["item"] == "deny_delete_staged_file"
    assert res2["stage_report"]["winerrors"] == [
        WINERROR_ACCESS_DENIED,
        WINERROR_SHARING_VIOLATION,
    ]
    assert res2["resource_and_cleanup"]["cleanup_ok"] is True
    assert open_handles == {}

    def garbage_launcher(py_exe, probe_script, spec_file, report_file):
        report_file.write_bytes(b"\x00not-a-report")
        return wps.WorkerExecutionResult(
            exit_code=1,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=True,
            job_bound_before_resume=True,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=b"\x00not-a-report",
        )

    with pytest.raises(ProtectedStagingError) as exc_info:
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_f05_diag_garbage",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=garbage_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
            workflow_id="diagnostic_script_spec_access",
            diagnostic_stop_after=stop,
        )
    assert exc_info.value.code == "worker_diagnostic_report_invalid"
    assert exc_info.value.diagnostics["worker_report_state"] == "malformed"
    assert exc_info.value.diagnostics["cleanup"]["disposable_tree_removed_verified"] is True
    assert open_handles == {}


def test_f05_containment_failure_diagnostics_fail_closed(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    open_handles = _install_simulated_ntfs_fakes(monkeypatch)
    custodian_tok, worker_tok = _simulated_tokens()

    def uncontained_launcher(py_exe, probe_script, spec_file, report_file):
        spec = json.loads(spec_file.read_text("utf-8"))
        nonce = spec["run_nonce"]
        doc, _ = _make_valid_worker_probe_doc(
            nonce,
            file_count=len(spec["expected_files"]),
            identities=spec["expected_object_identities"],
        )
        raw = json.dumps(doc).encode("utf-8")
        report_file.write_bytes(raw)
        return wps.WorkerExecutionResult(
            exit_code=0,
            worker_pid=DEFAULT_WORKER_PID,
            worker_creation_filetime=DEFAULT_CREATION_FT,
            created_suspended=True,
            job_bound=False,
            job_bound_before_resume=False,
            descendants_terminated_verified=True,
            active_job_processes_remaining=0,
            raw_report_bytes=raw,
        )

    with pytest.raises(ProtectedStagingError) as exc_info:
        execute_protected_stage_session(
            workspace_parent=tmp_path,
            stage_dir_name="sim_stage_f05_uncontained",
            fixture_files=dict(VERTICAL_SYNTHETIC_FIXTURES),
            custodian_token=custodian_tok,
            worker_token_snapshot=worker_tok,
            worker_primary_token_handle=999,
            worker_launcher=uncontained_launcher,
            worker_python_exe=Path("/usr/bin/python3"),
        )
    exc = exc_info.value
    assert exc.code == "worker_containment_unverified"
    assert exc.diagnostics["stage"] == "worker_launch_containment"
    assert exc.diagnostics["containment"]["verified"] is False
    assert exc.diagnostics["containment"]["job_bound"] is False
    assert exc.diagnostics["cleanup"]["disposable_tree_removed_verified"] is True
    assert open_handles == {}


def test_f05_fail_closed_cli_output_includes_only_sanitized_diagnostics(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    ws = tmp_path / "clean_ws"
    ws.mkdir()
    monkeypatch.setattr(wps, "run_preflight_checks", lambda **kw: {"preflight_status": "PASS"})
    monkeypatch.setenv("USERNAME", "zzqyywxxx")
    monkeypatch.setenv("COMPUTERNAME", "qqwnnxzzz")
    monkeypatch.setattr(wps.platform, "node", lambda: "nnnwwqzzzz")

    secret_detail = r"secret detail C:\Users\custodian-owner\AppData\secret.txt S-1-5-21-111-222-333-1001"

    def boom(**kw):
        raise ProtectedStagingError(
            "worker_process_nonzero_exit",
            secret_detail,
            diagnostics={
                "workflow": "vertical_synthetic_staging",
                "stage": "worker_execution",
                "worker_exit_code": 4,
                "worker_report_state": "absent",
                "containment": {
                    "verified": True,
                    "created_suspended": True,
                    "job_bound": True,
                    "job_bound_before_resume": True,
                    "descendants_terminated_verified": True,
                    "active_job_processes_remaining": 0,
                },
                "cleanup": {
                    "pinned_handles_closed": 12,
                    "open_handles_remaining": 0,
                    "disposable_tree_removed_verified": True,
                    "cleanup_ok": True,
                    "cleanup_error_count": 0,
                },
            },
            winerrors=(5,),
        )

    monkeypatch.setattr(wps, "run_all_protected_staging_verifications", boom)
    monkeypatch.setattr("sys.stdin", io.StringIO("not-echoed-password\n"))
    rc = staging_cli_main(
        [
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "LABHOST\\custodian-owner",
            "--worker-python",
            str(tmp_path / "python.exe"),
            "--password-stdin",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 1
    parsed = json.loads(out)
    assert parsed["overall_status"] == "FAIL_CLOSED"
    assert parsed["code"] == "worker_process_nonzero_exit"
    assert parsed["diagnostics"]["worker_exit_code"] == 4
    assert parsed["diagnostics"]["worker_report_state"] == "absent"
    assert parsed["diagnostics"]["containment"]["verified"] is True
    assert parsed["diagnostics"]["cleanup"]["disposable_tree_removed_verified"] is True
    assert parsed["winerrors"] == [5]
    # The worker-controlled/detail text and machine-identifying literals never print.
    assert "secret detail" not in out
    assert "AppData" not in out
    assert "S-1-5-21" not in out
    assert "custodian-owner" not in out
    assert "not-echoed-password" not in out


def test_f05_fail_closed_cli_falls_back_when_diagnostics_unsanitizable(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    ws = tmp_path / "clean_ws"
    ws.mkdir()
    monkeypatch.setattr(wps, "run_preflight_checks", lambda **kw: {"preflight_status": "PASS"})
    monkeypatch.setenv("USERNAME", "zzqyywxxx")
    monkeypatch.setenv("COMPUTERNAME", "qqwnnxzzz")
    monkeypatch.setattr(wps.platform, "node", lambda: "nnnwwqzzzz")

    def boom(**kw):
        raise ProtectedStagingError(
            "worker_process_nonzero_exit",
            "detail",
            diagnostics={"failing_item": "custodian-owner"},
        )

    monkeypatch.setattr(wps, "run_all_protected_staging_verifications", boom)
    monkeypatch.setattr("sys.stdin", io.StringIO("pw\n"))
    rc = staging_cli_main(
        [
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "LABHOST\\custodian-owner",
            "--password-stdin",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 1
    parsed = json.loads(out)
    assert parsed["overall_status"] == "FAIL_CLOSED"
    assert parsed["code"] == "diagnostic_report_failed_sanitization"
    assert "custodian-owner" not in out


def test_f05_fail_closed_cli_minimal_without_diagnostics(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    ws = tmp_path / "clean_ws"
    ws.mkdir()
    monkeypatch.setattr(wps, "run_preflight_checks", lambda **kw: {"preflight_status": "PASS"})

    def boom(**kw):
        raise ProtectedStagingError("preexisting_code", "detail that must not print")

    monkeypatch.setattr(wps, "run_all_protected_staging_verifications", boom)
    monkeypatch.setattr("sys.stdin", io.StringIO("pw\n"))
    rc = staging_cli_main(
        [
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "cai-a1-stage-worker",
            "--password-stdin",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 1
    parsed = json.loads(out)
    assert parsed == {
        "schema_version": AGGREGATE_REPORT_SCHEMA_VERSION,
        "overall_status": "FAIL_CLOSED",
        "code": "preexisting_code",
    }
    assert "detail that must not print" not in out


def test_f05_diagnostic_cli_refuses_report_out(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    ws = tmp_path / "clean_ws"
    ws.mkdir()
    out_path = tmp_path / "must_not_exist.json"
    monkeypatch.setattr("sys.stdin", io.StringIO("pw\n"))
    rc = staging_cli_main(
        [
            "--diagnostic-stage",
            "interpreter_startup",
            "--report-out",
            str(out_path),
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "cai-a1-stage-worker",
            "--password-stdin",
        ]
    )
    out = json.loads(capsys.readouterr().out)
    assert rc == 2
    assert out["code"] == "diagnostic_report_out_prohibited"
    assert out["diagnostic_only"] is True
    assert not out_path.exists()


def test_f05_diagnostic_cli_fails_closed_without_windows(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    if os.name == "nt":
        pytest.skip("non-Windows refusal check only")
    ws = tmp_path / "clean_ws"
    ws.mkdir()
    monkeypatch.setattr("sys.stdin", io.StringIO("pw\n"))
    rc = staging_cli_main(
        [
            "--diagnostic-stage",
            "token_containment",
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "cai-a1-stage-worker",
            "--password-stdin",
        ]
    )
    out = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert out["overall_status"] == "FAIL_CLOSED"
    assert out["code"] == "windows_required"


def test_f05_run_diagnostic_stage_mapping_and_fail_closed(
    tmp_path: Path, monkeypatch
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    monkeypatch.setattr(wps, "require_windows_nt", lambda: None)
    monkeypatch.setattr(wps, "verify_ntfs_volume_and_ancestors", lambda p: 0xCAFE1234)
    monkeypatch.setattr(wps, "run_preflight_checks", lambda **kw: {"preflight_status": "PASS"})
    monkeypatch.setattr(
        wps,
        "inspect_current_process_token",
        lambda: _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner"),
    )
    monkeypatch.setattr(wps, "close_win32_handle", lambda h: None)
    monkeypatch.setattr(
        wps, "logon_worker_token_for_inspection", lambda d, u, pw: object()
    )
    monkeypatch.setattr(
        wps,
        "inspect_token_handle",
        lambda h: _make_token(sid=WORKER_SID, account="LABHOST\\cai-a1-stage-worker"),
    )
    monkeypatch.setattr(
        wps,
        "evaluate_custodian_and_worker_tokens",
        lambda c, w: type("TokDecision", (), {"ok": True, "code": None, "detail": ""})(),
    )
    monkeypatch.setattr(
        wps,
        "_resolve_worker_python_executable",
        lambda h, explicit_worker_python=None: Path("/fake/machine-wide/python.exe"),
    )
    called: dict[str, Any] = {}

    def fake_session(**kwargs):
        called.update(kwargs)
        if kwargs.get("diagnostic_stop_after") is None:
            return {
                "status": "PASS",
                "resource_and_cleanup": {"cleanup_ok": True, "open_handles_remaining": 0},
            }
        return {
            "status": "DIAGNOSTIC_PASS",
            "diagnostic_only": True,
            "resource_and_cleanup": {"cleanup_ok": True, "open_handles_remaining": 0},
        }

    monkeypatch.setattr(wps, "execute_protected_stage_session", fake_session)
    res = run_diagnostic_stage(
        stage="permitted_reads",
        workspace_parent=tmp_path,
        worker_account="cai-a1-stage-worker",
        worker_password="pw",
    )
    assert res["overall_status"] == "DIAGNOSTIC_PASS"
    assert res["diagnostic_only"] is True
    assert res["stage"] == "permitted_reads"
    assert res["schema_version"] == DIAGNOSTIC_REPORT_SCHEMA_VERSION
    assert called["diagnostic_stop_after"] == "permitted_reads"
    assert called["workflow_id"] == "diagnostic_permitted_reads"

    res2 = run_diagnostic_stage(
        stage="report_validation",
        workspace_parent=tmp_path,
        worker_account="cai-a1-stage-worker",
        worker_password="pw",
    )
    assert called["diagnostic_stop_after"] is None
    assert res2["overall_status"] == "DIAGNOSTIC_PASS"
    assert called["workflow_id"] == "diagnostic_report_validation"

    def boom_session(**kwargs):
        raise ProtectedStagingError(
            "worker_process_nonzero_exit",
            "detail that must not leak",
            diagnostics={
                "workflow": "diagnostic_denial_probes",
                "stage": "worker_execution",
                "worker_exit_code": 3,
                "worker_report_state": "valid",
                "failure_code": "worker_denial_probe_not_denied",
                "failing_item": "deny_delete_staged_file",
                "containment": {"verified": True},
                "cleanup": {"disposable_tree_removed_verified": True, "cleanup_ok": True},
            },
            winerrors=(5,),
        )

    monkeypatch.setattr(wps, "execute_protected_stage_session", boom_session)
    res3 = run_diagnostic_stage(
        stage="denial_probes",
        workspace_parent=tmp_path,
        worker_account="cai-a1-stage-worker",
        worker_password="pw",
    )
    assert res3["overall_status"] == "DIAGNOSTIC_FAIL"
    assert res3["diagnostic_only"] is True
    assert res3["code"] == "worker_process_nonzero_exit"
    assert res3["winerrors"] == [5]
    assert res3["diagnostics"]["failing_item"] == "deny_delete_staged_file"
    assert res3["diagnostics"]["cleanup"]["disposable_tree_removed_verified"] is True
    assert "detail that must not leak" not in json.dumps(res3, sort_keys=True)


def test_f05_diagnostic_cli_runs_stage_and_sanitizes(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import term1_ai_worker.windows_protected_staging as wps

    ws = tmp_path / "clean_ws"
    ws.mkdir()
    monkeypatch.setattr(wps, "require_windows_nt", lambda: None)
    monkeypatch.setattr(wps, "verify_ntfs_volume_and_ancestors", lambda p: 0xCAFE1234)
    monkeypatch.setattr(wps, "run_preflight_checks", lambda **kw: {"preflight_status": "PASS"})
    monkeypatch.setattr(
        wps,
        "inspect_current_process_token",
        lambda: _make_token(sid=CUSTODIAN_SID, account="LABHOST\\custodian-owner"),
    )
    monkeypatch.setattr(wps, "close_win32_handle", lambda h: None)
    monkeypatch.setattr(wps, "logon_worker_token_for_inspection", lambda d, u, pw: object())
    monkeypatch.setattr(
        wps,
        "inspect_token_handle",
        lambda h: _make_token(sid=WORKER_SID, account="LABHOST\\cai-a1-stage-worker"),
    )
    monkeypatch.setattr(
        wps,
        "evaluate_custodian_and_worker_tokens",
        lambda c, w: type("TokDecision", (), {"ok": True, "code": None, "detail": ""})(),
    )
    monkeypatch.setattr(
        wps,
        "_resolve_worker_python_executable",
        lambda h, explicit_worker_python=None: Path("/fake/python.exe"),
    )

    def fake_session(**kwargs):
        return {
            "status": "DIAGNOSTIC_PASS",
            "diagnostic_only": True,
            "diagnostic_stage": "token_inspection",
            "resource_and_cleanup": {"cleanup_ok": True, "open_handles_remaining": 0},
        }

    monkeypatch.setattr(wps, "execute_protected_stage_session", fake_session)
    monkeypatch.setenv("USERNAME", "zzqyywxxx")
    monkeypatch.setenv("COMPUTERNAME", "qqwnnxzzz")
    monkeypatch.setattr(wps.platform, "node", lambda: "nnnwwqzzzz")
    monkeypatch.setattr("sys.stdin", io.StringIO("pw\n"))
    rc = staging_cli_main(
        [
            "--diagnostic-stage",
            "token_containment",
            "--workspace-parent",
            str(ws),
            "--worker-account",
            "cai-a1-stage-worker",
            "--password-stdin",
        ]
    )
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert rc == 0
    assert parsed["overall_status"] == "DIAGNOSTIC_PASS"
    assert parsed["diagnostic_only"] is True
    assert parsed["stage"] == "token_containment"
    assert "cai-a1-stage-worker" not in out


# --------------------------------------------------------------------------- #
# F06: Format-aware security-descriptor handling (no unconditional MakeSelfRelativeSD)
# --------------------------------------------------------------------------- #
SE_SELF_RELATIVE_BIT = 0x8000
SE_DACL_PRESENT_BIT = 0x0004
SE_DACL_PROTECTED_BIT = 0x1000
ERROR_INSUFFICIENT_BUFFER_CODE = 122
ERROR_BAD_DESCRIPTOR_FORMAT_CODE = 1361
MAX_SD_BYTES_FOR_TEST = 65536
_SD_SOURCE_CTRL = SE_SELF_RELATIVE_BIT | SE_DACL_PRESENT_BIT | SE_DACL_PROTECTED_BIT
_SD_ABSOLUTE_CTRL = SE_DACL_PRESENT_BIT | SE_DACL_PROTECTED_BIT


def _generic_mapping_cls():
    import ctypes as _ct

    class GENERIC_MAPPING(_ct.Structure):
        _fields_ = [
            ("GenericRead", _ct.c_ulong),
            ("GenericWrite", _ct.c_ulong),
            ("GenericExecute", _ct.c_ulong),
            ("GenericAll", _ct.c_ulong),
        ]

    return GENERIC_MAPPING


def _wintypes_module():
    import ctypes.wintypes as wintypes

    return wintypes


def _ptr_value(obj) -> int:
    if isinstance(obj, int):
        return obj
    value = getattr(obj, "value", None)
    if isinstance(value, int):
        return value
    return ctypes.addressof(obj)


class _FakeAdvApi32:
    """Scripted advapi32 stand-in exercising the exact production helper code.

    The source ``sd_ptr`` points at a real (backing) byte buffer so
    ``ctypes.string_at`` works exactly as in production. Source-descriptor calls
    are distinguished from copied-validation-buffer calls by pointer identity.
    """

    def __init__(
        self,
        *,
        source_bytes: bytes,
        source_ctrl: int,
        self_relative_length: int | None = None,
        sizing_err: int = ERROR_INSUFFICIENT_BUFFER_CODE,
        sizing_size: int | None = None,
        convert_ok: bool = True,
        convert_err: int = 0,
        converted_bytes: bytes | None = None,
        convert_written_back: int | None = None,
        is_valid_sd: bool = True,
        copy_control: int | None = None,
        copy_dacl_present: bool = True,
        copy_dacl_null: bool = False,
        dacl_query_ok: bool = True,
    ) -> None:
        self.source_bytes = source_bytes
        self.source_ctrl = source_ctrl
        self.self_relative_length = (
            len(source_bytes) if self_relative_length is None else self_relative_length
        )
        self.sizing_err = sizing_err
        self.sizing_size = sizing_size
        self.convert_ok = convert_ok
        self.convert_err = convert_err
        self.converted_bytes = (
            converted_bytes if converted_bytes is not None else b"\x01" + source_bytes
        )
        self.convert_written_back = convert_written_back
        self.is_valid_sd = is_valid_sd
        self.copy_control = copy_control
        self.copy_dacl_present = copy_dacl_present
        self.copy_dacl_null = copy_dacl_null
        self.dacl_query_ok = dacl_query_ok
        self.calls: list[str] = []
        self.last_error = 0
        self._backing = ctypes.create_string_buffer(source_bytes, len(source_bytes))
        self.sd_ptr = ctypes.c_void_p(ctypes.addressof(self._backing))

    def GetSecurityDescriptorLength(self, sd_ptr):
        self.calls.append("GetSecurityDescriptorLength")
        return self.self_relative_length

    def MakeSelfRelativeSD(self, sd_ptr, dest, size_ref):
        if dest is None:
            self.calls.append("MakeSelfRelativeSD_size")
            size_ref._obj.value = (
                len(self.converted_bytes)
                if self.sizing_size is None
                else self.sizing_size
            )
            self.last_error = self.sizing_err
            return 0  # documented: sizing call fails with ERROR_INSUFFICIENT_BUFFER
        self.calls.append("MakeSelfRelativeSD_convert")
        self.last_error = self.convert_err
        if not self.convert_ok:
            return 0
        sr_size = size_ref._obj
        n = min(len(self.converted_bytes), sr_size.value)
        ctypes.memmove(dest, self.converted_bytes, n)
        sr_size.value = (
            len(self.converted_bytes) if self.convert_written_back is None else self.convert_written_back
        )
        return 1

    def IsValidSecurityDescriptor(self, buf):
        self.calls.append("IsValidSecurityDescriptor")
        return 1 if self.is_valid_sd else 0

    def GetSecurityDescriptorControl(self, sd_ptr, ctrl_ref, rev_ref):
        self.calls.append("GetSecurityDescriptorControl")
        is_source = _ptr_value(sd_ptr) == int(self.sd_ptr.value)
        if is_source:
            ctrl_ref._obj.value = self.source_ctrl
        else:
            ctrl_ref._obj.value = (
                self.copy_control if self.copy_control is not None else _SD_SOURCE_CTRL
            )
        rev_ref._obj.value = 1
        return 1

    def GetSecurityDescriptorDacl(self, sd_ptr, present_ref, dacl_ref, defaulted_ref):
        self.calls.append("GetSecurityDescriptorDacl")
        if not self.dacl_query_ok:
            return 0
        is_source = _ptr_value(sd_ptr) == int(self.sd_ptr.value)
        if is_source:
            present_ref._obj.value = 1
            dacl_ref._obj.value = 0xDEADBEEF00
        else:
            present_ref._obj.value = 1 if self.copy_dacl_present else 0
            dacl_ref._obj.value = 0 if self.copy_dacl_null else 0xDEADBEEF00
        defaulted_ref._obj.value = 0
        return 1


def _fake_advapi_with_error(monkeypatch, fake: _FakeAdvApi32) -> None:
    monkeypatch.setattr(ctypes, "get_last_error", lambda: fake.last_error, raising=False)


def _run_security_helper(monkeypatch, fake: _FakeAdvApi32) -> bytes:
    from term1_ai_worker import windows_stage_security as wss

    _fake_advapi_with_error(monkeypatch, fake)
    return wss._self_relative_sd_bytes(fake, _wintypes_module(), fake.sd_ptr, fake.source_ctrl)


def _run_probe_helper(monkeypatch, fake: _FakeAdvApi32) -> bytes:
    from term1_ai_worker import windows_stage_worker_probe as wsp

    _fake_advapi_with_error(monkeypatch, fake)
    return wsp._self_relative_sd_bytes(fake, _wintypes_module(), fake.sd_ptr, fake.source_ctrl)


_RUNNERS = (_run_security_helper, _run_probe_helper)


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_already_self_relative_descriptor_copied_without_conversion(
    monkeypatch, runner
) -> None:
    src_bytes = b"\x01\x00\x04\x80" + b"\xAA" * 40
    fake = _FakeAdvApi32(source_bytes=src_bytes, source_ctrl=_SD_SOURCE_CTRL)
    raw = runner(monkeypatch, fake)
    assert raw == src_bytes
    assert "MakeSelfRelativeSD_size" not in fake.calls
    assert "MakeSelfRelativeSD_convert" not in fake.calls
    assert "GetSecurityDescriptorLength" in fake.calls
    assert "IsValidSecurityDescriptor" in fake.calls
    assert "GetSecurityDescriptorControl" in fake.calls
    assert "GetSecurityDescriptorDacl" in fake.calls


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_absolute_descriptor_uses_documented_two_step_conversion(
    monkeypatch, runner
) -> None:
    src_bytes = b"\x01\x00\x04\x00" + b"\xBB" * 32
    converted = b"\x01\x00\x04\x80" + b"\xCC" * 40
    fake = _FakeAdvApi32(
        source_bytes=src_bytes,
        source_ctrl=_SD_ABSOLUTE_CTRL,
        sizing_err=ERROR_INSUFFICIENT_BUFFER_CODE,
        converted_bytes=converted,
    )
    raw = runner(monkeypatch, fake)
    assert raw == converted
    assert fake.calls.count("MakeSelfRelativeSD_size") == 1
    assert fake.calls.count("MakeSelfRelativeSD_convert") == 1
    assert fake.calls.index("MakeSelfRelativeSD_size") < fake.calls.index(
        "MakeSelfRelativeSD_convert"
    )


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_sizing_call_error_1361_fails_closed(monkeypatch, runner) -> None:
    fake = _FakeAdvApi32(
        source_bytes=b"\x01\x00\x04\x00" + b"\xBB" * 16,
        source_ctrl=_SD_ABSOLUTE_CTRL,
        sizing_err=ERROR_BAD_DESCRIPTOR_FORMAT_CODE,
        sizing_size=0,
    )
    with pytest.raises(Exception) as exc_info:
        runner(monkeypatch, fake)
    assert "MakeSelfRelativeSD_convert" not in fake.calls
    if runner is _run_security_helper:
        assert isinstance(exc_info.value, ProtectedStagingError)
        assert exc_info.value.code == "sd_conversion_size_unexpected"
        assert ERROR_BAD_DESCRIPTOR_FORMAT_CODE in exc_info.value.winerrors
    else:
        import term1_ai_worker.windows_stage_worker_probe as wsp

        assert isinstance(exc_info.value, wsp._WorkerStageFailure)
        assert exc_info.value.code == "worker_sd_size_query_unexpected_error"
        assert ERROR_BAD_DESCRIPTOR_FORMAT_CODE in exc_info.value.winerrors


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_sizing_call_arbitrary_unexpected_error_fails_closed(
    monkeypatch, runner
) -> None:
    for bad_err in (5, 87, 1337, ERROR_BAD_DESCRIPTOR_FORMAT_CODE):
        fake = _FakeAdvApi32(
            source_bytes=b"\x01\x00\x04\x00" + b"\xBB" * 16,
            source_ctrl=_SD_ABSOLUTE_CTRL,
            sizing_err=bad_err,
            sizing_size=128,  # plausible size, wrong error code: still fail closed
        )
        with pytest.raises(Exception):
            runner(monkeypatch, fake)
        assert "MakeSelfRelativeSD_convert" not in fake.calls


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_zero_or_excessive_descriptor_length_rejected(monkeypatch, runner) -> None:
    cases = [
        dict(source_ctrl=_SD_SOURCE_CTRL, self_relative_length=0),
        dict(source_ctrl=_SD_SOURCE_CTRL, self_relative_length=MAX_SD_BYTES_FOR_TEST + 1),
        dict(
            source_ctrl=_SD_ABSOLUTE_CTRL,
            sizing_err=ERROR_INSUFFICIENT_BUFFER_CODE,
            sizing_size=0,
        ),
        dict(
            source_ctrl=_SD_ABSOLUTE_CTRL,
            sizing_err=ERROR_INSUFFICIENT_BUFFER_CODE,
            sizing_size=MAX_SD_BYTES_FOR_TEST + 1,
        ),
    ]
    for kwargs in cases:
        fake = _FakeAdvApi32(
            source_bytes=b"\x01\x00\x04\x80" + b"\xAA" * 32,
            **kwargs,
        )
        with pytest.raises(Exception):
            runner(monkeypatch, fake)


@pytest.mark.parametrize("runner", _RUNNERS, ids=["security", "worker_probe"])
def test_f06_invalid_or_inconsistent_descriptor_rejected(monkeypatch, runner) -> None:
    # Case 1: IsValidSecurityDescriptor rejects the copied bytes.
    fake = _FakeAdvApi32(
        source_bytes=b"\x01\x00\x04\x80" + b"\xAA" * 32,
        source_ctrl=_SD_SOURCE_CTRL,
        is_valid_sd=False,
    )
    with pytest.raises(Exception):
        runner(monkeypatch, fake)
    # Case 2: conversion claims it wrote more bytes than the buffer holds.
    fake = _FakeAdvApi32(
        source_bytes=b"\x01\x00\x04\x00" + b"\xBB" * 32,
        source_ctrl=_SD_ABSOLUTE_CTRL,
        sizing_size=64,
        converted_bytes=b"\x01" + b"\xCC" * 63,
        convert_written_back=10_000,
    )
    with pytest.raises(Exception):
        runner(monkeypatch, fake)
    # Case 3: copied bytes lose self-relative or DACL-present flags.
    for bad_copy_control in (SE_DACL_PRESENT_BIT, SE_SELF_RELATIVE_BIT, 0x0000):
        fake = _FakeAdvApi32(
            source_bytes=b"\x01\x00\x04\x80" + b"\xAA" * 32,
            source_ctrl=_SD_SOURCE_CTRL,
            copy_control=bad_copy_control,
        )
        with pytest.raises(Exception):
            runner(monkeypatch, fake)
    # Case 4: copied bytes carry a null or absent DACL.
    for kwargs in (dict(copy_dacl_present=False), dict(copy_dacl_null=True)):
        fake = _FakeAdvApi32(
            source_bytes=b"\x01\x00\x04\x80" + b"\xAA" * 32,
            source_ctrl=_SD_SOURCE_CTRL,
            **kwargs,
        )
        with pytest.raises(Exception):
            runner(monkeypatch, fake)
    # Case 5: conversion call fails with an OS error.
    fake = _FakeAdvApi32(
        source_bytes=b"\x01\x00\x04\x00" + b"\xBB" * 32,
        source_ctrl=_SD_ABSOLUTE_CTRL,
        sizing_size=64,
        convert_ok=False,
        convert_err=ERROR_BAD_DESCRIPTOR_FORMAT_CODE,
    )
    with pytest.raises(Exception) as exc_info:
        runner(monkeypatch, fake)
    if runner is _run_security_helper:
        assert exc_info.value.code == "self_relative_sd_failed"
        assert ERROR_BAD_DESCRIPTOR_FORMAT_CODE in exc_info.value.winerrors
    else:
        import term1_ai_worker.windows_stage_worker_probe as wsp

        assert isinstance(exc_info.value, wsp._WorkerStageFailure)
        assert exc_info.value.code == "worker_make_self_relative_failed"
        assert ERROR_BAD_DESCRIPTOR_FORMAT_CODE in exc_info.value.winerrors


def test_f06_inspect_handle_security_descriptor_end_to_end_fake(monkeypatch) -> None:
    """Full custodian SD inspection path with a scripted Win32 boundary."""
    import term1_ai_worker.windows_stage_security as wss

    src_bytes = b"\x01\x00\x04\x80" + b"\xAA" * 32
    fake = _FakeAdvApi32(source_bytes=src_bytes, source_ctrl=_SD_SOURCE_CTRL)
    _fake_advapi_with_error(monkeypatch, fake)

    # Real backing ACL buffer: inspect_handle_security_descriptor reads 8 header
    # bytes from the DACL pointer and must find acl_size >= 8.
    acl_backing = ctypes.create_string_buffer(struct.pack("<BBHHH", 2, 0, 16, 0, 0), 16)
    sid_backing = ctypes.create_string_buffer(b"\x01\x04\x00\x00", 4)

    def fake_get_security_info(h, obj_type, sec_info, o_ptr, g_ptr, d_ptr, s_ptr, sd_ptr):
        o_ptr._obj.value = ctypes.addressof(sid_backing)
        g_ptr._obj.value = ctypes.addressof(sid_backing)
        d_ptr._obj.value = ctypes.addressof(acl_backing)
        sd_ptr._obj.value = int(fake.sd_ptr.value)
        return 0

    fake.GetSecurityInfo = fake_get_security_info
    api_bundle = {
        "kernel32": type("Kernel32", (), {"LocalFree": staticmethod(lambda p: None)})(),
        "advapi32": fake,
        "wintypes": _wintypes_module(),
        "GENERIC_MAPPING": wss._win32()["GENERIC_MAPPING"] if False else _generic_mapping_cls(),
    }
    monkeypatch.setattr(wss, "_win32", lambda: api_bundle)
    monkeypatch.setattr(
        wss, "_sid_ptr_to_string", lambda advapi32, sid_ptr: CUSTODIAN_SID
    )
    monkeypatch.setattr(wss, "parse_windows_acl_bytes", lambda raw: ())

    snapshot = wss.inspect_handle_security_descriptor(123)
    assert snapshot.dacl_present is True
    assert snapshot.dacl_protected is True
    assert snapshot.dacl_is_null is False
    assert snapshot.self_relative_sd == src_bytes
    assert "MakeSelfRelativeSD_size" not in fake.calls


def test_f06_accesscheck_receives_copied_bytes_not_sd_pointer(
    monkeypatch,
) -> None:
    """AccessCheck must consume Python-owned bytes, not the GetSecurityInfo pointer."""
    import term1_ai_worker.windows_stage_security as wss

    src_bytes = b"\x01\x00\x04\x80" + b"\xAA" * 32
    fake = _FakeAdvApi32(source_bytes=src_bytes, source_ctrl=_SD_SOURCE_CTRL)
    _fake_advapi_with_error(monkeypatch, fake)

    seen_pointers: list[int] = []

    def fake_access_check(sd_buf, imp_token, desired, mapping_ref, priv_buf, priv_len_ref, granted_ref, status_ref):
        seen_pointers.append(ctypes.addressof(sd_buf) if hasattr(sd_buf, "_b_base_") else int(sd_buf))
        if desired == wss.MAXIMUM_ALLOWED_ACCESS:
            granted_ref._obj.value = WORKER_ALLOWED_FILE_MASK
            status_ref._obj.value = 1
        else:
            # Worker must NOT be granted any forbidden right bit.
            granted_ref._obj.value = 0
            status_ref._obj.value = 0
        return 1

    def fake_duplicate_token(primary, level, imp_ref):
        imp_ref._obj.value = primary + 1000
        return 1

    def fake_map_generic_mask(des_ref, mapping_ref):
        return None

    fake.DuplicateToken = fake_duplicate_token
    fake.AccessCheck = fake_access_check
    fake.MapGenericMask = fake_map_generic_mask

    api_bundle = {
        "kernel32": type("Kernel32", (), {
            "LocalFree": staticmethod(lambda p: None),
            "CloseHandle": staticmethod(lambda h: 1),
        })(),
        "advapi32": fake,
        "wintypes": _wintypes_module(),
        "GENERIC_MAPPING": _generic_mapping_cls(),
    }
    monkeypatch.setattr(wss, "_win32", lambda: api_bundle)
    monkeypatch.setattr(
        wss, "evaluate_effective_worker_mask", lambda mask, is_directory: type("D", (), {"ok": True, "detail": ""})()
    )

    result = wss.check_effective_access_with_token(
        src_bytes, 4242, is_directory=False
    )
    assert result.ok is True
    assert result.granted_mask == WORKER_ALLOWED_FILE_MASK
    assert len(result.denied_rights_verified) == 8
    assert seen_pointers, "AccessCheck was never called"
    assert int(fake.sd_ptr.value) not in seen_pointers


@pytest.mark.parametrize(
    "output_ok",
    [True, False],
    ids=["valid_group", "null_or_invalid_group"],
)
def test_f06_group_sid_validation_fails_closed(output_ok: bool) -> None:
    import term1_ai_worker.windows_stage_worker_probe as wsp

    class _FakeSidApi:
        def IsValidSid(self, sid):
            return 1 if output_ok else 0

    class _Ptr:
        value = 0x0000CAFE if output_ok else 0

    if output_ok:
        wsp._validate_sd_group_sid(_FakeSidApi(), _Ptr())
    else:
        with pytest.raises(wsp._WorkerStageFailure) as exc_info:
            wsp._validate_sd_group_sid(_FakeSidApi(), _Ptr())
        assert exc_info.value.code == "invalid_psid"
        assert exc_info.value.stage == "effective_access_verification"


def test_f06_group_sid_invalid_pointer_fails_closed() -> None:
    import term1_ai_worker.windows_stage_worker_probe as wsp

    class _FakeSidApi:
        def IsValidSid(self, sid):
            return 0  # not a valid SID

    class _Ptr:
        value = 0x0000CAFE

    with pytest.raises(wsp._WorkerStageFailure):
        wsp._validate_sd_group_sid(_FakeSidApi(), _Ptr())


@native_win
def test_native_windows_f06_self_relative_sd_helpers_roundtrip(tmp_path: Path) -> None:
    """Real Win32 SD APIs: GetSecurityInfo -> format-aware copy -> LocalFree -> AccessCheck."""
    import ctypes.wintypes

    import term1_ai_worker.windows_stage_security as wss
    import term1_ai_worker.windows_stage_worker_probe as wsp

    tok = wss.inspect_current_process_token()
    vol = wss.verify_ntfs_volume_and_ancestors(tmp_path)
    stage = tmp_path / "f06_native_stage"
    sddl = build_custodian_only_sddl(tok.user_sid, inherit_children=False)
    wss.create_fresh_protected_directory(stage, sddl)
    try:
        fpath = stage / "fixture.bin"
        wss.write_exclusive_protected_file(
            fpath,
            b"f06_native_synthetic_fixture",
            creation_sddl=sddl,
            sealed_sddl=sddl,
            expected_volume_serial=vol,
        )
        h_file, _ = wss.open_pinned_readonly_handle(
            fpath, is_directory=False, expected_volume_serial=vol
        )
        api = wss._win32()
        kernel32 = api["kernel32"]
        advapi32 = api["advapi32"]
        wintypes = api["wintypes"]
        try:
            owner_ptr = ctypes.c_void_p()
            group_ptr = ctypes.c_void_p()
            dacl_ptr = ctypes.c_void_p()
            sd_ptr = ctypes.c_void_p()
            rc = int(
                advapi32.GetSecurityInfo(
                    h_file,
                    wss.SE_FILE_OBJECT,
                    wss.OWNER_SECURITY_INFORMATION
                    | wss.GROUP_SECURITY_INFORMATION
                    | wss.DACL_SECURITY_INFORMATION,
                    ctypes.byref(owner_ptr),
                    ctypes.byref(group_ptr),
                    ctypes.byref(dacl_ptr),
                    None,
                    ctypes.byref(sd_ptr),
                )
            )
            assert rc == 0 and sd_ptr.value
            assert owner_ptr.value and group_ptr.value and dacl_ptr.value
            ctrl = wintypes.WORD(0)
            rev = wintypes.DWORD(0)
            assert advapi32.GetSecurityDescriptorControl(
                sd_ptr, ctypes.byref(ctrl), ctypes.byref(rev)
            )
            ctrl_int = int(ctrl.value)
            # GetSecurityInfo returns self-relative descriptors (documented); both
            # duplicated helpers must copy those bytes without calling MakeSelfRelativeSD.
            assert (ctrl_int & wss.SE_SELF_RELATIVE) != 0
            raw_security = wss._self_relative_sd_bytes(advapi32, wintypes, sd_ptr, ctrl_int)
            raw_probe = wsp._self_relative_sd_bytes(advapi32, wintypes, sd_ptr, ctrl_int)
            assert raw_security == raw_probe
            assert 0 < len(raw_security) == int(
                advapi32.GetSecurityDescriptorLength(sd_ptr)
            )
            # Root-cause confirmation (F06): MakeSelfRelativeSD on a self-relative
            # descriptor fails with ERROR_BAD_DESCRIPTOR_FORMAT (1361), which is the
            # exact winerror the native worker reported before this correction.
            sr_probe = wintypes.DWORD(0)
            if not advapi32.MakeSelfRelativeSD(sd_ptr, None, ctypes.byref(sr_probe)):
                assert int(kernel32.GetLastError()) == 1361
            else:  # pragma: no cover - defensive; documents an OS behavior change
                raise AssertionError("MakeSelfRelativeSD unexpectedly succeeded on self-relative SD")
        finally:
            kernel32.LocalFree(sd_ptr)
            wss.close_win32_handle(h_file)

        # The copied bytes must remain fully valid after the source SD is freed.
        buf = ctypes.create_string_buffer(raw_security, len(raw_security))
        assert advapi32.IsValidSecurityDescriptor(buf)
        ctrl2 = wintypes.WORD(0)
        rev2 = wintypes.DWORD(0)
        assert advapi32.GetSecurityDescriptorControl(
            buf, ctypes.byref(ctrl2), ctypes.byref(rev2)
        )
        assert (int(ctrl2.value) & wss.SE_SELF_RELATIVE) != 0
        dacl_present = wintypes.BOOL(0)
        dacl_copy = ctypes.c_void_p()
        dacl_defaulted = wintypes.BOOL(0)
        assert advapi32.GetSecurityDescriptorDacl(
            buf,
            ctypes.byref(dacl_present),
            ctypes.byref(dacl_copy),
            ctypes.byref(dacl_defaulted),
        )
        assert dacl_present.value and dacl_copy.value

        advapi32.OpenProcessToken.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        advapi32.OpenProcessToken.restype = wintypes.BOOL
        advapi32.AccessCheck.argtypes = [
            ctypes.c_void_p,
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(api["GENERIC_MAPPING"]),
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.BOOL),
        ]
        advapi32.AccessCheck.restype = wintypes.BOOL
        # Real kernel AccessCheck consumes the copied bytes with a real
        # identification-level duplicate of the current process token. The worker
        # least-privilege policy itself is exercised by the two-account workflow,
        # not by this test.
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        TOKEN_QUERY = 0x0008
        TOKEN_DUPLICATE = 0x0002
        SECURITY_IDENTIFICATION = 1
        h_token = wintypes.HANDLE()
        assert advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(),
            TOKEN_QUERY | TOKEN_DUPLICATE,
            ctypes.byref(h_token),
        )
        imp = wintypes.HANDLE()
        mapping = api["GENERIC_MAPPING"](
            GenericRead=WORKER_ALLOWED_FILE_MASK,
            GenericWrite=0x00120116,
            GenericExecute=0x001200A0,
            GenericAll=0x001F01FF,
        )
        try:
            assert advapi32.DuplicateToken(
                h_token, SECURITY_IDENTIFICATION, ctypes.byref(imp)
            )
            priv_buf = ctypes.create_string_buffer(256)
            priv_len = wintypes.DWORD(256)
            granted = wintypes.DWORD(0)
            status = wintypes.BOOL(0)
            sd_buf = ctypes.create_string_buffer(raw_security, len(raw_security))
            assert advapi32.AccessCheck(
                sd_buf,
                imp,
                0x02000000,  # MAXIMUM_ALLOWED
                ctypes.byref(mapping),
                priv_buf,
                ctypes.byref(priv_len),
                ctypes.byref(granted),
                ctypes.byref(status),
            )
            assert status.value == 1
            assert granted.value != 0
        finally:
            if imp:
                kernel32.CloseHandle(imp)
            kernel32.CloseHandle(h_token)
    finally:
        ok, errs = safe_remove_disposable_tree(stage, custodian_sid=tok.user_sid)
        assert ok and not errs and not stage.exists()
