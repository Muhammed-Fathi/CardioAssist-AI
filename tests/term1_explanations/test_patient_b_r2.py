from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from term1_explanations import (
    ExplanationRefusal,
    build_patient_b_presentation,
    build_patient_presentation,
    trusted_d4_educational_provenance,
    trusted_educational_provenance,
    validate_patient_b_presentation,
)
from term1_explanations.constants import FEATURE_ORDER
from term1_explanations.provenance import D4_PROVENANCE_BASIS

ROOT = Path(__file__).resolve().parents[2]
INPUT_PATH = ROOT / "term1_explanations/fixtures/presentation_input.json"


class TrustedArena2Grant:
    """A test double for Arena 2's void-returning exact-binding assertion."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    def assert_patient_b_scope(
        self, *, assessment_id: str, snapshot_id: str, result_id: str
    ) -> None:
        self.calls.append(
            {
                "assessment_id": assessment_id,
                "snapshot_id": snapshot_id,
                "result_id": result_id,
            }
        )


def production_source() -> dict:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    data["result"].update(
        {
            "model_id": "cai_real_da-a2_da_a2_resting_v1",
            "model_version": "0.2.0",
            "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
            "execution_profile": "CLEVELAND_D047_FROZEN_V1",
            "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
        }
    )
    return data


def d4_provenance(data: dict) -> dict:
    snapshot = data["snapshot"]
    result = data["result"]
    return {
        "schema_version": "cai.term1.d4_execution_provenance/v1",
        "execution_id": "1" * 64,
        "dispatched_request_sha256": "2" * 64,
        "executed_request_sha256": "2" * 64,
        "snapshot_sha256": snapshot["snapshot_sha256"],
        "assessment_id": snapshot["assessment_id"],
        "attempt_id": "44444444-4444-4444-8444-444444444444",
        "snapshot_id": snapshot["snapshot_id"],
        "generation": 0,
        "fence_token_sha256": "3" * 64,
        "worker_id": "d4-test-worker",
        "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "admission_deployment_id": "d4-test-deployment",
        "reviewed_execution_commit_sha": "4" * 40,
        "reviewed_execution_tree_sha": "5" * 40,
        "artifact_manifest_sha256": "6" * 64,
        "process_id": 1,
        "projected_at_monotonic_ns": 1,
        "result_id": result["result_id"],
        "result_sha256": result["result_sha256"],
    }


def genuine_d4(data: dict):
    return trusted_d4_educational_provenance(
        provenance=d4_provenance(data),
        snapshot=data["snapshot"],
        assessment=data["assessment"],
        result=data["result"],
    )


def render(data: dict, *, language: str = "en", grant=None) -> dict:
    return build_patient_b_presentation(
        data,
        language=language,
        authorization=TrustedArena2Grant() if grant is None else grant,
        provenance=genuine_d4(data),
    )


def test_r2_uses_actual_persisted_attributions_and_shared_ranking():
    data = production_source()
    assert "attributions" in data["result"]["shap"]
    assert "contributions" not in data["result"]["shap"]
    output = render(data)
    cards = {card["feature_id"]: card for card in output["feature_cards"]}
    assert cards["restecg"]["model_contribution"]["direction"] == "positive"
    assert cards["restecg"]["model_contribution"]["rank_among_nonzero_contributions"] == 1
    assert cards["age"]["model_contribution"]["relative_magnitude"] == pytest.approx(0.2 / 0.84)
    assert cards["trestbps"]["model_contribution"]["direction"] == "neutral"
    assert cards["trestbps"]["model_contribution"]["rank_among_nonzero_contributions"] is None
    assert output["overall_explanation"]["contributor_summary"][0]["feature_id"] == "restecg"


def _rebind_attributions(data: dict, values: dict[str, float]) -> None:
    result = data["result"]
    target = float(result["shap"]["base_value"]) + sum(values[name] for name in FEATURE_ORDER)
    result["shap"]["attributions"] = dict(values)
    result["shap"]["target"] = target
    result["shap"]["max_abs_discrepancy"] = 0.0
    result["calibrated_log_odds"] = target
    result["calibrated_research_score"] = 1.0 / (1.0 + math.exp(-target))
    result["shap"]["linked_probability_value"] = result["calibrated_research_score"]
    result["calibration_meta"]["intercept"] = target - result["calibration_meta"]["slope"] * result["raw_model_log_odds"]


def test_r2_preserves_zero_tiny_and_tie_semantics_without_rounding_direction():
    data = production_source()
    _rebind_attributions(
        data,
        {"age": 1e-10, "sex": -0.2, "cp": 0.0, "trestbps": 0.1, "restecg": -0.2},
    )
    output = render(data)
    cards = {card["feature_id"]: card for card in output["feature_cards"]}
    assert cards["age"]["model_contribution"]["direction"] == "positive"
    assert cards["age"]["model_contribution"]["relative_magnitude"] > 0
    assert cards["age"]["model_contribution"]["strength"] == "very_small"
    assert cards["age"]["model_contribution"]["rank_among_nonzero_contributions"] == 4
    assert cards["sex"]["model_contribution"]["direction"] == "negative"
    assert cards["sex"]["model_contribution"]["rank_among_nonzero_contributions"] == 1
    assert cards["restecg"]["model_contribution"]["rank_among_nonzero_contributions"] == 2
    assert cards["sex"]["model_contribution"]["reference_background"] == "MODEL_REFERENCE_BACKGROUND"
    assert cards["cp"]["model_contribution"]["direction"] == "neutral"
    assert cards["cp"]["model_contribution"]["strength"] == "zero"
    assert cards["cp"]["model_contribution"]["rank_among_nonzero_contributions"] is None


def test_r2_has_five_complete_cards_values_categories_units_and_review_state():
    data = production_source()
    data["snapshot"]["source_kind"] = "synthetic_demo_ocr_confirmed"
    data["snapshot"]["provenance"] = {feature: "ocr_confirmed" for feature in FEATURE_ORDER}
    data["assessment"]["review_state"] = "ACCEPTED"
    data["assessment"]["review_version"] = 2
    output = render(data, language="ar-EG")
    assert [card["feature_id"] for card in output["feature_cards"]] == list(FEATURE_ORDER)
    assert output["source"]["mode"] == "ocr_confirmed"
    assert output["provenance"]["ocr_is_not_clinician_verified"] is True
    assert output["doctor_review"] == {
        "state": "ACCEPTED",
        "version": 2,
        "text": "طبيب علّم ناتج البحث ده كمقبول في سير العمل التعليمي المسجل؛ وده مش بيخليه تشخيص إكلينيكي أو تصريح استخدام.",
    }
    sex = next(card for card in output["feature_cards"] if card["feature_id"] == "sex")
    assert sex["submitted_value"]["value"] == 1
    assert sex["submitted_value"]["unit"] is None
    assert sex["submitted_value"]["verified_category_description"]
    age = next(card for card in output["feature_cards"] if card["feature_id"] == "age")
    assert age["submitted_value"]["value"] == 52
    assert age["submitted_value"]["unit"] == "years"
    assert age["general_medical_relevance"]["is_model_attribution"] is False
    assert age["cardiovascular_body_relevance"]["is_model_attribution"] is False


def test_r2_score_scale_limitations_lime_and_no_patient_internal_fields():
    data = production_source()
    data["result"]["lime_status"] = "WITHHELD_QUALITY_NOT_MET"
    data["result"]["lime"] = None
    data["result"]["lime_meta"]["quality_status"] = "LOW_LOCAL_FIDELITY"
    output = render(data)
    assert output["research_score"]["value"] == data["result"]["calibrated_research_score"]
    assert output["research_score"]["scale"] == {
        "name": "zero_to_one_research_score",
        "minimum": 0,
        "maximum": 1,
    }
    assert output["limitations"]
    assert output["lime"]["availability"] == "WITHHELD_QUALITY_NOT_MET"
    assert output["lime"]["weights_exposed"] is False
    encoded = json.dumps(output, ensure_ascii=False).lower()
    for forbidden in (
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_log_odds",
        "log_odds",
        "model_identity",
        "result_id",
        "result_sha256",
        "snapshot_id",
        "assessment_id",
        "bundle_dir",
        "protocol_id",
        "diagnostic_threshold",
        "risk_band",
        "shap_value",
        "shap.contributions",
    ):
        assert forbidden not in encoded


def test_ordinary_patient_renderer_remains_status_only_even_with_a_result():
    output = build_patient_presentation(production_source())
    assert output["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert output["patient_display_state"] == "STATUS_ONLY"
    assert output["scientific"] is None
    assert output["feature_explanations"] == []


def test_r2_requires_arena2_capability_not_a_role_or_boolean():
    data = production_source()
    evidence = genuine_d4(data)
    for authorization in (None, True, "patient", object()):
        with pytest.raises(ExplanationRefusal) as excinfo:
            build_patient_b_presentation(
                data,
                authorization=authorization,
                provenance=evidence,
            )
        assert excinfo.value.code == "patient_display_b_not_authorized"

    class ReturningBoolean:
        def assert_patient_b_scope(self, **_kwargs):
            return True

    with pytest.raises(ExplanationRefusal) as excinfo:
        build_patient_b_presentation(
            data,
            authorization=ReturningBoolean(),
            provenance=evidence,
        )
    assert excinfo.value.code == "invalid_patient_b_authorization"


def test_r2_rejects_d3_or_unverified_provenance_and_never_mints_a_receipt():
    data = production_source()
    d3 = {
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
    d3_evidence = trusted_educational_provenance(
        receipt=d3,
        snapshot=data["snapshot"],
        assessment=data["assessment"],
        result=data["result"],
    )
    with pytest.raises(ExplanationRefusal) as excinfo:
        build_patient_b_presentation(
            data,
            authorization=TrustedArena2Grant(),
            provenance=d3_evidence,
        )
    assert excinfo.value.code == "patient_b_requires_trusted_d4_provenance"
    with pytest.raises(ExplanationRefusal) as excinfo:
        build_patient_b_presentation(
            data,
            authorization=TrustedArena2Grant(),
            provenance=None,
        )
    assert excinfo.value.code == "patient_b_requires_trusted_d4_provenance"


def test_d4_provenance_is_bound_to_exact_result_and_snapshot():
    data = production_source()
    provenance = d4_provenance(data)
    bad_result = copy.deepcopy(data["result"])
    bad_result["result_id"] = "55555555-5555-4555-8555-555555555555"
    with pytest.raises(ExplanationRefusal) as excinfo:
        trusted_d4_educational_provenance(
            provenance=provenance,
            snapshot=data["snapshot"],
            assessment=data["assessment"],
            result=bad_result,
        )
    assert excinfo.value.code == "d4_result_binding_mismatch"

    bad_provenance = dict(provenance)
    bad_provenance["snapshot_sha256"] = "7" * 64
    with pytest.raises(ExplanationRefusal) as excinfo:
        trusted_d4_educational_provenance(
            provenance=bad_provenance,
            snapshot=data["snapshot"],
            assessment=data["assessment"],
            result=data["result"],
        )
    assert excinfo.value.code == "d4_snapshot_digest_mismatch"

    evidence = genuine_d4(data)
    assert evidence.basis == D4_PROVENANCE_BASIS
    assert evidence.receipt_fingerprint is None
    assert evidence.execution_fingerprint
    assert evidence.binding_fingerprint

    altered = copy.deepcopy(data)
    altered["result"]["result_sha256"] = "8" * 64
    with pytest.raises(ExplanationRefusal) as excinfo:
        build_patient_b_presentation(
            altered,
            authorization=TrustedArena2Grant(),
            provenance=evidence,
        )
    assert excinfo.value.code == "patient_b_provenance_binding_mismatch"


def test_r2_bilingual_parity_preserves_numeric_semantics_and_is_deterministic():
    data = production_source()
    en = render(data, language="en")
    ar = render(data, language="ar-EG")
    assert en["research_score"]["value"] == ar["research_score"]["value"]
    assert en["semantic_parity"] == ar["semantic_parity"]
    for en_card, ar_card in zip(en["feature_cards"], ar["feature_cards"]):
        assert en_card["feature_id"] == ar_card["feature_id"]
        assert en_card["submitted_value"]["value"] == ar_card["submitted_value"]["value"]
        assert en_card["model_contribution"]["direction"] == ar_card["model_contribution"]["direction"]
        assert en_card["model_contribution"]["relative_magnitude"] == ar_card["model_contribution"]["relative_magnitude"]
    assert en["research_score"]["accessible_explanation"] != ar["research_score"]["accessible_explanation"]
    assert render(data) == render(data)


def test_r2_schema_accepts_renderer_output_when_jsonschema_is_available():
    jsonschema = pytest.importorskip("jsonschema")
    data = production_source()
    output = render(data)
    schema = json.loads((ROOT / "term1_explanations/schema/patient_b.schema.json").read_text())
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(output))
    assert errors == [], [error.message for error in errors]
    assert validate_patient_b_presentation(output) == output
