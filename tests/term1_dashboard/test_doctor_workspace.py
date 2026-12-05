"""UI02: the doctor workspace screens that are not the scientific result.

The dashboard, the assessment detail, the review-and-follow-up preview, the
notification feed and the durable-history design all share one rule: they may
*show* the scientific payload, but they may never add a clinical judgement to
it, and every interaction is simulated.
"""
from __future__ import annotations

import re

import pytest

LANGUAGES = ("en", "ar-EG")
DOCTOR_SCREENS = ("dashboard", "assessment", "review", "notifications", "history")


def _render(dashboard_root, screen, language="en", **session):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = "doctor"
    app.session_state["language"] = language
    app.session_state["doctor_screen"] = screen
    for key, value in session.items():
        app.session_state["doctor_scenario" if key == "scenario" else key] = value
    app.run()
    return app


def _text(app) -> str:
    parts = []
    for kind in ("markdown", "caption", "subheader", "write", "text", "title", "header", "info", "success", "error", "warning"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    for table in getattr(app, "dataframe", []):
        parts.append(str(table.value))
    return "\n".join(parts)


def _visible(text: str) -> str:
    text = re.sub(r"<style>.*?</style>", " ", text, flags=re.DOTALL)
    text = re.sub(r'\sstyle="[^"]*"', "", text)
    return re.sub(r"<[^>]+>", " ", text)


@pytest.mark.parametrize("screen", DOCTOR_SCREENS)
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_doctor_screen_renders_without_error(dashboard_root, screen, language):
    app = _render(dashboard_root, screen, language)
    assert not app.exception, [str(value.value) for value in app.exception]
    assert _visible(_text(app)).strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_doctor_dashboard_is_labelled_research_only(dashboard_root, catalog, language):
    text = _visible(_text(_render(dashboard_root, "dashboard", language)))
    assert catalog.message("doctor.dashboard.research_only", language) in text
    assert catalog.message("app.demo_banner", language) in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_doctor_dashboard_lists_the_demo_subject(dashboard_root, catalog, language):
    app = _render(dashboard_root, "dashboard", language)
    text = _visible(_text(app))
    assert catalog.message("doctor.dashboard.demo_subject", language) in text
    # the assessment table is a wide dataframe, so read its cells rather than
    # its (truncated) string rendering
    cells = [str(value) for table in app.dataframe for value in table.value.to_numpy().ravel()]
    assert "PENDING_REVIEW" in cells


@pytest.mark.parametrize("language", LANGUAGES)
def test_assessment_screen_shows_the_immutable_snapshot(dashboard_root, ibee_fixtures, catalog, language):
    snapshot = ibee_fixtures.presentation_input()["snapshot"]
    text = _visible(_text(_render(dashboard_root, "assessment", language)))
    assert snapshot["snapshot_sha256"] in text
    assert snapshot["panel"]["panel_id"] in text
    assert snapshot["panel"]["panel_contract_sha256"] in text
    assert catalog.message("doctor.assessment.snapshot_note", language) in text
    # the report is a fabricated page, and it says so
    assert catalog.message("doctor.assessment.fabricated_stamp", language) in text
    assert catalog.message("doctor.assessment.report_unavailable", language) in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_manual_scenario_shows_manual_provenance(dashboard_root, ibee_fixtures, language):
    payload = ibee_fixtures.doctor_payload("standard", language)
    assert payload["source"]["mode"] == "manual"
    text = _visible(_text(_render(dashboard_root, "assessment", language, scenario="standard")))
    assert "patient_manual" in text
    for feature in ("age", "sex", "cp", "trestbps", "restecg"):
        assert feature in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_review_screen_states_every_action_is_simulated(dashboard_root, catalog, language):
    text = _visible(_text(_render(dashboard_root, "review", language)))
    assert catalog.message("common.simulated_action", language) in text
    assert catalog.message("doctor.review.prescription_note", language) in text


def test_review_actions_write_only_to_the_session(dashboard_root, catalog):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = "doctor"
    app.session_state["language"] = "en"
    app.session_state["doctor_screen"] = "review"
    app.run()
    assert not app.exception
    submit = [button for button in app.button if button.label == catalog.message("doctor.review.submit", "en")]
    assert submit, [button.label for button in app.button]
    submit[0].click().run()
    decision = app.session_state["review_decision"]
    assert decision in {"ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"}, decision
    text = _visible(_text(app))
    assert catalog.message("doctor.review.recorded", "en", decision=decision) in text
    # nothing was sent anywhere: the notice is still on screen
    assert "session" in text.lower()


def test_review_screen_never_presents_pending_as_accepted(dashboard_root, catalog):
    text = _visible(_text(_render(dashboard_root, "assessment", "en")))
    assert catalog.message("patient.lifecycle.pending_is_not_accepted", "en") in text
    for sentence in re.split(r"[.!?]\s", text):
        if re.search(r"\bACCEPTED\b", sentence):
            assert re.search(r"\b(not|never|simulat|pending)\b", sentence, re.IGNORECASE), sentence


@pytest.mark.parametrize("language", LANGUAGES)
def test_notifications_and_history_are_design_only(dashboard_root, catalog, language):
    for screen, keys in (
        ("notifications", ("doctor.notif.lead",)),
        ("history", ("doctor.history.lead",)),
    ):
        text = _visible(_text(_render(dashboard_root, screen, language)))
        for key in keys:
            assert catalog.message(key, language) in text, (screen, key)


@pytest.mark.parametrize("language", LANGUAGES)
def test_doctor_screens_carry_no_patient_self_assessment_copy(dashboard_root, language):
    for screen in DOCTOR_SCREENS:
        text = _visible(_text(_render(dashboard_root, screen, language))).lower()
        for forbidden in ("your personal probability", "you have coronary", "self-assessment is"):
            assert forbidden not in text, (screen, forbidden)


def test_prescription_preview_has_no_real_drug_or_dose(dashboard_root):
    """An educational prescription preview must not look like a prescription."""
    text = _visible(_text(_render(dashboard_root, "review", "en"))).lower()
    for drug in ("statin", "aspirin", "mg", "beta blocker", "ace inhibitor"):
        assert drug not in text, drug
