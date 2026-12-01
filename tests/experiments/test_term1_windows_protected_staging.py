"""Tests for A1.1-R2 Windows two-account NTFS protected-staging lifecycle.

Cross-platform policy, parser, sanitizer, junction-safe cleanup, CLI credential
hygiene, and synthetic bundle integration tests execute on both Linux and
Windows. Native Win32 kernel handle, security-descriptor, AccessCheck, junction,
and sharing-violation tests execute on native Windows (``os.name == 'nt'``) and
skip explicitly as ``NOT_RUN`` in the Linux sandbox.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any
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
    MARKER_PROVENANCE_STATUS,
    VERTICAL_SYNTHETIC_FIXTURES,
    _build_fabricated_synthetic_accepted_bundle,
    execute_protected_stage_session,
    main as staging_cli_main,
    run_all_protected_staging_verifications,
    run_integrated_synthetic_bundle_staging_workflow,
    verify_expected_pass_report,
)
from term1_ai_worker.windows_stage_security import (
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
    MEDIUM_INTEGRITY_RID,
    ProtectedStagingError,
    TokenIdentitySnapshot,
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
    safe_remove_disposable_tree,
    split_windows_account_spec,
)
from term1_ai_worker.windows_stage_worker_probe import (
    REQUIRED_DENIAL_PROBES,
    WORKER_PROBE_SCHEMA_VERSION,
    WorkerProbeValidationError,
    main as worker_probe_main,
    validate_worker_probe_report,
)

CUSTODIAN_SID = "S-1-5-21-100000001-200000002-300000003-1001"
WORKER_SID = "S-1-5-21-100000001-200000002-300000003-1002"
OTHER_SID = "S-1-5-21-100000001-200000002-300000003-1999"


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


def _make_valid_worker_probe_doc(run_nonce: str = "ab" * 24, file_count: int = 3) -> dict:
    return {
        "schema_version": WORKER_PROBE_SCHEMA_VERSION,
        "run_nonce": run_nonce,
        "status": "PASS",
        "worker_pid": 42424,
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
        "prohibited_mutations": {
            name: (
                {
                    "denied": True,
                    "reparse_detected_on_external_junction": True,
                    "winerrors": [5],
                }
                if name == "deny_junction_or_reparse_substitution"
                else {"denied": True, "winerrors": [5]}
            )
            for name in REQUIRED_DENIAL_PROBES
        },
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

    # Identical SID refused
    same_sid = _make_token(sid=CUSTODIAN_SID, account="LABHOST\\different-label")
    res = evaluate_custodian_and_worker_tokens(custodian, same_sid)
    assert not res.ok and res.code == "identical_custodian_and_worker_sid"

    # Reserved C2 accounts refused on either side
    for bad_acct in ("LABHOST\\cai-ocr", "LABHOST\\cai-backend"):
        bad_w = _make_token(sid=WORKER_SID, account=bad_acct)
        assert evaluate_custodian_and_worker_tokens(custodian, bad_w).code == "reserved_c2_account_prohibited"
        bad_c = _make_token(sid=CUSTODIAN_SID, account=bad_acct)
        assert evaluate_custodian_and_worker_tokens(bad_c, worker).code == "reserved_c2_account_prohibited"

    # Admin group / elevated / high integrity / SYSTEM refused on worker
    assert (
        evaluate_custodian_and_worker_tokens(
            custodian, _make_token(enabled_groups=(SID_BUILTIN_ADMINS,))
        ).code
        == "worker_is_administrator"
    )
    assert (
        evaluate_custodian_and_worker_tokens(
            custodian, _make_token(is_elevated=True)
        ).code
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

    # Valid custodian-only pre-seal SD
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
    # Worker present during pre-seal -> refused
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
    # Valid sealed directory & file SD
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
    sealed_file_sd = _make_sealed_sd(include_worker=True, is_directory=False)
    assert (
        evaluate_stage_handle_dacl_policy(
            sealed_file_sd,
            custodian_sid=CUSTODIAN_SID,
            worker_sid=WORKER_SID,
            is_directory=False,
            allow_worker_read=True,
        ).ok
        is True
    )

    # Unprotected inheritance, NULL DACL, worker owner, and broad SID all refused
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


@pytest.mark.parametrize("probe_name", REQUIRED_DENIAL_PROBES)
def test_worker_probe_report_validator_requires_all_15_denials(probe_name: str) -> None:
    nonce = "cd" * 24
    valid = _make_valid_worker_probe_doc(nonce)
    raw_valid = json.dumps(valid).encode("utf-8")
    parsed = validate_worker_probe_report(
        raw_valid,
        expected_nonce=nonce,
        custodian_pid=1111,
        custodian_sid=CUSTODIAN_SID,
        expected_worker_sid=WORKER_SID,
        expected_file_count=3,
    )
    assert parsed["status"] == "PASS"

    broken = copy.deepcopy(valid)
    broken["prohibited_mutations"][probe_name]["denied"] = False
    with pytest.raises(WorkerProbeValidationError, match="prohibited_mutation_not_denied"):
        validate_worker_probe_report(
            json.dumps(broken).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
        )


def test_worker_probe_report_rejects_nonce_pid_duplicate_key_and_reparse_miss() -> None:
    nonce = "ef" * 24
    valid = _make_valid_worker_probe_doc(nonce)

    with pytest.raises(WorkerProbeValidationError, match="probe_nonce_mismatch"):
        validate_worker_probe_report(
            json.dumps(valid).encode("utf-8"),
            expected_nonce="00" * 24,
            custodian_pid=1111,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
        )

    with pytest.raises(WorkerProbeValidationError, match="invalid_worker_pid"):
        validate_worker_probe_report(
            json.dumps(valid).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=42424,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
        )

    no_junc = copy.deepcopy(valid)
    no_junc["prohibited_mutations"]["deny_junction_or_reparse_substitution"][
        "reparse_detected_on_external_junction"
    ] = False
    with pytest.raises(WorkerProbeValidationError, match="junction_reparse_detection_missing"):
        validate_worker_probe_report(
            json.dumps(no_junc).encode("utf-8"),
            expected_nonce=nonce,
            custodian_pid=1111,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
        )

    dup_raw = b'{"schema_version":"x","schema_version":"y"}'
    with pytest.raises(WorkerProbeValidationError, match="duplicate_json_key"):
        validate_worker_probe_report(
            dup_raw,
            expected_nonce=nonce,
            custodian_pid=1111,
            custodian_sid=CUSTODIAN_SID,
            expected_worker_sid=WORKER_SID,
            expected_file_count=3,
        )


def test_report_sanitizer_and_expected_pass_verifier() -> None:
    clean_wf = {
        "status": "PASS",
        "identity_separation": {
            "custodian_and_worker_distinct_sids": True,
            "custodian_and_worker_distinct_pids": True,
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
            "permitted_files_read_count": 3,
            "permitted_files_sha256_verified": True,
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
            "pinned_handles_opened": 7,
            "open_handles_remaining": 0,
            "worker_job_bound": True,
            "run_root_removed_verified": True,
            "cleanup_ok": True,
        },
    }
    bundle_wf = {
        **copy.deepcopy(clean_wf),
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
    full_report = {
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
            "vertical_synthetic_staging": clean_wf,
            "integrated_synthetic_bundle_staging": bundle_wf,
        },
        "adversarial_checks": [
            {"name": f"check_{i}", "status": "PASS", "refusal_code": "expected"}
            for i in range(8)
        ],
        "summary": {"total_checks": 10, "passed_checks": 10, "failed_checks": 0},
    }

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

    leaked_handle = copy.deepcopy(full_report)
    leaked_handle["workflows"]["vertical_synthetic_staging"]["resource_and_cleanup"][
        "open_handles_remaining"
    ] = 1
    with pytest.raises(ProtectedStagingError, match="workflow_invariant_failed"):
        verify_expected_pass_report(leaked_handle, mode="all")


def test_safe_remove_disposable_tree_never_follows_symlink_to_external_target(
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

    link_to_external = run_root / "stage" / "symlink_escape"
    try:
        link_to_external.symlink_to(external_dir, target_is_directory=True)
    except OSError:
        if os.name == "nt":
            pytest.skip("Windows account lacks symlink creation privilege")
        raise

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

    # Historical admission and operational deserialization gates remain CLOSED.
    with pytest.raises(Refusal) as exc_prod:
        _producer_evidence(None)
    assert exc_prod.value.code == "producer_compatibility_unproven"

    with pytest.raises(Refusal) as exc_cust:
        _require_deserialization_custody()
    assert exc_cust.value.code == "deserialization_custody_unproven"


def test_workspace_inside_repo_is_refused() -> None:
    from term1_ai_worker.windows_protected_staging import (
        REPO_ROOT,
        _assert_workspace_outside_repo,
    )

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

    # 1. Clean end-to-end session succeeds and closes every handle & removes run_root.
    def clean_launcher(
        py_exe: Path, probe_script: Path, spec_file: Path, report_file: Path
    ) -> wps.WorkerExecutionResult:
        spec = json.loads(spec_file.read_text("utf-8"))
        doc = _make_valid_worker_probe_doc(
            spec["run_nonce"], file_count=len(spec["expected_files"])
        )
        raw = json.dumps(doc).encode("utf-8")
        report_file.write_bytes(raw)
        return wps.WorkerExecutionResult(
            exit_code=0, worker_pid=42424, job_bound=True, raw_report_bytes=raw
        )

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
    assert res["resource_and_cleanup"]["run_root_removed_verified"] is True
    assert open_handles == {}
    assert_sanitized_report(res, forbidden_literals=["custodian-owner", "cai-a1-stage-worker"])

    # 2. Simulated post-worker byte mutation is caught and cleaned up safely.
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

    # 3. Simulated post-worker DACL drift is caught and cleaned up safely.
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

    # 4. Integrated 8-file synthetic bundle workflow runs WindowsBundleCapture +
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


# --------------------------------------------------------------------------- #
# Native Windows NTFS Kernel Tests (NOT_RUN in Arena Linux Sandbox)
# --------------------------------------------------------------------------- #

native_win = pytest.mark.skipif(
    os.name != "nt",
    reason="NOT_RUN: native Windows NTFS handles, security descriptors, and AccessCheck required",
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
def test_native_windows_preexisting_handle_hardlink_junction_and_cleanup_reseal(
    tmp_path: Path,
) -> None:
    from term1_ai_worker.windows_stage_security import (
        FILE_SHARE_DELETE,
        FILE_SHARE_READ,
        FILE_SHARE_WRITE,
        GENERIC_WRITE_ACCESS,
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
        # 1. Pre-existing writer handle refused at pin time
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

        # 2. Hardlink alias (link_count == 2) refused at pin time
        alias = box / "alias.bin"
        os.link(f1, alias)
        with pytest.raises(ProtectedStagingError, match="link_count=2"):
            open_pinned_readonly_handle(f1, is_directory=False, expected_volume_serial=vol)
        alias.unlink()

        # 3. NTFS mount-point junction refused and junction-safe cleanup preserves target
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

        # 4. Cleanup fault reseals surviving file to custodian-only and returns False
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
