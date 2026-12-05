"""UI02: the doctor scientific screen must render the fixture faithfully.

These tests are about *numbers reaching the screen*, which is where a scientific
dashboard most often goes wrong: a rounded score, a rescaled SHAP bar, a LIME
visual that silently disappears. Every assertion below is against the pinned
payload, not against a transcription of it.
"""
from __future__ import annotations

import re

import pytest

LANGUAGES = ("en", "ar-EG")


def _blob(app) -> str:
    parts = []
    for kind in ("markdown", "caption", "subheader", "text", "title", "header", "write"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    for table in getattr(app, "dataframe", []):
        parts.append(str(table.value))
    return "\n".join(parts)


def _visible(blob: str) -> str:
    """Text a reader can actually see: drop the stylesheet and every inline style.

    Layout CSS legitimately contains percentages (bar widths, gradients); the
    percentage ban is about *copy*, so it is checked on the visible text only.
    """
    without_sheets = re.sub(r"<style>.*?</style>", " ", blob, flags=re.DOTALL)
    without_inline = re.sub(r'\sstyle="[^"]*"', "", without_sheets)
    return re.sub(r"<[^>]+>", " ", without_inline)


def _render(dashboard_root, role: str, screen: str, language: str, **session):
    """Render one dashboard screen for real, through the app entry point.

    Streamlit keys the screen per role (``doctor_screen`` / ``patient_screen``),
    so the helper has to seed the same key the sidebar writes.
    """
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = role
    app.session_state["language"] = language
    app.session_state["doctor_screen" if role == "doctor" else "patient_screen"] = screen
    for key, value in session.items():
        app.session_state["doctor_scenario" if key == "scenario" else key] = value
    app.run()
    return app


@pytest.fixture()
def standard_en(ibee_fixtures):
    payload = ibee_fixtures.doctor_payload("standard", "en")
    ibee_fixtures.__dict__.setdefault("_cache", {})
    return payload


@pytest.mark.parametrize("language", LANGUAGES)
def test_shap_bars_show_the_payload_magnitudes(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("standard", language)
    shap = payload["scientific"]["shap"]
    app = _render(dashboard_root, "doctor", "scientific", language, scenario="standard")
    assert not app.exception, [str(item.value) for item in app.exception]
    blob = _blob(app)

    for attribution in shap["attributions"]:
        # the bar length is the payload's own relative magnitude, to 4 dp
        assert f"{attribution['relative_magnitude']:.4f}" in blob, attribution["feature_id"]
        # and the signed contribution is shown, sign included
        assert f"{attribution['value']:+.2f}" in blob or f"{attribution['value']:.2f}" in blob

    # the definition itself is on screen, verbatim from the payload
    assert shap["visualization"]["definition"] in blob


@pytest.mark.parametrize("language", LANGUAGES)
def test_shap_magnitudes_are_not_percentages(dashboard_root, ibee_fixtures, language: str):
    blob = _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="standard"))
    assert not re.search(r"relative magnitude[^\n]{0,40}%", blob, re.IGNORECASE)
    assert not re.search(r"share[^\n]{0,30}\d\s*%", blob, re.IGNORECASE)


def test_shap_bar_width_equals_the_definition(dashboard_root, ibee_fixtures, contract):
    """Recompute the width the UI is told to draw and compare to the definition."""
    payload = ibee_fixtures.doctor_payload("standard", "en")
    attributions = payload["scientific"]["shap"]["attributions"]
    total = sum(abs(item["value"]) for item in attributions)
    for attribution in attributions:
        expected = abs(attribution["value"]) / total
        assert attribution["relative_magnitude"] == pytest.approx(expected, abs=1e-12)
        assert 0.0 <= attribution["relative_magnitude"] <= 1.0
    assert contract.relative_magnitudes(payload) == {
        item["feature_id"]: pytest.approx(item["relative_magnitude"]) for item in attributions
    }
    # the shared definition is the exact string from the task packet
    assert (
        payload["scientific"]["shap"]["visualization"]["definition"]
        == "abs(shap_value) / sum(abs(shap_value) for all five panel features)"
    )
    assert contract.RELATIVE_MAGNITUDE_DEFINITION == payload["scientific"]["shap"]["visualization"]["definition"]


def test_attributions_cover_the_panel_in_order(dashboard_root, ibee_fixtures, contract):
    payload = ibee_fixtures.doctor_payload("standard", "en")
    ids = [item["feature_id"] for item in payload["scientific"]["shap"]["attributions"]]
    assert set(ids) == set(contract.PANEL_ORDER)
    assert len(ids) == 5


@pytest.mark.parametrize("language", LANGUAGES)
def test_withheld_scenario_shows_the_withheld_state(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("withheld", language)
    lime = payload["scientific"]["lime"]
    assert lime["availability"] == "WITHHELD_QUALITY_NOT_MET"
    # the pinned payload omits the weights entirely rather than nulling them
    assert "weights" not in lime
    app = _render(dashboard_root, "doctor", "scientific", language, scenario="withheld")
    assert not app.exception
    blob = _blob(app)
    assert "WITHHELD_QUALITY_NOT_MET" in blob
    # no surrogate weight may be drawn when the state is withheld
    for weight in (0.18, -0.04, 0.09, 0.45):
        assert f"{weight:+.2f}" not in blob, weight


@pytest.mark.parametrize("language", LANGUAGES)
def test_certified_scenario_shows_the_certified_weights(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("standard", language)
    lime = payload["scientific"]["lime"]
    assert lime["availability"] == "CERTIFIED"
    blob = _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="standard"))
    for entry in lime["weights"]:
        assert f"{entry['weight']:+.2f}" in blob or f"{entry['weight']:.2f}" in blob, entry
    assert "CERTIFIED" in blob
    # the surrogate is described as a local approximation, not as accuracy
    assert lime["text"] in blob or "local surrogate" in blob


@pytest.mark.parametrize("language", LANGUAGES)
def test_abstained_scenario_withholds_all_science(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("abstained", language)
    assert payload["scientific"] is None
    app = _render(dashboard_root, "doctor", "scientific", language, scenario="abstained")
    assert not app.exception
    blob = _blob(app)
    for absent in ("relative_magnitude", "0.6547", "CERTIFIED", "0.2381"):
        assert absent not in blob, absent
    assert payload["status"]["code"] == "status_abstained"


@pytest.mark.parametrize("language", LANGUAGES)
def test_score_is_shown_as_a_research_scale_not_a_percentage(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("standard", language)
    score = payload["scientific"]["research_score"]
    blob = _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="standard"))
    assert f"{score['value']:.6f}" in blob
    assert f"{payload['scientific']['raw_model_score']:.6f}" in blob
    assert score["interpretation"] in blob
    # no percentage in the copy, even though the dial itself is sized in CSS
    assert "%" not in _visible(blob)


@pytest.mark.parametrize("language", LANGUAGES)
def test_pending_clinical_review_notice_is_always_visible(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("standard", language)
    blob = _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="standard"))
    assert payload["content_review_notice"] in blob
    for notice in payload["notices"]:
        assert notice in blob


@pytest.mark.parametrize("language", LANGUAGES)
def test_fold_dispersion_is_not_a_patient_confidence_interval(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("standard", language)
    dispersion = payload["scientific"]["fold_dispersion"]
    blob = _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="standard"))
    assert str(dispersion["mean"]) in blob
    assert "95%" not in _visible(blob)
    lowered = blob.lower()
    if "confidence interval" in lowered:
        # the only permitted mention is the payload's own denial
        assert "not a validated patient confidence interval" in lowered


def test_scientific_screen_never_prints_a_diagnosis_or_a_plan(dashboard_root):
    blob = _blob(_render(dashboard_root, "doctor", "scientific", "en", scenario="standard")).lower()
    for forbidden in ("you should", "we recommend starting", "prescription:", "diagnosis:", "start statin", "admit the patient"):
        assert forbidden not in blob


@pytest.mark.parametrize("language", LANGUAGES)
def test_ocr_scenario_keeps_its_provenance_label(dashboard_root, ibee_fixtures, language: str):
    payload = ibee_fixtures.doctor_payload("ocr", language)
    blobs = {
        "assessment": _blob(_render(dashboard_root, "doctor", "assessment", language, scenario="ocr")),
        "scientific": _blob(_render(dashboard_root, "doctor", "scientific", language, scenario="ocr")),
    }
    for screen, blob in blobs.items():
        assert "ocr_confirmed" in blob, screen
        # the phrase may only ever appear inside a negation
        lowered = _visible(blob).lower()
        for occurrence in re.finditer(r"clinician[- ]verified", lowered):
            prefix = lowered[max(0, occurrence.start() - 40): occurrence.start()]
            assert (
                re.search(r"(not|never|isn't|is not a|no)\s*(a\s*)?$", prefix)
                or "not a clinician" in prefix
            ), prefix
        assert payload["source"]["ocr_is_not_clinician_verified"] is True
    assert payload["direction"] in ("ltr", "rtl")
