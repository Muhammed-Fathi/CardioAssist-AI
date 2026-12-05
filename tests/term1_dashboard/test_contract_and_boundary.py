"""Contract validation and the patient display boundary.

The boundary is the single most important behaviour in this delivery: the
current patient role is ``PATIENT_DISPLAY_UNAUTHORIZED`` / ``STATUS_ONLY`` and
nothing scientific may reach it. These tests attack that boundary directly
rather than reading the source and hoping.

The validator is also cross-checked against the real ``jsonschema`` library when
it is installed, so a hand-written subset cannot drift silently.
"""
from __future__ import annotations

import copy
import json

import pytest


LANGUAGES = ("en", "ar-EG")


def _all_doctor_payloads(ibee_fixtures):
    for language in LANGUAGES:
        for scenario in ibee_fixtures.DOCTOR_SCENARIOS:
            yield f"doctor/{scenario}/{language}", ibee_fixtures.doctor_payload(scenario, language)


def _all_patient_payloads(ibee_fixtures):
    for language in LANGUAGES:
        yield f"patient/{language}", ibee_fixtures.patient_payload(language)
        for case_id, payload in ibee_fixtures.patient_lifecycle(language).items():
            yield f"patient/{case_id}/{language}", payload


# ------------------------------------------------------------------ validity
def test_every_shipped_payload_satisfies_the_contract(ibee_fixtures, contract):
    checked = 0
    for name, payload in _all_doctor_payloads(ibee_fixtures):
        errors = contract.validate_doctor_presentation(payload)
        assert errors == [], f"{name}: {errors}"
        checked += 1
    for name, payload in _all_patient_payloads(ibee_fixtures):
        errors = contract.validate_presentation(payload)
        assert errors == [], f"{name}: {errors}"
        # the render-safety layer is doctor-only; a patient payload has no science
        assert contract.scientific_invariants(payload) == []
        checked += 1
    # 4 scenarios x 2 languages = 8 doctor payloads
    # 2 pinned patient projections + 10 lifecycle cases x 2 languages = 22 patient payloads
    assert checked == 30


def test_validator_agrees_with_jsonschema(ibee_fixtures, contract):
    """Cross-check: the dependency-free subset must match the real library."""
    jsonschema = pytest.importorskip("jsonschema")
    schema = ibee_fixtures.presentation_schema()
    validator = jsonschema.Draft202012Validator(schema)

    payloads = [payload for _, payload in _all_doctor_payloads(ibee_fixtures)]
    payloads += [payload for _, payload in _all_patient_payloads(ibee_fixtures)]
    for payload in payloads:
        assert bool(list(validator.iter_errors(payload))) == bool(contract.validate_presentation(payload))


@pytest.mark.parametrize(
    "mutation",
    [
        "score_above_one",
        "role_flipped_to_patient",
        "patient_with_feature_cards",
        "patient_wrong_presentation_status",
        "patient_missing_display_state",
        "doctor_carrying_display_state",
        "unsupported_language",
        "extra_top_level_key",
        "malformed_snapshot_digest",
        "relative_magnitude_above_one",
        "invalid_lime_quality_status",
        "invalid_direction",
        "missing_required_notices",
        "missing_feature_card",
        "missing_knowledge_reference",
        "snapshot_not_uuid",
    ],
)
def test_validator_rejects_tampering(ibee_fixtures, contract, mutation: str):
    doctor = ibee_fixtures.doctor_payload("standard", "en")
    patient = ibee_fixtures.patient_payload("en")
    payload = copy.deepcopy(doctor)
    if mutation == "score_above_one":
        payload["scientific"]["research_score"]["value"] = 1.5
    elif mutation == "role_flipped_to_patient":
        payload["role"] = "patient"
    elif mutation == "patient_with_feature_cards":
        payload = copy.deepcopy(patient)
        payload["feature_explanations"] = [doctor["feature_explanations"][0]]
    elif mutation == "patient_wrong_presentation_status":
        payload = copy.deepcopy(patient)
        payload["presentation_status"] = "SCIENTIFIC_EXPLANATION_READY_FOR_DOCTOR_REVIEW"
    elif mutation == "patient_missing_display_state":
        payload = copy.deepcopy(patient)
        payload.pop("patient_display_state")
    elif mutation == "doctor_carrying_display_state":
        payload["patient_display_state"] = "STATUS_ONLY"
    elif mutation == "unsupported_language":
        payload["language"] = "fr"
    elif mutation == "extra_top_level_key":
        payload["doctor_only_extra"] = 1
    elif mutation == "malformed_snapshot_digest":
        payload["binding"]["snapshot_sha256"] = "not-a-digest"
    elif mutation == "relative_magnitude_above_one":
        payload["scientific"]["shap"]["attributions"][0]["relative_magnitude"] = 2.0
    elif mutation == "invalid_lime_quality_status":
        payload["scientific"]["lime"]["quality"]["quality_status"] = "TOTALLY_FINE"
    elif mutation == "invalid_direction":
        payload["scientific"]["shap"]["attributions"][0]["direction"] = "upward"
    elif mutation == "missing_required_notices":
        payload.pop("notices")
    elif mutation == "missing_feature_card":
        payload["feature_explanations"] = payload["feature_explanations"][:4]
    elif mutation == "missing_knowledge_reference":
        payload["feature_explanations"][0].pop("knowledge_references")
    elif mutation == "snapshot_not_uuid":
        payload["binding"]["snapshot_id"] = "not-a-uuid"
    else:  # pragma: no cover
        raise AssertionError(mutation)
    assert contract.validate_doctor_presentation(payload), f"{mutation} was accepted"


# -------------------------------------------------------------- the boundary
@pytest.mark.parametrize("language", LANGUAGES)
def test_patient_projection_is_status_only(ibee_fixtures, language: str):
    payload = ibee_fixtures.patient_payload(language)
    assert payload["role"] == "patient"
    assert payload["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert payload["patient_display_state"] == "STATUS_ONLY"
    assert payload["feature_explanations"] == []
    assert payload["scientific"] is None
    assert payload["overall_explanation"] is None
    assert payload["result_binding"] is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_lifecycle_case_stays_status_only(ibee_fixtures, language: str):
    cases = ibee_fixtures.patient_lifecycle(language)
    assert len(cases) == 10
    for case_id, payload in cases.items():
        assert payload["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED", case_id
        assert payload["scientific"] is None, case_id
        assert payload["feature_explanations"] == [], case_id


def test_patient_gate_rejects_the_doctor_payload(ibee_fixtures, contract):
    with pytest.raises(contract.BoundaryViolation):
        contract.assert_patient_safe(ibee_fixtures.doctor_payload("standard", "en"))


def test_patient_gate_rejects_a_smuggled_scientific_section(contract):
    payload = copy.deepcopy(_patient())
    payload["scientific"] = {"anything": 1}
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_patient_safe(payload)


def test_patient_gate_rejects_a_smuggled_feature_card(contract):
    payload = copy.deepcopy(_patient())
    payload["feature_explanations"] = [{"feature_id": "age"}]
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_patient_safe(payload)


def test_patient_gate_rejects_a_non_null_result_binding(contract):
    payload = copy.deepcopy(_patient())
    payload["result_binding"] = {"result_id": "x"}
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_patient_safe(payload)


def test_doctor_gate_rejects_the_patient_payload(ibee_fixtures, contract):
    with pytest.raises(contract.BoundaryViolation):
        contract.assert_doctor_payload(ibee_fixtures.patient_payload("en"))


def test_doctor_gate_rejects_a_rewritten_research_interpretation(ibee_fixtures, contract):
    payload = copy.deepcopy(ibee_fixtures.doctor_payload("standard", "en"))
    payload["scientific"]["research_score"]["interpretation"] = "INDIVIDUAL_RISK_PERCENTAGE"
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_doctor_payload(payload)


def test_doctor_gate_rejects_a_rewritten_shap_scale(ibee_fixtures, contract):
    payload = copy.deepcopy(ibee_fixtures.doctor_payload("standard", "en"))
    payload["scientific"]["shap"]["scale"] = "probability"
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_doctor_payload(payload)


def test_doctor_gate_rejects_a_rewritten_magnitude_definition(ibee_fixtures, contract):
    payload = copy.deepcopy(ibee_fixtures.doctor_payload("standard", "en"))
    payload["scientific"]["shap"]["visualization"]["definition"] = "share of disease risk"
    with pytest.raises((contract.BoundaryViolation, contract.ContractError)):
        contract.assert_doctor_payload(payload)


def test_patient_screen_text_carries_no_doctor_identifier(ibee_fixtures, contract):
    """Rendered patient text must not contain a scientist-only identifier."""
    for language in LANGUAGES:
        payload = ibee_fixtures.patient_payload(language)
        blob = json.dumps(payload, ensure_ascii=False)
        assert contract.find_doctor_only_tokens(blob) == ()


def test_doctor_only_token_scan_detects_a_leak(contract):
    with pytest.raises(contract.BoundaryViolation):
        contract.assert_no_doctor_only_text("relative_magnitude 0.24")


# ------------------------------------------------------------------- SHAP math
def test_relative_magnitude_definition_is_exact(ibee_fixtures, contract):
    for language in LANGUAGES:
        payload = ibee_fixtures.doctor_payload("standard", language)
        assert contract.magnitude_check(payload) is True
        recomputed = contract.relative_magnitudes(payload)
        for item in payload["scientific"]["shap"]["attributions"]:
            assert recomputed[item["feature_id"]] == pytest.approx(item["relative_magnitude"], abs=1e-12)


def test_relative_magnitude_sums_to_one_when_nonzero(ibee_fixtures):
    payload = ibee_fixtures.doctor_payload("standard", "en")
    total = sum(item["relative_magnitude"] for item in payload["scientific"]["shap"]["attributions"])
    assert total == pytest.approx(1.0, abs=1e-12)


def test_relative_magnitude_is_not_a_probability(ibee_fixtures):
    """Every magnitude is a share of |SHAP|, so it is bounded by 1 and unit-free."""
    payload = ibee_fixtures.doctor_payload("standard", "en")
    for item in payload["scientific"]["shap"]["attributions"]:
        assert 0.0 <= item["relative_magnitude"] <= 1.0
    definition = payload["scientific"]["shap"]["visualization"]["definition"]
    assert definition == "abs(shap_value) / sum(abs(shap_value) for all five panel features)"
    assert "%" not in definition


def test_additivity_holds_on_the_payload(ibee_fixtures, contract):
    for language in LANGUAGES:
        assert contract.additivity_check(ibee_fixtures.doctor_payload("standard", language)) is True


def test_magnitude_check_detects_a_tampered_share(ibee_fixtures, contract):
    payload = copy.deepcopy(ibee_fixtures.doctor_payload("standard", "en"))
    payload["scientific"]["shap"]["attributions"][0]["relative_magnitude"] += 0.01
    assert contract.magnitude_check(payload) is False


# ------------------------------------------------------------------- LIME states
def test_lime_certified_state_is_rendered_from_weights(ibee_fixtures, contract):
    payload = ibee_fixtures.doctor_payload("standard", "en")
    assert contract.lime_state(payload) == "CERTIFIED"
    lime = payload["scientific"]["lime"]
    assert lime["scale"] == "calibrated_log_odds"
    assert {item["feature_id"] for item in lime["weights"]} == {"age", "sex", "cp", "trestbps", "restecg"}


def test_lime_withheld_state_ships_no_weights(ibee_fixtures, contract):
    payload = ibee_fixtures.doctor_payload("withheld", "en")
    assert contract.lime_state(payload) == "WITHHELD_QUALITY_NOT_MET"
    lime = payload["scientific"]["lime"]
    assert "weights" not in lime
    assert lime["quality"]["quality_status"] != "ACCEPTABLE_LOCAL_APPROXIMATION"


def test_lime_is_absent_when_the_scientific_result_is_absent(ibee_fixtures, contract):
    payload = ibee_fixtures.doctor_payload("abstained", "en")
    assert payload["scientific"] is None
    assert contract.lime_state(payload) == "NONE"


def _patient() -> dict:
    from term1_dashboard.ibee import fixtures as _fixtures

    return _fixtures.patient_payload("en")
