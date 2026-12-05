"""Transport-mode selection, sign-in and the operational screens.

This module is the only place that decides *how* the dashboard is connected. It
is deliberately separate from ``views/patient.py``, ``views/doctor.py`` and
``views/patient_b_study.py``:

* the demonstration screens keep rendering the pinned IBEE fixtures exactly as
  reviewer-approved in UI01–UI04/UI-R1;
* the connected screens below render served responses only;
* the design study stays in the demonstration area and is never reachable from a
  connected patient or doctor session.

No screen here computes a scientific value. Where the served contract withholds
something, the screen says it withheld it.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Callable, Final

import streamlit as st

from .. import client, state
from ..i18n import catalog
from ..transport import (CAPABILITIES, D5C_DEPENDENCIES, ReturnedBodyError, TransportError,
                         UnsupportedCapability)
from ..transport import contract as c
from ..ui import components as ui
from . import patient_response, patient_science

PANEL_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")
MANDATORY: Final[frozenset[str]] = frozenset(("age", "sex", "cp"))
OPTIONAL: Final[frozenset[str]] = frozenset(("trestbps", "restecg"))
MISSING_REASONS: Final[tuple[str, ...]] = ("not_provided", "not_measured", "not_available_at_time", "unknown")

PATIENT_SCREENS: Final[tuple[str, ...]] = (
    "overview",
    "profile",
    "assessment",
    "assessments",
    "patient_science",
    "documents",
    "messages",
    "notifications",
    "history",
    "account",
)
DOCTOR_SCREENS: Final[tuple[str, ...]] = (
    "patients",
    "queue",
    "scientific",
    "enrolment",
    "notifications",
    "history",
    "account",
)
ADMIN_SCREENS: Final[tuple[str, ...]] = ("admin", "account")

SCREEN_KEYS: Final[dict[str, str]] = {
    "overview": "connected.nav_overview",
    "profile": "connected.nav_profile",
    "assessment": "connected.nav_assessment",
    "assessments": "connected.nav_assessments",
    "patient_science": "connected.nav_patient_science",
    "documents": "connected.nav_documents",
    "messages": "connected.nav_messages",
    "notifications": "connected.nav_notifications",
    "history": "connected.nav_history",
    "account": "connected.nav_account",
    "patients": "connected.nav_patients",
    "queue": "connected.nav_review_queue",
    "scientific": "connected.nav_scientific",
    "enrolment": "connected.nav_enrolment",
    "admin": "connected.nav_admin",
}

#: The served review vocabulary, with the reason codes the backend accepts for
#: each decision (``constants.REASON_CODES_BY_DECISION``).
DECISION_REASONS: Final[dict[str, tuple[str, ...]]] = c.REASON_CODES_BY_DECISION

#: The served attestation codes (``constants.ATTESTATION_CODES``).
ATTESTATIONS: Final[tuple[str, ...]] = (
    "PRIOR_IN_PERSON_VISIT_DEMO",
    "PRIOR_TELEHEALTH_VISIT_DEMO",
)

#: The demo templates the backend admits by content (``fixture_manifest.json``).
DEMO_TEMPLATES: Final[dict[str, tuple[str, str]]] = {
    "RESTING_CARDIAC_DEMO_REPORT": ("CAI-DEMO-RESTING-CARDIAC-REPORT-V1", "resting cardiac demo report"),
    "UNRELATED_LAB_DEMO_REPORT": ("CAI-DEMO-UNRELATED-LABS-V1", "unrelated labs demo report"),
}


# --------------------------------------------------------------------- helpers
def screens_for(role: str) -> tuple[str, ...]:
    if role == "patient":
        return PATIENT_SCREENS
    if role == "doctor":
        return DOCTOR_SCREENS
    if role == "admin":
        return ADMIN_SCREENS
    return ()


def current_screen() -> str:
    role = client.role()
    options = screens_for(role)
    saved = st.session_state.get("connected_screen")
    if saved in options:
        return str(saved)
    return options[0] if options else ""


def set_screen(key: str) -> None:
    if key not in screens_for(client.role()):
        # A screen outside the session's role is refused, not silently applied.
        raise client.WrongRole(client.role(), key)
    st.session_state["connected_screen"] = key


def _error_block(error: BaseException) -> None:
    described = client.record_error(error)
    ui.banner(state.t("connected.error_title"), tone="danger", glyph="✕")
    st.caption(state.t("connected.error_hint"))
    rows = [("code", described["code"])]
    if described.get("status"):
        rows.append(("status", str(described["status"])))
    if described.get("capability"):
        rows.append(("capability", str(described["capability"])))
    st.markdown(ui.kv(rows), unsafe_allow_html=True)
    st.caption(described.get("message") or "")
    if isinstance(error, UnsupportedCapability):
        st.caption(CAPABILITIES[str(described.get("capability", ""))].note
                   if str(described.get("capability", "")) in CAPABILITIES else "")


def guarded(action: Callable[[], Any]) -> Any:
    """Run a page action, rendering a typed failure instead of falling back."""

    try:
        value = action()
    except client.WrongRole as error:
        _error_block(error)
        return None
    except UnsupportedCapability as error:
        _error_block(error)
        return None
    except TransportError as error:
        if error.code == "session_expired" or (error.status == 401):
            ui.banner(state.t("connected.session_expired"), tone="danger", glyph="✕")
            client.sign_out()
            st.rerun()
        elif error.code in ("upstream_unavailable", "not_connected"):
            ui.banner(state.t("connected.backend_unavailable"), tone="danger", glyph="✕")
            st.caption(str(error))
        else:
            _error_block(error)
        return None
    except c.RequestShapeError as error:
        st.error(str(error))
        return None
    client.clear_error()
    return value


def _last_error_notice() -> None:
    error = client.last_error()
    if not error:
        return
    with st.container():
        ui.banner(state.t("connected.error_title"), tone="warn", glyph="!")
        st.caption(f"code = {error['code']}" + (f" · status = {error['status']}" if error.get("status") else ""))
        if st.button(state.t("connected.dismiss"), key="dismiss_last_error"):
            client.clear_error()
            st.rerun()


# ------------------------------------------------------------- mode + sign-in
def mode_gate() -> None:
    """The first screen of the app: choose a mode, explicitly."""

    st.subheader(state.t("connected.mode_label"))
    options = (client.MODE_DEMO, client.MODE_CONNECTED)
    labels = (state.t("connected.mode_demo"), state.t("connected.mode_connected"))
    current = client.mode()
    choice = st.radio(
        state.t("connected.mode_label"),
        options=labels,
        index=options.index(current),
        key="mode_radio",
    )
    chosen = options[labels.index(choice)]
    st.caption(state.t("connected.mode_demo_note") if chosen == client.MODE_DEMO
               else state.t("connected.mode_connected_note"))

    if chosen == client.MODE_DEMO:
        if st.button(state.t("connected.enter_demo"), key="enter_demo", type="primary"):
            client.start_demo()
            st.rerun()
        return

    url = st.text_input(
        state.t("connected.base_url"),
        value=client.base_url(),
        key="connected_base_url_input",
        help=state.t("connected.base_url_help"),
    )
    if not url.strip():
        ui.banner(state.t("connected.no_backend"), tone="warn", glyph="!")
    if st.button(state.t("connected.enter_connected"), key="enter_connected", type="primary"):
        if not url.strip():
            st.error(state.t("connected.no_backend"))
        else:
            client._connection().base_url = url.strip().rstrip("/")
            client._set_mode(client.MODE_CONNECTED)
            st.rerun()


def signin_screen() -> None:
    conn = client.connection()
    st.subheader(state.t("connected.signin_title"))
    st.write(state.t("connected.signin_lead"))
    st.caption(f"base_url = {conn.base_url or client.base_url() or '—'}")

    with st.form("connected_signin", clear_on_submit=False):
        email = st.text_input(state.t("connected.email"), key="connected_email")
        password = st.text_input(state.t("connected.password"), type="password", key="connected_password")
        submitted = st.form_submit_button(state.t("connected.signin"), type="primary")
    if submitted:
        if "@" not in email or not password:
            st.error(state.t("patient.auth.validation_email"))
        else:
            def attempt() -> Any:
                return client.login(email, password)

            if guarded(attempt) is not None:
                st.rerun()
    if st.button(state.t("connected.enter_demo"), key="signin_back_to_demo"):
        client.start_demo()
        st.rerun()


def password_gate() -> None:
    """A temporary-password account can do exactly three things: read, change, leave."""

    conn = client.connection()
    st.subheader(state.t("connected.change_password"))
    ui.banner(state.t("connected.password_change_required"), tone="warn", glyph="!")
    st.caption(state.t("connected.password_policy"))
    with st.form("connected_password_change"):
        current = st.text_input(state.t("connected.current_password"), type="password", key="pw_current")
        new = st.text_input(state.t("connected.new_password"), type="password", key="pw_new")
        repeat = st.text_input(state.t("connected.new_password"), type="password", key="pw_repeat")
        submitted = st.form_submit_button(state.t("connected.change_password"), type="primary")
    if submitted:
        if new != repeat:
            st.error(state.t("patient.auth.validation_consent"))
        else:
            def change() -> Any:
                return client.change_password(current, new)

            if guarded(change) is not None:
                st.success(state.t("connected.password_changed"))
                st.rerun()
    if st.button(state.t("connected.signout"), key="password_gate_signout"):
        client.sign_out()
        st.rerun()
    st.caption(conn.base_url)


# --------------------------------------------------------------- chrome pieces
def sidebar(role: str) -> tuple[str, ...]:
    options = screens_for(role)
    if not options:
        return options
    labels = [state.t(SCREEN_KEYS[key]) for key in options]
    current = current_screen()
    index = options.index(current) if current in options else 0
    choice = st.radio(
        state.t("connected.nav_title"),
        options=labels,
        index=index,
        key=f"connected_nav_{role}_{current}",
    )
    chosen = options[labels.index(choice)]
    if chosen != current:
        set_screen(chosen)
        st.rerun()
    return options


def identity_card() -> None:
    conn = client.connection()
    ui.card(
        state.t("connected.role_from_server"),
        ui.kv(
            [
                (state.t("connected.account.user"), conn.user_id or "—"),
                (state.t("connected.account.role"), conn.role or "—"),
                (state.t("connected.account.email"), conn.email or "—"),
                (state.t("common.status"), conn.status or "—"),
            ]
        ),
        eyebrow=str(conn.base_url or ""),
    )
    # The role-fixed note is printed once by the sidebar, next to the identity
    # card, so it is not repeated under the card as well.


def sign_out_button(key: str = "sidebar_signout") -> None:
    if st.button(state.t("connected.signout"), key=key):
        client.sign_out()
        st.rerun()


# ------------------------------------------------------------- patient: profile
def _panel_widgets(profile: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], bool]:
    """The five-field editor over the served panel rules.

    Returns ``(inputs, units, missing_reasons, complete)``. Units are the only
    derived thing here, and they are derived from the *contract's* fixed unit
    tokens (years, mmHg), not from a model.
    """

    values: dict[str, Any] = {}
    reasons: dict[str, Any] = {}
    stored_inputs = profile.get("inputs") or {}
    stored_reasons = profile.get("missing_reasons") or {}

    left, right = st.columns(2)
    with left:
        age = st.number_input(
            "age", min_value=0, max_value=120, step=1,
            value=int(stored_inputs.get("age") or 0), key="panel_age",
        )
        values["age"] = int(age)
        sex = st.selectbox("sex", options=[0, 1], index=[0, 1].index(int(stored_inputs.get("sex") or 0)),
                           key="panel_sex", format_func=lambda v: f"{v}")
        values["sex"] = int(sex)
        cp = st.selectbox("cp", options=[1, 2, 3, 4],
                          index=[1, 2, 3, 4].index(int(stored_inputs.get("cp") or 1)),
                          key="panel_cp", format_func=lambda v: f"{v}")
        values["cp"] = int(cp)
    with right:
        for field in ("trestbps", "restecg"):
            present = stored_inputs.get(field)
            record = st.checkbox(
                state.t("patient.panel.record_missing"),
                value=present is None,
                key=f"panel_missing_{field}",
                help=field,
            )
            if record:
                reason = st.selectbox(
                    state.t("patient.panel.missing_reason"), options=MISSING_REASONS,
                    index=MISSING_REASONS.index(stored_reasons.get(field, "not_provided")),
                    key=f"panel_reason_{field}",
                )
                reasons[field] = reason
            else:
                if field == "trestbps":
                    values[field] = int(st.number_input("trestbps", min_value=40, max_value=300, step=1,
                                                        value=int(present or 120), key="panel_trestbps"))
                else:
                    values[field] = int(st.selectbox("restecg", options=[0, 1, 2],
                                                     index=[0, 1, 2].index(int(present or 0)),
                                                     key="panel_restecg", format_func=lambda v: f"{v}"))

    units = {field: "years" for field in ("age",) if values.get("age") is not None}
    if values.get("trestbps") is not None:
        units["trestbps"] = "mmHg"
    # Completeness follows the served rule: the profile is COMPLETE when the
    # three mandatory history fields are present. An optional field recorded as
    # missing keeps its reason and does not make the profile incomplete.
    complete = all(values.get(field) is not None for field in sorted(MANDATORY))
    return values, units, reasons, complete


def profile_screen() -> None:
    st.subheader(state.t("connected.profile.title"))
    st.write(state.t("connected.profile.lead"))
    profile = guarded(client.health_profile)
    if profile is None:
        return
    status = str(profile.get("status") or "")
    ui.card(
        state.t("connected.profile.title"),
        ui.kv(
            [
                (state.t("connected.profile.version"), str(profile.get("version_number", "—"))),
                (state.t("connected.profile.status"), status or "—"),
                (state.t("connected.profile.digest"), str(profile.get("profile_sha256") or "—")),
                (state.t("patient.assessment.source"), str((profile.get("provenance") or {}).get("source_kind") or "—")),
            ]
        ),
        eyebrow=str(profile.get("health_profile_id") or ""),
    )
    if status != "COMPLETE":
        ui.banner(state.t("connected.profile.incomplete"), tone="warn", glyph="!")

    st.markdown(f"#### {state.t('patient.panel.title')}")
    inputs, units, reasons, complete = _panel_widgets(profile)
    st.caption(state.t("patient.panel.no_meaning_note"))
    if st.button(state.t("connected.profile.save"), key="save_profile", type="primary"):
        if not complete:
            st.error(state.t("patient.panel.missing_reason_required"))
        else:
            def save() -> Any:
                return client.patch_health_profile(
                    inputs=inputs, units=units, missing_reasons=reasons,
                    version=int(profile.get("version_number") or 1),
                )

            saved = guarded(save)
            if saved is not None:
                st.success(state.t("connected.profile.saved"))
                st.rerun()


# --------------------------------------------------------- patient: assessment
def _assignment_id() -> str:
    data = client.assignments()
    for item in data.get("assignments") or []:
        if item.get("active"):
            return str(item["assignment_id"])
    return ""


def assessment_screen() -> None:
    st.subheader(state.t("connected.assessment.title"))
    st.write(state.t("connected.assessment.lead"))
    profile = guarded(client.health_profile)
    if profile is None:
        return
    if str(profile.get("status")) != "COMPLETE":
        ui.banner(state.t("connected.profile.incomplete"), tone="warn", glyph="!")
    assignment_id = _assignment_id()
    if not assignment_id:
        ui.banner(state.t("connected.assessment.no_assignment"), tone="warn", glyph="!")
        return
    ui.card(
        state.t("doctor.dashboard.assignment_id"),
        ui.kv(
            [
                (state.t("doctor.dashboard.assignment_id"), assignment_id),
                (state.t("connected.profile.version"), str(profile.get("version_number"))),
                (state.t("connected.profile.digest"), str(profile.get("profile_sha256"))),
            ]
        ),
    )
    st.caption(state.t("connected.assessment.ocr_blocked"))
    if st.button(state.t("connected.assessment.submit"), key="submit_assessment", type="primary"):
        def submit() -> Any:
            return client.create_assessment(assignment_id=assignment_id,
                                            health_profile_id=str(profile["health_profile_id"]))

        payload = guarded(submit)
        if payload is not None:
            st.success(state.t("connected.assessment.submitted"))
            st.caption(f"assessment_id = {payload.get('assessment_id')} · status = {payload.get('status')}")
            st.session_state["connected_assessment_id"] = payload.get("assessment_id")
            st.rerun()


def assessments_screen() -> None:
    st.subheader(state.t("connected.patient.title"))
    st.write(state.t("connected.patient.lead"))
    data = guarded(client.assessments)
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.patient.no_assessments"), tone="info", glyph="ⓘ")
        return
    rows = [
        {
            state.t("patient.assessment.assessment_id"): item.get("assessment_id"),
            state.t("common.status"): item.get("status"),
            state.t("patient.assessment.review_state"): item.get("review_state"),
            state.t("patient.assessment.source"): item.get("source_kind"),
            state.t("common.date"): item.get("created_at"),
        }
        for item in items
    ]
    st.dataframe(rows, hide_index=True, width="stretch")

    labels = [f"{item.get('created_at')} · {item.get('status')}" for item in items]
    choice = st.selectbox(state.t("patient.assessment.assessment_id"), options=labels, key="connected_assessment_pick")
    selected = items[labels.index(choice)]
    assessment_id = str(selected["assessment_id"])

    detail = guarded(lambda: client.assessment(assessment_id))
    if detail is None:
        return
    payload = patient_response.adapt_served_assessment(detail)
    patient_response.render_status_only_notice(payload)
    patient_response.render_status_card(payload)

    if st.button(state.t("connected.assessment.poll"), key="poll_assessment"):
        def poll() -> Any:
            return client.poll_assessment(assessment_id, interval=1.0, max_attempts=6)

        polled = guarded(poll)
        if polled is not None:
            terminal = bool(polled.get("_poll_terminal"))
            result = patient_response.adapt_served_assessment(polled)
            patient_response.render_status_card(result, index=1)
            (st.success if terminal else st.info)(
                state.t("connected.assessment.terminal") if terminal
                else state.t("connected.assessment.still_running")
            )


def _ocr_confirmed_panel(document_id: str, extraction: dict[str, Any]) -> None:
    """Submit the confirmed extraction for an OCR-confirmed assessment.

    The body carries ``ocr_source`` = {document_id, extraction_id,
    extraction_version} and **no** ``panel_input``: the backend re-reads the five
    values from the confirmed extraction, so a caller cannot substitute manual
    values and the provenance cannot be relabelled manual.
    """

    capability = CAPABILITIES["assessments.create_ocr"]
    st.markdown(f"#### {state.t('connected.ocr_assessment.title')}")
    st.write(state.t("connected.ocr_assessment.lead"))
    ui.banner(state.t("connected.ocr_assessment.identity_only"), tone="info", glyph="ⓘ")
    st.markdown(
        ui.kv(
            [
                ("document_id", document_id),
                ("extraction_id", str(extraction.get("extraction_id"))),
                ("extraction_version", str(extraction.get("extraction_version"))),
                ("capability state", capability.state),
            ]
        ),
        unsafe_allow_html=True,
    )
    st.caption(state.t("connected.ocr_assessment.refusal_note"))

    assignment_id = _assignment_id()
    if not assignment_id:
        ui.banner(state.t("connected.assessment.no_assignment"), tone="warn", glyph="!")
        return
    profile = guarded(client.health_profile)
    if profile is None:
        return
    if st.button(state.t("connected.ocr_assessment.submit"), key="submit_ocr_assessment",
                 type="primary"):
        payload = guarded(lambda: client.create_ocr_assessment(
            assignment_id=assignment_id,
            health_profile_id=str(profile["health_profile_id"]),
            document_id=document_id,
            extraction_id=str(extraction["extraction_id"]),
            extraction_version=int(extraction["extraction_version"]),
        ))
        if payload is not None:
            st.success(state.t("connected.ocr_assessment.submitted"))
            st.caption(f"assessment_id = {payload.get('assessment_id')} · "
                       f"input_mode = ocr_confirmed · status = {payload.get('status')}")
            st.session_state["connected_assessment_id"] = payload.get("assessment_id")


# ------------------------------------------------- patient: scientific read
def patient_science_screen() -> None:
    """The patient scientific read: strict two-shape consumer, fail closed.

    The backend's answer decides everything. There is no switch on this screen
    that can produce science: if the backend serves the pending route it will
    answer either a status-only document or a validated IBEE-R2 patient
    document; anything else is rendered as a refusal with no content.
    """

    st.subheader(state.t("patient.science.title"))
    st.write(state.t("patient.science.lead"))

    capability = CAPABILITIES["patient.scientific_read"]
    probe = state.patient_science_endpoint_probe()
    if not capability.available and not (
        capability.state == "PENDING_D5_D" and probe
    ):
        ui.banner(state.t("patient.science.pending_banner"), tone="warn", glyph="⊘")
        ui.card(
            state.t("patient.science.pending_title"),
            ui.kv(
                [
                    ("capability", "patient.scientific_read"),
                    ("state", capability.state),
                    ("method", str(capability.method or "—")),
                    ("path", str(capability.path or "—")),
                    ("dependency", str(capability.d5c_dependency or "—")),
                ]
            ),
        )
        st.caption(state.t("patient.science.pending_lead"))
        patient_science.render_status_only(None)
        return

    if capability.state == "PENDING_D5_D" and not probe:
        # Default build: the pinned inventory has no route, so nothing is sent.
        ui.banner(state.t("patient.science.pending_banner"), tone="warn", glyph="⊘")
        return

    data = guarded(client.assessments)
    items = (data or {}).get("items") or []
    if not items:
        ui.banner(state.t("connected.assessment.none"), tone="info", glyph="ⓘ")
        return
    labels = [
        f"{item.get('created_at')} · {item.get('status')} · {str(item.get('assessment_id'))[:8]}"
        for item in items
    ]
    known = st.session_state.get("connected_assessment_id")
    index = next(
        (position for position, item in enumerate(items)
         if str(item.get("assessment_id")) == str(known)),
        0,
    )
    choice = st.selectbox(state.t("patient.assessment.assessment_id"),
                          options=labels, index=index, key="patient_science_pick")
    assessment_id = str(items[labels.index(choice)]["assessment_id"])

    language = state.language()
    st.caption(state.t("patient.science.language_note"))

    def read() -> Any:
        return client.patient_scientific_read(assessment_id, language,
                                               route_available=probe)

    try:
        document = read()
    except UnsupportedCapability as error:
        ui.banner(state.t("patient.science.pending_banner"), tone="warn", glyph="⊘")
        st.caption(str(error))
        patient_science.render_status_only(None)
        return
    except ReturnedBodyError as error:
        result = patient_science.PatientScience(
            patient_science.KIND_REFUSED, language, refusal="malformed_json", detail=str(error)
        )
        patient_science.render_refusal(result)
        return
    except TransportError as error:
        if error.code == "not_served":
            refusal = "not_served"
        else:
            refusal = {
                401: "unauthenticated",
                403: "forbidden",
                404: "not_found",
            }.get(int(error.status or 0), "upstream_unavailable")
        result = patient_science.PatientScience(
            patient_science.KIND_REFUSED, language, refusal=refusal,
            detail=f"{error.code}: {error}",
        )
        patient_science.render_refusal(result)
        return

    result = patient_science.classify(document, language=language)
    if result.renders_science:
        patient_science.render(result.document or {}, language=language)
    elif result.renders_status:
        patient_science.render_status_only(result.document)
    else:
        patient_science.render_refusal(result)


# ---------------------------------------------------------- patient: documents
def documents_screen() -> None:
    st.subheader(state.t("connected.documents.title"))
    st.write(state.t("connected.documents.lead"))
    ui.banner(state.t("connected.documents.ocr_not_inference"), tone="warn", glyph="!")

    with st.expander(state.t("connected.documents.upload"), expanded=False):
        kind_label = st.selectbox(state.t("connected.documents.template"),
                                  options=[v[1] for v in DEMO_TEMPLATES.values()],
                                  key="upload_template_label")
        kind = next(k for k, v in DEMO_TEMPLATES.items() if v[1] == kind_label)
        uploaded = st.file_uploader(state.t("connected.documents.file"),
                                    type=["pdf", "png", "jpg", "jpeg"], key="upload_file")
        st.caption(state.t("connected.documents.upload_media"))
        if st.button(state.t("connected.documents.upload"), key="do_upload", type="primary"):
            if uploaded is None:
                st.error(state.t("connected.documents.file"))
            else:
                content = uploaded.getvalue()
                media = c.UPLOAD_EXTENSIONS.get(uploaded.name.rsplit(".", 1)[-1].lower(), "")
                if media not in c.UPLOAD_MEDIA_TYPES or len(content) > c.UPLOAD_MAX_BYTES:
                    st.error(state.t("connected.documents.upload_media"))
                else:
                    def upload() -> Any:
                        return client.upload_document(
                            filename=uploaded.name, content=content, media_type=media,
                            document_kind=kind, fixture_template_id=DEMO_TEMPLATES[kind][0],
                        )

                    payload = guarded(upload)
                    if payload is not None:
                        st.success(state.t("connected.documents.uploaded"))
                        st.caption(f"document_id = {payload.get('document_id')} · status = {payload.get('status')}")

    data = guarded(client.documents)
    if data is None:
        return
    items = data.get("items") or []
    st.markdown(f"#### {state.t('connected.documents.list')}")
    if not items:
        ui.banner(state.t("connected.documents.none"), tone="info", glyph="ⓘ")
        return
    labels = [f"{item.get('created_at')} · {item.get('document_kind')} · {str(item.get('document_id'))[:8]}" for item in items]
    choice = st.selectbox(state.t("connected.documents.list"), options=labels, key="document_pick")
    document = items[labels.index(choice)]
    document_id = str(document["document_id"])

    ui.card(
        state.t("connected.documents.metadata"),
        ui.kv(
            [
                ("document_id", document_id),
                (state.t("common.status"), str(document.get("status"))),
                ("document_kind", str(document.get("document_kind"))),
                ("fixture_template_id", str(document.get("fixture_template_id"))),
                ("declared_media_type", str(document.get("declared_media_type"))),
                ("byte_size", str(document.get("byte_size"))),
                ("content_sha256", str(document.get("content_sha256"))),
                ("latest_extraction_status", str(document.get("latest_extraction_status") or "—")),
            ]
        ),
    )

    if st.button(state.t("connected.documents.download"), key="download_document"):
        loaded = guarded(lambda: client.document_bytes(document_id))
        if loaded is not None:
            content, media = loaded
            st.success(state.t("connected.documents.downloaded"))
            st.download_button(
                state.t("connected.documents.download"),
                data=content,
                file_name=f"{document_id}.{ 'pdf' if media == 'application/pdf' else ('png' if media == 'image/png' else 'jpg')}",
                mime=media or "application/octet-stream",
                key="download_document_button",
            )

    col_extract, col_confirm = st.columns(2)
    with col_extract:
        if st.button(state.t("connected.documents.extract"), key="run_extract", type="primary"):
            payload = guarded(lambda: client.extract_document(document_id))
            if payload is not None:
                status = str(payload.get("extraction_status") or "")
                if status == "UNSUPPORTED_TEMPLATE":
                    ui.banner(state.t("connected.documents.unsupported_template"), tone="warn", glyph="⊘")
                else:
                    st.success(state.t("connected.documents.extracted"))
                    if status == "NEEDS_MANUAL_REVIEW":
                        st.caption(state.t("connected.documents.needs_review"))

    extraction_payload = guarded(lambda: client.extraction(document_id))
    if extraction_payload is None:
        return
    if not extraction_payload:
        ui.banner(state.t("connected.documents.extraction_none"), tone="info", glyph="ⓘ")
        return
    fields = extraction_payload.get("fields") or []
    st.markdown(f"#### {state.t('connected.documents.extract')}")
    st.caption(
        f"extraction_id = {extraction_payload.get('extraction_id')} · "
        f"version = {extraction_payload.get('extraction_version')} · "
        f"status = {extraction_payload.get('extraction_status')} · "
        f"is_confirmed = {extraction_payload.get('is_confirmed')}"
    )
    rows = [
        {
            state.t("connected.documents.field"): field.get("field_name"),
            state.t("connected.documents.raw"): field.get("raw_text"),
            state.t("connected.documents.value"): field.get("typed_value_json"),
            state.t("connected.documents.parse"): field.get("parse_status"),
            state.t("connected.documents.confidence"): field.get("confidence"),
            state.t("common.source"): field.get("provenance_kind"),
        }
        for field in fields
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(state.t("connected.documents.not_clinician_verified"))

    # The served extraction is a draft: ``confirmed_value_json`` is null for every
    # field until the patient confirms it. The dashboard therefore asks for the
    # five values (pre-filled from the draft's typed value) and a missing reason
    # for anything left empty. It never confirms a value the patient did not see.
    draft = {str(row.get("field_name")): row for row in fields if str(row.get("field_name")) in PANEL_ORDER}
    with st.form("extraction_confirm_form", clear_on_submit=False):
        st.markdown(f"#### {state.t('connected.documents.confirm')}")
        st.caption(state.t("connected.documents.confirm_lead"))
        editor_values: dict[str, int | None] = {}
        editor_reasons: dict[str, str] = {}
        for name in PANEL_ORDER:
            row = draft.get(name) or {}
            typed = row.get("typed_value_json")
            try:
                typed_int = int(typed) if typed is not None else None
            except (TypeError, ValueError):
                typed_int = None
            left, right = st.columns(2)
            with left:
                raw = st.text_input(
                    f"{name} · {state.t('connected.documents.raw')}",
                    value="" if typed_int is None else str(typed_int),
                    key=f"confirm_value_{name}",
                    help=str(row.get("raw_text") or ""),
                )
            with right:
                editor_reasons[name] = st.selectbox(
                    f"{name} · {state.t('patient.panel.missing_reason')}",
                    options=list(MISSING_REASONS),
                    index=list(MISSING_REASONS).index("not_provided"),
                    key=f"confirm_reason_{name}",
                    help=state.t("connected.documents.confirm_hint"),
                )
            stripped = raw.strip()
            if not stripped:
                editor_values[name] = None
            elif re.fullmatch(r"-?\d{1,4}", stripped):
                editor_values[name] = int(stripped)
            else:
                editor_values[name] = None
                editor_reasons[name] = "__invalid__"

        confirmed_clicked = st.form_submit_button(
            state.t("connected.documents.confirm"), type="primary",
            disabled=bool(extraction_payload.get("is_confirmed")),
        )

    if confirmed_clicked:
        confirmed: dict[str, Any] = {k: v for k, v in editor_values.items() if v is not None}
        reasons: dict[str, Any] = {k: v for k, v in editor_reasons.items() if k not in confirmed}
        units: dict[str, Any] = {k: ("years" if k == "age" else "mmHg")
                                 for k in ("age", "trestbps") if k in confirmed}
        if any(reason == "__invalid__" for reason in reasons.values()):
            st.error(state.t("patient.panel.validation_error_numeric"))
        elif any(field in MANDATORY and field not in confirmed for field in MANDATORY):
            st.error(state.t("patient.panel.validation_error_required"))
        elif any(reason not in MISSING_REASONS for reason in reasons.values()):
            st.error(state.t("patient.panel.missing_reason_required"))
        else:
            payload = guarded(lambda: client.confirm_document(
                document_id,
                extraction_id=str(extraction_payload["extraction_id"]),
                extraction_version=int(extraction_payload["extraction_version"]),
                inputs=confirmed, units=units, missing_reasons=reasons,
            ))
            if payload is not None:
                st.success(state.t("connected.documents.confirmed"))
                st.caption(f"confirmed_values_sha256 = {payload.get('confirmed_values_sha256')}")
                st.rerun()

    # The confirmed extraction is the only way OCR values may reach inference,
    # and it is submitted as *identities*, never as caller-supplied values.
    if extraction_payload.get("is_confirmed"):
        _ocr_confirmed_panel(document_id, extraction_payload)


# --------------------------------------------------- messages / notifications
def messages_screen() -> None:
    st.subheader(state.t("connected.messages.title"))
    st.write(state.t("connected.messages.lead"))
    data = guarded(client.messages)
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.messages.none"), tone="info", glyph="ⓘ")
        return
    for item in items:
        ui.card(
            str(item.get("created_at") or ""),
            ui.quoted_markup(str(item.get("body") or "")),
            eyebrow=state.t("patient.messages.from_doctor"),
        )
        prescription = item.get("prescription_json")
        if prescription:
            st.markdown(f"**{state.t('connected.messages.prescription')}**")
            for entry in prescription.get("items") or []:
                st.markdown(f"- {entry}")
        st.caption(
            f"delivery_state = {item.get('delivery_state')} · version = {item.get('notification_version')} · "
            f"read_at = {item.get('read_at') or '—'}"
        )


def notifications_screen() -> None:
    st.subheader(state.t("connected.notifications.title"))
    st.write(state.t("connected.notifications.lead"))
    data = guarded(client.notifications)
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.notifications.none"), tone="info", glyph="ⓘ")
        return
    rows = [
        {
            "type": item.get("type"),
            state.t("common.status"): item.get("delivery_state"),
            "version": item.get("version"),
            state.t("common.date"): item.get("created_at"),
            state.t("connected.notifications.read_at"): item.get("read_at") or "—",
        }
        for item in items
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    labels = [f"{item.get('type')} · {item.get('created_at')}" for item in items]
    choice = st.selectbox(state.t("connected.notifications.title"), options=labels, key="notification_pick")
    item = items[labels.index(choice)]
    if str(item.get("delivery_state")) == "READ":
        st.caption(state.t("connected.notifications.marked"))
    if st.button(state.t("connected.notifications.mark_read"), key="mark_read", type="primary"):
        payload = guarded(lambda: client.mark_notification_read(
            str(item["notification_id"]), int(item.get("version") or 0)
        ))
        if payload is not None:
            st.success(state.t("connected.notifications.marked"))


def history_screen() -> None:
    st.subheader(state.t("connected.history.title"))
    st.write(state.t("connected.history.lead"))
    if client.role() == "doctor":
        patients = guarded(client.assigned_patients)
        if not patients:
            return
        items = patients.get("items") or []
        if not items:
            ui.banner(state.t("connected.doctor.no_patients"), tone="info", glyph="ⓘ")
            return
        labels = [f"{item.get('patient_label')} · {str(item.get('assignment_id'))[:8]}" for item in items]
        choice = st.selectbox(state.t("connected.doctor.patients"), options=labels, key="history_assignment")
        data = guarded(lambda: client.doctor_history(str(items[labels.index(choice)]["assignment_id"])))
    else:
        data = guarded(client.history)
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.history.none"), tone="info", glyph="ⓘ")
        return
    st.dataframe(items, hide_index=True, width="stretch")


def account_screen() -> None:
    st.subheader(state.t("connected.account.title"))
    st.write(state.t("connected.account.lead"))
    payload = guarded(client.me)
    conn = client.connection()
    ui.card(
        state.t("connected.account.title"),
        ui.kv(
            [
                (state.t("connected.account.user"), conn.user_id or "—"),
                (state.t("connected.account.role"), str(payload.get("role") if payload else conn.role)),
                (state.t("connected.account.email"), str((payload or {}).get("email") or "—")),
                (state.t("common.status"), str((payload or {}).get("status") or "—")),
                (state.t("connected.account.expires"), conn.signed_in_at or "—"),
            ]
        ),
        eyebrow=str(conn.base_url or ""),
    )
    if conn.password_change_required:
        ui.banner(state.t("connected.password_change_required"), tone="warn", glyph="!")
    sign_out_button("account_signout")


# ----------------------------------------------------------------- doctor views
def patients_screen() -> None:
    st.subheader(state.t("connected.doctor.patients"))
    st.write(state.t("connected.doctor.patients_lead"))
    data = guarded(client.assigned_patients)
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.doctor.no_patients"), tone="info", glyph="ⓘ")
        return
    st.dataframe(items, hide_index=True, width="stretch")
    st.caption(f"count = {len(items)}")


def _select_assignment() -> tuple[str, str]:
    data = guarded(client.assigned_patients)
    items = (data or {}).get("items") or []
    if not items:
        ui.banner(state.t("connected.doctor.no_patients"), tone="info", glyph="ⓘ")
        return "", ""
    labels = [f"{item.get('patient_label')} · {str(item.get('assignment_id'))[:8]}" for item in items]
    choice = st.selectbox(state.t("connected.doctor.patients"), options=labels, key="assignment_pick")
    item = items[labels.index(choice)]
    return str(item["assignment_id"]), str(item.get("patient_label") or "")


def queue_screen() -> None:
    st.subheader(state.t("connected.doctor.queue"))
    st.write(state.t("connected.doctor.queue_lead"))
    assignment_id, patient_label = _select_assignment()
    if not assignment_id:
        return
    data = guarded(lambda: client.review_queue(assignment_id))
    if data is None:
        return
    items = data.get("items") or []
    if not items:
        ui.banner(state.t("connected.doctor.queue_empty"), tone="info", glyph="ⓘ")
        return
    rows = [
        {
            state.t("patient.assessment.assessment_id"): item.get("assessment_id"),
            state.t("common.status"): item.get("status"),
            state.t("patient.assessment.review_state"): item.get("review_state"),
            state.t("patient.assessment.review_version"): item.get("review_version"),
            state.t("common.date"): item.get("created_at"),
        }
        for item in items
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    labels = [f"{item.get('created_at')} · {item.get('status')}" for item in items]
    choice = st.selectbox(state.t("patient.assessment.assessment_id"), options=labels, key="queue_pick")
    selected = items[labels.index(choice)]
    if st.button(state.t("connected.doctor.open"), key="open_from_queue", type="primary"):
        st.session_state["connected_assessment_id"] = selected["assessment_id"]
        set_screen("scientific")
        st.rerun()
    _review_form(str(selected["assessment_id"]), patient_label)


def _review_form(assessment_id: str, patient_label: str) -> None:
    detail = guarded(lambda: client.assessment(assessment_id))
    if detail is None:
        return
    review_state = str(detail.get("review_state") or "NOT_REVIEWED")
    review_version = int(detail.get("review_version") if detail.get("review_version") is not None else 0)

    st.markdown(f"#### {state.t('connected.doctor.review_title')}")
    st.write(state.t("connected.doctor.review_lead"))
    st.caption(f"assessment_id = {assessment_id} · patient_label = {patient_label or '—'} · "
               f"expected_review_state = {review_state} · expected_review_version = {review_version}")

    with st.form(f"review_form_{assessment_id}"):
        decision_label = st.radio(
            state.t("connected.doctor.decision"),
            options=[state.t("doctor.review.accepted"), state.t("doctor.review.rejected"), state.t("doctor.review.reassess")],
            key=f"decision_{assessment_id}",
        )
        decision = ("ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED")[
            [state.t("doctor.review.accepted"), state.t("doctor.review.rejected"),
             state.t("doctor.review.reassess")].index(decision_label)
        ]
        reason = st.selectbox(state.t("connected.doctor.reason"),
                              options=list(DECISION_REASONS[decision]), key=f"reason_{assessment_id}")
        rationale = st.text_area(state.t("connected.doctor.rationale"), key=f"rationale_{assessment_id}",
                                 max_chars=c.RATIONALE_MAX)
        submitted = st.form_submit_button(state.t("connected.doctor.submit_review"), type="primary")
    if submitted:
        if not rationale.strip():
            st.error(state.t("connected.doctor.rationale"))
            return
        payload = guarded(lambda: client.record_review(
            assessment_id=assessment_id, decision=decision, reason_code=reason, rationale=rationale,
            expected_review_state=review_state, expected_review_version=review_version,
        ))
        if payload is not None:
            st.success(state.t("connected.doctor.review_recorded"))
            st.caption(f"review_id = {payload.get('review_id')} · effective_state = {payload.get('effective_state')} "
                       f"· review_version = {payload.get('review_version')}")
            st.session_state["connected_review_id"] = payload.get("review_id")
            st.rerun()

    if review_state != "NOT_REVIEWED":
        _follow_up_form(assessment_id)


def _follow_up_form(assessment_id: str) -> None:
    st.markdown(f"#### {state.t('connected.doctor.follow_up_title')}")
    st.write(state.t("connected.doctor.follow_up_lead"))
    review_id = str(st.session_state.get("connected_review_id") or "")
    if not review_id:
        ui.banner(state.t("connected.doctor.needs_review_first"), tone="info", glyph="ⓘ")
        st.caption("review_id: open the queue and record a decision first.")
        return
    with st.form(f"followup_form_{assessment_id}"):
        note = st.text_area(state.t("connected.doctor.note"), key=f"note_{assessment_id}",
                            max_chars=c.NOTE_MAX)
        items = st.multiselect(state.t("connected.doctor.prescription"),
                               options=list(c.EDUCATIONAL_DEMO_ITEMS), key=f"rx_{assessment_id}")
        submitted = st.form_submit_button(state.t("connected.doctor.send_follow_up"), type="primary")
    if submitted:
        if not note.strip():
            st.error(state.t("connected.doctor.note"))
            return
        payload = guarded(lambda: client.create_follow_up(
            assessment_id=assessment_id, review_id=review_id, note=note, prescription_items=items,
        ))
        if payload is not None:
            st.success(state.t("connected.doctor.follow_up_sent"))
            st.caption(f"message_id = {payload.get('message_id')} · notification_id = {payload.get('notification_id')}")


def scientific_screen() -> None:
    st.subheader(state.t("connected.scientific.title"))
    st.write(state.t("connected.scientific.lead"))

    assignment_id, patient_label = _select_assignment()
    if not assignment_id:
        return
    queue = guarded(lambda: client.review_queue(assignment_id))
    items = (queue or {}).get("items") or []
    known = st.session_state.get("connected_assessment_id")
    ids = [str(item["assessment_id"]) for item in items]
    if known and known not in ids:
        ids.insert(0, str(known))
    if not ids:
        ui.banner(state.t("connected.doctor.queue_empty"), tone="info", glyph="ⓘ")
        return
    choice = st.selectbox(state.t("patient.assessment.assessment_id"), options=ids,
                          index=ids.index(str(known)) if known in ids else 0, key="scientific_pick")
    assessment_id = str(choice)

    envelope = guarded(lambda: client.scientific_read(assessment_id))
    if envelope is None:
        return

    classification = str(envelope.get("presentation_evidence_class") or "")
    fabricated = envelope.get("values_are_fabricated")
    presentation = str(envelope.get("scientific_presentation") or "")
    research = envelope.get("research_output")

    ui.card(
        state.t("doctor.scientific.evidence_class"),
        ui.kv(
            [
                (state.t("doctor.scientific.evidence_class"), classification or "—"),
                (state.t("evidence.trusted_upstream"),
                 str(envelope.get("evidence_is_trusted_upstream")).lower()),
                (state.t("evidence.basis"), str(envelope.get("evidence_basis") or "—")),
                ("values_are_fabricated", "null (unknown)" if fabricated is None else str(fabricated).lower()),
                ("scientific_presentation", presentation or "—"),
                (state.t("common.status"), str(envelope.get("status") or "—")),
                (state.t("patient.assessment.review_state"), str(envelope.get("review_state") or "—")),
                (state.t("patient.assessment.review_version"),
                 "—" if envelope.get("review_version") is None else str(envelope.get("review_version"))),
            ]
        ),
        eyebrow=str(envelope.get("assessment_id") or ""),
    )

    if fabricated is None:
        st.caption(state.t("connected.scientific.unknown_provenance"))

    if research is None or presentation in ("WITHHELD_NO_RESULT", "WITHHELD_UNVERIFIED"):
        basis = str(envelope.get("evidence_basis") or "")
        # Two different truths, two different sentences: a withheld presentation
        # over a served result is not the same as no payload at all.
        if research is None and basis == "no_scientific_payload":
            ui.banner(state.t("connected.scientific.withheld_no_payload"), tone="warn", glyph="⊘")
        else:
            ui.banner(state.t("connected.scientific.withheld"), tone="warn", glyph="⊘")
            if presentation == "WITHHELD_UNVERIFIED" or research is not None:
                st.caption(state.t("connected.scientific.withheld_unverified"))
        return

    if fabricated is True:
        ui.banner(state.t("connected.scientific.fabricated_warning"), tone="violet", glyph="◇")
    elif fabricated is False:
        ui.banner(state.t("connected.scientific.genuine"), tone="ok", glyph="✓")

    # The presentation itself: whichever language envelope arrives is rendered
    # verbatim; the UI language only selects among the returned renderings.
    language = state.language()
    explanations = envelope.get("explanations") or {}
    presentation_payload = (
        explanations.get(language)
        or explanations.get("en")
        or envelope.get("presentation")
        or {}
    )
    if not presentation_payload:
        ui.banner(state.t("connected.scientific.withheld"), tone="warn", glyph="⊘")
        return
    st.caption(state.t("connected.scientific.language_cached"))
    _render_presentation(presentation_payload)


def _render_presentation(payload: dict[str, Any]) -> None:
    """Draw one IBEE presentation. Every value is printed; none is recomputed.

    The IBEE presentation carries ``scientific`` as the flat
    ``actual_integration.result_view`` mapping: ``calibrated_research_score``,
    ``raw_model_log_odds``, ``calibrated_log_odds``, ``model_id``,
    ``model_version``, ``protocol_id``, ``execution_profile``, ``result_sha256``
    and ``shap`` (``method``/``scale``/``base_value``/``attributions``/...).
    Nothing here divides, sums or rounds a served number.
    """

    scientific = payload.get("scientific") or {}

    # The presentation's own prose, rendered before any number.
    if payload.get("overall_explanation"):
        st.write(str(payload["overall_explanation"]))
    if payload.get("content_review_notice"):
        st.caption(str(payload["content_review_notice"]))
    for notice in payload.get("notices") or []:
        ui.banner(str(notice), tone="warn", glyph="!")

    score_value = scientific.get("calibrated_research_score")
    if score_value is not None:
        left, right = st.columns([2, 3])
        with left:
            ui.card(
                state.t("doctor.scientific.score"),
                ui.kv(
                    [
                        ("score", str(score_value)),
                        ("raw_model_score", str(scientific.get("raw_model_score", "—"))),
                        ("interpretation", str(scientific.get("score_interpretation") or "—")),
                        ("eligibility", str(scientific.get("serving_eligibility") or "—")),
                        ("clinical_use", str(scientific.get("clinical_use_authorized")).lower()),
                    ]
                ),
            )
            raw_log_odds = scientific.get("raw_model_log_odds")
            calibrated_log_odds = scientific.get("calibrated_log_odds")
            st.caption(
                "raw_model_log_odds = "
                + ("—" if raw_log_odds is None else f"{float(raw_log_odds):+.6f}")
                + " · calibrated_log_odds = "
                + ("—" if calibrated_log_odds is None else f"{float(calibrated_log_odds):+.6f}")
            )
        with right:
            identity = [
                ("model_id", scientific.get("model_id")),
                ("model_version", scientific.get("model_version")),
                ("protocol_id", scientific.get("protocol_id")),
                ("execution_profile", scientific.get("execution_profile")),
                ("result_sha256", scientific.get("result_sha256")),
            ]
            ui.card(
                state.t("doctor.scientific.model_identity"),
                ui.kv([(key, "—" if value is None else str(value)) for key, value in identity]),
                eyebrow="RESEARCH_ONLY",
            )
            for limitation in scientific.get("limitations") or []:
                st.caption(str(limitation))

    shap = scientific.get("shap") or {}
    if shap:
        st.markdown(f"### {state.t('doctor.scientific.shap_title')}")
        st.caption(
            f"method = {shap.get('method', '—')} · scale = {shap.get('scale', '—')} · "
            f"base_value = {shap.get('base_value', '—')} · target = {shap.get('target', '—')}"
        )
        attributions = shap.get("attributions") or {}
        # Only the served attribution is printed. A relative share is a *derived*
        # scientific quantity; when the presentation does not carry one, the
        # dashboard does not compute it.
        rows = [
            {
                "feature_id": name,
                state.t("doctor.scientific.shap_value"): f"{float(value):+.6f}",
            }
            for name, value in attributions.items()
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(
            f"sum_check_passed = {str(shap.get('sum_check_passed')).lower()} · "
            f"max_abs_discrepancy = {shap.get('max_abs_discrepancy', '—')} · "
            f"additive_on_calibrated_probability = "
            f"{str(shap.get('additive_on_calibrated_probability')).lower()}"
        )

def enrolment_screen() -> None:
    st.subheader(state.t("connected.enrolment.title"))
    st.write(state.t("connected.enrolment.lead"))

    with st.form("visit_form"):
        visit_ref = st.text_input(state.t("connected.enrolment.visit_ref"), key="visit_ref")
        identifier = st.text_input(state.t("connected.enrolment.identifier"), value="DEMO-ID-4821",
                                    key="visit_identifier", help=state.t("connected.enrolment.identifier_help"))
        when = st.text_input(state.t("connected.enrolment.visit_at"),
                             value=_dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                             key="visit_at")
        attestation = st.selectbox(state.t("connected.enrolment.attestation"), options=list(ATTESTATIONS),
                                   key="visit_attestation")
        submitted = st.form_submit_button(state.t("connected.enrolment.create_visit"), type="primary")
    if submitted:
        payload = guarded(lambda: client.create_visit(
            visit_ref=visit_ref, subject_identifier=identifier, asserted_visit_at=when,
            attestation_code=attestation,
        ))
        if payload is not None:
            st.success(state.t("connected.enrolment.visit_created"))
            st.caption(f"visit_id = {payload.get('visit_id')} · subject_label = {payload.get('subject_label')}")

    visit = st.session_state.get("connected_visit") or {}
    if visit.get("visit_id"):
        st.markdown(f"#### {state.t('connected.enrolment.create_invitation')}")
        st.caption(f"visit_id = {visit['visit_id']} · visit_ref = {visit.get('visit_ref')}")
        if st.button(state.t("connected.enrolment.create_invitation"), key="create_invitation", type="primary"):
            payload = guarded(lambda: client.create_invitation(str(visit["visit_id"])))
            if payload is not None:
                st.session_state["connected_invitation"] = payload

    invitation = st.session_state.get("connected_invitation") or {}
    if invitation.get("access_code"):
        ui.card(
            state.t("connected.enrolment.access_code"),
            ui.kv([
                ("access_code", str(invitation["access_code"])),
                ("invitation_id", str(invitation.get("invitation_id"))),
                ("expires_at", str(invitation.get("expires_at"))),
                ("max_attempts", str(invitation.get("max_attempts"))),
            ]),
            eyebrow=state.t("app.synthetic_tag"),
        )
        ui.banner(state.t("connected.enrolment.code_warning"), tone="warn", glyph="!")

    st.markdown(f"#### {state.t('connected.enrolment.register_section')}")
    st.caption(state.t("connected.enrolment.register_lead"))
    with st.form("register_form"):
        code = st.text_input(state.t("patient.auth.access_code"), key="register_code")
        reg_identifier = st.text_input(state.t("connected.enrolment.identifier"), value="DEMO-ID-4821",
                                       key="register_identifier")
        email = st.text_input(state.t("connected.email"), key="register_email")
        password = st.text_input(state.t("connected.password"), type="password", key="register_password")
        consent = st.checkbox(state.t("connected.enrolment.consent"), key="register_consent")
        submitted = st.form_submit_button(state.t("patient.auth.submit_register"), type="primary")
    if submitted:
        if not consent:
            st.error(state.t("patient.auth.validation_consent"))
        else:
            payload = guarded(lambda: client.register_patient(
                access_code=code, identifier=reg_identifier, email=email,
                password=password, consent_ack=consent,
            ))
            if payload is not None:
                st.success(state.t("connected.enrolment.registered"))
                st.rerun()

    st.markdown(f"#### {state.t('connected.enrolment.link_section')}")
    with st.form("link_form"):
        link_code = st.text_input(state.t("patient.auth.access_code"), key="link_code")
        link_identifier = st.text_input(state.t("connected.enrolment.identifier"), value="DEMO-ID-4821",
                                        key="link_identifier")
        submitted = st.form_submit_button(state.t("connected.enrolment.link_section"), type="primary")
    if submitted:
        payload = guarded(lambda: client.link_patient(link_code, link_identifier))
        if payload is not None:
            st.success(state.t("connected.enrolment.linked"))


# ----------------------------------------------------------------------- admin
def admin_screen() -> None:
    st.subheader(state.t("connected.admin.title"))
    st.write(state.t("connected.admin.lead"))
    st.caption(state.t("connected.admin.email_domain"))
    st.caption(state.t("connected.temp_password_note"))
    with st.form("provision_form"):
        email = st.text_input(state.t("connected.email"), key="doctor_email")
        name = st.text_input(state.t("connected.admin.display_name"), key="doctor_name")
        submitted = st.form_submit_button(state.t("connected.admin.create"), type="primary")
    if submitted:
        payload = guarded(lambda: client.provision_doctor(email, name))
        if payload is not None:
            st.success(state.t("connected.admin.created"))
            st.caption(f"doctor_id = {payload.get('doctor_id')} · user_id = {payload.get('user_id')}")
            # The temp secret is shown once, in this run only, and is never put in
            # a widget key, a caption that survives a rerun, or session state.
            ui.banner(state.t("connected.temp_secret_warning"), tone="danger", glyph="!")
            st.code(str(payload.get("temp_secret") or ""), language=None)


# ------------------------------------------------------------------- capability
def capability_screen() -> None:
    st.subheader(state.t("connected.capability.title"))
    st.write(state.t("connected.capability.lead"))
    rows = client.capability_rows()
    st.dataframe(
        [
            {
                state.t("transport.capability"): row["capability"],
                "method": row["method"],
                "path": row["path"],
                state.t("connected.capability.state"): row["state"],
                state.t("connected.capability.reason"): row["reason"],
            }
            for row in rows
        ],
        hide_index=True,
        width="stretch",
    )
    st.markdown(f"#### {state.t('connected.pending.title')}")
    st.write(state.t("connected.pending.lead"))
    st.dataframe(
        [{"dependency": key, "why": why} for key, why in D5C_DEPENDENCIES],
        hide_index=True,
        width="stretch",
    )


SCREENS: Final[dict[str, Callable[[], None]]] = {
    "overview": assessments_screen,
    "profile": profile_screen,
    "assessment": assessment_screen,
    "assessments": assessments_screen,
    "patient_science": patient_science_screen,
    "documents": documents_screen,
    "messages": messages_screen,
    "notifications": notifications_screen,
    "history": history_screen,
    "account": account_screen,
    "patients": patients_screen,
    "queue": queue_screen,
    "scientific": scientific_screen,
    "enrolment": enrolment_screen,
    "admin": admin_screen,
}


def sidebar_identity_and_nav() -> None:
    """The sidebar in connected mode: identity, role-scoped nav, sign out.

    There is deliberately no role selector here. The role is whatever the
    backend's session says it is, and the navigation is derived from it.
    """

    identity_card()
    # One note, printed once, next to the identity card that explains itself.
    st.caption(state.t("connected.role_fixed"))
    if client.connection().password_change_required:
        st.caption(state.t("connected.password_change_required"))
        sign_out_button("sidebar_signout")
        return
    sidebar(client.role())
    st.divider()
    sign_out_button("sidebar_signout")


def render_connected() -> None:
    """One connected script run, after the mode gate has chosen connected mode."""

    if not client.signed_in():
        signin_screen()
        return
    capability_screen_choice = st.checkbox(state.t("connected.capability.title"), key="show_capabilities")
    if client.connection().password_change_required:
        password_gate()
        return
    if capability_screen_choice:
        capability_screen()
        return
    _last_error_notice()
    key = current_screen()
    screen = SCREENS.get(key)
    if screen is None:
        st.error(f"unknown connected screen: {key}")
        return
    screen()


__all__ = [
    "ADMIN_SCREENS",
    "DECISION_REASONS",
    "DEMO_TEMPLATES",
    "DOCTOR_SCREENS",
    "PATIENT_SCREENS",
    "SCREENS",
    "capability_screen",
    "current_screen",
    "mode_gate",
    "render_connected",
    "sidebar_identity_and_nav",
    "screens_for",
    "set_screen",
    "signin_screen",
]
