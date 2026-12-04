"""D3 — bounded educational scientific adapter candidate: focused tests.

Evidence classes (kept distinct, per the standing rules):

* FABRICATED-TEST-MATERIAL — every identity digest, token, calibration value,
  SHAP attribution, LIME weight, fold statistic and application binding in the
  fixtures below is fabricated synthetic test material on disposable state.
  Nothing here touches the owner's bundle, any owner key or any real patient
  data, and no test runs inference.
* ORACLE — the ONLY real-world numbers in this module are the sanitized owner
  observation values Central verified and restated in the D3 directive §1
  (raw/calibrated scores, calibrated log-odds, SHAP discrepancy, LIME status
  and R2 values, determinism, fold count, criterion count). They appear HERE,
  in the test module, strictly as a comparison oracle: the adapter module
  itself must contain none of them (test_never_hardcodes_observation proves
  it), and no observed prediction is ever used as an application response.
* MECHANISM — the scientific enforcement under test is the EXISTING operational
  validator (proposed_response.validate_synthetic_response) and the EXISTING
  request validator; the adapter adds mapping and binding checks only.

Governance: FULL_OPERATIONAL_A2=NOT_ACCEPTED; the adapter output is not
operational evidence; persistence still requires the separately authorized A3
path; LIVE_ACTIVATION=NOT_AUTHORIZED; MERGE=HOLD.
"""
from __future__ import annotations

import hashlib
import math
import uuid
from pathlib import Path

import pytest

from backend.app.term1 import constants as t1_constants
from backend.app.term1_c2 import proposed_response as contract
from backend.app.term1_c2 import lime_evidence as lime_policy
from backend.app.term1_c2.worker import PANEL_HASH, validate_request
from term1_ai_worker import d3_scientific_adapter as adapter
from term1_ai_worker import d3_execution_binding as binding_mod
from ai import diagnostic_inference as diag
from ai import diagnostic_scope as scope_mod

ROOT = Path(__file__).resolve().parents[2]

# --------------------------------------------------------------------------- #
# ORACLE — sanitized owner observation values, Central-verified (D3 directive §1).
# Comparison oracle ONLY. Not application data. Never embedded in the adapter.
# --------------------------------------------------------------------------- #
ORACLE_RAW_SCORE = 0.2272918369710833
ORACLE_CAL_SCORE = 0.2378920668167186
ORACLE_CAL_LOG_ODDS = -1.1642711202146692
ORACLE_SHAP_DISCREPANCY = 0.0
ORACLE_LIME_STATUS = "ACCEPTABLE_LOCAL_APPROXIMATION"
ORACLE_LIME_WEIGHTED_R2 = 0.9996994855193992
ORACLE_LIME_HOLDOUT_R2 = 0.9993416793030762
ORACLE_DETERMINISTIC = True
ORACLE_FOLD_COUNT = 5
ORACLE_LIME_CRITERIA_PASSED = 13
ORACLE_FEATURE_COUNT = 5

# --------------------------------------------------------------------------- #
# Fabricated fixture material (deterministic, labeled).
# --------------------------------------------------------------------------- #

def _fabricated_digest(label: str) -> str:
    return hashlib.sha256(f"fabricated-d3-fixture:{label}".encode()).hexdigest()

# Contract identity constant of the approved artifact (published pins, not
# secret, not an observation): the caller-attested independently authenticated
# identity of the D2 execution equals these pins by definition of the route.
def _identity_pins() -> dict:
    return dict(contract.IDENTITY)

def _trusted_siblings() -> dict:
    # File-name keyed, exactly the SIBLINGS key shape both the adapter and the
    # existing validator require; the validator's stored mapping renames to the
    # six column names itself.
    return {file_name: _fabricated_digest(file_name) for file_name in contract.SIBLINGS}

def _raw_log_odds() -> float:
    # DERIVED, not observed: the contract identity sigmoid(raw_log)==raw.
    return math.log(ORACLE_RAW_SCORE / (1.0 - ORACLE_RAW_SCORE))

def _shap_fixture() -> dict:
    base = -1.2
    target = ORACLE_CAL_LOG_ODDS
    first_four = [0.05, -0.02, 0.08, 0.01]
    # Partial sum in the validator's own FIELDS accumulation order.
    partial = 0.0
    for value in first_four:
        partial += value
    last = (target - base) - partial
    attributions = {
        "age": first_four[0], "sex": first_four[1], "cp": first_four[2],
        "trestbps": first_four[3], "restecg": last,
    }
    return {"base": base, "target": target, "attributions": attributions,
            "partial": partial, "last": last}

def _lime_numbers() -> dict:
    model = ORACLE_CAL_LOG_ODDS
    surrogate = model + 0.01
    error = abs(model - surrogate)
    sd = 0.1
    return {
        "model": model, "surrogate": surrogate, "error": error,
        "relative": error / max(1, abs(model)), "sd": sd, "sigma": error / sd,
    }

def _calibration_fixture() -> dict:
    slope = 0.99
    intercept = ORACLE_CAL_LOG_ODDS - slope * _raw_log_odds()
    return {
        "intercept": intercept, "slope": slope,
        "input_link": "exact_raw_log_odds",
        "fit_scope": "FULL_DEVELOPMENT_OOF_FINAL",
        "development_prevalence": 0.31,
    }

def _request() -> dict:
    return {
        "assessment_id": str(uuid.uuid4()),
        "attempt_id": str(uuid.uuid4()),
        "snapshot_id": str(uuid.uuid4()),
        "schema_version": "term1.c2.result/v1",
        "generation": 1,
        "fence_token": _fabricated_digest("fence"),
        "worker_id": "educational_adapter",
        "snapshot_sha256": _fabricated_digest("snapshot"),
        "panel_id": "da_a2_resting_v1",
        "panel_version": "1.0.0",
        "panel_contract_sha256": PANEL_HASH,
        "source_contract_version": "term1.c2.intake/v1",
        "source_kind": "synthetic_demo_patient_manual",
        "lime_seed": 20261026,
        "inputs": {"age": 63, "sex": 1, "cp": 2, "trestbps": 145, "restecg": 1},
        "units": {"age": "years", "trestbps": "mmHg"},
        "missing_reasons": {},
    }

def _scores_block() -> dict:
    return {
        "raw_model_score": ORACLE_RAW_SCORE,
        "raw_model_log_odds": _raw_log_odds(),
        "calibrated_research_score": ORACLE_CAL_SCORE,
        "calibrated_log_odds": ORACLE_CAL_LOG_ODDS,
        "recomputed_calibrated_log_odds": ORACLE_CAL_LOG_ODDS,
        "exploratory_threshold": 0.5,
        "exploratory_above_threshold_flag": False,
        "score_interpretation": "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
        "deterministic_on_repeat": ORACLE_DETERMINISTIC,
        "passed": True,
    }

def _shap_block() -> dict:
    fx = _shap_fixture()
    values = fx["attributions"]
    return {
        "method": "linear_shap_interventional",
        "explained_quantity": "calibrated_log_odds",
        "scale": "calibrated_log_odds",
        "additive_on_calibrated_probability": False,
        "base_value": fx["base"],
        "sum_of_attributions": fx["partial"] + fx["last"],
        "target_prediction_on_scale": fx["target"],
        "max_abs_discrepancy": ORACLE_SHAP_DISCREPANCY,
        "linked_probability_value": ORACLE_CAL_SCORE,
        "sum_check_passed": True,
        "attributions": [
            {"feature_name": name, "shap_value": values[name]}
            for name in contract.FIELDS
        ],
        "passed": True,
    }

def _lime_quality_block() -> dict:
    criteria = [
        {"name": f"criterion_{i}", "dimension": "fidelity", "observed": 1,
         "threshold": 0, "comparison": "<=", "outcome": "PASSED", "unit": "",
         "rationale": "fabricated fixture criterion"}
        for i in range(ORACLE_LIME_CRITERIA_PASSED)
    ]
    return {
        "schema_version": "fabricated-quality-block",
        "status": ORACLE_LIME_STATUS,
        "is_reliable_for_interpretation": True,
        "is_diagnostic_only": True,
        "criteria": criteria,
        "failed_criteria": [],
        "unassessed_criteria": [],
        "warnings": [],
        "stability_seeds": list(lime_policy.SEEDS),
        "stability_summary": {"top_k": 3, "seeds": list(lime_policy.SEEDS),
                              "min_pairwise_spearman": 0.8},
        "policy_sha256": lime_policy.POLICY_SHA256,
        "policy": {"fabricated": True},
    }

def _lime_block(status: str = ORACLE_LIME_STATUS) -> dict:
    n = _lime_numbers()
    certified = status == ORACLE_LIME_STATUS
    return {
        "requested": True,
        "status": status,
        "feature_weights_trusted": certified,
        "feature_weights": ({"age": 0.31, "sex": -0.12, "cp": 0.44,
                             "trestbps": 0.08, "restecg": -0.21}
                            if certified else None),
        "weights_suppression_reason": None if certified else "fabricated suppression",
        "explained_quantity": "calibrated_log_odds",
        "scale": "calibrated_log_odds",
        "config_sha256": _fabricated_digest("lime-config"),
        "seeds": list(lime_policy.SEEDS),
        "stability_assessment": "STABLE_ACROSS_SEEDS",
        "per_seed_fidelity_statuses": ["ACCEPTABLE"] * 3,
        "fidelity": {
            "local_fidelity_abs_error": n["error"],
            "local_fidelity_relative_error": n["relative"],
            "neighborhood_output_weighted_sd": n["sd"],
            "local_fidelity_error_in_neighborhood_sigma": n["sigma"],
            "weighted_rmse": 0.02,
            "unweighted_rmse": 0.03,
            "n_effective_samples": 200,
            "design_condition_number": 100000.0,
            "surrogate_intercept": 0.05,
            "surrogate_prediction_at_instance": n["surrogate"],
            "model_rows_scored": 500,
            "model_call_count": 1200,
            "weighted_r2": ORACLE_LIME_WEIGHTED_R2,
            "unweighted_r2": 0.9991,
            "holdout_weighted_r2": ORACLE_LIME_HOLDOUT_R2,
        },
        "stability_metrics": {
            "max_feature_weight_std": 0.01,
            "mean_feature_weight_std": 0.008,
            "max_abs_weight_deviation_from_reference_seed": 0.015,
            "min_pairwise_spearman": 0.8,
            "mean_pairwise_spearman": 0.85,
            "sign_agreement_fraction": 0.9,
            "top_k_overlap_fraction": 0.7,
            "max_local_prediction_abs_deviation": 0.02,
            "max_local_fidelity_relative_error": 0.01,
        },
        "comparability": {"comparable": True,
                          "explained_quantity": "calibrated_log_odds",
                          "scale": "calibrated_log_odds"},
        "quality": _lime_quality_block(),
        "passed": certified,
    }

def _uncertainty_block(missing: bool = False) -> dict:
    completeness = {
        "present_feature_count": 4 if missing else 5,
        "total_panel_features": 5,
        "stage_completeness_fraction": 0.8 if missing else 1.0,
        "missing_optional_features": (
            [{"field": "restecg", "reason": "not_measured"}] if missing else []),
    }
    return {
        "uncertainty_semantics": adapter.UNCERTAINTY_SEMANTICS,
        "validated_epistemic_uncertainty": False,
        "validated_patient_specific_interval": False,
        "action_threshold_validated": False,
        "fold_ensemble_count": ORACLE_FOLD_COUNT,
        "fold_model_families": ["l2_logistic_regression"] * ORACLE_FOLD_COUNT,
        "homogeneous_model_family": True,
        "each_fold_calibrated_by_own_training_fold_calibrator": True,
        "fold_raw_score_dispersion": {"min": 0.20, "max": 0.26,
                                      "mean": ORACLE_RAW_SCORE, "std": 0.014,
                                      "iqr": 0.04, "range": 0.26 - 0.20},
        "fold_calibrated_score_dispersion": {
            "min": 0.21, "max": 0.27,
            "mean": ORACLE_CAL_SCORE, "std": 0.015,
            "iqr": 0.045, "range": 0.27 - 0.21},
        "input_completeness": completeness,
    }

def _record(index: int, *, missing: bool = False) -> dict:
    limitations = list(diag.DIAGNOSTIC_LIMITATIONS)
    if missing:
        limitations = limitations + [
            "1 optional stage field(s) (restecg (not_measured)) were absent "
            "and imputed from training-fold statistics."]
    return {
        "record_index": index,
        "synthetic_input_confirmed": True,
        "scores": _scores_block(),
        "shap": _shap_block(),
        "lime": _lime_block(),
        "uncertainty": _uncertainty_block(missing=missing),
        "limitations": limitations,
        "all_exact_checks_passed": not missing,
        "lime_weights_trusted": not missing,
    }

def _observation(*, extra_missing_record: bool = False, tamper: str | None = None) -> dict:
    registry = scope_mod.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[scope_mod.DIAGNOSTIC_SCOPE_ID]
    target = scope_mod.DIAGNOSTIC_TARGET_BUNDLE
    records = [_record(0)]
    if extra_missing_record:
        records.append(_record(1, missing=True))
    envelope = {
        "status": "OK",
        "command": "offline-diagnostics",
        "interface_version": diag.DIAGNOSTIC_INTERFACE_VERSION,
        "scope_id": scope_mod.DIAGNOSTIC_SCOPE_ID,
        "scope": {
            "scope_id": scope_mod.DIAGNOSTIC_SCOPE_ID,
            "governance_pr_number": registry["governance_pr_number"],
            "governance_baseline_commit_sha": registry["governance_baseline_commit_sha"],
            "approved_implementation_commit_sha": registry["approved_implementation_commit_sha"],
            "activation_merge_commit_sha": adapter.APPROVED_EXECUTION_COMMIT_SHA,
            "activation_registry_relative_path": "ai/diagnostic_scope.py",
            "expected_bundle_dir_name": registry["expected_bundle_dir_name"],
            "expected_manifest_sha256": registry["expected_manifest_sha256"],
            "expected_dataset_id": registry["expected_dataset_id"],
            "expected_panel_id": registry["expected_panel_id"],
            "expected_execution_profile": registry["expected_execution_profile"],
            "expected_model_family": registry["expected_model_family"],
            "expected_selected_c": registry["expected_selected_c"],
            "approved_operations": ["offline_synthetic_input_diagnostic_inference"],
        },
        "bundle": {
            "bundle_dir_name": registry["expected_bundle_dir_name"],
            "manifest_sha256": registry["expected_manifest_sha256"],
            "panel_contract_sha256": target["expected_panel_contract_sha256"],
            "panel_id": registry["expected_panel_id"],
            "ordered_feature_names": list(target["expected_ordered_feature_names"]),
            "selected_model_family": registry["expected_model_family"],
            "selected_c": registry["expected_selected_c"],
            "execution_profile": registry["expected_execution_profile"],
            "verified_artifact_hashes": {
                file_name: _trusted_siblings()[file_name]
                for file_name in contract.SIBLINGS
            },
            "producer_authenticated": True,
            "post_run_acceptance_verified": True,
            "quarantine_marker_absent": True,
        },
        "input": {
            "schema_version": diag.DIAGNOSTIC_INPUT_SCHEMA_VERSION,
            "records_are_synthetic": True,
            "contains_patient_data": False,
            "panel_id": registry["expected_panel_id"],
            "record_count": len(records),
        },
        "verification": {
            "checks_applied": ["explicit_local_operator_authorization",
                               "score_and_calibration_consistency"],
            "no_api_serving": True, "no_telemetry": True, "no_uploads": True,
            "no_bundle_writes": True, "no_retraining_or_tuning": True,
            "no_real_patient_inputs": True,
        },
        "records": records,
        "governance": {
            "serving_eligibility": "RESEARCH_ONLY",
            "approved_for_serving": False,
            "clinical_use_authorized": False,
            "gate_pt_p1": "PENDING",
            "gate_pt_p3": "CLOSED",
            "supervisor_signoff_claimed": False,
            "governance_document": scope_mod.DIAGNOSTIC_GOVERNANCE_DOCUMENT_RELATIVE_PATH,
        },
        "limitations": list(diag.DIAGNOSTIC_LIMITATIONS),
    }
    if tamper == "manifest":
        envelope["bundle"]["manifest_sha256"] = "f" * 64
    elif tamper == "activation":
        envelope["scope"]["activation_merge_commit_sha"] = "a" * 40
    elif tamper == "scope_id":
        envelope["scope"]["scope_id"] = "CAI-SCOPE-OTHER"
    elif tamper == "limitations":
        envelope["limitations"] = ["fabricated replacement"]
    elif tamper == "governance":
        envelope["governance"]["clinical_use_authorized"] = True
    elif tamper == "producer":
        envelope["bundle"]["producer_authenticated"] = False
    return envelope

def _execution_receipt(observation: dict, request: dict) -> dict:
    """SIMULATED future execution wrapper — FABRICATED test material.

    In the future operational educational path the execution process calls
    ``d3_execution_binding.build_execution_receipt`` in-process, immediately
    after the ratified runner returns, and persists the receipt WITH the
    envelope. Here the same pure builder is driven by the fabricated
    envelope + request so the fixture exercises the real chain logic.
    """
    return binding_mod.build_execution_receipt(
        observation=observation, record_index=0, dispatch_request=request)


def _binding(*, observation: dict | None = None, **overrides) -> dict:
    request = _request()
    obs = observation if observation is not None else _observation()
    binding = {
        "record_index": 0,
        "request": request,
        "identity_pins": _identity_pins(),
        "trusted_sibling_sha256s": _trusted_siblings(),
        "trusted_calibration": _calibration_fixture(),
        "lime_evidence": {
            "model_prediction_at_instance": _lime_numbers()["model"],
            "holdout_rows": 100,
            "top_k": 3,
            "num_perturbations": 500,
        },
        "attestations": {
            "shap_faithful_to_model_family": True,
            "shap_synthetic_placeholder": False,
        },
        "fold_ensemble_count": ORACLE_FOLD_COUNT,
        "execution_receipt": _execution_receipt(obs, request),
    }
    binding.update(overrides)
    return binding

def _admission(**overrides) -> dict:
    record = {
        "candidate_id": adapter.EDUCATIONAL_ADMISSION_CANDIDATE,
        "decision_id": adapter.OWNER_ACTIVATION_DECISION,
        # FABRICATED decision-record reference for the test only; the real one
        # is the owner's, and verifying a human decision is never this module's job.
        "decision_reference": "FABRICATED-OWNER-DECISION-REFERENCE",
        "ratified": True,
        "scope_id": scope_mod.DIAGNOSTIC_SCOPE_ID,
        "activation_commit_sha": adapter.APPROVED_EXECUTION_COMMIT_SHA,
        "permitted_use": adapter.PERMITTED_USE,
        "bundle_pins": {
            "bundle_dir_name": contract.IDENTITY["bundle_dir_name"],
            "manifest_sha256": contract.IDENTITY["manifest_sha256"],
            "source_sha256": contract.IDENTITY["source_sha256"],
        },
        "non_claims": list(adapter.REQUIRED_NON_CLAIMS),
        "evidence_class": adapter.EVIDENCE_CLASS,
    }
    record.update(overrides)
    return record

def _run(**kwargs):
    observation = kwargs.pop("observation", None)
    if observation is None:
        observation = _observation(
            **{k: v for k, v in kwargs.items()
               if k in ("extra_missing_record", "tamper")})
    admission = kwargs.pop("admission", _admission())
    # The default binding is built against the SAME observation being run, so
    # its execution receipt binds the exact envelope (explicit bindings win).
    binding = kwargs.pop("execution_binding", None) or _binding(observation=observation)
    return adapter.adapt_offline_observation(
        observation=observation, admission=admission, execution_binding=binding)

def _refusal_code(**kwargs) -> str:
    with pytest.raises(adapter.ScientificAdapterRefusal) as excinfo:
        _run(**kwargs)
    return excinfo.value.code

# --------------------------------------------------------------------------- #
# Fixture sanity (the fabricated material must itself be contract-consistent).
# --------------------------------------------------------------------------- #

def test_fixture_arithmetic_is_contract_consistent():
    fx = _shap_fixture()
    values = [fx["attributions"][name] for name in contract.FIELDS]
    actual = abs(fx["base"] + sum(values) - fx["target"])
    assert actual <= 1e-12  # the oracle discrepancy 0.0 stays validator-consistent
    assert abs(math.exp(fx["target"]) / (1 + math.exp(fx["target"]))
               - ORACLE_CAL_SCORE) <= 1e-9
    cal = _calibration_fixture()
    assert abs(cal["intercept"] + cal["slope"] * _raw_log_odds()
               - ORACLE_CAL_LOG_ODDS) <= 1e-9
    validate_request(contract.canonical(_request()))  # the fixture request is valid


# --------------------------------------------------------------------------- #
# Positive path + oracle comparison.
# --------------------------------------------------------------------------- #

def test_positive_path_maps_to_37_key_contract():
    report = _run()
    stored = report["scientific_response"]["stored_mapping"]
    assert frozenset(stored) == frozenset(t1_constants.RESULT_STORED_KEYS)
    assert len(t1_constants.RESULT_STORED_KEYS) == 37
    doc = report["scientific_response"]["wire_document"]
    assert frozenset(doc) == frozenset(contract.SUCCESS_KEYS)
    assert doc["status"] == "PENDING_REVIEW" and doc["reason_code"] is None
    assert report["candidate"] == adapter.D3_ADAPTER_CANDIDATE
    assert report["operational_effect"] == "NONE"
    assert report["record_selection"] == {"record_index": 0, "complete_input": True}


def test_oracle_values_pass_through_exactly():
    report = _run()
    stored = report["scientific_response"]["stored_mapping"]
    # Scores: exact pass-through of the Central-verified observation values.
    assert stored["raw_model_score"] == ORACLE_RAW_SCORE
    assert stored["calibrated_research_score"] == ORACLE_CAL_SCORE
    assert stored["calibrated_log_odds"] == ORACLE_CAL_LOG_ODDS
    # SHAP: the observed discrepancy 0.0 passes through untouched.
    assert stored["shap_json"]["max_abs_discrepancy"] == ORACLE_SHAP_DISCREPANCY
    assert stored["shap_json"]["scale"] == "calibrated_log_odds"
    assert stored["shap_json"]["explained_quantity"] == "calibrated_log_odds"
    assert set(stored["shap_json"]["attributions"]) == set(contract.FIELDS)
    # LIME: observed verdict + R2 values.
    assert stored["lime_status"] == "CERTIFIED"
    evidence = stored["lime_meta_json"]["evidence"]
    assert evidence["fidelity"]["weighted_r2"] == ORACLE_LIME_WEIGHTED_R2
    assert evidence["fidelity"]["holdout_weighted_r2"] == ORACLE_LIME_HOLDOUT_R2
    assert stored["lime_meta_json"]["quality_status"] == ORACLE_LIME_STATUS
    # Repeatability + fold count + feature count are enforced gates, not prose.
    assert report["record_selection"]["complete_input"] is True
    obs0 = _observation()["records"][0]
    assert obs0["uncertainty"]["fold_ensemble_count"] == ORACLE_FOLD_COUNT
    assert len(obs0["shap"]["attributions"]) == ORACLE_FEATURE_COUNT
    assert len(obs0["uncertainty"]["input_completeness"]
               ["missing_optional_features"]) == 0
    quality = _observation()["records"][0]["lime"]["quality"]
    assert len(quality["criteria"]) == ORACLE_LIME_CRITERIA_PASSED
    # Governance labels ride along, unchanged.
    assert stored["serving_eligibility"] == "RESEARCH_ONLY"
    assert stored["clinical_use_authorized"] is False


def test_digest_protocol_matches_persistence_contract():
    report = _run()
    stored = report["scientific_response"]["stored_mapping"]
    doc = report["scientific_response"]["wire_document"]
    digest = hashlib.sha256(contract.canonical(stored)).hexdigest()
    assert doc["result_sha256"] == digest == report["scientific_response"]["result_sha256"]


def test_existing_validator_is_the_enforcement():
    """The adapter's wire document passes the EXISTING operational validator
    unchanged, and the validator's own stored projection equals the adapter's.

    The SAME binding object is reused, so the request echoed in the wire doc
    matches the binding fed to the validator (a fresh _binding() would carry
    fresh random UUIDs and fail the identity echo by design)."""
    binding = _binding()
    report = _run(execution_binding=binding)
    doc = report["scientific_response"]["wire_document"]
    stored = contract.validate_synthetic_response(
        validate_request(contract.canonical(binding["request"])),
        contract.canonical(doc),
        trusted_sibling_sha256s=binding["trusted_sibling_sha256s"],
        trusted_calibration=binding["trusted_calibration"])
    assert stored == report["scientific_response"]["stored_mapping"]


# --------------------------------------------------------------------------- #
# Scientific consistency enforcement (via the existing validator).
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("mutation,expected", [
    # Tampering the calibrated log-odds breaks the adapter's own consistency
    # pre-check against the verified binding first (fail-closed, early).
    ("calibrated_log_odds", "lime_evidence_binding_inconsistent"),
    # Tampering the calibrated probability breaks the SHAP link inside the
    # EXISTING validator; tampering the raw score breaks the sigmoid identity
    # there too. Both surface as the validator refusal, never a silent fix.
    ("calibrated_research_score", "scientific_validator_refusal"),
    ("raw_model_score", "scientific_validator_refusal"),
])
def test_score_calibration_consistency_enforced(mutation, expected):
    observation = _observation()
    observation["records"][0]["scores"][mutation] += 1e-6
    # The receipt binds the exact envelope, so the fixture binding is rebuilt
    # against the (tampered) observation; the scientific enforcement under test
    # is then reached and must refuse.
    assert _refusal_code(observation=observation,
                         execution_binding=_binding(observation=observation)) == expected


def test_shap_scale_enforced():
    observation = _observation()
    observation["records"][0]["shap"]["scale"] = "raw_model_score"
    assert _refusal_code(observation=observation) == "shap_scale_mismatch"


def test_shap_additivity_enforced():
    observation = _observation()
    # Break additivity beyond the wire's 1e-9 while the reported discrepancy
    # stays at the oracle 0.0: the existing validator must refuse.
    observation["records"][0]["shap"]["attributions"][0]["shap_value"] += 2e-9
    assert _refusal_code(observation=observation,
                         execution_binding=_binding(observation=observation)) \
        == "scientific_validator_refusal"


def test_lime_untrusted_weights_never_published():
    observation = _observation()
    lime = observation["records"][0]["lime"]
    lime["feature_weights_trusted"] = False  # weights still present: inconsistent
    assert _refusal_code(observation=observation) == "lime_trust_inconsistent"


def test_lime_policy_cross_check():
    observation = _observation()
    observation["records"][0]["lime"]["quality"]["policy_sha256"] = "b" * 64
    assert _refusal_code(observation=observation) == "lime_policy_mismatch"


def test_lime_certified_thresholds_enforced():
    observation = _observation()
    observation["records"][0]["lime"]["fidelity"]["weighted_r2"] = 0.4
    assert _refusal_code(observation=observation,
                         execution_binding=_binding(observation=observation)) \
        == "scientific_validator_refusal"


def test_withheld_quality_path_requires_verified_evidence_and_never_publishes_weights():
    observation = _observation()
    lime = observation["records"][0]["lime"]
    lime["status"] = "LOW_LOCAL_FIDELITY"
    lime["feature_weights"] = None
    lime["feature_weights_trusted"] = False
    lime["passed"] = False
    # Without the binding evidence block: refusal.
    assert _refusal_code(observation=observation) == "lime_evidence_binding_missing"
    # With it: maps to the withheld wire state; weights stay unpublished.
    n = _lime_numbers()
    withheld_evidence = {
        "policy_version": lime_policy.POLICY_VERSION,
        "policy_sha256": lime_policy.POLICY_SHA256,
        "fidelity": {
            "model_prediction_at_instance": n["model"],
            "local_fidelity_abs_error": n["error"],
            "local_fidelity_relative_error": n["relative"],
            "neighborhood_output_weighted_sd": n["sd"],
            "local_fidelity_error_in_neighborhood_sigma": n["sigma"],
            "weighted_r2": ORACLE_LIME_WEIGHTED_R2,
            "holdout_weighted_r2": ORACLE_LIME_HOLDOUT_R2,
            "holdout_rows": 100,
        },
        "surrogate": {
            "surrogate_prediction_at_instance": n["surrogate"],
            "n_effective_samples": 200,
            "design_condition_number": 100000.0,
        },
        "stability": {
            "seeds": list(lime_policy.SEEDS), "top_k": 3,
            "min_pairwise_spearman": 0.8, "sign_agreement_fraction": 0.9,
            "top_k_overlap_fraction": 0.7,
        },
        "num_perturbations": 500,
    }
    report = _run(observation=observation,
                  execution_binding=_binding(observation=observation,
                                             withheld_lime_evidence=withheld_evidence))
    stored = report["scientific_response"]["stored_mapping"]
    assert stored["lime_status"] == "WITHHELD_QUALITY_NOT_MET"
    assert stored["lime_json"] is None
    assert stored["lime_meta_json"]["quality_status"] == "LOW_LOCAL_FIDELITY"


# --------------------------------------------------------------------------- #
# Identity / digest / scope binding.
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("tamper", ["manifest", "activation", "scope_id",
                                    "limitations", "governance", "producer"])
def test_envelope_binding_refusals(tamper):
    codes = {
        "manifest": "observation_identity_mismatch",
        "activation": "observation_activation_commit_mismatch",
        "scope_id": "observation_scope_mismatch",
        "limitations": "observation_limitations_mismatch",
        "governance": "observation_governance_not_refused",
        "producer": "observation_producer_not_authenticated",
    }
    assert _refusal_code(tamper=tamper) == codes[tamper]


def test_sibling_digest_mismatch_refused():
    binding = _binding()
    binding["trusted_sibling_sha256s"]["model.joblib"] = _fabricated_digest("other")
    assert _refusal_code(execution_binding=binding) == "sibling_digest_mismatch"


def test_identity_pin_mismatch_refused():
    binding = _binding()
    binding["identity_pins"] = dict(contract.IDENTITY, source_sha256="0" * 64)
    assert _refusal_code(execution_binding=binding) == "binding_identity_pin_mismatch"


def test_fold_count_mismatch_refused():
    binding = _binding(fold_ensemble_count=4)
    assert _refusal_code(execution_binding=binding) == "fold_count_mismatch"


def test_shap_attestation_required_never_defaulted():
    binding = _binding(attestations={})
    assert _refusal_code(execution_binding=binding) == "shap_attestation_missing"


# --------------------------------------------------------------------------- #
# D3-R1/F02 — execution-to-request binding negative controls.
# --------------------------------------------------------------------------- #

def test_receipt_input_mismatch_refused():
    """NEGATIVE CONTROL 1: an observation/receipt from one execution cannot be
    reused for DIFFERENT feature values — the request's normalized inputs must
    reproduce the execution-time input digest."""
    binding = _binding()
    binding["request"] = {
        **binding["request"],
        "inputs": {**binding["request"]["inputs"], "age": 64},
    }
    assert _refusal_code(execution_binding=binding) == \
        "execution_receipt_input_mismatch"


def test_receipt_identity_relabel_refused():
    """NEGATIVE CONTROL 2: a result from one execution cannot be relabeled as
    another assessment or attempt — the identity echo is bound at execution
    time from the validated dispatch request."""
    binding = _binding()
    binding["request"] = {
        **binding["request"],
        "assessment_id": str(uuid.uuid4()),
        "attempt_id": str(uuid.uuid4()),
    }
    assert _refusal_code(execution_binding=binding) == \
        "execution_receipt_identity_mismatch"


def test_receipt_envelope_swap_refused():
    """The receipt binds the EXACT emitted envelope; a different (even valid)
    observation cannot consume it."""
    assert _refusal_code(
        observation=_observation(extra_missing_record=True),
        execution_binding=_binding(),
    ) == "execution_receipt_envelope_mismatch"


def test_receipt_scope_pin_mismatch_refused():
    binding = _binding()
    binding["execution_receipt"] = {
        **binding["execution_receipt"],
        "scope_id": "CAI-SCOPE-OTHER",
    }
    assert _refusal_code(execution_binding=binding) == \
        "execution_receipt_scope_mismatch"


def test_missing_execution_receipt_refused():
    """A historical binding without an execution-emitted receipt never maps
    (negative control 3, structural layer — the genuine D2 observation is
    covered in the separate compatibility module)."""
    binding = _binding()
    del binding["execution_receipt"]
    assert _refusal_code(execution_binding=binding) == \
        "execution_binding_missing_field"


# --------------------------------------------------------------------------- #
# D3-R1/F01+F04 — actual six-field dispersion schema regressions.
# --------------------------------------------------------------------------- #

def test_six_field_dispersion_projects_four_and_preserves_observation_side():
    """The genuine producer emits {min,max,mean,std,iqr,range}; the 37-key
    contract carries exactly the four. iqr/range ride in the report's
    observation-side projection section only — the contract is unchanged."""
    report = _run()
    stored = report["scientific_response"]["stored_mapping"]
    assert set(stored["fold_dispersion_json"]) == {"min", "max", "mean", "std"}
    projection = report["observation_projection"]["fold_dispersion_observation_only"]
    assert set(projection) == {"iqr", "range"}
    assert abs(projection["range"] - (0.27 - 0.21)) <= 1e-12
    assert projection["iqr"] == 0.045


def test_dispersion_range_identity_enforced():
    """range == max - min is the producer's own exact identity; a deviation
    refuses (semantics preserved, never silently repaired)."""
    observation = _observation()
    observation["records"][0]["uncertainty"][
        "fold_calibrated_score_dispersion"]["range"] = 0.9
    assert _refusal_code(observation=observation,
                         execution_binding=_binding(observation=observation)) \
        == "fold_dispersion_range_inconsistent"


def test_dispersion_six_field_schema_required():
    """A fragment of the actual six-field producer schema is not an
    observation: the exact key set is enforced."""
    observation = _observation()
    del observation["records"][0]["uncertainty"][
        "fold_calibrated_score_dispersion"]["iqr"]
    assert _refusal_code(observation=observation,
                         execution_binding=_binding(observation=observation)) \
        == "fold_dispersion_invalid"


# --------------------------------------------------------------------------- #
# Unauthorized-execution refusal (admission evaluated BEFORE anything else).
# --------------------------------------------------------------------------- #

def test_admission_gate_refusals():
    cases = [
        (None, "admission_record_invalid"),
        (_admission(ratified=False), "admission_not_ratified"),
        (_admission(scope_id="CAI-SCOPE-OTHER"), "admission_scope_mismatch"),
        (_admission(activation_commit_sha="a" * 40),
         "admission_activation_commit_mismatch"),
        (_admission(non_claims=list(adapter.REQUIRED_NON_CLAIMS)[:-1]),
         "admission_non_claims_incomplete"),
        (_admission(decision_reference=""), "admission_field_missing"),
        (_admission(decision_id="SOME-OTHER-DECISION"),
         "admission_decision_mismatch"),
    ]
    for admission, code in cases:
        assert _refusal_code(admission=admission) == code


def test_admission_is_evaluated_before_scientific_content():
    # A garbage observation cannot matter while the admission is not
    # structural: the admission gate refuses before the envelope, the binding
    # or any scientific content is touched. (Called directly so the fixture
    # builder never has to digest a non-finite envelope.)
    observation = _observation()
    observation["records"][0]["scores"]["raw_model_score"] = float("nan")
    with pytest.raises(adapter.ScientificAdapterRefusal) as excinfo:
        adapter.adapt_offline_observation(
            observation=observation, admission=None, execution_binding={})
    assert excinfo.value.code == "admission_record_invalid"


def test_admission_classifier_is_verify_only():
    report = adapter.evaluate_educational_integration_admission(
        admission=_admission(), observation=_observation())
    assert report.admitted_structurally is True
    assert report.evidence_issued is False
    assert report.evidence_manufactured is False
    assert report.assessment_only is True
    assert report.governance["FULL_OPERATIONAL_A2"] == "NOT_ACCEPTED"
    refused = adapter.evaluate_educational_integration_admission(
        admission=_admission(ratified=False))
    assert refused.admitted_structurally is False
    assert refused.evidence_issued is False
    assert refused.governance["FULL_OPERATIONAL_A2"] == "NOT_ACCEPTED"


# --------------------------------------------------------------------------- #
# Missingness separation.
# --------------------------------------------------------------------------- #

def test_missingness_evidence_stays_separate():
    report = _run(extra_missing_record=True)
    abstentions = report["missingness_separation"]["abstention_records"]
    assert len(abstentions) == 1
    entry = abstentions[0]
    assert entry["record_index"] == 1
    assert entry["missing_optional_features"] == [
        {"field": "restecg", "reason": "not_measured"}]
    assert entry["mapped_to_scientific_response"] is False
    assert report["missingness_separation"]["imputed_values"] is False
    # The successful complete-input record is the one mapped.
    assert report["record_selection"]["record_index"] == 0


def test_selecting_a_missingness_record_is_a_refusal():
    assert _refusal_code(extra_missing_record=True,
                         execution_binding=_binding(record_index=1)) \
        == "selected_record_not_complete_input"


# --------------------------------------------------------------------------- #
# Inertness / non-hardcoding governance tests.
# --------------------------------------------------------------------------- #

def test_never_hardcodes_observation():
    source = (ROOT / "term1_ai_worker" / "d3_scientific_adapter.py").read_text(
        encoding="utf-8")
    for oracle in ("0.2272918369710833", "0.2378920668167186",
                   "1.1642711202146692", "0.9996994855193992",
                   "0.9993416793030762"):
        assert oracle not in source
    for forbidden in ("os.environ", "import os", "subprocess", "socket",
                      "urllib", "open(", "joblib", "pickle"):
        assert forbidden not in source, forbidden


def test_governance_constants_and_report_shape():
    assert adapter.OPERATIONAL_EFFECT == "NONE"
    assert adapter.OWNER_ACTIVATION_DECISION == "D3-ADMIT-1"
    assert adapter.GOVERNANCE_CONSTANTS["FULL_OPERATIONAL_A2"] == "NOT_ACCEPTED"
    assert adapter.GOVERNANCE_CONSTANTS["API_SERVING"] == "NOT_AUTHORIZED"
    assert adapter.GOVERNANCE_CONSTANTS["MIGRATION_20261202_11"] == "NOT_PROMOTED"
    assert adapter.GOVERNANCE_CONSTANTS["PUBLICATION_BARRIER"] == "UNCHANGED"
    report = _run()
    assert report["governance"] == dict(adapter.GOVERNANCE_CONSTANTS)
    assert report["missingness_separation"][
        "missingness_evidence_separate_from_observation"] is True
    assert len(report["schema_differences_resolved"]) >= 10
    assert "NOT OPERATIONAL EVIDENCE" in report["evidence_note"]
    assert report["admission"]["evidence_issued"] is False
