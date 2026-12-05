"""Session state for the demonstration.

Everything here is *UI* state: which role is being previewed, which pinned
payload the doctor screen shows, which lifecycle step the patient simulation is
on, and which demo document the OCR preview has confirmed. Nothing here writes
to disk, calls a backend, or stores a scientific value that did not come from a
pinned file.

Two invariants are enforced by construction:

* ``role == "design"`` is the only role that may render the design study, and
  it is never reachable from a patient screen: the patient sidebar has no such
  option (:func:`nav_options` is role-scoped).
* the patient lifecycle case is chosen from the pinned derived set only.
"""
from __future__ import annotations

from typing import Any, Final

import streamlit as st

from .i18n import catalog
from .ibee import fixtures

ROLES: Final[dict[str, dict[str, str]]] = {
    "patient": {"glyph": "☺", "tone": "pending"},
    "doctor": {"glyph": "✚", "tone": "ok"},
    "design": {"glyph": "◇", "tone": "violet"},
    "evidence": {"glyph": "▤", "tone": "neutral"},
}

PATIENT_SCREENS: Final[tuple[str, ...]] = (
    "auth",
    "overview",
    "new_assessment",
    "assessments",
    "documents",
    "review",
    "messages",
    "history",
)

DOCTOR_SCREENS: Final[tuple[str, ...]] = (
    "dashboard",
    "assessment",
    "scientific",
    "review",
    "notifications",
    "history",
)

SCREEN_LABEL_KEYS: Final[dict[str, str]] = {
    "auth": "patient.auth.title",
    "overview": "patient.nav.overview",
    "new_assessment": "patient.nav.new_assessment",
    "assessments": "patient.nav.assessments",
    "documents": "patient.nav.documents",
    "review": "patient.nav.review",
    "messages": "patient.nav.messages",
    "history": "patient.nav.history",
    "dashboard": "doctor.nav.patients",
    "assessment": "doctor.nav.assessments",
    "scientific": "doctor.nav.scientific",
    "notifications": "doctor.nav.notifications",
    "doctor_review": "doctor.nav.review",
    "doctor_history": "doctor.nav.history",
}

_DEFAULTS: Final[dict[str, Any]] = {
    "role": "patient",
    "language": catalog.DEFAULT_LANGUAGE,
    "patient_screen": "overview",
    "doctor_screen": "dashboard",
    "doctor_scenario": "standard",
    "patient_b_acknowledged": False,
    "patient_b_open": False,
    "lifecycle_case": "pending_review",
    "panel_values": {},
    "panel_missing": {},
    "panel_errors": (),
    "panel_validated": False,
    "selected_document": None,
    "documents_confirmed": {},
    "document_upload_events": 0,
    "review_decision": None,
    "review_rationale": "",
    "review_reason_code": "",
    "review_version": 0,
}


def init() -> None:
    """Seed the session, honouring a ``?lang=`` deep link.

    The deep link exists so a reviewer (and the screenshot harness) can pin the
    dashboard to a language and share a link. The parameter is a preference, not
    state: it is re-applied on every run, so it wins over a stale session value
    but is itself overridden by the in-app language radio (which rewrites the
    parameter). It can only ever choose a language from the fixed catalog; it
    cannot select a role, a screen or a payload.
    """
    for key, value in _DEFAULTS.items():
        st.session_state.setdefault(key, value)
    requested = st.query_params.get("lang")
    if requested in catalog.LANGUAGES:
        st.session_state["language"] = requested
    # ``role`` / ``screen`` deep links exist for review and capture only. They
    # select a *view*, never a payload beyond the fixed demonstration sets, and
    # a patient-role link still cannot reach the design study or a scientific
    # screen because :func:`nav_options` filters by role.
    requested_role = st.query_params.get("role")
    if requested_role in ROLES:
        st.session_state["role"] = requested_role
    requested_screen = st.query_params.get("screen")
    current = st.session_state["role"]
    if requested_screen:
        if current == "doctor" and requested_screen in DOCTOR_SCREENS:
            st.session_state["doctor_screen"] = requested_screen
        elif current == "patient" and requested_screen in PATIENT_SCREENS:
            st.session_state["patient_screen"] = requested_screen
    requested_scenario = st.query_params.get("scenario")
    if requested_scenario in fixtures.DOCTOR_SCENARIOS:
        st.session_state["doctor_scenario"] = requested_scenario
    requested_case = st.query_params.get("case")
    if requested_case in fixtures.PATIENT_CASE_ORDER:
        st.session_state["lifecycle_case"] = requested_case


def language() -> str:
    return st.session_state["language"]


def direction() -> str:
    return catalog.direction(language())


def t(key: str, **kwargs: object) -> str:
    return catalog.message(key, language(), **kwargs)


def role() -> str:
    return st.session_state["role"]


def set_role(new_role: str) -> None:
    if new_role not in ROLES:
        raise ValueError(new_role)
    st.session_state["role"] = new_role


def set_language(new_language: str) -> None:
    if new_language not in catalog.LANGUAGES:
        raise ValueError(new_language)
    st.session_state["language"] = new_language


def nav_options() -> tuple[str, ...]:
    """Screens available to the current role.

    The design study is deliberately absent from the patient and doctor lists:
    it is opened from the separate ``design`` reviewer area only.
    """
    current = role()
    if current == "patient":
        return PATIENT_SCREENS
    if current == "doctor":
        return DOCTOR_SCREENS
    return ()


def screen_key() -> str:
    current = role()
    if current == "doctor":
        return st.session_state["doctor_screen"]
    return st.session_state["patient_screen"]


def nav_labels() -> tuple[str, ...]:
    """Labels for the current role's screens, guaranteed to be distinct.

    Streamlit radio widgets carry the *option value*, so the screen list is
    mapped by value identity. Distinct labels per role are therefore a hard
    requirement; :func:`term1_dashboard.state` raises rather than silently
    collapsing two screens into one.
    """
    keys = nav_options()
    labels = tuple(screen_label(key) for key in keys)
    if len(set(labels)) != len(labels):
        duplicates = sorted({label for label in labels if labels.count(label) > 1})
        raise ValueError(f"duplicate screen labels for role {role()!r}: {duplicates}")
    return labels


def set_screen(key: str) -> None:
    if role() == "doctor":
        if key not in DOCTOR_SCREENS:
            raise ValueError(key)
        st.session_state["doctor_screen"] = key
    else:
        if key not in PATIENT_SCREENS:
            raise ValueError(key)
        st.session_state["patient_screen"] = key


def screen_label(key: str) -> str:
    if key == "review" and role() == "doctor":
        return t("doctor.nav.review")
    if key == "review":
        return t("patient.nav.review")
    if key == "doctor_review":
        return t("doctor.nav.review")
    if key == "history" and role() == "doctor":
        return t("doctor.nav.history")
    return t(SCREEN_LABEL_KEYS[key])


# ------------------------------------------------------------------ demo accessors
def demo_state() -> dict[str, Any]:
    return _demo_state_cached()


@st.cache_data(show_spinner=False)
def _demo_state_cached() -> dict[str, Any]:
    from .ibee.fixtures import _read_json  # local import keeps the module import graph flat

    return _read_json(str(fixtures.DATA_DIR / "demo_dashboard" / "demo_state.json"))


def documents_catalog() -> dict[str, Any]:
    return fixtures.demo_documents()


def reset_demo() -> None:
    preserve_role = st.session_state["role"]
    preserve_language = st.session_state["language"]
    for key, value in _DEFAULTS.items():
        st.session_state[key] = value
    st.session_state["role"] = preserve_role
    st.session_state["language"] = preserve_language


#: Session key a deployment (or the isolated mock harness) sets to indicate that
#: the backend it talks to *does* serve the patient scientific-read route.
#: It is not a permission: the served document still decides everything, and the
#: consumer renders a refusal for anything it does not recognize. It only lets
#: the pending screen reach the wire on a backend that has the route.
PATIENT_SCIENCE_PROBE_KEY = "patient_science_endpoint_available"


def patient_science_endpoint_probe() -> bool:
    """Whether this session may *ask* for the pending patient route.

    Set explicitly by the isolated mock harness (``tests/…/mock_d5c.py``) or by a
    deployment whose backend has landed the route. It is never set by a role, a
    query parameter or a language switch, and it grants no display: every answer
    still passes through ``views.patient_science.classify``.
    """

    if st.session_state.get(PATIENT_SCIENCE_PROBE_KEY):
        return True
    import os

    return os.environ.get("CARDIOASSIST_PATIENT_SCIENCE_ROUTE", "").strip() == "1"
