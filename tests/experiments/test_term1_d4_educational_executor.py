"""D4-B — the request-bound educational executor, exercised for real.

Every test here runs the EXISTING trained model (fabricated but genuinely
trained synthetic package) through the EXISTING verified-byte loader and the
EXISTING scientific validator. Nothing is mocked at the scientific boundary:
only the artifact is synthetic, exactly as the standing fixture discipline
requires.

Evidence class: **Arena-side fabricated fixture execution**. These numbers are
NOT the historical owner observation and are never claimed to be.
"""

from __future__ import annotations

import copy
import json

import pytest

from term1_ai_worker import d3_execution_binding as binding
from term1_ai_worker import d4_educational_executor as executor
from term1_ai_worker.synthetic_ipc_harness import (
    authenticate_synthetic_development_capture,
    build_synthetic_development_package,
    capture_development_inventory,
    capture_sha256,
    load_artifact_predictor,
    trusted_calibration_from_capture,
    artifact_identity_from_capture,
    trusted_sibling_digests_from_capture,
)

# One synthetic five-field panel; deliberately NOT the historical record.
INPUTS = {"age": 61, "sex": 0, "cp": 2, "trestbps": 152, "restecg": 1}
UNITS = {"age": "years", "trestbps": "mmHg"}
IDS = {
    "assessment_id": "11111111-1111-4111-8111-111111111111",
    "attempt_id": "22222222-2222-4222-8222-222222222222",
    "snapshot_id": "33333333-3333-4333-8333-333333333333",
}
FENCE = "a" * 64
SNAPSHOT_SHA = "b" * 64


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    root = tmp_path_factory.mktemp("d4b_package")
    return build_synthetic_development_package(root)


@pytest.fixture(scope="module")
def loaded(package):
    """Authenticate the capture and load the predictor via the real loader."""
    captured = capture_development_inventory(package.bundle_dir)
    manifest_sha = capture_sha256(captured, "manifest.json")
    authenticate_synthetic_development_capture(
        captured, signing_key=package.signing_key,
        expected_manifest_sha256=manifest_sha,
    )
    predictor = load_artifact_predictor(
        package.bundle_dir, captured, signing_key=package.signing_key,
        trusted_root=package.trusted_root, manifest_sha256=manifest_sha,
    )
    identity = artifact_identity_from_capture(package.bundle_dir.name, captured)
    return {
        "predictor": predictor,
        "trusted_calibration": trusted_calibration_from_capture(captured),
        "sibling_sha256s": trusted_sibling_digests_from_capture(captured),
        "expected_identity": identity,
        "captured": captured,
    }


def _execute(loaded, **overrides):
    kwargs = {
        "predictor": loaded["predictor"],
        "trusted_calibration": loaded["trusted_calibration"],
        "sibling_sha256s": loaded["sibling_sha256s"],
        "expected_identity": loaded["expected_identity"],
        "inputs": INPUTS,
        "units": UNITS,
        "missing_reasons": {},
        "ids": IDS,
        "generation": 1,
        "fence_token": FENCE,
        "worker_id": "d4b-synthetic-worker",
        "snapshot_sha256": SNAPSHOT_SHA,
        "source_kind": "synthetic_demo_patient_manual",
        "consent_synthetic": True,
    }
    kwargs.update(overrides)
    return executor.execute_educational(**kwargs)


# --------------------------------------------------------------------------- #
# 1. Genuine execution produces fresh science
# --------------------------------------------------------------------------- #


def test_execution_produces_fresh_finite_scores(loaded):
    out = _execute(loaded)
    projection = out["projection"]
    for field in ("raw_model_score", "raw_model_log_odds",
                  "calibrated_research_score", "calibrated_log_odds"):
        value = projection[field]
        assert type(value) is float and value == value
        assert -50.0 < value < 50.0


def test_execution_is_repeatable_for_the_same_inputs(loaded):
    first = _execute(loaded)
    second = _execute(loaded)
    for field in ("raw_model_score", "calibrated_research_score",
                  "calibrated_log_odds"):
        assert first["projection"][field] == second["projection"][field]


def test_different_inputs_produce_different_scores(loaded):
    base = _execute(loaded)
    other_inputs = dict(INPUTS, age=47, cp=4, trestbps=120)
    other = _execute(loaded, inputs=other_inputs)
    assert (other["projection"]["raw_model_log_odds"]
            != base["projection"]["raw_model_log_odds"]), (
        "a genuinely different input must not reproduce the same score")


def test_output_does_not_reproduce_the_historical_observation(loaded):
    """The fabricated synthetic run must not equal the historical D2 record."""
    out = _execute(loaded)
    for field, historical in executor.HISTORICAL_D2_SCORES.items():
        assert abs(out["projection"][field] - historical) > executor.REPLAY_TOLERANCE


# --------------------------------------------------------------------------- #
# 2. Request binding and receipt provenance
# --------------------------------------------------------------------------- #


def test_receipt_is_produced_by_the_executor_and_verifies(loaded):
    out = _execute(loaded)
    receipt = out["receipt"]
    assert frozenset(receipt) == binding.EXECUTION_RECEIPT_KEYS
    assert receipt["schema_version"] == binding.RECEIPT_SCHEMA_VERSION

    # identity echo equals the request we executed
    for field in binding.RECEIPT_IDENTITY_ECHO_FIELDS:
        assert receipt[field] == out["request"][field]

    # and the chain verifies against that same request and observation
    verified = binding.verify_execution_receipt(
        receipt, observation=out["observation"],
        dispatch_request=out["request"], record_index=0,
    )
    assert verified["normalized_inputs_sha256"] == receipt["normalized_inputs_sha256"]


def test_receipt_input_digest_binds_the_executed_inputs(loaded):
    out = _execute(loaded)
    ordered = out["observation"]["bundle"]["ordered_feature_names"]
    expected = binding.normalized_inputs_digest(dict(INPUTS), ordered)
    assert out["receipt"]["normalized_inputs_sha256"] == expected


def test_receipt_echoes_the_exact_assessment_identity(loaded):
    out = _execute(loaded)
    assert out["receipt"]["assessment_id"] == IDS["assessment_id"]
    assert out["receipt"]["attempt_id"] == IDS["attempt_id"]
    assert out["receipt"]["snapshot_id"] == IDS["snapshot_id"]
    assert out["receipt"]["snapshot_sha256"] == SNAPSHOT_SHA
    assert out["receipt"]["generation"] == 1


def test_receipt_for_a_different_request_is_refused(loaded):
    """Cross-assessment replay: a receipt cannot be re-pointed at another request."""
    out = _execute(loaded)
    other_request = dict(out["request"])
    other_request["assessment_id"] = "44444444-4444-4444-8444-444444444444"
    with pytest.raises(binding.ExecutionBindingRefusal) as excinfo:
        binding.verify_execution_receipt(
            out["receipt"], observation=out["observation"],
            dispatch_request=other_request, record_index=0,
        )
    assert excinfo.value.args[0] == "execution_receipt_identity_mismatch"


def test_receipt_for_different_inputs_is_refused(loaded):
    """Different-input replay: changing the inputs breaks the binding."""
    out = _execute(loaded)
    other_request = copy.deepcopy(out["request"])
    other_request["inputs"]["age"] = 42
    with pytest.raises(binding.ExecutionBindingRefusal) as excinfo:
        binding.verify_execution_receipt(
            out["receipt"], observation=out["observation"],
            dispatch_request=other_request, record_index=0,
        )
    assert excinfo.value.args[0] == "execution_receipt_input_mismatch"


def test_receipt_against_a_different_envelope_is_refused(loaded):
    out = _execute(loaded)
    tampered = copy.deepcopy(out["observation"])
    tampered["records"][0]["scores"]["raw_model_score"] += 1e-9
    with pytest.raises(binding.ExecutionBindingRefusal) as excinfo:
        binding.verify_execution_receipt(
            out["receipt"], observation=tampered,
            dispatch_request=out["request"], record_index=0,
        )
    assert excinfo.value.args[0] == "execution_receipt_envelope_mismatch"


# --------------------------------------------------------------------------- #
# 3. The caller cannot manufacture provenance
# --------------------------------------------------------------------------- #


def test_receipt_cannot_be_attached_to_a_foreign_observation(loaded):
    """A reconstructed/historical envelope must never acquire a receipt."""
    out = _execute(loaded)
    foreign = copy.deepcopy(out["observation"])
    foreign["records"][0]["scores"] = dict(executor.HISTORICAL_D2_SCORES)
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        executor.build_receipt_for_result(
            execution={
                "request": out["request"],
                "observation": foreign,
                "receipt": out["receipt"],
                "provenance": out["provenance"],
            }
        )
    assert excinfo.value.code in {
        "execution_observation_not_from_this_execution",
        "execution_observation_mutated_after_execution",
    }


def test_build_receipt_requires_the_provenance_token(loaded):
    out = _execute(loaded)
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        executor.build_receipt_for_result(
            execution={"request": out["request"], "observation": out["observation"],
                       "receipt": out["receipt"], "provenance": None}
        )
    assert excinfo.value.code == "execution_provenance_missing"


def test_build_receipt_reproves_provenance_for_a_genuine_execution(loaded):
    out = _execute(loaded)
    receipt = executor.build_receipt_for_result(execution=out)
    assert receipt == out["receipt"]


# --------------------------------------------------------------------------- #
# 4. Historical-observation reuse refusal
# --------------------------------------------------------------------------- #


def test_historical_observation_scores_are_refused_as_a_new_result():
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        executor.assert_not_historical_replay(dict(executor.HISTORICAL_D2_SCORES))
    assert excinfo.value.code == "historical_observation_replay_refused"


def test_historical_scores_with_tampering_are_still_refused():
    tampered = dict(executor.HISTORICAL_D2_SCORES)
    tampered["raw_model_score"] += 1e-15  # below tolerance on purpose
    with pytest.raises(executor.ExecutionRefusal):
        executor.assert_not_historical_replay(tampered)


def test_genuine_synthetic_projection_passes_the_replay_guard(loaded):
    out = _execute(loaded)
    executor.assert_not_historical_replay(out["projection"])  # must not raise


# --------------------------------------------------------------------------- #
# 5. Scientific envelope shape and content
# --------------------------------------------------------------------------- #


def test_envelope_carries_the_research_only_limitations(loaded):
    from backend.app.term1_c2.proposed_response import LIMITATIONS

    out = _execute(loaded)
    assert out["observation"]["limitations"] == list(LIMITATIONS)
    assert len(out["observation"]["limitations"]) == 7
    assert out["record"]["limitations"] == list(LIMITATIONS)


def test_envelope_governance_is_research_only(loaded):
    out = _execute(loaded)
    governance = out["observation"]["governance"]
    assert governance["serving_eligibility"] == "RESEARCH_ONLY"
    assert governance["clinical_use_authorized"] is False
    assert governance["approved_for_serving"] is False
    assert governance["supervisor_signoff_claimed"] is False


def test_envelope_dispersion_is_descriptive_only(loaded):
    out = _execute(loaded)
    uncertainty = out["record"]["uncertainty"]
    assert uncertainty["validated_epistemic_uncertainty"] is False
    assert uncertainty["validated_patient_specific_interval"] is False
    assert uncertainty["uncertainty_semantics"].startswith("DESCRIPTIVE_OUTER_FOLD")


def test_envelope_shap_is_on_the_calibrated_log_odds_scale(loaded):
    out = _execute(loaded)
    shap = out["record"]["shap"]
    assert shap["scale"] == "calibrated_log_odds"
    assert shap["additive_on_calibrated_probability"] is False
    assert shap["faithful_to_model_family"] is True
    assert shap["synthetic_placeholder"] is False
    assert [a["feature_name"] for a in shap["attributions"]] == list(INPUTS)
    assert shap["sum_check_passed"] is True
    assert shap["max_abs_discrepancy"] <= 1e-9


def test_envelope_lime_is_preserved_or_explicitly_withheld(loaded):
    out = _execute(loaded)
    lime = out["record"]["lime"]
    assert lime["status"] in {"CERTIFIED", "WITHHELD_QUALITY_NOT_MET"}
    if lime["status"] == "CERTIFIED":
        assert lime["feature_weights_trusted"] is True
        assert set(lime["feature_weights"]) == set(INPUTS)
    else:
        assert lime["feature_weights_trusted"] is False
        assert lime["passed"] is False


def test_envelope_calibration_comes_from_authenticated_bytes(loaded):
    out = _execute(loaded)
    calibration = out["observation"]["calibration"]
    trusted = loaded["trusted_calibration"]
    for field in ("intercept", "slope", "input_link", "fit_scope",
                  "development_prevalence"):
        assert calibration[field] == trusted[field]


def test_envelope_binding_echoes_the_request(loaded):
    out = _execute(loaded)
    binding_block = out["observation"]["binding"]
    request = out["request"]
    for field in ("assessment_id", "attempt_id", "snapshot_id", "generation",
                  "snapshot_sha256", "schema_version", "panel_id",
                  "panel_version", "panel_contract_sha256",
                  "source_contract_version", "source_kind", "worker_id"):
        assert binding_block[field] == request[field]
    # the fence token itself is never echoed, only its digest
    assert "fence_token" not in binding_block
    assert len(binding_block["fence_token_sha256"]) == 64


def test_envelope_is_json_serialisable_without_nan(loaded):
    out = _execute(loaded)
    encoded = json.dumps(out["observation"], allow_nan=False)
    assert "NaN" not in encoded and "Infinity" not in encoded


# --------------------------------------------------------------------------- #
# 6. Educational scope and input admission (fail closed)
# --------------------------------------------------------------------------- #


def test_non_synthetic_source_kind_is_refused(loaded):
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        _execute(loaded, source_kind="real_patient_record")
    assert excinfo.value.code == "educational_scope_not_synthetic"


def test_missing_synthetic_consent_is_refused(loaded):
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        _execute(loaded, consent_synthetic=False)
    assert excinfo.value.code == "educational_scope_consent_missing"


def test_incomplete_panel_inputs_are_refused(loaded):
    partial = {k: v for k, v in INPUTS.items() if k != "restecg"}
    with pytest.raises(executor.ExecutionRefusal) as excinfo:
        _execute(loaded, inputs=partial)
    assert excinfo.value.code in {"educational_inputs_field_mismatch",
                                  "educational_inputs_incomplete"}


def test_extra_input_field_is_refused(loaded):
    extra = dict(INPUTS, chol=240)
    with pytest.raises(executor.ExecutionRefusal):
        _execute(loaded, inputs=extra)


def test_prohibited_laboratory_field_is_refused_by_the_existing_validator(loaded):
    """The existing panel validator refuses lab leakage; we do not reimplement it."""
    with pytest.raises(Exception) as excinfo:
        _execute(loaded, inputs=dict(INPUTS, chol=240))
    # either our field-set guard or the existing prohibited-field validator
    code = getattr(excinfo.value, "code", None) or str(excinfo.value)
    assert "prohibited_clinical_field" in str(code) or "field_mismatch" in str(code)


def test_missing_reason_supplied_for_a_present_value_is_refused(loaded):
    with pytest.raises(Exception) as excinfo:
        _execute(loaded, missing_reasons={"age": "not_measured"})
    code = getattr(excinfo.value, "code", None) or str(excinfo.value)
    assert "missing_reason_mismatch" in str(code)


def test_wrong_units_are_refused(loaded):
    with pytest.raises(Exception) as excinfo:
        _execute(loaded, units={"age": "months", "trestbps": "mmHg"})
    code = getattr(excinfo.value, "code", None) or str(excinfo.value)
    assert "invalid_panel_input" in str(code)
