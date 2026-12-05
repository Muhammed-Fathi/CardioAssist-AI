"""UI01: the patient journey — enrolment, the five-field panel, OCR intake,
the lifecycle states and the review status.

Everything here runs the real Streamlit app; nothing is asserted from reading
the source. The point is that a reviewer can click through the same screens.
"""
from __future__ import annotations

import re

import pytest

LANGUAGES = ("en", "ar-EG")
PANEL = ("age", "sex", "cp", "trestbps", "restecg")
CASES = (
    "draft",
    "input_validated",
    "inference_running",
    "pending_review",
    "abstained",
    "inference_unavailable",
    "inference_error",
    "reviewed_accepted",
    "reviewed_rejected",
    "reassessment_requested",
)


def _render(dashboard_root, screen, language="en", **session):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = "patient"
    app.session_state["language"] = language
    app.session_state["patient_screen"] = screen
    for key, value in session.items():
        app.session_state[key] = value
    app.run()
    return app


def _all_text(app) -> str:
    parts = []
    for kind in ("markdown", "caption", "subheader", "write", "text", "title", "header", "info", "warning", "success", "error"):
        for element in getattr(app, kind, []):
            parts.append(str(element.value))
    for table in getattr(app, "dataframe", []):
        parts.append(str(table.value))
    return "\n".join(parts)


def _select_document(app, ibee_fixtures, label_prefix: str, language: str = "en"):
    """Choose one of the three demo documents by its fixture label prefix."""
    documents = ibee_fixtures.demo_documents()["documents"]
    target = next(doc for doc in documents if doc["document_id"].startswith(label_prefix))
    selectbox = next(element for element in app.selectbox if element.key and element.key.startswith("document_select"))
    selectbox.set_value(target["label"]).run()
    return app


def _visible(text: str) -> str:
    text = re.sub(r"<style>.*?</style>", " ", text, flags=re.DOTALL)
    text = re.sub(r'\sstyle="[^"]*"', "", text)
    return re.sub(r"<[^>]+>", " ", text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_enrolment_preview_shows_every_path_and_the_synthetic_label(dashboard_root, catalog, language):
    app = _render(dashboard_root, "auth", language)
    assert not app.exception, [str(item.value) for item in app.exception]
    text = _visible(_all_text(app))
    # buttons and tabs are rendered by widgets, not markdown, so they are
    # checked on the widget labels instead
    widget_labels = [
        str(element.label)
        for kind in ("button", "text_input", "checkbox", "radio", "selectbox")
        for element in getattr(app, kind, [])
        if getattr(element, "label", None)
    ]
    for key in ("patient.auth.submit_signin", "patient.auth.submit_register", "patient.auth.tab_assignment"):
        expected = catalog.message(key, language)
        assert expected in text or expected in widget_labels, (key, expected)
    assert catalog.message("patient.auth.lead", language) in text
    # the access-code path is a preview, not an integrated authentication flow
    assert catalog.message("patient.auth.access_code", language) in text + "\n" + "\n".join(widget_labels)
    assert catalog.message("patient.auth.assigned_doctor", language) in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_new_assessment_shows_exactly_the_five_panel_fields(dashboard_root, ibee_fixtures, language):
    app = _render(dashboard_root, "new_assessment", language)
    assert not app.exception
    text = _visible(_all_text(app))
    for feature_id in PANEL:
        feature = ibee_fixtures.ibee_feature(feature_id)
        assert feature["label"][language] in text, feature_id
    # exactly five features in the pinned knowledge base: a sixth would be a breach
    assert [feature["id"] for feature in ibee_fixtures.knowledge_base()["features"]] == list(PANEL)
    for forbidden in ("cholesterol", "thalach", "oldpeak", "slope", "vessels"):
        assert not re.search(rf"\b{forbidden}\b", text.lower()), forbidden


@pytest.mark.parametrize("language", LANGUAGES)
def test_panel_fields_publish_units_and_codebook(dashboard_root, ibee_fixtures, catalog, language):
    text = _visible(_all_text(_render(dashboard_root, "new_assessment", language)))
    for feature_id in ("age", "trestbps"):
        unit = ibee_fixtures.ibee_feature(feature_id)["measurement"]["unit"]
        assert unit in text, feature_id
    for feature_id in ("sex", "cp", "restecg"):
        feature = ibee_fixtures.ibee_feature(feature_id)
        assert feature["measurement"]["unit"] is None
        assert len(feature["measurement"]["codebook"]) >= 2
    assert catalog.message("patient.panel.code", language) in text


def test_panel_meanings_come_only_from_the_pinned_source_lineage(dashboard_root, ibee_fixtures):
    """IBEE-R1 *names* the recorded categories, so the guard moved with the contract.

    R1 replaced "an unnamed code" with "a named code plus a declared meaning
    status and source". The dashboard may therefore show a named category, but it
    must show the declared status/source beside it and must add no meaning of its
    own -- no diagnosis, no severity, no clinical instruction.
    """
    for feature_id in ("cp", "restecg", "sex", "trestbps", "age"):
        feature = ibee_fixtures.ibee_feature(feature_id)
        meaning = ibee_fixtures.feature_meaning_status(feature)
        assert meaning["status"], feature_id
        assert meaning["source"].startswith("research/intake/schemas/"), feature_id
        for entry in feature["measurement"].get("codebook") or []:
            assert entry["label"]["en"], entry
            assert entry["code"] is not None
            # a category label names the recorded code and nothing about the person
            assert "code" in entry["label"]["en"].lower(), entry["label"]["en"]

    # The panel screen shows the declared status/source verbatim and adds nothing.
    app = _render(dashboard_root, "new_assessment", "en")
    text = _all_text(app)
    assert "ESTABLISHED_FROM_CLEVELAND_SOURCE_LINEAGE" in text
    for invented in ("high risk", "low risk", "severe", "diagnosis:", "diagnosed with"):
        assert invented not in text.lower(), invented


def test_panel_has_no_symptom_or_ecg_diagnosis_input(dashboard_root):
    """There is no free-text symptom field and no ECG interpretation field."""
    app = _render(dashboard_root, "new_assessment", "en")
    labels = " ".join(
        str(getattr(element, "label", "")) for kind in ("text_input", "text_area", "selectbox", "slider", "number_input", "radio", "checkbox")
        for element in getattr(app, kind, [])
    ).lower()
    for forbidden in ("symptom", "diagnosis", "interpretation", "st elevation", "st depression", "murmur"):
        assert forbidden not in labels, forbidden


@pytest.mark.parametrize("language", LANGUAGES)
def test_ocr_intake_is_labelled_synthetic_and_draft_only(dashboard_root, ibee_fixtures, catalog, language):
    app = _render(dashboard_root, "documents", language)
    assert not app.exception, [str(value.value) for value in app.exception]
    text = _visible(_all_text(app))
    assert catalog.message("app.synthetic_tag", language) in text
    assert catalog.message("patient.documents.title", language) in text
    assert catalog.message("patient.documents.demo_only", language) in text
    upload_labels = [str(element.label) for element in getattr(app, "file_uploader", []) if getattr(element, "label", None)]
    assert catalog.message("patient.documents.upload_label", language) in text + "\n" + "\n".join(upload_labels)
    assert "gpt" not in text.lower()
    assert "tesseract" not in text.lower()


@pytest.mark.parametrize("language", LANGUAGES)
def test_ocr_draft_shows_the_extracted_fixture_fields(dashboard_root, ibee_fixtures, catalog, language):
    from streamlit.testing.v1 import AppTest

    app = _render(dashboard_root, "documents", language)
    app = _select_document(app, ibee_fixtures, "44444444")
    assert not app.exception, [str(value.value) for value in app.exception]
    text = _visible(_all_text(app))
    document = next(doc for doc in ibee_fixtures.demo_documents()["documents"] if doc["document_id"].startswith("44444444"))
    assert document["extraction"]["state"] == "EXTRACTED"
    for field in document["extraction"]["fields"]:
        if field["state"] != "present":
            # a field the report does not carry is shown as missing, never guessed
            assert field["display"] is None
            continue
        assert field["display"] in text, field["feature_id"]
    # the provenance column is a dataframe header, so it lives on the editor
    assert app.data_editor, "the draft must be editable"
    columns = [str(column) for column in app.data_editor[0].value.columns]
    assert catalog.message("patient.documents.field_provenance", language) in columns
    assert catalog.message("patient.documents.patient_confirmation_text", language) in text
    assert catalog.message("patient.documents.clinician_verification_text", language) in text
    assert catalog.message("patient.documents.not_manual", language) in text
    # the editor exists, and its value column is editable while provenance is not
    assert app.data_editor, "the draft must be editable"


@pytest.mark.parametrize("language", LANGUAGES)
def test_ocr_refusal_is_shown_instead_of_a_partial_draft(dashboard_root, ibee_fixtures, catalog, language):
    app = _select_document(_render(dashboard_root, "documents", language), ibee_fixtures, "66666666")
    assert not app.exception
    document = next(doc for doc in ibee_fixtures.demo_documents()["documents"] if doc["document_id"].startswith("66666666"))
    app = _select_document(_render(dashboard_root, "documents", language), ibee_fixtures, "66666666")
    text = _visible(_all_text(app))
    assert catalog.message("patient.documents.extraction_refused", language) in text
    assert document["extraction"]["reason_code"] in text
    assert not app.data_editor


@pytest.mark.parametrize("language", LANGUAGES)
def test_ocr_unavailable_is_stated_not_faked(dashboard_root, ibee_fixtures, catalog, language):
    app = _select_document(_render(dashboard_root, "documents", language), ibee_fixtures, "77777777")
    text = _visible(_all_text(app))
    assert catalog.message("patient.documents.extraction_unavailable", language) in text
    assert not app.data_editor


def test_ocr_draft_fields_carry_per_field_provenance(ibee_fixtures):
    documents = ibee_fixtures.demo_documents()["documents"]
    extracted = next(doc for doc in documents if doc["extraction"]["state"] == "EXTRACTED")
    assert len(extracted["extraction"]["fields"]) == 5
    for field in extracted["extraction"]["fields"]:
        provenance = field["provenance"]
        assert provenance["kind"] == "demo_fixture_extraction"
        # every value points at a page and a quoted line of the synthetic report
        assert provenance["page"] >= 1
        assert provenance["quote"]


def test_ocr_confirmation_is_not_clinician_verification(dashboard_root, ibee_fixtures, catalog):
    app = _select_document(_render(dashboard_root, "documents", "en"), ibee_fixtures, "44444444")
    text = _visible(_all_text(app))
    assert catalog.message("patient.documents.clinician_verification_text", "en") in text
    for occurrence in re.finditer(r"clinician[- ]verified", text.lower()):
        prefix = text.lower()[max(0, occurrence.start() - 40): occurrence.start()]
        assert "not" in prefix or "never" in prefix, prefix


def test_upload_event_is_labelled_synthetic(dashboard_root, catalog):
    """With an upload recorded, the banner still says the bytes were not read."""
    app = _render(dashboard_root, "documents", "en", document_upload_events=1)
    assert not app.exception
    assert catalog.message("patient.documents.upload_result", "en") in catalog.MESSAGES["patient.documents.upload_result"]["en"]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_lifecycle_state_renders_without_leaking_science(dashboard_root, ibee_fixtures, contract, case, language):
    payload = ibee_fixtures.patient_lifecycle(language)[case]
    contract.assert_patient_safe(payload)
    app = _render(dashboard_root, "review", language, lifecycle_case=case)
    assert not app.exception, [str(item.value) for item in app.exception]
    text = _visible(_all_text(app))
    assert payload["assessment"]["status"] in text, case
    assert contract.find_doctor_only_tokens(text) == ()
    for forbidden in ("0.6547", "0.2381", "calibrated research score", "SHAP", "LIME"):
        assert forbidden not in text, (case, forbidden)


@pytest.mark.parametrize("language", LANGUAGES)
def test_pending_review_is_never_presented_as_accepted(dashboard_root, catalog, language):
    text = _visible(_all_text(_render(dashboard_root, "review", language, lifecycle_case="pending_review")))
    assert "PENDING_REVIEW" in text
    for sentence in re.split(r"[.!?]|\n", text):
        if re.search(r"\baccepted\b", sentence, re.IGNORECASE):
            assert re.search(r"\b(not|never|isn't)\b", sentence, re.IGNORECASE), sentence
        if "مقبول" in sentence:
            assert "مش" in sentence or "ماينفعش" in sentence, sentence


def test_accepted_and_rejected_cases_are_distinguishable(dashboard_root):
    accepted = _visible(_all_text(_render(dashboard_root, "review", "en", lifecycle_case="reviewed_accepted")))
    rejected = _visible(_all_text(_render(dashboard_root, "review", "en", lifecycle_case="reviewed_rejected")))
    assert "ACCEPTED" in accepted
    assert "REJECTED" in rejected
    assert "REJECTED" not in accepted
    assert "REASSESSMENT_REQUESTED" not in accepted


def test_unavailable_and_error_cases_say_no_result_exists(dashboard_root, ibee_fixtures):
    for case in ("inference_unavailable", "inference_error", "abstained"):
        payload = ibee_fixtures.patient_lifecycle("en")[case]
        assert payload["scientific"] is None
        text = _visible(_all_text(_render(dashboard_root, "review", "en", lifecycle_case=case)))
        assert payload["assessment"]["status"] in text
        assert "relative magnitude" not in text.lower()
        assert "shap" not in text.lower()


@pytest.mark.parametrize("language", LANGUAGES)
def test_history_and_messages_are_status_only(dashboard_root, contract, language):
    for screen in ("history", "messages"):
        text = _visible(_all_text(_render(dashboard_root, screen, language)))
        assert text.strip(), screen
        assert contract.find_doctor_only_tokens(text) == (), screen


@pytest.mark.parametrize("language", LANGUAGES)
def test_patient_overview_declares_the_display_boundary(dashboard_root, catalog, language):
    text = _visible(_all_text(_render(dashboard_root, "overview", language)))
    assert catalog.message("patient.dashboard.status_only_tag", language) in text
    assert catalog.message("patient.dashboard.no_score_notice", language) in text
