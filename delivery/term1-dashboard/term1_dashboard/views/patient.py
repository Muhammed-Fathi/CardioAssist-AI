"""Patient experience (UI01).

Hard rules encoded in this module:

* every patient-role screen renders the *pinned patient projection*
  (``PATIENT_DISPLAY_UNAUTHORIZED`` / ``STATUS_ONLY``) after
  ``contract.assert_patient_safe`` -- there is no code path here that can read
  ``doctor_payload``;
* the five-field panel shows the IBEE knowledge-base label, the registered
  codebook and the frozen unit for each field, and adds **no** clinical meaning
  to a code the contract left unnamed;
* a missing value is recorded with its reason and is never replaced;
* the OCR preview is demo fixture data, keeps its provenance label, and
  distinguishes patient confirmation from clinician verification;
* ``PENDING_REVIEW`` is never rendered as accepted.

The one module-level import of the doctor projection would be a boundary
violation, so it is checked by ``tests/term1_dashboard/test_boundaries.py``
(no patient view module may import ``doctor_payload``).
"""
from __future__ import annotations

from typing import Any, Final

import streamlit as st

from .. import state
from ..i18n import catalog
from ..ibee import contract, fixtures
from ..ui import components as ui

PANEL_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")
OPTIONAL_FIELDS: Final[frozenset[str]] = frozenset(("trestbps", "restecg"))
NUMERIC_FIELDS: Final[frozenset[str]] = frozenset(("age", "trestbps"))
MISSING_REASON_KEYS: Final[dict[str, str]] = {
    "not_measured": "patient.panel.missing_reason_not_measured",
    "not_available_at_time": "patient.panel.missing_reason_not_available",
    "unknown": "patient.panel.missing_reason_unknown",
    "not_provided": "patient.panel.missing_reason_not_provided",
}

CASE_TO_STATUS: Final[dict[str, str]] = {
    "draft": "DRAFT",
    "input_validated": "INPUT_VALIDATED",
    "inference_running": "INFERENCE_RUNNING",
    "pending_review": "PENDING_REVIEW",
    "inference_unavailable": "INFERENCE_UNAVAILABLE",
    "abstained": "INFERENCE_ABSTAINED",
    "inference_error": "INFERENCE_ERROR",
    "reviewed_accepted": "ACCEPTED",
    "reviewed_rejected": "REJECTED",
    "reassessment_requested": "REASSESSMENT_REQUESTED",
}

CASE_TO_LABEL: Final[dict[str, str]] = {
    "draft": "patient.lifecycle.state_draft",
    "input_validated": "patient.lifecycle.state_input_validated",
    "inference_running": "patient.lifecycle.state_inference_running",
    "pending_review": "patient.lifecycle.state_pending_review",
    "inference_unavailable": "patient.lifecycle.state_unavailable",
    "abstained": "patient.lifecycle.state_abstained",
    "inference_error": "patient.lifecycle.state_error",
    "reviewed_accepted": "patient.lifecycle.state_accepted",
    "reviewed_rejected": "patient.lifecycle.state_rejected",
    "reassessment_requested": "patient.lifecycle.state_reassessment",
}

CASE_GLYPHS: Final[dict[str, str]] = {
    "draft": "▢",
    "input_validated": "✓",
    "inference_running": "◌",
    "pending_review": "◕",
    "inference_unavailable": "⊘",
    "abstained": "⊘",
    "inference_error": "✕",
    "reviewed_accepted": "✓",
    "reviewed_rejected": "✕",
    "reassessment_requested": "↻",
}


# --------------------------------------------------------------------- helpers
def patient_projection(language: str | None = None) -> dict[str, Any]:
    """The pinned patient projection, guarded before it is handed to a renderer."""
    payload = fixtures.patient_payload(language or state.language())
    contract.assert_patient_safe(payload)
    return payload


def lifecycle_projection(case_id: str, language: str | None = None) -> dict[str, Any]:
    cases = fixtures.patient_lifecycle(language or state.language())
    payload = cases[case_id]
    contract.assert_patient_safe(payload)
    return payload


def current_case() -> str:
    return st.session_state.get("lifecycle_case", "pending_review")


def status_tone(state_key: str) -> str:
    return {
        "draft": "neutral",
        "input_validated": "info",
        "inference_running": "info",
        "pending_review": "pending",
        "inference_unavailable": "muted",
        "abstained": "warn",
        "inference_error": "danger",
        "reviewed_accepted": "ok",
        "reviewed_rejected": "danger",
        "reassessment_requested": "warn",
    }.get(state_key, "neutral")


def status_badge(case_id: str) -> str:
    label = state.t(CASE_TO_LABEL[case_id])
    return ui.badge(label, status_tone(case_id), CASE_GLYPHS[case_id])


def evidence_label(payload: dict[str, Any]) -> str:
    """Localized label for the payload's declared IBEE-R1 evidence class.

    The classification itself is read, never derived: an absent or unknown class
    renders as "unknown" and is not defaulted to a fabricated fixture.
    """
    classification = contract.evidence_classification(payload).get("class")
    return state.t(contract.evidence_message_key(classification))


def show_status_only_notice(payload: dict[str, Any] | None = None) -> None:
    ui.banner(state.t("patient.dashboard.no_score_notice"), tone="info", glyph="ⓘ")
    if payload is not None:
        st.caption(evidence_label(payload))


def next_step_text(case_id: str) -> str:
    mapping = {
        "draft": "patient.dashboard.next_step_validated",
        "input_validated": "patient.dashboard.next_step_validated",
        "inference_running": "patient.lifecycle.run_inference_help",
        "pending_review": "patient.dashboard.next_step_pending",
        "inference_unavailable": "patient.dashboard.next_step_unavailable",
        "abstained": "patient.dashboard.next_step_abstained",
        "inference_error": "patient.dashboard.next_step_error",
        "reviewed_accepted": "patient.dashboard.review_acceptance_note",
        "reviewed_rejected": "doctor.review.not_diagnosis",
        "reassessment_requested": "patient.dashboard.next_step_abstained",
    }
    return state.t(mapping.get(case_id, "patient.dashboard.next_step_validated"))


# --------------------------------------------------------------------- panel
def _codebook_label(feature: dict[str, Any], code: int, language: str) -> str:
    codebook = feature["measurement"].get("codebook") or []
    for entry in codebook:
        if entry["code"] == code:
            return entry["label"][language]
    return str(code)


def panel_defaults() -> None:
    if st.session_state.get("panel_values"):
        return
    source = fixtures.presentation_input()["snapshot"]
    st.session_state["panel_values"] = dict(source["inputs"])
    st.session_state["panel_missing"] = dict(source["missing_reasons"])


def panel_field(feature_id: str) -> None:
    language = state.language()
    feature = fixtures.ibee_feature(feature_id)
    label = feature["label"][language]
    definition = feature["definition"][language]
    optional = feature_id in OPTIONAL_FIELDS
    unit = feature["measurement"].get("unit")
    values = st.session_state["panel_values"]
    missing = st.session_state["panel_missing"]

    suffix = f" · {state.t('common.optional')}" if optional else ""
    header = f"{label}{suffix}"
    st.markdown(f"**{header}**")
    st.caption(definition)

    if feature_id in NUMERIC_FIELDS:
        raw = st.number_input(
            state.t("patient.panel.field_hint_numeric") + (f" ({unit})" if unit else ""),
            min_value=0,
            max_value=400,
            value=int(values.get(feature_id) or 0),
            step=1,
            key=f"panel_num_{feature_id}",
            label_visibility="collapsed",
        )
        values[feature_id] = int(raw)
        missing.pop(feature_id, None)
    else:
        codebook = feature["measurement"].get("codebook") or []
        codes = [entry["code"] for entry in codebook]
        options = [None] + codes
        current = values.get(feature_id)
        index = options.index(current) if current in options else 0
        pretty = {
            None: state.t("patient.panel.missing_choice"),
            **{code: _codebook_label(feature, code, language) for code in codes},
        }
        # Options are the rendered labels, mapped back to codes, so the widget
        # state streamlit records is always one of the option values.
        chosen_label = st.selectbox(
            state.t("patient.panel.field_hint_code"),
            options=[pretty[code] for code in options],
            index=index,
            key=f"panel_sel_{feature_id}_{language}",
            label_visibility="collapsed",
        )
        chosen = options[[pretty[code] for code in options].index(chosen_label)]
        if chosen is None:
            values.pop(feature_id, None)
            reason_labels = [state.t(MISSING_REASON_KEYS[key]) for key in MISSING_REASON_KEYS]
            reason_label = st.selectbox(
                state.t("patient.panel.missing_reason"),
                options=reason_labels,
                key=f"panel_reason_{feature_id}_{language}",
            )
            missing[feature_id] = list(MISSING_REASON_KEYS)[reason_labels.index(reason_label)]
        else:
            values[feature_id] = int(chosen)
            missing.pop(feature_id, None)

    if unit:
        st.caption(f"{state.t('common.unit')}: {unit}")
    else:
        st.caption(f"{state.t('common.code')}: {', '.join(str(c) for c in codes)}")

    # IBEE-R1 declares, per feature, how much of the recorded *meaning* the
    # source establishes. It is shown verbatim: the UI never upgrades an
    # UNRESOLVED context into a claim, and never adds a clinical gloss.
    meaning = fixtures.feature_meaning_status(feature)
    if meaning["status"]:
        st.caption(f"{state.t('patient.panel.meaning_status')}: {meaning['status']}")
        st.caption(f"{state.t('evidence.basis')}: {meaning['source']}")

    if optional:
        st.caption(state.t("patient.panel.substitution_blocked"))
    st.markdown('<hr class="cai-divider" />', unsafe_allow_html=True)


def validate_panel() -> tuple[bool, tuple[str, ...]]:
    values = st.session_state["panel_values"]
    missing = st.session_state["panel_missing"]
    errors: list[str] = []
    for feature_id in PANEL_ORDER:
        if feature_id in values and values[feature_id] is not None:
            continue
        if feature_id in OPTIONAL_FIELDS and missing.get(feature_id):
            continue
        if feature_id in OPTIONAL_FIELDS:
            errors.append(state.t("patient.panel.validation_error_reason"))
        else:
            errors.append(state.t("patient.panel.validation_error_required"))
    st.session_state["panel_errors"] = tuple(errors)
    st.session_state["panel_validated"] = not errors
    return (not errors, tuple(errors))


def panel_summary_markup() -> str:
    language = state.language()
    values = st.session_state["panel_values"]
    missing = st.session_state["panel_missing"]
    rows: list[tuple[str, str]] = []
    for feature_id in PANEL_ORDER:
        feature = fixtures.ibee_feature(feature_id)
        label = feature["label"][language]
        unit = feature["measurement"].get("unit")
        if feature_id in values and values[feature_id] is not None:
            code = values[feature_id]
            if feature_id in NUMERIC_FIELDS:
                display = f"{code} {unit}" if unit else str(code)
            else:
                display = _codebook_label(feature, code, language)
        else:
            reason = missing.get(feature_id)
            display = state.t(MISSING_REASON_KEYS.get(reason, "common.missing"))
        rows.append((label, display))
    return ui.kv(rows)


# --------------------------------------------------------------------- OCR preview
def _document_provenance(provenance: dict[str, Any]) -> str:
    if provenance.get("kind") != "demo_fixture_extraction":
        return state.t("patient.documents.provenance_manual")
    return state.t(
        "patient.documents.provenance_page",
        page=provenance.get("page", "?"),
        line=provenance.get("line", "?"),
    )


def _extraction_state_block(document: dict[str, Any]) -> None:
    extraction = document["extraction"]
    kind = extraction["state"]
    if kind == "EXTRACTED":
        st.success(state.t("patient.documents.demo_only"))
        language = state.language()
        rows: list[dict[str, Any]] = []
        for field in extraction["fields"]:
            feature = fixtures.ibee_feature(field["feature_id"])
            entry = {
                "id": field["feature_id"],
                "label": feature["label"][language],
                "value": field["display"] if field["state"] == "present" else None,
                "unit": field["unit"],
                "state": field["state"],
                "missing_reason": field.get("missing_reason"),
                "provenance": _document_provenance(field["provenance"]),
                "quote": field["provenance"].get("quote", ""),
            }
            rows.append(entry)

        table = st.data_editor(
            [
                {
                    state.t("doctor.scientific.feature_submitted"): row["label"],
                    state.t("common.value"): row["value"],
                    state.t("common.unit"): row["unit"] or "—",
                    state.t("patient.documents.field_provenance"): row["provenance"],
                    state.t("patient.documents.quote_column"): row["quote"],
                    "_feature_id": row["id"],
                    "_original": row["value"],
                }
                for row in rows
            ],
            hide_index=True,
            disabled=[
                state.t("doctor.scientific.feature_submitted"),
                state.t("patient.documents.field_provenance"),
                state.t("patient.documents.quote_column"),
                "_feature_id",
                "_original",
            ],
            column_config={"_feature_id": None, "_original": None},
            key=f"draft_editor_{document['document_id']}_{language}",
        )
        st.caption(state.t("patient.documents.not_manual"))
        st.caption(state.t("patient.documents.edit_draft"))

        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown(f"**{state.t('patient.documents.patient_confirmation')}**")
            st.caption(state.t("patient.documents.patient_confirmation_text"))
        with col_b:
            st.markdown(f"**{state.t('patient.documents.clinician_verification')}**")
            st.caption(state.t("patient.documents.clinician_verification_text"))

        if st.button(state.t("patient.documents.confirm_simulated"), key=f"confirm_{document['document_id']}"):
            st.session_state["documents_confirmed"][document["document_id"]] = True
        if st.session_state["documents_confirmed"].get(document["document_id"]):
            ui.banner(state.t("patient.documents.confirmed_banner"), tone="ok", glyph="✓")
            st.caption(state.t("patient.documents.clinician_verification_text"))
    elif kind == "UNAVAILABLE":
        ui.banner(state.t("patient.documents.extraction_unavailable"), tone="warn", glyph="⊘")
        st.caption(state.t("common.requires_backend"))
    else:
        ui.banner(
            f"{state.t('patient.documents.extraction_refused')} ({extraction.get('reason_code')})",
            tone="danger",
            glyph="✕",
        )
        st.caption(extraction.get("text", ""))


def documents_screen() -> None:
    language = state.language()
    st.subheader(state.t("patient.documents.title"))
    st.write(state.t("patient.documents.lead"))
    ui.banner(state.t("common.simulated_action"), tone="info", glyph="ⓘ")

    catalog_doc = state.documents_catalog()
    documents = catalog_doc["documents"]
    labels = [doc["label"] for doc in documents]
    selected_label = st.selectbox(
        state.t("patient.documents.select"),
        options=labels,
        key=f"document_select_{language}",
    )
    document = documents[labels.index(selected_label)]

    uploaded = st.file_uploader(state.t("patient.documents.upload_label"), type=None, key="demo_upload")
    if uploaded is not None:
        if st.session_state.get("last_upload_name") != uploaded.name:
            st.session_state["document_upload_events"] += 1
            st.session_state["last_upload_name"] = uploaded.name
        ui.banner(state.t("patient.documents.upload_result"), tone="ok", glyph="✓")

    left, right = st.columns([3, 2])
    with left:
        lines = [f"{document['label']}  [{document['fixture_template_id']}]"]
        if document["extraction"]["state"] == "EXTRACTED":
            for field in document["extraction"]["fields"]:
                feature = fixtures.ibee_feature(field["feature_id"])
                value = field["display"] if field["state"] == "present" else state.t("doctor.assessment.report_not_recorded")
                lines.append(f"{feature['label']['en']}: {value}")
        else:
            lines.append(state.t("doctor.assessment.report_no_content"))
        ui.report_page(
            lines,
            stamp=state.t("doctor.assessment.fabricated_stamp"),
            footer=(
                f"content_sha256 {document['content_sha256'][:24]}… · "
                f"{document['page_count']} · {document['fixture_template_id']}"
            ),
        )
    with right:
        ui.card(
            state.t("patient.documents.metadata"),
            ui.kv(
                [
                    (state.t("patient.documents.kind"), document["document_kind"]),
                    (state.t("patient.documents.template"), document["fixture_template_id"]),
                    (state.t("patient.documents.pages"), str(document["page_count"])),
                    (state.t("common.status"), document["status"]),
                    ("content_sha256", document["content_sha256"][:32] + "…"),
                ]
            ),
            eyebrow=state.t("app.synthetic_tag"),
        )

    st.markdown(f"### {state.t('patient.documents.extracted')}")
    _extraction_state_block(document)
    ui.banner(state.t("patient.documents.not_manual"), tone="info", glyph="ⓘ")


# --------------------------------------------------------------------- screens
def auth_screen() -> None:
    st.subheader(state.t("patient.auth.title"))
    st.write(state.t("patient.auth.lead"))
    ui.banner(state.t("common.simulated_action"), tone="info", glyph="ⓘ")
    tab_signin, tab_register, tab_assignment = st.tabs(
        [
            state.t("patient.auth.tab_signin"),
            state.t("patient.auth.tab_register"),
            state.t("patient.auth.tab_assignment"),
        ]
    )
    with tab_signin:
        email = st.text_input(state.t("patient.auth.email"), key="auth_email")
        password = st.text_input(state.t("patient.auth.password"), type="password", key="auth_password")
        if st.button(state.t("patient.auth.submit_signin"), key="signin_button"):
            if "@" not in email:
                st.error(state.t("patient.auth.validation_email"))
            else:
                st.success(state.t("patient.auth.synthetic_label"))
                state.set_screen("overview")
                st.rerun()
    with tab_register:
        code = st.text_input(state.t("patient.auth.access_code"), key="auth_code")
        st.caption(state.t("patient.auth.access_code_help"))
        identifier = st.text_input(state.t("patient.auth.identifier"), value="DEMO-SUBJECT-4F2A91C7", key="auth_identifier")
        st.caption(state.t("patient.auth.identifier_help"))
        email = st.text_input(state.t("patient.auth.email"), key="auth_email_reg")
        password = st.text_input(state.t("patient.auth.password"), type="password", key="auth_password_reg")
        consent = st.checkbox(state.t("patient.auth.consent"), key="auth_consent")
        if st.button(state.t("patient.auth.submit_register"), key="register_button"):
            errors = []
            if len(code) < 32:
                errors.append(state.t("patient.auth.validation_code"))
            if not consent:
                errors.append(state.t("patient.auth.validation_consent"))
            if "@" not in email:
                errors.append(state.t("patient.auth.validation_email"))
            for error in errors:
                st.error(error)
            if not errors:
                st.success(state.t("patient.auth.synthetic_label"))
                state.set_screen("overview")
                st.rerun()
    with tab_assignment:
        ui.card(
            state.t("patient.auth.assigned_doctor"),
            ui.kv(
                [
                    (state.t("doctor.dashboard.patient_label"), state.t("patient.auth.assigned_doctor_demo")),
                    (state.t("doctor.dashboard.assignment_id"), state.demo_state()["assignment"]["assignment_id"]),
                    (state.t("common.status"), state.t("common.active")),
                ]
            ),
        )
        st.caption(state.t("patient.auth.assignment_note"))


def overview_screen() -> None:
    demo = state.demo_state()
    case = current_case()
    payload = lifecycle_projection(case)

    st.subheader(state.t("patient.dashboard.greeting"))
    ui.badge_row(
        [
            (state.t("app.role_patient"), "pending", "☺"),
            (state.t("app.synthetic_tag"), "warn", "◆"),
            (state.t("app.read_only_tag"), "neutral", "▤"),
        ]
    )
    st.write("")
    ui.metric_row(
        [
            (state.t("patient.dashboard.count_assessments"), str(len(demo["assessments"])), None),
            (state.t("patient.dashboard.count_documents"), str(len(demo["documents"])), None),
            (
                state.t("patient.dashboard.pending_review"),
                str(sum(1 for item in demo["assessments"] if item["status"] == "PENDING_REVIEW")),
                state.t("patient.lifecycle.pending_is_not_accepted"),
            ),
        ]
    )
    st.write("")

    left, right = st.columns([3, 2])
    with left:
        body = (
            f'<div class="cai-grid" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px">'
            f"{status_badge(case)}{ui.badge(payload['assessment']['review']['state'], 'pending', '◕')}</div>"
            + ui.paragraph(next_step_text(case))
        )
        if case == "pending_review":
            body += ui.paragraph(state.t("patient.lifecycle.pending_is_not_accepted"))
        if case in {"reviewed_accepted", "reviewed_rejected", "reassessment_requested"}:
            body += ui.paragraph(state.t("patient.dashboard.review_acceptance_note"))
        ui.card(
            state.t("patient.dashboard.status_card"),
            body,
            eyebrow=state.t("patient.dashboard.status_only_tag"),
        )
    with right:
        ui.card(
            state.t("patient.dashboard.next_step"),
            ui.paragraph(next_step_text(case))
            + ui.paragraph(state.t("app.language_switch_note")),
            eyebrow=state.t("common.status"),
        )

    show_status_only_notice(payload)
    st.caption(state.t("patient.dashboard.next_step_pending") if case == "pending_review" else "")

    st.markdown(f"### {state.t('patient.dashboard.start_new')}")
    if st.button(state.t("patient.dashboard.start_new"), key="start_new_assessment", type="primary"):
        state.set_screen("new_assessment")
        st.rerun()
    if st.button(state.t("patient.dashboard.open_latest"), key="open_latest"):
        state.set_screen("assessments")
        st.rerun()

    st.markdown(f"### {state.t('patient.lifecycle.title')}")
    st.write(state.t("patient.lifecycle.lead"))
    case_names = [state.t(CASE_TO_LABEL[case_id]) for case_id in fixtures.PATIENT_CASE_ORDER]
    chosen_name = st.radio(
        state.t("patient.lifecycle.step"),
        options=case_names,
        index=list(fixtures.PATIENT_CASE_ORDER).index(case),
        horizontal=True,
        key=f"lifecycle_radio_{case}",
    )
    chosen = fixtures.PATIENT_CASE_ORDER[case_names.index(chosen_name)]
    if chosen != case:
        st.session_state["lifecycle_case"] = chosen
        st.rerun()
    if st.button(state.t("patient.lifecycle.reset"), key="reset_lifecycle"):
        st.session_state["lifecycle_case"] = "pending_review"
        st.rerun()
    st.caption(state.t("patient.lifecycle.run_inference_help"))


def new_assessment_screen() -> None:
    language = state.language()
    st.subheader(state.t("patient.panel.title"))
    st.write(state.t("patient.panel.lead"))
    snapshot = fixtures.presentation_input()["snapshot"]
    ui.badge_row(
        [
            (f"{state.t('patient.panel.panel_id')}: {snapshot['panel']['panel_id']}", "neutral", "▤"),
            (f"v{snapshot['panel']['panel_version']}", "neutral", "▤"),
            (state.t("app.synthetic_tag"), "warn", "◆"),
        ]
    )
    st.write("")
    panel_defaults()

    left, right = st.columns([3, 2])
    with left:
        for feature_id in PANEL_ORDER:
            panel_field(feature_id)
    with right:
        ui.card(state.t("common.value"), panel_summary_markup(), eyebrow=state.t("patient.panel.title"))
        st.caption(state.t("patient.panel.units_note"))
        ui.banner(state.t("patient.panel.no_meaning_note"), tone="info", glyph="ⓘ")
        ui.banner(state.t("patient.panel.optional_note"), tone="warn", glyph="!")

    if st.button(state.t("patient.panel.submit"), key="validate_panel", type="primary"):
        ok, errors = validate_panel()
        if ok:
            st.success(state.t("patient.panel.validation_ok"))
            st.session_state["lifecycle_case"] = "input_validated"
        else:
            for error in errors:
                st.error(error)

    if st.session_state.get("panel_validated"):
        st.success(state.t("patient.panel.validation_ok"))
        if st.button(state.t("patient.lifecycle.run_inference"), key="run_inference"):
            st.session_state["lifecycle_case"] = "pending_review"
            state.set_screen("overview")
            st.rerun()
        st.caption(state.t("patient.lifecycle.run_inference_help"))


def assessments_screen() -> None:
    demo = state.demo_state()
    language = state.language()
    st.subheader(state.t("patient.nav.assessments"))
    show_status_only_notice(lifecycle_projection(current_case()))
    # One selector drives both the list highlight and the detail card below, so
    # a reviewer can never read the status of one assessment beside the detail
    # of another. It writes the same session key the lifecycle radio uses.
    case = current_case()
    cases = fixtures.PATIENT_CASE_ORDER
    case_names = [state.t(CASE_TO_LABEL[case_id]) for case_id in cases]
    chosen_name = st.radio(
        state.t("patient.lifecycle.step"),
        options=case_names,
        index=list(cases).index(case),
        horizontal=True,
        key=f"assessments_case_{case}",
    )
    chosen = cases[case_names.index(chosen_name)]
    if chosen != case:
        st.session_state["lifecycle_case"] = chosen
        st.rerun()
    rows = []
    for item in demo["assessments"]:
        rows.append(
            {
                state.t("common.status"): item["status"],
                state.t("patient.assessment.review_state"): item["review_state"],
                state.t("patient.assessment.source"): item["source_kind"],
                state.t("common.date"): item["created_at"],
                state.t("patient.assessment.assessment_id"): item["assessment_id"],
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(state.t("patient.assessment.demo_rows_note"))
    st.caption(state.t("patient.assessment.withheld_notice"))

    case = current_case()
    payload = lifecycle_projection(case)
    st.markdown(f"### {state.t('patient.assessment.title')}")
    st.markdown(status_badge(case), unsafe_allow_html=True)
    # IBEE-R1 redacts the patient binding to {}: the status-only projection no
    # longer carries an assessment id, a snapshot id or a digest. The screen
    # therefore states the redaction instead of falling back to another source.
    body = ui.kv(
        [
            (state.t("patient.assessment.assessment_id"), state.t("patient.assessment.redacted")),
            (state.t("patient.assessment.snapshot_id"), state.t("patient.assessment.redacted")),
            ("snapshot_sha256", state.t("patient.assessment.redacted")),
            (
                state.t("patient.assessment.evidence_class"),
                contract.evidence_classification(payload).get("class") or state.t("common.not_available"),
            ),
            (state.t("patient.assessment.review_state"), payload["assessment"]["review"]["state"]),
            (state.t("patient.assessment.review_version"), str(payload["assessment"]["review"]["version"])),
            (state.t("common.status"), payload["assessment"]["status"]),
            (state.t("patient.assessment.source"), payload["source"]["text"]),
        ]
    )
    ui.card(state.t("patient.assessment.binding"), body, eyebrow=payload["status"]["code"].upper())
    st.caption(evidence_label(payload))
    st.caption(state.t("patient.assessment.binding_redacted_note"))
    if payload["status"].get("inference_text"):
        st.caption(payload["status"]["inference_text"])
    st.write(payload["assessment"]["review"]["text"])
    ui.banner(payload["status"]["text"], tone="info", glyph="ⓘ")
    if payload["assessment"]["status"] == "PENDING_REVIEW":
        ui.banner(state.t("patient.lifecycle.pending_is_not_accepted"), tone="warn", glyph="!")
    st.caption(state.t("patient.assessment.no_doctor_metadata"))
    st.caption(state.t("patient.assessment.contact_note"))


def review_screen() -> None:
    case = current_case()
    payload = lifecycle_projection(case)
    st.subheader(state.t("patient.nav.review"))
    st.write(state.t("patient.assessment.title"))
    ui.card(
        state.t("patient.assessment.review_state"),
        f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px">'
        f"{status_badge(case)}"
        f"{ui.badge(payload['assessment']['review']['state'], 'pending', '◕')}</div>"
        + ui.kv(
            [
                (state.t("common.status"), payload["assessment"]["status"]),
                (state.t("patient.assessment.review_state"), payload["assessment"]["review"]["state"]),
            ]
        )
        + ui.paragraph(payload["assessment"]["review"]["text"]),
    )
    if payload["assessment"]["status"] == "PENDING_REVIEW":
        ui.banner(state.t("patient.lifecycle.pending_is_not_accepted"), tone="warn", glyph="!")
    if case == "reviewed_accepted":
        ui.banner(state.t("patient.dashboard.review_acceptance_note"), tone="ok", glyph="✓")
        st.caption(state.t("patient.lifecycle.accepted_not_diagnosis"))
    if case == "reviewed_rejected":
        ui.banner(state.t("doctor.review.not_diagnosis"), tone="danger", glyph="✕")
    if case == "reassessment_requested":
        ui.banner(state.t("patient.dashboard.next_step_abstained"), tone="warn", glyph="↻")

    st.markdown(f"### {state.t('doctor.scientific.notices_title')}")
    for notice in payload["notices"]:
        st.caption(f"• {notice}")


def messages_screen() -> None:
    demo = state.demo_state()
    language = state.language()
    st.subheader(state.t("patient.messages.title"))
    st.write(state.t("patient.messages.lead"))

    for notification in demo["notifications"]:
        tone = {"PENDING": "warn", "DELIVERED": "info", "READ": "ok"}.get(notification["delivery_state"], "neutral")
        ui.card(
            notification["type"],
            ui.kv(
                [
                    (state.t("common.status"), notification["delivery_state"]),
                    (state.t("common.date"), notification["created_at"]),
                    ("notification_id", notification["notification_id"]),
                ]
            ),
            eyebrow=state.t("common.status"),
            tight=True,
        )
        st.markdown(ui.badge(notification["delivery_state"], tone, "●"), unsafe_allow_html=True)

    st.markdown(f"### {state.t('patient.messages.from_doctor')}")
    for message in demo["messages"]:
        # The doctor's own text is preserved verbatim and labelled with its
        # authored language; the UI language never translates it.
        original = message["body_en"]
        ui.card(
            state.t("patient.messages.from_doctor"),
            ui.paragraph(f'{state.t("patient.messages.original_language_tag")}: {message["authored_language"]}')
            + ui.quoted_markup(message["body_en"])
            + ui.kv(
                [
                    (state.t("common.date"), message["created_at"]),
                    ("message_id", message["message_id"]),
                ]
            ),
            eyebrow=state.t("app.synthetic_tag"),
        )
        rx = message["prescription_json"]
        with st.expander(state.t("doctor.review.prescription_title")):
            st.caption(rx["disclaimer_en"] if language == "en" else rx["disclaimer_ar"])
            for item in rx["items"]:
                st.markdown(f"- {item['text_en'] if language == 'en' else item['text_ar']}")

    ui.banner(state.t("patient.messages.notification_read_blocked"), tone="warn", glyph="⊘")
    st.caption(state.t("patient.messages.durable_history_note"))


def history_screen() -> None:
    demo = state.demo_state()
    st.subheader(state.t("patient.history.title"))
    st.write(state.t("patient.history.lead"))
    rows = []
    for item in demo["history"]:
        if item["kind"] == "ASSESSMENT":
            rows.append(
                {
                    state.t("common.date"): item["created_at"],
                    state.t("patient.history.kind_assessment"): item["assessment_id"],
                    state.t("common.status"): item["status"],
                    state.t("patient.assessment.review_state"): item["review_state"],
                }
            )
        else:
            rows.append(
                {
                    state.t("common.date"): item["created_at"],
                    state.t("patient.history.kind_message"): item["message_id"],
                    state.t("common.status"): item["delivery_state"],
                    state.t("patient.assessment.review_state"): "—",
                }
            )
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(state.t("patient.messages.durable_history_note"))


SCREENS = {
    "auth": auth_screen,
    "overview": overview_screen,
    "new_assessment": new_assessment_screen,
    "assessments": assessments_screen,
    "documents": documents_screen,
    "review": review_screen,
    "messages": messages_screen,
    "history": history_screen,
}


def render() -> None:
    key = state.screen_key()
    screen = SCREENS.get(key)
    if screen is None:  # pragma: no cover - guarded by state.nav_options
        st.error(f"unknown patient screen: {key}")
        return
    screen()
