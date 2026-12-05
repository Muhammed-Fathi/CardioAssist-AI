"""UI01: the future-patient design preview is a separate, gated component.

The preview exists to show the React/Flutter teams a layout. It must be
impossible to mistake for the patient app or for real output, so these tests
check the gate, the label set, the data source and the wording.
"""
from __future__ import annotations

import json

import pytest

LANGUAGES = ("en", "ar-EG")


def _render(dashboard_root, role, screen=None, language="en", **session):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = role
    app.session_state["language"] = language
    if screen:
        app.session_state["patient_screen" if role == "patient" else "doctor_screen"] = screen
    for key, value in session.items():
        app.session_state[key] = value
    app.run()
    return app


def _visible(text: str) -> str:
    """Drop stylesheets and inline styles: layout CSS legitimately uses %."""
    import re

    text = re.sub(r"<style>.*?</style>", " ", text, flags=re.DOTALL)
    text = re.sub(r'\sstyle="[^"]*"', "", text)
    return re.sub(r"<[^>]+>", " ", text)


def _text(app) -> str:
    parts = []
    for kind in ("markdown", "caption", "subheader", "write", "text"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    return "\n".join(parts)


def test_design_preview_requires_an_explicit_acknowledgement(dashboard_root):
    app = _render(dashboard_root, "design")
    assert not app.exception
    text = _text(app)
    assert "fabricat" in text.lower()
    # the study content is not reachable before the box is ticked
    assert "relative magnitude" not in text.lower()
    buttons = [button for button in app.button]
    assert buttons, "the gate must have an open button"
    assert buttons[0].disabled is True
    assert app.session_state["design_open"] in (None, False)


def test_design_preview_opens_only_after_acknowledgement(dashboard_root):
    app = _render(dashboard_root, "design", design_acknowledged=True)
    assert not app.exception
    buttons = [button for button in app.button if button.label]
    open_button = buttons[0]
    assert open_button.disabled is False
    open_button.click().run()
    text = _text(app)
    assert "0.4110" in text  # the dial prints the fabricated score to 4 dp
    assert "fabricated" in text.lower() or "design study" in text.lower()


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_design_screen_says_fabricated(dashboard_root, language: str):
    app = _render(dashboard_root, "design", language=language, design_acknowledged=True, design_open=True)
    assert not app.exception
    text = _text(app)
    markers = ("FABRICATED", "fabricat", "مُختلق", "مصطنع", "تصميم")
    assert any(marker in text for marker in markers), text[:400]
    # the fabricated example id and score are present, i.e. the study is real UI
    assert "0.4110" in text


def test_design_preview_reads_only_the_fabricated_example(dashboard_root, ibee_fixtures):
    example = json.loads(
        (dashboard_root / "term1_dashboard" / "data" / "design_preview" / "patient_future_example.json").read_text("utf-8")
    )
    assert example["status"] == "DESIGN_ONLY_FABRICATED"
    doctor = ibee_fixtures.doctor_payload("standard", "en")
    # not the doctor score, not the doctor attributions, not the doctor LIME
    assert example["research_score"]["value"] != doctor["scientific"]["research_score"]["value"]
    doctor_values = {item["value"] for item in doctor["scientific"]["shap"]["attributions"]}
    example_values = {feature["shap_value"] for feature in example["features"]}
    assert doctor_values != example_values
    assert example["research_score"]["value"] == pytest.approx(0.41095956594133487)


def test_design_preview_lists_all_five_features_with_magnitudes(dashboard_root, ibee_fixtures):
    example = ibee_fixtures.design_preview_example()
    ids = [feature["feature_id"] for feature in example["features"]]
    assert ids == ["age", "sex", "cp", "trestbps", "restecg"]
    for feature in example["features"]:
        assert 0.0 <= feature["relative_magnitude"] <= 1.0
    assert sum(feature["relative_magnitude"] for feature in example["features"]) == pytest.approx(1.0)


def test_design_preview_is_unreachable_from_the_patient_role(dashboard_root):
    """A patient deep link to the design area must land on a patient screen."""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.query_params["role"] = "patient"
    app.query_params["screen"] = "design"
    app.run()
    assert not app.exception
    assert app.session_state["role"] == "patient"
    assert "design_open" not in app.session_state or not app.session_state["design_open"]
    text = _text(app)
    assert "fabricated" not in text.lower()


def test_design_preview_never_calls_itself_the_patient_app(dashboard_root, catalog):
    """The gate says so, and the open study repeats it in its banner."""
    gate = _visible(_text(_render(dashboard_root, "design")))
    assert catalog.message("design.not_patient_app", "en") in gate

    study = _visible(_text(_render(dashboard_root, "design", design_acknowledged=True, design_open=True)))
    assert catalog.message("design.not_patient_app", "en") in study or catalog.message("design.banner", "en") in study
    text = study
    # every mention of authorization is a denial
    for occurrence in text.lower().split("authorized")[:-1]:
        tail = occurrence.rsplit(".", 1)[-1]
        assert "not" in tail, tail


def test_design_preview_score_is_on_a_zero_to_one_scale(dashboard_root):
    text = _visible(_text(_render(dashboard_root, "design", design_acknowledged=True, design_open=True)))
    assert "0.0 – 1.0" in text or "zero" in text.lower()
    assert "%" not in text
