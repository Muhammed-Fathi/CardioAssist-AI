"""D5-C §8 — the Patient B candidate, and the proof B stays unauthorized.

Evidence class: SYNTHETIC-FABRIC. Every value here is a fabricated design fixture
or a fabricated persisted result. No model executes and nothing is displayed to a
patient.

B is NOT authorized. These tests prove the candidate is ready while the default
remains a hard refusal.
"""

from __future__ import annotations

import json

import pytest

from backend.app.term1 import patient_b_candidate as B


def _result() -> dict:
    """A fabricated result in the persisted shape the doctor read also uses."""
    return {
        "result_id": "00000000-0000-4000-8000-000000000001",
        "calibrated_research_score": 0.6547534606063192,
        "raw_model_score": 0.71,
        "limitations": [
            "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
            "SYNTHETIC_DEMO_INPUTS",
        ],
        "lime_status": "WITHHELD",
        "shap": {
            "contributions": [
                {"feature": "age", "contribution": 0.42},
                {"feature": "sex", "contribution": -0.11},
                {"feature": "cp", "contribution": 0.87},
                {"feature": "trestbps", "contribution": 0.23},
                {"feature": "restecg", "contribution": -0.05},
            ]
        },
    }


def _assessment() -> dict:
    return {
        "assessment_id": "00000000-0000-4000-8000-000000000002",
        "review_state": "ACCEPTED",
        "review_version": 2,
        "source_kind": "synthetic_demo_ocr_confirmed",
    }


def _authorize() -> B.PatientBAuthorization:
    """Mint a capability from inside the module's own sealed constructor.

    Only a test can do this, and only by reaching the private seal. Production
    code has no such call, which is what keeps B closed.
    """
    return B.PatientBAuthorization(B._SEAL)


# --------------------------------------------------------------------------- #
# 1. Default denial — the property that must not regress.
# --------------------------------------------------------------------------- #


def test_b_is_unauthorized_by_default():
    """No capability exists for any real deployment."""
    assert B.patient_b_authorization() is None


def test_projection_refuses_without_a_capability():
    with pytest.raises(PermissionError, match="patient_display_b_not_authorized"):
        B.build_patient_b_projection(
            authorization=B.patient_b_authorization(),
            result=_result(),
            assessment=_assessment(),
            language="en",
        )


def test_capability_cannot_be_constructed_by_a_caller():
    """A boolean, a role selector or a fabricated seal cannot grant B."""
    for attempt in (object(), True, "authorized", 1):
        with pytest.raises(TypeError, match="cannot be constructed"):
            B.PatientBAuthorization(attempt)


def test_no_production_module_mints_a_capability():
    """Nothing under backend/app calls the sealed constructor."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "backend" / "app"
    offenders = []
    for path in root.rglob("*.py"):
        if path.name == "patient_b_candidate.py":
            continue
        source = path.read_text(encoding="utf-8")
        if "PatientBAuthorization(" in source or "_SEAL" in source:
            offenders.append(path.name)
    assert offenders == [], offenders


def test_no_served_route_exposes_the_b_projection():
    """The candidate is unreachable from the API surface."""
    from backend.app.term1 import openapi

    for _method, path in openapi.SERVED_OPERATIONS:
        assert "patient-b" not in path
        assert "patient_b" not in path


# --------------------------------------------------------------------------- #
# 2. The projection carries exactly what §8 requires.
# --------------------------------------------------------------------------- #


def test_projection_contains_every_required_element():
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language="en",
    )
    # calibrated research score on an explicit zero-to-one scale
    assert 0.0 <= projection["research_score"]["value"] <= 1.0
    assert projection["research_score"]["scale"] == {
        "name": "zero_to_one_research_score",
        "minimum": 0,
        "maximum": 1,
    }
    assert projection["research_score"]["interpretation"] == (
        B.RESEARCH_INTERPRETATION
    )
    # clear limitations
    assert projection["limitations"]
    # five individual feature cards
    assert len(projection["feature_cards"]) == 5
    assert {card["feature_id"] for card in projection["feature_cards"]} == set(
        B.FEATURE_ORDER
    )
    # certified or withheld LIME
    assert projection["lime"]["availability"] in ("CERTIFIED", "WITHHELD")
    assert projection["lime"]["weights_exposed"] is False
    # manual/OCR provenance
    assert projection["provenance"]["input_source"] == (
        "synthetic_demo_ocr_confirmed"
    )
    assert projection["provenance"]["ocr_is_not_clinician_verified"] is True
    # actual doctor-review state
    assert projection["doctor_review"] == {"state": "ACCEPTED", "version": 2}


def test_feature_cards_carry_signed_direction_magnitude_and_rank():
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language="en",
    )
    cards = {card["feature_id"]: card for card in projection["feature_cards"]}

    # SIGNED direction from the persisted contribution sign
    assert cards["cp"]["direction"] == "INCREASES"  # +0.87
    assert cards["sex"]["direction"] == "DECREASES"  # -0.11

    # rank 1 is the largest absolute contribution (cp, |0.87|)
    assert cards["cp"]["rank"] == 1
    # rank 5 is the smallest absolute contribution (restecg, |0.05|)
    assert cards["restecg"]["rank"] == 5

    # relative magnitudes are shares of the total and sum to ~1
    total = sum(card["relative_magnitude"] for card in projection["feature_cards"])
    assert abs(total - 1.0) < 1e-6
    # |cp| > |age| > |trestbps| > |sex| > |restecg|  (relative magnitude order)
    assert (
        cards["cp"]["relative_magnitude"]
        > cards["age"]["relative_magnitude"]
        > cards["trestbps"]["relative_magnitude"]
        > cards["sex"]["relative_magnitude"]
        > cards["restecg"]["relative_magnitude"]
    )


@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_both_languages_are_supported(language):
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language=language,
    )
    assert projection["language"] == language


def test_unsupported_language_is_refused():
    with pytest.raises(ValueError, match="unsupported_language"):
        B.build_patient_b_projection(
            authorization=_authorize(),
            result=_result(),
            assessment=_assessment(),
            language="fr",
        )


# --------------------------------------------------------------------------- #
# 3. Prohibited content — the §8 exclusions.
# --------------------------------------------------------------------------- #


def test_no_raw_scores_identifiers_or_artifact_details_leak():
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language="en",
    )
    serialized = json.dumps(projection)
    for forbidden in (
        "raw_model_score",
        "0.71",  # the raw score value
        "result_id",
        "assessment_id",
        "bundle_dir",
        "protocol_id",
        "training_",
    ):
        assert forbidden not in serialized, forbidden


def test_no_clinical_risk_band_diagnosis_or_probability():
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language="en",
    )
    serialized = json.dumps(projection).lower()
    for forbidden in (
        "risk_band",
        "risk band",
        "diagnosis",
        "treatment",
        "probability of",
        "recommendation",
    ):
        assert forbidden not in serialized, forbidden


def test_the_candidate_is_not_labelled_authorized():
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=_result(),
        assessment=_assessment(),
        language="en",
    )
    assert projection["activation_status"] == "PATIENT_DISPLAY_B_NOT_AUTHORIZED"


def test_an_unknown_key_on_the_result_is_never_projected():
    """The projection is a whitelist: extra input keys cannot reach the output.

    This is the FIRST defence. The runtime guard below is the second, and exists
    for the day a future B decision adds a field by hand.
    """
    poisoned = _result()
    poisoned["risk_band"] = "HIGH"
    projection = B.build_patient_b_projection(
        authorization=_authorize(),
        result=poisoned,
        assessment=_assessment(),
        language="en",
    )
    assert "risk_band" not in json.dumps(projection)


def test_the_runtime_guard_refuses_a_forbidden_key():
    """The second defence, asserted directly on the guard itself."""
    with pytest.raises(ValueError, match="prohibited_key:risk_band"):
        B._assert_no_prohibited_content({"card": {"risk_band": "HIGH"}})


def test_the_runtime_guard_refuses_a_forbidden_concept_in_prose():
    """A forbidden idea smuggled into a string is still refused."""
    with pytest.raises(ValueError, match="prohibited_content"):
        B._assert_no_prohibited_content({"text": "This is your diagnosis."})


def test_result_set_guard_covers_the_required_exclusions():
    """The prohibition list itself must not silently shrink."""
    for required in (
        "raw_model_score",
        "bundle_dir_name",
        "protocol_id",
        "result_id",
        "assessment_id",
        "risk_band",
        "diagnosis",
        "treatment",
        "probability",
        "future_event_probability",
    ):
        assert required in B.PROHIBITED_KEYS, required


# --------------------------------------------------------------------------- #
# 4. The existing patient status-only path is untouched.
# --------------------------------------------------------------------------- #


def test_patient_status_only_renderer_still_takes_no_result():
    import inspect

    from backend.app.term1 import explanation_adapter

    signature = inspect.signature(explanation_adapter.render_patient_status)
    assert set(signature.parameters) == {"assessment", "snapshot", "language"}
    assert "result" not in signature.parameters


def test_the_b_candidate_does_not_import_the_patient_renderer():
    """B is a separate projection; it must not be wired into the status path."""
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[3]
        / "backend"
        / "app"
        / "term1"
        / "explanation_adapter.py"
    ).read_text(encoding="utf-8")
    assert "patient_b_candidate" not in source
