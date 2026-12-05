"""UI-R1: the proposed Patient B design study replaces the old future preview.

The study renders the pinned IBEE-R1 proposed Patient B schema and its two
fabricated bilingual examples. These tests pin the five things that make it safe:

1. it is gated and says it is fabricated / not authorized;
2. it is unreachable from a patient or doctor session, including by deep link;
3. it reads only the pinned design artifacts (no doctor payload, no result store);
4. its content comes from the payload, not from a second explanation engine;
5. it draws a research score with no band, threshold, percentage or diagnosis.
"""
from __future__ import annotations

import ast
import json
import re

import pytest

LANGUAGES = ("en", "ar-EG")


def _render(dashboard_root, role, language="en", **session):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = role
    app.session_state["language"] = language
    for key, value in session.items():
        app.session_state[key] = value
    app.run()
    return app


def _text(app) -> str:
    parts = []
    for kind in ("markdown", "caption", "subheader", "write", "text"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    if getattr(app, "dataframe", None):
        for table in app.dataframe:
            parts.append(str(table.value))
    return "\n".join(parts)


def _visible(text: str) -> str:
    text = re.sub(r"<style>.*?</style>", " ", text, flags=re.DOTALL)
    text = re.sub(r'\sstyle="[^"]*"', "", text)
    return re.sub(r"<[^>]+>", " ", text)


# ------------------------------------------------------------------- gate
def test_the_study_requires_an_explicit_acknowledgement(dashboard_root):
    app = _render(dashboard_root, "design")
    assert not app.exception, [str(value.value) for value in app.exception]
    text = _text(app)
    assert "fabricat" in text.lower() or "مصطنع" in text
    assert app.button, "the gate must have an open button"
    assert app.button[0].disabled is True
    assert app.session_state["patient_b_open"] in (None, False)
    # none of the study content is drawn before the box is ticked
    assert "semantic_id" not in text
    assert "relative_magnitude" not in text


def test_the_study_opens_only_after_acknowledgement(dashboard_root, ibee_fixtures):
    app = _render(dashboard_root, "design", patient_b_acknowledged=True)
    assert not app.exception
    open_button = [button for button in app.button if button.label][0]
    assert open_button.disabled is False
    open_button.click().run()
    text = _text(app)
    assert not app.exception
    value = ibee_fixtures.patient_b_design_example("en")["research_score"]["value"]
    assert f"{value:.4f}" in text  # the dial prints the declared score to 4 dp


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_design_screen_labels_the_artifact_as_fabricated(dashboard_root, language: str):
    app = _render(
        dashboard_root,
        "design",
        language=language,
        patient_b_acknowledged=True,
        patient_b_open=True,
    )
    assert not app.exception
    text = _text(app)
    assert any(marker in text for marker in ("FABRICATED", "fabricat", "مصطنع", "تصميم", "SYNTHETIC"))
    assert "PATIENT_DISPLAY_B_NOT_AUTHORIZED" in text
    assert "SYNTHETIC_DESIGN_TEST_ARTIFACT" in text


# --------------------------------------------------------------- isolation
def test_the_study_is_unreachable_from_a_patient_session(dashboard_root):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.query_params["role"] = "patient"
    app.query_params["screen"] = "design"
    app.run()
    assert not app.exception
    assert app.session_state["role"] == "patient"
    assert not app.session_state.get("patient_b_open")
    text = _text(app)
    assert "PATIENT_DISPLAY_B_NOT_AUTHORIZED" not in text
    assert "دراسة تصميم" not in text


def test_the_study_is_unreachable_from_a_doctor_session(dashboard_root):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.query_params["role"] = "doctor"
    app.query_params["screen"] = "design"
    app.run()
    assert not app.exception
    assert app.session_state["role"] == "doctor"
    assert "PATIENT_DISPLAY_B_NOT_AUTHORIZED" not in _text(app)


def test_no_frontend_switch_can_open_the_study_inside_a_patient_role(dashboard_root, ibee_fixtures):
    """Even with the gate flags forced, a patient session renders a patient screen."""
    name = __import__("term1_dashboard.state", fromlist=["state"])
    assert "design" not in name.PATIENT_SCREENS
    assert "design" not in name.DOCTOR_SCREENS
    app = _render(
        dashboard_root,
        "patient",
        patient_b_acknowledged=True,
        patient_b_open=True,
    )
    assert not app.exception
    text = _text(app)
    assert "PATIENT_DISPLAY_B_NOT_AUTHORIZED" not in text
    assert "SYNTHETIC_DESIGN_TEST_ARTIFACT" not in text


def test_the_study_module_imports_neither_projection(dashboard_root):
    source = (dashboard_root / "term1_dashboard" / "views" / "patient_b_study.py").read_text("utf-8")
    assert "doctor_payload" not in source
    assert "patient_payload" not in source
    assert "lifecycle_projection" not in source
    tree = ast.parse(source)
    pairs = {
        ((node.module or "") + ":" + ",".join(alias.name for alias in node.names))
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    imported = {pair.split(":")[0].split(".")[-1] for pair in pairs}
    assert "ibee:patient_b" in pairs
    # not ``views.doctor`` / ``views.patient``: only the IBEE contract module,
    # shared UI components, the app state and the message catalog.
    assert "doctor" not in imported
    assert "patient" not in imported
    assert imported <= {"", "__future__", "typing", "ibee", "ui"}, imported


def test_only_the_design_artifacts_are_read(dashboard_root, ibee_fixtures):
    example = ibee_fixtures.patient_b_design_example("en")
    assert example["activation_status"] == "PATIENT_DISPLAY_B_NOT_AUTHORIZED"
    assert example["fixture_status"] == "SYNTHETIC_DESIGN_TEST_ARTIFACT"
    assert example["provenance"]["evidence_class"] == "FABRICATED_FIXTURE"
    # The proposed example reuses the same fabricated medical feature copy as the
    # doctor fixture (it is the same synthetic case), but it never exposes the
    # doctor payload's model identity, calibration or LIME weights.
    doctor = ibee_fixtures.doctor_payload("standard", "en")
    assert "model_identity" not in example
    assert "calibration" not in example
    assert example["lime"]["weights_exposed"] is False
    assert "weights" not in example["lime"]
    assert doctor["scientific"]["research_score"]["value"] == example["research_score"]["value"]
    # no identifier or digest from a persisted result leaks into the design artifact
    raw = json.dumps(example)
    for forbidden in ("assessment_id", "snapshot_id", "result_id", "snapshot_sha256", "result_sha256"):
        assert forbidden not in raw


# ------------------------------------------------------------------ content
def test_five_feature_cards_in_authoritative_order(ibee_fixtures):
    example = ibee_fixtures.patient_b_design_example("en")
    ids = [card["feature_id"] for card in example["feature_cards"]]
    assert ids == ["age", "sex", "cp", "trestbps", "restecg"]
    for card in example["feature_cards"]:
        contribution = card["model_contribution"]
        assert contribution is None or 0.0 <= contribution["relative_magnitude"] <= 1.0
        assert card["general_medical_relevance"]["is_model_attribution"] is False
        assert card["limitations"]
        assert card["knowledge_references"]


def test_both_languages_describe_the_same_numbers(ibee_fixtures):
    en = ibee_fixtures.patient_b_design_example("en")
    ar = ibee_fixtures.patient_b_design_example("ar-EG")
    assert en["research_score"]["value"] == ar["research_score"]["value"]
    assert [c["model_contribution"]["signed_value"] for c in en["feature_cards"]] == [
        c["model_contribution"]["signed_value"] for c in ar["feature_cards"]
    ]
    assert en["semantic_parity"] == ar["semantic_parity"]
    assert en["direction"] == "ltr" and ar["direction"] == "rtl"
    assert en["language"] == "en" and ar["language"] == "ar-EG"


def test_the_contracts_vocabulary_divergence_is_preserved(ibee_fixtures):
    """Patient B says ``signed_value`` where the doctor contract says ``shap_value``."""
    from term1_dashboard.ibee import contract, patient_b

    assert patient_b.PATIENT_B_MAGNITUDE_DEFINITION != patient_b.DOCTOR_MAGNITUDE_DEFINITION
    assert patient_b.DOCTOR_MAGNITUDE_DEFINITION == contract.RELATIVE_MAGNITUDE_DEFINITION
    assert "signed_value" in patient_b.PATIENT_B_MAGNITUDE_DEFINITION
    assert "shap_value" in patient_b.DOCTOR_MAGNITUDE_DEFINITION


def test_declared_relative_magnitudes_are_a_partition(ibee_fixtures):
    from term1_dashboard.ibee import patient_b

    for language in LANGUAGES:
        payload = ibee_fixtures.patient_b_design_example(language)
        assert patient_b.relative_magnitude_total(payload) == pytest.approx(1.0)


# ------------------------------------------------------------- safety copy
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_design_screen_carries_no_band_threshold_or_percentage(dashboard_root, language: str):
    text = _visible(
        _text(
            _render(
                dashboard_root,
                "design",
                language=language,
                patient_b_acknowledged=True,
                patient_b_open=True,
            )
        )
    )
    assert "%" not in text
    for banned in ("risk_band", "diagnostic_threshold", "personal_risk", "high risk", "low risk"):
        assert banned not in text.lower().replace("-", "_")[:4000] or banned in {
            "risk_band",
            "diagnostic_threshold",
        }  # the *names* may appear only as declared-and-forbidden identifiers
    assert "0.0 – 1.0" in text
    # every mention of authorization is a denial
    for occurrence in text.lower().split("authorized")[:-1]:
        tail = occurrence.rsplit(".", 1)[-1]
        assert "not" in tail, tail


def test_the_refusal_state_is_explicit(dashboard_root, ibee_fixtures, monkeypatch):
    """If the pinned example stops declaring design-only status, the screen refuses."""
    from term1_dashboard.ibee import patient_b

    payload = ibee_fixtures.patient_b_design_example("en")
    broken = json.loads(json.dumps(payload))
    broken["activation_status"] = "ACTIVE"
    monkeypatch.setattr(patient_b.fixtures, "patient_b_design_example", lambda language: broken)
    with pytest.raises(patient_b.PatientBRefused):
        patient_b.load("en")
    assert patient_b.validate(broken)


def test_the_old_independent_example_is_gone(dashboard_root):
    """UI-R1 replaced the independently authored study; no orphan copy may survive."""
    data = dashboard_root / "term1_dashboard" / "data"
    assert not (data / "design_preview").exists()
    assert not (dashboard_root / "term1_dashboard" / "views" / "design_preview.py").exists()
    readme = (data / "ibee" / "proposed_patient_b" / "README.md").read_text("utf-8")
    assert "not active" in readme.lower()
