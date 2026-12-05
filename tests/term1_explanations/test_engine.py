from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from term1_explanations import (
    EvidenceDescriptor,
    ExplanationRefusal,
    build_doctor_presentation,
    build_patient_presentation,
    canonical_json,
    get_feature,
    get_knowledge_base,
    render_explanation,
    validate_presentation_input,
)
from term1_explanations.constants import FEATURE_ORDER, LIMITATIONS
from term1_explanations.provenance import (
    fabricated_fixture_provenance,
    trusted_educational_provenance,
)
from term1_explanations.testing import (
    FABRICATED_TEST_IDENTITY,
    build_fabricated_doctor_presentation,
    validate_fabricated_presentation_input,
)

ROOT = Path(__file__).resolve().parents[2]
INPUT_PATH = ROOT / "term1_explanations" / "fixtures" / "presentation_input.json"


def source() -> dict:
    return json.loads(INPUT_PATH.read_text(encoding="utf-8"))


def doctor(value: dict, *, language: str = "en") -> dict:
    return build_fabricated_doctor_presentation(
        value, language=language, provenance=fabricated_fixture_provenance()
    )


def ready_source(language: str = "en", role: str = "doctor") -> dict:
    if role == "doctor":
        return doctor(source(), language=language)
    return build_patient_presentation(source(), language=language)


def refusal_code(callable_, *args, **kwargs) -> str:
    with pytest.raises(ExplanationRefusal) as excinfo:
        callable_(*args, **kwargs)
    return excinfo.value.code


def rebind_attributions(document: dict, attributions: dict[str, float]) -> dict:
    """Return a valid fabricated result after changing only SHAP values."""
    updated = copy.deepcopy(document)
    result = updated["result"]
    base = float(result["shap"]["base_value"])
    target = base + sum(attributions[name] for name in FEATURE_ORDER)
    result["shap"]["attributions"] = dict(attributions)
    result["shap"]["target"] = target
    result["shap"]["max_abs_discrepancy"] = 0.0
    result["calibrated_log_odds"] = target
    result["calibrated_research_score"] = 1.0 / (1.0 + math.exp(-target))
    result["shap"]["linked_probability_value"] = result["calibrated_research_score"]
    calibration = result["calibration_meta"]
    calibration["intercept"] = target - calibration["slope"] * result["raw_model_log_odds"]
    return updated


def test_authoritative_codebook_is_exact_and_nominal_categories_are_not_inferred():
    kb = get_knowledge_base()
    assert [item["id"] for item in kb["features"]] == list(FEATURE_ORDER)
    assert get_feature("age")["measurement"]["unit"] == "years"
    assert get_feature("trestbps")["measurement"]["unit"] == "mmHg"
    assert [x["code"] for x in get_feature("sex")["measurement"]["codebook"]] == [0, 1]
    assert [x["code"] for x in get_feature("cp")["measurement"]["codebook"]] == [1, 2, 3, 4]
    assert [x["code"] for x in get_feature("restecg")["measurement"]["codebook"]] == [0, 1, 2]
    cp = get_feature("cp")["measurement"]
    restecg = get_feature("restecg")["measurement"]
    assert cp["category_meaning_status"] == "ESTABLISHED_FROM_CLEVELAND_SOURCE_LINEAGE"
    assert restecg["category_meaning_status"] == "ESTABLISHED_FROM_CLEVELAND_SOURCE_LINEAGE"
    assert cp["codebook"][0]["label"]["en"] == "Typical angina (source code 1)"
    assert restecg["codebook"][2]["label"]["en"].startswith("Probable or definite left ventricular hypertrophy")
    assert kb["content_review_status"] == "PENDING_CLINICAL_CONTENT_REVIEW"


def test_dynamic_ranking_uses_actual_sign_magnitude_and_stable_tie_order():
    data = rebind_attributions(
        source(),
        {"age": 0.2, "sex": 0.0, "cp": 0.1, "trestbps": -0.05, "restecg": -0.2},
    )
    output = doctor(data)
    cards = {card["feature_id"]: card for card in output["feature_explanations"]}
    assert cards["age"]["model_contribution"]["direction"] == "positive"
    assert cards["trestbps"]["model_contribution"]["direction"] == "negative"
    assert cards["sex"]["model_contribution"]["direction"] == "neutral"
    assert cards["age"]["model_contribution"]["rank_among_nonzero_contributions"] == 1
    assert cards["restecg"]["model_contribution"]["rank_among_nonzero_contributions"] == 2
    assert cards["age"]["model_contribution"]["tie_group"] == cards["restecg"]["model_contribution"]["tie_group"]
    assert cards["age"]["model_contribution"]["relative_magnitude"] == pytest.approx(0.2 / 0.55)
    assert cards["sex"]["model_contribution"]["rank_among_nonzero_contributions"] is None
    assert output["overall_explanation"]["contributors"][0]["feature_id"] == "age"


def test_zero_and_very_small_contributions_are_not_misleadingly_rounded():
    data = rebind_attributions(
        source(),
        {"age": 1e-10, "sex": -0.2, "cp": 0.0, "trestbps": 0.0, "restecg": 0.1},
    )
    cards = {card["feature_id"]: card for card in doctor(data)["feature_explanations"]}
    tiny = cards["age"]["model_contribution"]
    assert tiny["shap_value"] == 1e-10
    assert tiny["direction"] == "positive"
    assert tiny["strength"] == "very_small"
    assert "very small" in tiny["direction_text"]
    assert cards["cp"]["model_contribution"]["direction"] == "neutral"
    assert cards["cp"]["model_contribution"]["strength"] == "zero"


def test_all_zero_contributions_have_no_rank_and_zero_visualization_share():
    data = rebind_attributions(
        source(), {"age": 0.0, "sex": 0.0, "cp": 0.0, "trestbps": 0.0, "restecg": 0.0}
    )
    output = doctor(data)
    assert output["overall_explanation"]["contributors"] == []
    assert all(card["model_contribution"]["relative_magnitude"] == 0 for card in output["feature_explanations"])
    assert all(card["model_contribution"]["rank_among_nonzero_contributions"] is None for card in output["feature_explanations"])


def test_language_switch_is_deterministic_and_preserves_semantic_numerics():
    english = doctor(source(), language="en")
    arabic = doctor(source(), language="ar-EG")
    assert english["language"] == "en" and english["direction"] == "ltr"
    assert arabic["language"] == "ar-EG" and arabic["direction"] == "rtl"
    assert english["scientific"]["research_score"]["value"] == arabic["scientific"]["research_score"]["value"]
    for en_card, ar_card in zip(english["feature_explanations"], arabic["feature_explanations"]):
        assert en_card["feature_id"] == ar_card["feature_id"]
        assert en_card["submitted_value"]["raw"] == ar_card["submitted_value"]["raw"]
        assert en_card["model_contribution"]["shap_value"] == ar_card["model_contribution"]["shap_value"]
        assert en_card["model_contribution"]["direction"] == ar_card["model_contribution"]["direction"]
    assert english["scientific"]["research_score"]["text"] != arabic["scientific"]["research_score"]["text"]


def test_output_is_stable_across_repeated_calls_and_canonicalization():
    first = doctor(source(), language="en")
    second = doctor(source(), language="en")
    assert first == second
    assert canonical_json(first) == canonical_json(second)


def test_manual_and_ocr_provenance_remain_distinct_and_ocr_is_not_clinician_verified():
    manual = doctor(source())
    ocr = source()
    ocr["snapshot"]["source_kind"] = "synthetic_demo_ocr_confirmed"
    ocr["snapshot"]["provenance"] = {field: "ocr_confirmed" for field in FEATURE_ORDER}
    output = doctor(ocr, language="ar-EG")
    assert manual["source"]["mode"] == "manual"
    assert output["source"]["mode"] == "ocr_confirmed"
    assert output["source"]["ocr_is_not_clinician_verified"] is True
    assert "مش قياس اتراجع أو اتأكد منه طبيب" in output["source"]["text"]
    assert output["feature_explanations"][0]["submitted_value"]["provenance"] == "ocr_confirmed"


def test_production_identity_rejects_the_fabricated_artifact_identity():
    assert refusal_code(build_doctor_presentation, source()) == "result_identity_mismatch"
    assert FABRICATED_TEST_IDENTITY["model_id"] != "cai_real_da-a2_da_a2_resting_v1"

    production = source()
    production["result"].update(
        {
            "model_id": "cai_real_da-a2_da_a2_resting_v1",
            "model_version": "0.2.0",
            "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
            "execution_profile": "CLEVELAND_D047_FROZEN_V1",
            "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
        }
    )
    assert refusal_code(
        build_doctor_presentation,
        production,
        provenance=fabricated_fixture_provenance(),
    ) == "provenance_identity_mismatch"


def test_fabricated_test_boundary_is_explicit_and_non_operational():
    output = doctor(source())
    assert output["status"]["evidence_classification"]["class"] == "FABRICATED_FIXTURE"
    assert output["scientific"]["model_identity"]["model_id"] == FABRICATED_TEST_IDENTITY["model_id"]
    assert refusal_code(
        build_fabricated_doctor_presentation,
        source(),
        provenance={"class": "GENUINE_EDUCATIONAL_INFERENCE"},
    ) == "untrusted_provenance_material"


def _genuine_educational_source() -> tuple[dict, EvidenceDescriptor]:
    data = source()
    data["result"].update(
        {
            "model_id": "cai_real_da-a2_da_a2_resting_v1",
            "model_version": "0.2.0",
            "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
            "execution_profile": "CLEVELAND_D047_FROZEN_V1",
            "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
        }
    )
    receipt = {
        "schema_version": "cai.term1.d3_execution_receipt/v1",
        "scope_id": "cai.term1.d3.educational",
        "activation_commit_sha": "a" * 40,
        "panel_id": "da_a2_resting_v1",
        "panel_contract_sha256": "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8",
        "ordered_feature_names": list(FEATURE_ORDER),
        "normalized_inputs_sha256": "b" * 64,
        "envelope_sha256": "c" * 64,
        "record_index": 0,
        "assessment_id": data["snapshot"]["assessment_id"],
        "attempt_id": "44444444-4444-4444-8444-444444444444",
        "snapshot_id": data["snapshot"]["snapshot_id"],
        "generation": 0,
        "snapshot_sha256": data["snapshot"]["snapshot_sha256"],
    }
    provenance = trusted_educational_provenance(
        receipt=receipt,
        snapshot=data["snapshot"],
        assessment=data["assessment"],
        result=data["result"],
    )
    return data, provenance


def test_trusted_educational_provenance_is_distinct_from_fixture_provenance():
    data, provenance = _genuine_educational_source()
    output = build_doctor_presentation(data, provenance=provenance)
    evidence = output["status"]["evidence_classification"]
    assert evidence["class"] == "GENUINE_EDUCATIONAL_INFERENCE"
    assert output["scientific"]["model_identity"]["model_id"] == "cai_real_da-a2_da_a2_resting_v1"
    assert "FABRICATED" not in output["fixture_notice"]


def test_unverified_provenance_is_neutral_not_fabricated_or_genuine():
    data, _ = _genuine_educational_source()
    output = build_doctor_presentation(data)
    evidence = output["status"]["evidence_classification"]
    assert evidence["class"] == "UNVERIFIED_UPSTREAM_PROVENANCE"
    assert output["scientific"] is None
    assert output["result_binding"] is None
    assert "FABRICATED" not in output["fixture_notice"]
    assert "TRUSTED EDUCATIONAL" not in output["fixture_notice"]


def test_plain_boolean_or_arbitrary_evidence_label_is_rejected():
    assert refusal_code(
        build_doctor_presentation,
        {**source()},
        provenance=True,
    ) == "untrusted_provenance_material"
    forged = EvidenceDescriptor(
        classification="GENUINE_EDUCATIONAL_INFERENCE",
        trusted_upstream=True,
        basis="caller_label",
    )
    assert refusal_code(build_doctor_presentation, source(), provenance=forged) == "untrusted_provenance_material"
    assert refusal_code(
        build_fabricated_doctor_presentation,
        source(),
        provenance=False,
    ) == "untrusted_provenance_material"


def test_missing_input_produces_no_scientific_result_or_attribution():
    data = source()
    data["snapshot"]["inputs"]["restecg"] = None
    data["snapshot"]["missing_reasons"] = {"restecg": "not_measured"}
    del data["snapshot"]["provenance"]["restecg"]
    data["assessment"]["status"] = "INFERENCE_ABSTAINED"
    data["assessment"]["reason_code"] = "optional_panel_field_missing"
    data["assessment"].pop("current_result_id")
    data["result"] = None
    output = doctor(data)
    assert output["presentation_status"] == "SCIENTIFIC_RESULT_UNAVAILABLE"
    assert output["scientific"] is None
    assert all(card["model_contribution"] is None for card in output["feature_explanations"])
    assert "abstained" in output["status"]["text"].lower()


def test_patient_status_only_does_not_require_or_access_doctor_result():
    data = source()
    data.pop("result")
    output = build_patient_presentation(data, language="en")
    assert output["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert output["scientific"] is None
    assert output["result_binding"] is None
    assert output["status"]["assessment_status"] == "PENDING_REVIEW"

    # An opaque doctor-only object is tolerated for legacy envelope callers but
    # is never read by the patient path and cannot leak into the output.
    legacy = source()
    legacy["result"] = {"raw_model_score": "doctor-only"}
    opaque_output = build_patient_presentation(legacy, language="en")
    assert opaque_output["scientific"] is None
    assert "doctor-only" not in json.dumps(opaque_output)


@pytest.mark.parametrize(
    "status,reason",
    [
        ("PENDING_REVIEW", None),
        ("INFERENCE_RUNNING", None),
        ("INFERENCE_UNAVAILABLE", "real_ai_not_authorized"),
        ("INFERENCE_ERROR", "worker_error"),
        ("INFERENCE_ABSTAINED", "optional_panel_field_missing"),
    ],
)
def test_patient_status_only_supports_all_lifecycle_inference_states(status, reason):
    data = source()
    data["assessment"]["status"] = status
    data["assessment"]["reason_code"] = reason
    output = build_patient_presentation(data)
    assert output["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert output["scientific"] is None
    assert output["feature_explanations"] == []


@pytest.mark.parametrize("review_state", ["NOT_REVIEWED", "ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"])
def test_patient_status_only_supports_all_review_states(review_state):
    data = source()
    data["assessment"]["review_state"] = review_state
    output = build_patient_presentation(data)
    assert output["assessment"]["review"]["state"] == review_state
    assert output["scientific"] is None


def test_unavailable_inference_is_status_only():
    data = source()
    data["assessment"]["status"] = "INFERENCE_UNAVAILABLE"
    data["assessment"]["reason_code"] = "real_ai_not_authorized"
    data["assessment"].pop("current_result_id")
    data["result"] = None
    output = doctor(data)
    assert output["scientific"] is None
    assert "No scientific result is available" in output["status"]["text"]


def test_result_snapshot_binding_refuses_mismatch():
    data = source()
    data["result"]["snapshot_id"] = "44444444-4444-4444-8444-444444444444"
    assert refusal_code(validate_fabricated_presentation_input, data) == "result_snapshot_binding_mismatch"


def test_assessment_result_pointer_mismatch_refuses_relabeling():
    data = source()
    data["assessment"]["current_result_id"] = "44444444-4444-4444-8444-444444444444"
    assert refusal_code(validate_fabricated_presentation_input, data) == "result_pointer_mismatch"


@pytest.mark.parametrize(
    "mutator, expected",
    [
        (lambda d: d["snapshot"]["inputs"].update(age=float("nan")), "nonfinite_scientific_value"),
        (lambda d: d["snapshot"]["inputs"].update(cp=0), "invalid_feature_code"),
        (lambda d: d["snapshot"].update(source_kind="real_patient"), "source_kind_mismatch"),
        (lambda d: d["snapshot"].update(synthetic_demo=False), "non_synthetic_presentation_refused"),
        (lambda d: d.update(authorization_granted=True), "malformed_presentation_input"),
        (lambda d: d["result"].update(raw_model_score=float("inf")), "nonfinite_scientific_value"),
    ],
)
def test_malformed_nonfinite_and_caller_authority_inputs_refuse(mutator, expected):
    data = source()
    mutator(data)
    assert refusal_code(validate_presentation_input, data) == expected


def test_certified_lime_preserves_actual_weights_and_scale():
    output = doctor(source())
    lime = output["scientific"]["lime"]
    assert lime["availability"] == "CERTIFIED"
    assert lime["scale"] == "calibrated_log_odds"
    assert [item["feature_id"] for item in lime["weights"]] == list(FEATURE_ORDER)
    assert lime["weights"][0]["weight"] == 0.18
    assert "local surrogate" in lime["text"]


def test_withheld_lime_has_no_fallback_weights_and_does_not_relabel_shap():
    data = source()
    data["result"]["lime_status"] = "WITHHELD_QUALITY_NOT_MET"
    data["result"]["lime"] = None
    data["result"]["lime_meta"]["quality_status"] = "LOW_LOCAL_FIDELITY"
    output = doctor(data)
    lime = output["scientific"]["lime"]
    assert lime["availability"] == "WITHHELD_QUALITY_NOT_MET"
    assert "weights" not in lime
    assert "SHAP" not in lime["text"] or "not labeled as LIME" in lime["text"]
    assert output["scientific"]["shap"]["scale"] == "calibrated_log_odds"


def test_review_state_messages_do_not_upgrade_pending_review():
    for state, expected in [
        ("NOT_REVIEWED", "pending"),
        ("ACCEPTED", "accepted"),
        ("REJECTED", "rejected"),
        ("REASSESSMENT_REQUESTED", "new assessment"),
    ]:
        data = source()
        data["assessment"]["review_state"] = state
        text = doctor(data)["assessment"]["review"]["text"].lower()
        assert expected in text
    pending_text = doctor(source())["assessment"]["review"]["text"].lower()
    assert "review is pending" in pending_text
    assert "not" in pending_text and "accepted" in pending_text


def test_patient_projection_is_explicit_status_only_and_does_not_leak_scientific_fields():
    output = build_patient_presentation(source(), language="ar-EG")
    encoded = json.dumps(output, ensure_ascii=False).lower()
    assert output["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert output["patient_display_state"] == "STATUS_ONLY"
    assert output["scientific"] is None
    assert output["feature_explanations"] == []
    assert output["binding"] == {}
    for forbidden in (
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_research_score",
        "calibrated_log_odds",
        "result_sha256",
        "assessment_id",
        "snapshot_id",
        "result_id",
        "shap_value",
        "lime",
        "model_identity",
    ):
        assert forbidden not in encoded
    assert "مصرح" in encoded


def test_knowledge_references_and_review_notice_are_present_in_doctor_payload():
    output = doctor(source())
    assert output["content_review_notice"]
    assert all(card["knowledge_references"] for card in output["feature_explanations"])
    assert all(ref["accessed"] == "2026-12-02" for card in output["feature_explanations"] for ref in card["knowledge_references"])
    assert output["scientific"]["limitations"] == list(LIMITATIONS)


def test_schema_and_all_reference_fixtures_are_valid_json():
    schema = json.loads((ROOT / "term1_explanations/schema/presentation.schema.json").read_text())
    assert schema["$schema"].startswith("https://json-schema.org/")
    for path in (ROOT / "term1_explanations/fixtures").glob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))
    outputs = (
        ROOT / "term1_explanations/fixtures/doctor_en.json",
        ROOT / "term1_explanations/fixtures/doctor_ar_eg.json",
        ROOT / "term1_explanations/fixtures/patient_en.json",
        ROOT / "term1_explanations/fixtures/patient_ar_eg.json",
    )
    for path in outputs:
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["fixture_status"] == "SYNTHETIC_DEMONSTRATION_ONLY"
        assert document["schema_version"] == schema["properties"]["schema_version"]["const"]
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema)
    for path in outputs:
        validator.validate(json.loads(path.read_text(encoding="utf-8")))


def test_proposed_patient_b_schema_and_bilingual_fixtures_are_separate_and_inactive():
    jsonschema = pytest.importorskip("jsonschema")
    schema_path = ROOT / "term1_explanations/schema/patient_b_proposed.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    documents = {}
    for language, suffix in (("en", "en"), ("ar-EG", "ar_eg")):
        path = ROOT / "term1_explanations/fixtures/proposed_patient_b" / f"patient_b_proposed_{suffix}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        validator.validate(document)
        documents[language] = document
        assert document["activation_status"] == "PATIENT_DISPLAY_B_NOT_AUTHORIZED"
        assert document["fixture_status"] == "SYNTHETIC_DESIGN_TEST_ARTIFACT"
        assert document["provenance"]["evidence_class"] == "FABRICATED_FIXTURE"
        encoded = json.dumps(document, ensure_ascii=False).lower()
        for forbidden in (
            "raw_model_score",
            "raw_model_log_odds",
            "diagnostic_threshold",
            "risk_band",
            "personal_risk_percentage",
            "model_identity",
            "private_artifacts",
            "result_sha256",
            "snapshot_id",
        ):
            assert forbidden not in encoded
        assert all(card["general_medical_relevance"]["is_model_attribution"] is False for card in document["feature_cards"])
        assert document["lime"]["weights_exposed"] is False
    english, arabic = documents["en"], documents["ar-EG"]
    assert english["research_score"]["value"] == arabic["research_score"]["value"]
    assert english["semantic_parity"] == arabic["semantic_parity"]
    for en_card, ar_card in zip(english["feature_cards"], arabic["feature_cards"]):
        assert en_card["feature_id"] == ar_card["feature_id"]
        assert en_card["submitted_value"]["value"] == ar_card["submitted_value"]["value"]
        en_contribution = en_card["model_contribution"]
        ar_contribution = ar_card["model_contribution"]
        assert en_contribution["signed_value"] == ar_contribution["signed_value"]
        assert en_contribution["direction"] == ar_contribution["direction"]
        assert en_contribution["relative_magnitude"] == ar_contribution["relative_magnitude"]
        assert en_contribution["rank_among_nonzero_contributions"] == ar_contribution["rank_among_nonzero_contributions"]


def test_public_dispatch_rejects_unknown_role_and_language():
    assert refusal_code(render_explanation, source(), role="nurse") == "unsupported_presentation_role"
    assert refusal_code(render_explanation, source(), role="doctor", language="fr") == "unsupported_language"


def test_canonical_json_rejects_nonfinite_values():
    assert refusal_code(canonical_json, {"x": float("nan")}) == "nonfinite_presentation_output"
