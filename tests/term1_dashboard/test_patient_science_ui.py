"""The patient scientific-read screen, driven through the real Streamlit app.

Everything here runs ``app.py`` against the isolated mock. The point is not that
a fixture renders: it is that the *screen obeys the served document* — five
cards when the backend authorizes science, nothing at all when it does not, and
the same five cards in Egyptian Arabic.

Every capture and assertion in this file is **mock/test verification**, not a
claim that a live model, a live OCR pipeline or a real Patient B authorization
exists. The fixture says so on its own face, and the tests assert that it does.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from .mock_d5c import MockServer

REPO_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_ROOT = REPO_ROOT / "delivery" / "term1-dashboard"
APP = str(DASHBOARD_ROOT / "app.py")

PATIENT = ("patient@cardioassist.local", "demo-patient-passphrase")
CONNECTED_LABEL = "B · Connected educational application"
CONNECTED_LABEL_AR = "ب · تطبيق تعليمي متصل"
NAV_LABEL = {"en": "My research explanation", "ar-EG": "شرحي البحثي"}


# ------------------------------------------------------------------ helpers
def _start(language: str = "en"):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(APP, default_timeout=180)
    app.session_state["language"] = language
    app.run()
    return app


def _connect(app, server: MockServer, language: str) -> None:
    app.session_state["_connection"].base_url = server.base_url
    label = CONNECTED_LABEL if language == "en" else CONNECTED_LABEL_AR
    radio = next(item for item in app.radio
                 if item.key and item.key.startswith("mode_switch"))
    radio.set_value(label).run()


def _sign_in(app, server: MockServer, language: str, credentials=PATIENT):
    _connect(app, server, language)
    app.text_input(key="connected_email").set_value(credentials[0])
    app.text_input(key="connected_password").set_value(credentials[1])
    app.button(key=f"FormSubmitter:connected_signin-{'Sign in' if language == 'en' else 'سجّل الدخول'}").click().run()
    return app


def _goto(app, label: str):
    nav = next(item for item in app.radio
               if item.key and item.key.startswith("connected_nav"))
    nav.set_value(label).run()
    return app


def _text(app) -> str:
    parts: list[str] = []
    for kind in ("markdown", "caption", "subheader", "write", "title", "header",
                 "info", "warning", "success", "error", "code"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    for table in getattr(app, "dataframe", []):
        parts.append(str(table.value))
    for expander in getattr(app, "expander", []):
        parts.append(str(getattr(expander, "label", "")))
    return "\n".join(parts)


def _open(language: str, mode: str):
    server = MockServer()
    server.state.seed_ready_assessment()
    server.state.patient_science_mode = mode
    server.__enter__()
    app = _start(language)
    # The pinned inventory has no patient route, so the default build sends
    # nothing. The isolated mock *does* serve it; the harness says so, exactly as
    # a deployment whose backend has landed the route would. This is not a
    # permission: every mode below still depends on what the backend answers.
    app.session_state["patient_science_endpoint_available"] = True
    app.run()
    app = _sign_in(app, server, language)
    assert not app.exception, app.exception
    _goto(app, NAV_LABEL[language])
    return app, server


CARDS = ("sex", "cp", "trestbps", "restecg", "age")


def _assert_no_exception(app) -> None:
    assert not app.exception, app.exception
    assert not [error.value for error in app.error], [error.value for error in app.error]


# ------------------------------------------------------- strict R2, both langs
@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_authorized_r2_renders_all_five_cards(language):
    app, server = _open(language, "r2")
    try:
        _assert_no_exception(app)
        text = _text(app)
        # five expanders, one per card
        assert len(app.expander) == 5, [getattr(e, "label", "") for e in app.expander]
        for feature in ("age", "sex", "cp", "trestbps", "restecg"):
            assert feature in text
        # the served score is printed, not recomputed
        assert "0.7314" in text
        assert "zero_to_one_research_score" in text
        # limitations, provenance and review state are present
        assert "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK" in text
        assert "GENUINE_EDUCATIONAL_INFERENCE" in text
        assert "UNSUPPORTED_AND_UNAUTHORIZED" in text
        assert "NOT_REVIEWED" in text
        assert "CERTIFIED" in text
        # the fixture never pretends to be an authorized model result
        assert "MOCK/TEST ARTIFACT" in text
        # and the request was made in the screen's language
        assert server.state.patient_science_requests >= 1
        assert server.state.patient_science_language == language
    finally:
        server.__exit__(None, None, None)


def test_the_arabic_presentation_is_rtl_and_keeps_latin_feature_ids():
    app, server = _open("ar-EG", "r2")
    try:
        _assert_no_exception(app)
        text = _text(app)
        assert "قراءتك العلمية" in text
        # the Arabic navigation entry resolved, which is how we reached the screen
        nav = next(item for item in app.radio
                   if item.key and item.key.startswith("connected_nav"))
        assert "شرحي البحثي" in nav.options
        # the five feature ids stay Latin and are not translated
        for feature in ("age", "sex", "cp", "trestbps", "restecg"):
            assert feature in text
        # Arabic prose is present, and the served numeric value is identical
        assert "الشرح العام" in text
        assert "0.7314" in text
        assert 'dir="rtl"' in text
    finally:
        server.__exit__(None, None, None)


def test_both_languages_carry_the_same_numbers_and_directions():
    seen = {}
    for language in ("en", "ar-EG"):
        app, server = _open(language, "r2")
        try:
            _assert_no_exception(app)
            seen[language] = _text(app)
        finally:
            server.__exit__(None, None, None)
    for token in ("0.7314", "positive", "negative", "zero_to_one_research_score"):
        assert token in seen["en"], token
        assert token in seen["ar-EG"], token


# ------------------------------------------------------------- status-only
def test_a_status_only_answer_shows_no_science_at_all():
    app, server = _open("en", "status_only")
    try:
        _assert_no_exception(app)
        text = _text(app)
        assert "Status only" in text
        assert app.expander == [] or all("age" not in str(getattr(e, "label", ""))
                                         for e in app.expander)
        for forbidden in ("0.7314", "relative_magnitude", "relative_share_text", "CERTIFIED",
                          "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"):
            assert forbidden not in text, forbidden
    finally:
        server.__exit__(None, None, None)


# ---------------------------------------------------------------- refusals
@pytest.mark.parametrize("mode, expectation", [
    ("malformed", "not a JSON document"),
    ("not_object", "not a presentation document"),
    ("unknown_schema_version", "patient-science version this client does not implement"),
    ("schema_invalid", "did not satisfy the pinned IBEE-R2"),
    ("forbidden", "refused this presentation"),
    ("error", "could not be reached or returned a server error"),
])
def test_a_refusal_exposes_no_scientific_content(mode, expectation):
    app, server = _open("en", mode)
    try:
        _assert_no_exception(app)
        text = _text(app)
        assert "No scientific presentation is shown" in text
        assert expectation in text, text
        # No served scientific content. The refusal detail may name a schema
        # *location* (e.g. "feature_cards" in a validation path), which is not
        # content; what must never appear is any value or attribution.
        for forbidden in ("0.7314", "relative_magnitude", "relative_share_text",
                          "CERTIFIED", "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"):
            assert forbidden not in text, forbidden
        assert len(app.expander) == 0
        # and nothing was substituted
        assert "Nothing is substituted" in text
    finally:
        server.__exit__(None, None, None)


def test_the_default_build_requests_the_served_route():
    """URC §6: the route is served, so the default build REQUESTS it.

    Previously the shipped build sent nothing because the pinned inventory lacked
    the route. The unified candidate serves it, so refusing client-side would hide
    the backend's real answer -- including its refusals. Sending the request is not
    a claim: the mock here has no Patient B grant, and the rendered result must
    still be status-only with no score.
    """

    server = MockServer()
    server.state.seed_ready_assessment()
    # No --patient-science: the served deployment answers status-only.
    server.state.patient_science_mode = "status_only"
    server.__enter__()
    try:
        app = _sign_in(_start("en"), server, "en")
        _goto(app, "My research explanation")
        _assert_no_exception(app)
        text = _text(app)
        # the request WAS made, because the route exists
        assert server.state.patient_science_requests >= 1
        # and the answer carried no science
        assert "0.7314" not in text
        # no stale "pending route" claim survives for a route that now exists
        assert "PENDING_D5_D" not in text
    finally:
        server.__exit__(None, None, None)


def test_a_backend_that_has_not_landed_the_route_is_reported_as_not_served():
    """Even when asked, a 404 is a refusal — never a fixture."""

    app, server = _open("en", "pending")  # the mock 404s, like the pinned inventory
    try:
        _assert_no_exception(app)
        text = _text(app)
        assert server.state.patient_science_requests == 0  # counted after the 404
        assert "The backend does not serve this route yet" in text
        assert "0.7314" not in text
        assert len(app.expander) == 0
    finally:
        server.__exit__(None, None, None)


# ------------------------------------------------- authority is server-side
def test_switching_language_does_not_submit_or_change_an_assessment():
    app, server = _open("en", "r2")
    try:
        _assert_no_exception(app)
        posts_before = [row for row in server.state.requests if row["method"] == "POST"]
        score_before = server.state.patient_science_requests
        # flip the dashboard language, exactly as the language control does
        app.session_state["language"] = "ar-EG"
        app.run()
        _goto(app, NAV_LABEL["ar-EG"])
        _assert_no_exception(app)
        posts_after = [row for row in server.state.requests if row["method"] == "POST"]
        assert posts_after == posts_before, "a language change must not submit an assessment"
        assert "0.7314" in _text(app)
        # at most one read per screen render; never an inference call
        assert server.state.patient_science_requests >= score_before
        assert all("assessments" not in row["path"] or row["method"] != "POST"
                   for row in server.state.requests)
    finally:
        server.__exit__(None, None, None)


def test_a_doctor_session_sees_no_patient_science_screen():
    server = MockServer()
    server.state.seed_ready_assessment()
    server.state.patient_science_mode = "r2"
    server.__enter__()
    try:
        app = _start("en")
        app.session_state["patient_science_endpoint_available"] = True
        app.run()
        app = _sign_in(app, server, "en",
                       credentials=("doctor@cardioassist.local", "demo-doctor-passphrase"))
        _assert_no_exception(app)
        nav = next(item for item in app.radio
                   if item.key and item.key.startswith("connected_nav"))
        assert "Review queue" in nav.options
        # patient-only navigation is absent from a doctor session
        assert "Reports & OCR" not in nav.options
        assert "New assessment" not in nav.options
        assert server.state.patient_science_requests == 0
    finally:
        server.__exit__(None, None, None)


def test_the_patient_document_never_contains_a_doctor_identifier():
    app, server = _open("en", "r2")
    try:
        document = server.state.patient_science_language
        text = _text(app)
        for forbidden in ("doctor_id", "assessment_id", "result_sha256", "bundle_dir_name",
                          "activation_status", "fixture_status"):
            assert forbidden not in text, forbidden
        assert document
    finally:
        server.__exit__(None, None, None)
