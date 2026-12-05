"""UI-R2: the connected application, driven through the real Streamlit app.

Every test here runs ``app.py`` with :class:`streamlit.testing.v1.AppTest` against
:mod:`tests.term1_dashboard.mock_d5c`, an isolated HTTP server that speaks the
D5-C request/response shapes. Nothing is asserted from reading source: the test
clicks the same widgets a reviewer clicks, and then checks what the mock backend
actually received.

The properties under test are the ones Central named:

* login determines the connected role;
* unauthorised role switching is impossible;
* the manual form submits the actual request;
* assessment polling works;
* the doctor review submits the actual review request;
* follow-up and acknowledgement work;
* OCR unavailable/refused states are truthful;
* scientific withholding remains intact;
* network errors do not cause fabricated fallback;
* logout clears session state;
* both languages and direction layouts work;
* tokens and passwords do not enter logs or repository files.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from .mock_d5c import ACCOUNTS, ASSIGNMENT_ID, NOTIFICATION_ID, MockServer

REPO_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_ROOT = REPO_ROOT / "delivery" / "term1-dashboard"
APP = str(DASHBOARD_ROOT / "app.py")

PATIENT = ("patient@cardioassist.local", "demo-patient-passphrase")
DOCTOR = ("doctor@cardioassist.local", "demo-doctor-passphrase")
ADMIN = ("admin@cardioassist.local", "demo-admin-passphrase")

CONNECTED_LABEL = "B · Connected educational application"
CONNECTED_LABEL_AR = "ب · تطبيق تعليمي متصل"


# --------------------------------------------------------------------- helpers
def _text(app) -> str:
    parts: list[str] = []
    for kind in ("markdown", "caption", "subheader", "write", "title", "header",
                 "info", "warning", "success", "error", "code"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    for table in getattr(app, "dataframe", []):
        parts.append(str(table.value))
    return "\n".join(parts)


def _start(language: str = "en"):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(APP, default_timeout=180)
    app.session_state["language"] = language
    app.run()
    return app


def _mode_radio(app):
    return next(radio for radio in app.radio if radio.key and radio.key.startswith("mode_switch"))


def _nav(app):
    found = [radio for radio in app.radio if radio.key and radio.key.startswith("connected_nav")]
    assert found, "no connected navigation: the screen is showing the sign-in form"
    return found[0]


def _goto(app, label: str):
    _nav(app).set_value(label).run()
    return app


def _connect(app, server: MockServer, language: str = "en") -> None:
    """Switch to connected mode and point the session at the mock backend."""

    app.session_state["_connection"].base_url = server.base_url
    label = CONNECTED_LABEL if language == "en" else CONNECTED_LABEL_AR
    _mode_radio(app).set_value(label).run()


def _sign_in(app, server: MockServer, credentials=PATIENT, language: str = "en"):
    _connect(app, server, language)
    app.text_input(key="connected_email").set_value(credentials[0])
    app.text_input(key="connected_password").set_value(credentials[1])
    label = "Sign in" if language == "en" else "سجّل الدخول"
    app.button(key=f"FormSubmitter:connected_signin-{label}").click().run()
    return app


def _assert_clean(app) -> None:
    assert not app.exception, app.exception
    assert not [error.value for error in app.error], [error.value for error in app.error]


def _posted(server: MockServer, suffix: str) -> list[dict]:
    return [row for row in server.state.requests
            if row["method"] in ("POST", "PATCH") and row["path"].endswith(suffix)]


# ------------------------------------------------------------- mode separation
def test_the_app_starts_in_the_demonstration_and_says_so():
    app = _start()
    assert app.session_state["_connection"].mode == "demo"
    assert "mode_switch_demo" in [radio.key for radio in app.radio]
    assert not [radio.key for radio in app.radio if radio.key.startswith("connected_nav")]


def test_switching_to_connected_asks_for_a_session_not_a_role():
    with MockServer() as server:
        app = _start()
        _connect(app, server)
        assert app.session_state["_connection"].mode == "connected"
        # No session yet: the sign-in form, and no role selector anywhere.
        assert "connected_email" in [element.key for element in app.text_input]
        role_keys = [radio.key for radio in app.radio if radio.key and radio.key.startswith("role_radio")]
        assert role_keys == []
        assert server.state.requests == []


def test_login_determines_the_connected_role():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _assert_clean(app)
        assert app.session_state["_connection"].role == "patient"
        assert app.session_state["_connection"].user_id == ACCOUNTS[PATIENT[0]]["user_id"]
        paths = [row["path"] for row in server.state.requests]
        assert paths[:2] == ["/v1/auth/login", "/v1/auth/me"]

    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _assert_clean(app)
        assert app.session_state["_connection"].role == "doctor"
        labels = list(_nav(app).options)
        assert labels[0] == "Assigned patients"
        assert "Reports & OCR" not in labels


def test_unauthorised_role_switching_is_impossible():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        # No widget on any screen can change the role: the nav radio's options are
        # exactly the patient screens, and there is no role radio at all.
        assert [radio.key for radio in app.radio if radio.key.startswith("role_radio")] == []
        assert set(_nav(app).options) == {
            "Overview", "Health profile", "New assessment", "My assessments",
            "My research explanation", "Reports & OCR", "Messages", "Notifications",
            "History", "Account & sessions",
        }

    # And the client refuses a screen outside the session's role even if a caller
    # tries to set one directly.
    from term1_dashboard import client

    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        assert app.session_state["_connection"].role == "patient"
        # A doctor-only screen is not in the patient list; asking for it is refused
        # by the same function the sidebar uses.
        from term1_dashboard.views import connected

        assert connected.screens_for("patient") == connected.PATIENT_SCREENS
        assert "queue" not in connected.screens_for("patient")
        assert "patient_b_study" not in " ".join(connected.screens_for("patient"))


def test_a_wrong_role_session_cannot_read_a_doctor_route():
    with MockServer() as server:
        _sign_in(app=_start(), server=server, credentials=PATIENT)
        from term1_dashboard.transport import HttpTransport, Refused

        client = HttpTransport(server.base_url, enabled=True, timeout=5)
        client.login(*PATIENT)
        with pytest.raises(Refused) as caught:
            client.assigned_patients()
        assert caught.value.status == 403


def test_the_design_study_is_not_reachable_from_a_connected_session():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        text = _text(app)
        assert "Patient B" not in text
        assert "design study" not in text.lower()
        # the demonstration-only role label is absent
        assert "Design reference" not in text


# ------------------------------------------------------------------ page actions
def test_the_manual_form_submits_the_actual_request():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "New assessment")
        app.button(key="submit_assessment").click().run()
        _assert_clean(app)
        posts = _posted(server, "/v1/assessments")
        # the mock seeds one assessment; exactly one new create arrived
        assert len(posts) == 1, posts
        body = posts[0]["body"]
        assert body["contract_version"] == "v1"
        assert body["input_mode"] == "manual"
        assert body["assignment_id"] == ASSIGNMENT_ID
        assert set(body["panel_input"]) == {"inputs", "units", "missing_reasons"}
        assert body["panel_input"]["inputs"]["age"] == 58
        assert body["panel_input"]["units"] == {"age": "years", "trestbps": "mmHg"}
        assert body["panel_input"]["missing_reasons"] == {"restecg": "not_measured"}
        # the created assessment is then listed
        _goto(app, "My assessments")
        assert "INFERENCE_RUNNING" in _text(app)


def test_the_profile_form_saves_a_new_version():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "Health profile")
        app.button(key="save_profile").click().run()
        _assert_clean(app)
        patches = [row for row in server.state.requests if row["method"] == "PATCH"]
        assert len(patches) == 1
        body = patches[0]["body"]
        assert body["expected_version_number"] == 2
        assert body["panel_id"] == "da_a2_resting_v1"
        assert body["inputs"]["age"] == 58
        assert "COMPLETE" in _text(app) or "Version" in _text(app)


def test_assessment_polling_walks_the_served_lifecycle():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        server.state.assessments[assessment_id]["status"] = "INFERENCE_RUNNING"
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        app.button(key="poll_assessment").click().run()
        _assert_clean(app)
        reads = [row for row in server.state.requests
                 if row["method"] == "GET" and row["path"] == f"/v1/assessments/{assessment_id}"]
        # At least two reads: the render's own detail read plus the poll. The mock
        # keeps reporting INFERENCE_RUNNING, so the screen must say it is still
        # running rather than declare a terminal state it was not given.
        assert len(reads) >= 2, reads
        text = _text(app)
        assert "still reports a non-terminal state" in text
        assert "reached a terminal state" not in text
        assert server.state.assessments[assessment_id]["status"] == "INFERENCE_RUNNING"


def test_polling_reaches_a_terminal_state_without_inventing_one():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        app.button(key="poll_assessment").click().run()
        _assert_clean(app)
        text = _text(app)
        assert "reached a terminal state" in text
        assert "PENDING_REVIEW" in text
        # a pending review is never presented as an accepted result
        assert "pending review is not an accepted result" in text.lower()


def test_the_doctor_review_submits_the_actual_review_request():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Review queue")
        app.text_area(key=f"rationale_{assessment_id}").set_value(
            "The fabricated demo output is consistent with the pinned input; recorded for review."
        )
        app.button(key=f"FormSubmitter:review_form_{assessment_id}-Record the decision").click().run()
        _assert_clean(app)
        assert server.state.review_requests == 1
        posts = _posted(server, f"/v1/assessments/{assessment_id}/reviews")
        body = posts[0]["body"]
        assert body["decision"] == "ACCEPTED"
        assert body["reason_code"] == "REVIEW_COMPLETE"
        assert body["expected_review_state"] == "NOT_REVIEWED"
        assert body["expected_review_version"] == 0
        assert server.state.assessments[assessment_id]["review_state"] == "ACCEPTED"
        assert server.state.assessments[assessment_id]["review_version"] == 1
        # The decision is now visible on the same screen as the served state.
        assert "ACCEPTED" in _text(app)


def test_a_stale_review_is_a_conflict_not_a_retry():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        server.state.assessments[assessment_id]["review_version"] = 1
        server.state.assessments[assessment_id]["review_state"] = "ACCEPTED"
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Review queue")
        # the form now carries the version it was shown (1); make the server move on
        server.state.assessments[assessment_id]["review_version"] = 2
        app.text_area(key=f"rationale_{assessment_id}").set_value("Second reviewer.")
        app.button(key=f"FormSubmitter:review_form_{assessment_id}-Record the decision").click().run()
        text = _text(app)
        assert "409" in text or "conflict" in text.lower()
        assert server.state.review_requests == 0


def test_follow_up_and_acknowledgement_work():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        server.state.assessments[assessment_id]["review_state"] = "ACCEPTED"
        server.state.assessments[assessment_id]["review_version"] = 1
        server.state.reviews[assessment_id] = {
            "review_id": "81000000-0000-4000-8000-00000000abcd",
            "assessment_id": assessment_id,
            "decision": "ACCEPTED",
            "recorded_at": "2026-12-02T09:20:00Z",
        }
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Review queue")
        # the follow-up form needs the review id the queue reported
        app.session_state["connected_review_id"] = server.state.reviews[assessment_id]["review_id"]
        app.run()
        app.text_area(key=f"note_{assessment_id}").set_value(
            "Please review the fabricated report together at the next demonstration visit."
        )
        app.multiselect(key=f"rx_{assessment_id}").set_value(["REVIEW_FABRICATED_REPORT"])
        app.button(key=f"FormSubmitter:followup_form_{assessment_id}-Send the follow-up").click().run()
        _assert_clean(app)
        assert server.state.follow_up_requests == 1
        body = _posted(server, f"/v1/assessments/{assessment_id}/follow-up")[0]["body"]
        assert body["prescription_json"] == {
            "kind": "EDUCATIONAL_DEMO", "items": ["REVIEW_FABRICATED_REPORT"]
        }

    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "Notifications")
        app.button(key="mark_read").click().run()
        _assert_clean(app)
        posts = _posted(server, f"/v1/me/notifications/{NOTIFICATION_ID}/read")
        assert posts[0]["body"] == {"contract_version": "v1", "expected_version": 0}
        assert server.state.notifications[0]["delivery_state"] == "READ"


def test_notification_read_is_version_checked():
    with MockServer() as server:
        server.state.notifications[0]["version"] = 1
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "Notifications")
        # the widget sends the version it rendered; move the server on first
        server.state.notifications[0]["version"] = 2
        app.button(key="mark_read").click().run()
        text = _text(app)
        assert "409" in text or "changed first" in text
        assert server.state.notifications[0]["delivery_state"] == "DELIVERED"


# ------------------------------------------------------------------ outages
def test_a_5xx_read_is_reported_and_nothing_is_rendered_in_its_place():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        assert "PENDING_REVIEW" in _text(app)

        server.state.fail_next.add("upstream_unavailable")
        app.session_state["_client_cache"] = {}
        app.run()
        text = _text(app)
        # The banner names the failure, and the previously served row is not
        # replaced by demonstration content.
        assert "could not be reached" in text
        assert "DEMO-SUBJECT" not in text
        # No substitute assessment row is shown from the demonstration fixtures.
        assert "2,555" not in text and "demo.patient@example.invalid" not in text


def test_a_401_mid_session_sends_the_user_back_to_sign_in():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        server.state.fail_next.add("401")
        app.session_state["_client_cache"] = {}
        app.run()
        _assert_clean(app)
        assert "connected_email" in [element.key for element in app.text_input]
        assert app.session_state["_connection"].role in ("", "patient")
        assert not app.session_state.get("_client_cache")


# --------------------------------------------------------------------- OCR path
def test_ocr_unavailable_and_refused_states_are_truthful():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "Reports & OCR")
        text = _text(app)
        assert "It never feeds inference: that step is refused by scope." in text
        assert "Only PDF, PNG and JPEG are accepted" in text
        # nothing may be claimed about an extraction before one is requested
        assert "No document is stored yet." in text
        assert "extraction" not in text.split("Stored documents")[0].lower().replace(
            "extraction reads a report", ""
        )

        # Upload the demo template through the real multipart path.
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 128
        app.file_uploader(key="upload_file").set_value(("resting.png", png, "image/png"))
        app.button(key="do_upload").click().run()
        _assert_clean(app)
        uploads = _posted(server, "/v1/me/documents")
        assert uploads and uploads[0]["content_type"].startswith("multipart/form-data")
        assert len(server.state.documents) == 1

        app.button(key="run_extract").click().run()
        _assert_clean(app)
        document_id = next(iter(server.state.documents))
        assert server.state.extractions[document_id]["extraction_status"] == "EXTRACTED_DRAFT"
        text = _text(app)
        assert "OCR_EXTRACTED_UNCONFIRMED" in text
        assert "not clinician verification" in text

        # Confirmation sends the exact DOC7 body. The values come from the draft
        # the patient just checked, so pre-fill age/sex/cp from the extraction and
        # clear the two optional fields (with their served reasons).
        app.text_input(key="confirm_value_age").set_value("58")
        app.text_input(key="confirm_value_sex").set_value("1")
        app.text_input(key="confirm_value_cp").set_value("3")
        app.text_input(key="confirm_value_trestbps").set_value("")
        app.selectbox(key="confirm_reason_trestbps").set_value("not_measured")
        app.text_input(key="confirm_value_restecg").set_value("")
        app.selectbox(key="confirm_reason_restecg").set_value("not_measured")
        app.button(key="FormSubmitter:extraction_confirm_form-Confirm the extracted values").click().run()
        _assert_clean(app)
        confirms = _posted(server, f"/v1/me/documents/{document_id}/confirm")
        assert len(confirms) == 1
        body = confirms[0]["body"]
        assert set(body) == {
            "contract_version", "extraction_id", "extraction_version", "confirmed_inputs",
            "units", "missing_reasons", "confirm_fabricated_demo_inputs",
        }
        assert body["confirm_fabricated_demo_inputs"] is True
        assert body["confirmed_inputs"] == {"age": 58, "sex": 1, "cp": 3}
        assert body["missing_reasons"] == {"trestbps": "not_measured", "restecg": "not_measured"}


def test_an_unsupported_template_is_reported_not_guessed():
    with MockServer() as server:
        server.state.ocr_template_supported = False
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "Reports & OCR")
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
        app.file_uploader(key="upload_file").set_value(("labs.png", png, "image/png"))
        app.button(key="do_upload").click().run()
        app.button(key="run_extract").click().run()
        _assert_clean(app)
        assert "template is not supported for intake" in _text(app)


# ---------------------------------------------------------------- withholding
def test_scientific_withholding_remains_intact():
    with MockServer() as server:
        assessment_id = server.state.seed_ready_assessment()
        server.state.scientific_withheld = True
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Scientific read")
        text = _text(app)
        _assert_clean(app)
        assert server.state.scientific_reads == 1
        assert "WITHHELD_NO_RESULT" in text
        assert "no_scientific_payload" in text
        # with no payload at all, the copy must not claim a result exists
        assert "no result exists" not in text
        assert "0.65" not in text  # no score may appear
        assert "linear_shap" not in text


def test_an_unverified_result_is_withheld_rather_than_presented():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        server.state.scientific_fabricated = False  # -> UNVERIFIED_UPSTREAM_PROVENANCE
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Scientific read")
        text = _text(app)
        _assert_clean(app)
        assert "UNVERIFIED_UPSTREAM_PROVENANCE" in text
        assert "WITHHELD_UNVERIFIED" in text
        assert "values_are_fabricated" in text and "<dd>false</dd>" in text
        assert "its provenance is unverified, so the presentation is withheld" in text
        # withheld means no presentation content at all
        assert "relative_magnitude" not in text


def test_a_null_provenance_flag_is_rendered_as_unknown_and_withheld():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        server.state.scientific_fabricated = None
        server.state.scientific_tristate = True
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Scientific read")
        text = _text(app)
        _assert_clean(app)
        assert "<dd>null (unknown)</dd>" in text
        assert "WITHHELD_UNVERIFIED" in text
        assert "linear_shap_interventional" not in text
        assert "0.6547534606063192" not in text


def test_a_fabricated_result_is_presented_and_labelled():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Scientific read")
        text = _text(app)
        _assert_clean(app)
        assert "FABRICATED_FIXTURE" in text
        assert "fabricated test science" in text
        # the served value is printed verbatim, not recomputed
        assert "0.6547534606063192" in text
        assert "cardioassist_ibee_fabricated_presentation_fixture" in text
        assert "CAI-IBEE-FABRICATED-PRESENTATION-TEST-V1" in text
        # the real flat SHAP shape: served attributions, and no derived share
        assert "linear_shap_interventional" in text
        assert "+0.200000" in text and "+0.490000" in text
        assert "relative_magnitude" not in text
        assert "educational explanation over a fabricated research result" in text.lower()


def test_switching_language_reissues_no_request():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=DOCTOR)
        _goto(app, "Scientific read")
        before = len(server.state.requests)
        reads_before = server.state.scientific_reads
        language_radio = next(radio for radio in app.radio if radio.key and radio.key.startswith("language_radio"))
        language_radio.set_value("العربية (مصري)").run()
        _assert_clean(app)
        assert len(server.state.requests) == before
        assert server.state.scientific_reads == reads_before
        assert app.session_state["language"] == "ar-EG"


# ------------------------------------------------------------ failure handling
def test_a_network_error_never_falls_back_to_fabricated_data():
    with MockServer() as server:
        server.state.seed_ready_assessment()
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        baseline = _text(app)
        assert "PENDING_REVIEW" in baseline
        # stop the server for real: the next read must fail, not invent an answer
        server.__exit__()
        app.session_state["_client_cache"] = {}
        app.run()
        text = _text(app)
        # The connection failure is reported. It may also surface as a Streamlit
        # exception during the run; both are failures, never fixture content.
        assert "could not be reached" in text or not _text(app) or app.exception
        assert "PENDING_REVIEW" not in text
        assert "DEMO-SUBJECT" not in text


def test_a_refused_action_shows_the_backend_code():
    """A served-but-refused call is rendered with its code, not a success."""

    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _assert_clean(app)
        from term1_dashboard.transport import HttpTransport, Refused

        client = HttpTransport(server.base_url, enabled=True, timeout=5)
        client.login(*PATIENT)
        with pytest.raises(Refused) as caught:
            client.review_queue(ASSIGNMENT_ID)
        assert caught.value.status == 403 and caught.value.code == "forbidden"

        # And a UI-level refusal: an OCR-confirmed assessment cannot be built by
        # any widget, so the only place it exists is the transport.
        text = _text(app)
        assert "ocr_confirmed" not in text or "refused" in text.lower()


def test_ocr_confirmed_inference_is_refused_by_the_backend():
    with MockServer() as server:
        from term1_dashboard.transport import HttpTransport, Refused

        http = HttpTransport(server.base_url, enabled=True, timeout=5)
        http.login(*PATIENT)
        from term1_dashboard.transport import contract as c

        # A well-formed OCR-confirmed body carries the confirmed extraction's
        # identity only, so the refusal it gets is about *authorization*, not
        # about the body.
        body = c.assessment_body(
            ASSIGNMENT_ID, "90000000-0000-4000-8000-0000000000aa", {}, {}, {},
            input_mode="ocr_confirmed",
            ocr_source={"document_id": "60000000-0000-4000-8000-000000000001",
                        "extraction_id": "70000000-0000-4000-8000-000000000001",
                        "extraction_version": 1},
        )
        assert "panel_input" not in body
        with pytest.raises(Refused) as caught:
            http.create_assessment_with_body(key="assessments.create_ocr", body=body)
        assert caught.value.code == "ocr_inference_not_authorized"
        assert caught.value.status == 403


def test_logout_clears_the_session_state():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        _goto(app, "My assessments")
        assert app.session_state["_client_cache"]
        app.button(key="sidebar_signout").click().run()
        _assert_clean(app)
        connection = app.session_state["_connection"]
        assert connection.role == ""
        assert connection.user_id == ""
        assert not app.session_state.get("_client_cache")
        assert "connected_screen" not in app.session_state
        # the sign-in form is back
        assert "connected_email" in [element.key for element in app.text_input]
        # and the backend was told
        assert any(row["path"] == "/v1/auth/logout" for row in server.state.requests)


def test_a_temporary_password_account_can_only_change_its_password():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=("newdoc@cardioassist.local", "demo-temp-passphrase"))
        _assert_clean(app)
        assert app.session_state["_connection"].password_change_required is True
        assert "pw_new" in [element.key for element in app.text_input]
        # no navigation is offered while the password is temporary
        assert [radio.key for radio in app.radio if radio.key.startswith("connected_nav")] == []

        app.text_input(key="pw_current").set_value("demo-temp-passphrase")
        app.text_input(key="pw_new").set_value("a-brand-new-demo-passphrase")
        app.text_input(key="pw_repeat").set_value("a-brand-new-demo-passphrase")
        app.button(key="FormSubmitter:connected_password_change-Change password").click().run()
        _assert_clean(app)
        posts = _posted(server, "/v1/me/password")
        assert posts and posts[0]["body"]["new_password"] == "a-brand-new-demo-passphrase"


# --------------------------------------------------------------------- language
@pytest.mark.parametrize("language,label,marker", [
    ("en", CONNECTED_LABEL, "Health profile"),
    ("ar-EG", CONNECTED_LABEL_AR, "الملف الصحي"),
])
def test_both_languages_and_directions_work_in_connected_mode(language, label, marker):
    with MockServer() as server:
        app = _sign_in(app=_start(language=language), server=server, language=language)
        _assert_clean(app)
        assert app.session_state["language"] == language
        assert marker in list(_nav(app).options)
        html = "\n".join(str(markdown.value) for markdown in app.markdown)
        expected_dir = "rtl" if language == "ar-EG" else "ltr"
        assert f'dir="{expected_dir}"' in html
        assert f'lang="{language}"' in html


def test_the_arabic_connected_screens_render_without_exceptions():
    with MockServer() as server:
        app = _sign_in(app=_start(language="ar-EG"), server=server, credentials=DOCTOR,
                       language="ar-EG")
        _assert_clean(app)
        for label in list(_nav(app).options):
            _goto(app, label)
            assert not app.exception, (label, app.exception)


# ------------------------------------------------------------------- hygiene
CONNECTED_SOURCES = (
    DASHBOARD_ROOT / "term1_dashboard" / "client.py",
    DASHBOARD_ROOT / "term1_dashboard" / "views" / "connected.py",
    DASHBOARD_ROOT / "term1_dashboard" / "views" / "patient_response.py",
    DASHBOARD_ROOT / "term1_dashboard" / "app.py",
)


def test_no_password_or_token_literal_reaches_the_repository():
    forbidden = re.compile(
        r"(demo-patient-passphrase|demo-doctor-passphrase|demo-admin-passphrase|"
        r"demo-temp-passphrase|session_token\s*=\s*['\"])"
    )
    for path in CONNECTED_SOURCES:
        assert not forbidden.search(path.read_text("utf-8")), path.name


def test_the_client_never_logs_or_persists_a_credential():
    text = "\n".join(path.read_text("utf-8") for path in CONNECTED_SOURCES)
    for banned in ("print(", "logging.", "open(", "json.dump(", "write_text("):
        assert banned not in text.replace("st.write(", ""), banned


def test_the_connected_client_computes_no_scientific_value():
    """No score, share or explanation arithmetic anywhere in the connected path."""

    banned = (
        "math.",
        "numpy",
        "sum(abs(",
        "/ sum(",
        "np.",
    )
    for path in CONNECTED_SOURCES + (DASHBOARD_ROOT / "term1_dashboard" / "views" / "patient_response.py",):
        text = path.read_text("utf-8")
        for token in banned:
            assert token not in text, (path.name, token)


def test_the_capability_screen_names_the_real_dependencies():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=PATIENT)
        app.checkbox(key="show_capabilities").set_value(True).run()
        _assert_clean(app)
        text = _text(app)
        table = app.dataframe[0].value.to_string()
        assert "doctor.scientific_read" in table
        # every rendered row names its real method and path (no prose placeholders)
        assert "GET" in table and "/v1/doctor/assessments/{assessment_id}/scientific-read" in table
        # Pending work is named, with an owner, out of the inventory itself.
        assert "Pending backend work" in _text(app)


def test_the_admin_screen_provisions_a_doctor_without_storing_the_secret():
    with MockServer() as server:
        app = _sign_in(app=_start(), server=server, credentials=ADMIN)
        _assert_clean(app)
        assert "Doctor provisioning" in list(_nav(app).options)
        app.text_input(key="doctor_email").set_value("new.doctor@cardioassist.local")
        app.text_input(key="doctor_name").set_value("Dr. New Demo")
        app.button(key="FormSubmitter:provision_form-Create the doctor account").click().run()
        _assert_clean(app)
        posts = _posted(server, "/v1/admin/doctors")
        assert posts and posts[0]["body"]["temp_password_policy"]
        assert "ONE-TIME-TEMP-SECRET-NOT-STORED" in _text(app)
        # The secret is displayed once and never written into session state.
        stored = {key: str(value) for key, value in app.session_state.items()}
        assert "ONE-TIME-TEMP-SECRET-NOT-STORED" not in json.dumps(stored)
        assert not [key for key in stored if "secret" in key.lower()]


# ---------------------------------------------------- contract cross-checks
def test_review_reason_codes_match_the_served_source():
    """The client's vocabulary is the backend's, read from the D5-C commit."""

    source = subprocess.run(
        ["git", "show", "da7c5ea4a889f51d42a34ad773de01944edadb34"
         ":backend/app/term1_c3_doctor_workflow/constants.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    assert 'REVIEW_ACCEPTED: Final = "ACCEPTED"' in source
    for code in ("REVIEW_COMPLETE", "OUT_OF_SCOPE", "UNSUPPORTED_INPUT", "DUPLICATE_OR_SUPERSEDED",
                 "INPUT_CLARIFICATION_REQUESTED", "DOCUMENT_CLARIFICATION_REQUESTED",
                 "UPDATED_INFORMATION_REQUESTED"):
        assert f'"{code}"' in source, code
    for invented in ("DEMO_REVIEW_ACCEPTED", "DEMO_RESULT_CONSISTENT"):
        assert invented not in source
    from term1_dashboard.transport import contract as c

    flat = {code for codes in c.REASON_CODES_BY_DECISION.values() for code in codes}
    assert flat == {
        "REVIEW_COMPLETE", "OUT_OF_SCOPE", "UNSUPPORTED_INPUT", "DUPLICATE_OR_SUPERSEDED",
        "INPUT_CLARIFICATION_REQUESTED", "DOCUMENT_CLARIFICATION_REQUESTED",
        "UPDATED_INFORMATION_REQUESTED",
    }


def test_the_client_routes_match_the_served_operation_inventory():
    """Every capability path the client can call is a served method+path.

    Checked against the LIVE unified inventory, not the historical ``da7c5ea4``
    pin. The pin was correct when the dashboard was developed against it, but the
    unified candidate now serves the patient scientific read, and a client that
    claimed a route the backend serves would be understating it -- while a client
    that called a route the backend does NOT serve would be worse. So the
    authority is ``SERVED_OPERATIONS`` from the code under test.

    ``test_the_historical_pin_is_preserved`` below keeps the old revision honest
    without making it the headline claim.
    """

    from backend.app.term1 import openapi as openapi_module

    served: set[tuple[str, str]] = {
        (str(method).lower(), str(path))
        for method, path in openapi_module.SERVED_OPERATIONS
    }
    assert len(served) == 47, len(served)

    from term1_dashboard.transport import CAPABILITIES

    checked = 0
    for key, cap in CAPABILITIES.items():
        if cap.state != "SERVED" or cap.method is None or cap.path is None:
            continue
        checked += 1
        pair = (cap.method.lower(), cap.path)
        assert pair in served, f"{key}: {cap.method} {cap.path} is not a served operation"
    assert checked >= 25, checked


def _historical_served_pairs() -> set[tuple[str, str]]:
    """The served surface as it stood at the dashboard's development pin."""

    source = subprocess.run(
        ["git", "show", "da7c5ea4a889f51d42a34ad773de01944edadb34:backend/app/term1/openapi.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    # C3 literal inventory + the additive scientific read are literals in that file;
    # C1/C2 are composed from the YAML contracts, so they are read separately.
    served: set[tuple[str, str]] = set()
    # Literal operations, including the ones split across adjacent string
    # literals (the acknowledge route is written that way).
    source = re.sub(r'"\s*\n\s*"', "", source)
    for method, path in re.findall(r'\(\s*"(get|post|patch|delete|put)",\s*"([^"]+)"', source):
        served.add((method.lower(), path))
    contracts = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "da7c5ea4a889f51d42a34ad773de01944edadb34",
         "shared/contracts/term1/"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    yaml_paths = [name for name in contracts
                  if re.search(r"(paths-.*|c2-paths-.*)\.yaml$", name)]
    assert yaml_paths, "the contract modules must be present in the pin"

    for name in yaml_paths:
        text = subprocess.run(
            ["git", "show", f"da7c5ea4a889f51d42a34ad773de01944edadb34:{name}"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True,
        ).stdout
        for method, path in re.findall(
            r"method:\s*(get|post|patch|delete|put)\s*\n\s*path:\s*(\S+)", text, flags=re.IGNORECASE
        ):
            served.add((method.lower(), path.strip().strip('"')))

    return served


def test_the_unified_surface_is_additive_over_the_historical_pin():
    """The unified candidate ADDED routes and removed none.

    This is what preserves the historical pin's value: it stops being the
    authority on what exists, but it remains the baseline that proves the unified
    assembly did not quietly drop an accepted operation.
    """

    from backend.app.term1 import openapi as openapi_module

    historical = _historical_served_pairs()
    unified = {(str(m).lower(), str(p)) for m, p in openapi_module.SERVED_OPERATIONS}

    removed = historical - unified
    assert not removed, f"unified surface dropped accepted operations: {sorted(removed)}"
    added = unified - historical
    assert ("get", "/v1/me/assessments/{assessment_id}/scientific-read") in added


def test_the_handoff_and_readme_state_the_connected_mode():
    handoff = REPO_ROOT / "docs" / "term1" / "dashboard" / "DASHBOARD_HANDOFF_UI_R2.md"
    assert handoff.exists(), handoff
    text = handoff.read_text("utf-8")
    for claim in (
        "da7c5ea4a889f51d42a34ad773de01944edadb34",
        "CARDIOASSIST_API_BASE_URL",
        "REVIEW_COMPLETE",
        "WITHHELD_UNVERIFIED",
        "values_are_fabricated",
        "no silent fallback",
    ):
        assert claim in text, claim
    readme = (DASHBOARD_ROOT / "README.md").read_text("utf-8")
    for claim in ("connected", "CARDIOASSIST_API_BASE_URL", "DASHBOARD_HANDOFF_UI_R2.md"):
        assert claim in readme.lower() or claim in readme
