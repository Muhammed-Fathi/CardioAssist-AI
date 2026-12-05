"""The authoritative-response renderer for the patient workspace.

One renderer, two data sources, and a hard rule between them.

The renderer takes an *authorized backend response* -- the D5-C
``term1_assessment_get_response`` (status-only, ``research_output`` always null)
or, when IBEE-R2 lands, the authoritative patient presentation that carries the
same binding identifiers plus explanation text -- and draws what that response
declares. It performs **no** scientific arithmetic: no score, no attribution
share, no explanation sentence is computed here, derived here, or borrowed from
a fixture.

That is the difference from the demonstration screens in ``views/patient.py``,
which render the pinned IBEE `patient_*.json` fixtures directly. When the
connected session is active this module is used instead, and a fixture is never a
substitute for a missing response.

``AdaptedPatientPayload`` is the seam for IBEE-R2. Today the served patient
response is status-only, so :func:`adapt_served_assessment` produces a payload
with ``presentation_status = PATIENT_DISPLAY_UNAUTHORIZED`` and no scientific
block. When the authoritative contract exists, only that adapter changes; the
renderer below stays as it is, because it only ever reads declared fields.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

import streamlit as st

from .. import state
from ..ibee import contract
from ..ui import components as ui

#: The only two presentation states this renderer accepts. Anything else is a
#: contract violation and renders as an explicit failure, not as a blank page.
PATIENT_STATUS_ONLY: Final[str] = "PATIENT_DISPLAY_UNAUTHORIZED"
PATIENT_WITH_PRESENTATION: Final[str] = "PATIENT_DISPLAY_AUTHORIZED"

#: The D5-C lifecycle vocabulary a patient-facing screen must render verbatim.
SERVED_STATUS_TO_KEY: Final[dict[str, str]] = {
    "INPUT_VALIDATED": "patient.lifecycle.state_input_validated",
    "INFERENCE_RUNNING": "patient.lifecycle.state_inference_running",
    "INFERENCE_SUCCEEDED": "patient.lifecycle.state_pending_review",
    "PENDING_REVIEW": "patient.lifecycle.state_pending_review",
    "INFERENCE_ABSTAINED": "patient.lifecycle.state_abstained",
    "INFERENCE_UNAVAILABLE": "patient.lifecycle.state_unavailable",
    "INFERENCE_ERROR": "patient.lifecycle.state_error",
    "DRAFT": "patient.lifecycle.state_draft",
}

#: Server review states, in the *served* vocabulary (``NOT_REVIEWED|ACCEPTED|
#: REJECTED|REASSESSMENT_REQUESTED``), which is not the same enum as the C3
#: review projection. Both are named; neither is translated into the other.
SERVED_REVIEW_TO_KEY: Final[dict[str, str]] = {
    "NOT_REVIEWED": "patient.lifecycle.state_not_reviewed",
    "ACCEPTED": "patient.lifecycle.state_accepted",
    "REJECTED": "patient.lifecycle.state_rejected",
    "REASSESSMENT_REQUESTED": "patient.lifecycle.state_reassessment",
}

STATUS_TONE: Final[dict[str, str]] = {
    "INPUT_VALIDATED": "info",
    "INFERENCE_RUNNING": "info",
    "INFERENCE_SUCCEEDED": "pending",
    "PENDING_REVIEW": "pending",
    "INFERENCE_ABSTAINED": "warn",
    "INFERENCE_UNAVAILABLE": "muted",
    "INFERENCE_ERROR": "danger",
    "DRAFT": "neutral",
}

STATUS_GLYPH: Final[dict[str, str]] = {
    "INPUT_VALIDATED": "✓",
    "INFERENCE_RUNNING": "◌",
    "INFERENCE_SUCCEEDED": "◕",
    "PENDING_REVIEW": "◕",
    "INFERENCE_ABSTAINED": "⊘",
    "INFERENCE_UNAVAILABLE": "⊘",
    "INFERENCE_ERROR": "✕",
    "DRAFT": "▢",
}


class PatientPresentationError(RuntimeError):
    """The payload claims a presentation this build may not render."""


@dataclass
class AdaptedPatientPayload:
    """A backend response reduced to what a patient screen may display.

    ``presentation_status`` is the only switch. ``scientific`` is present only
    when the response carried an authorized patient-facing presentation, and is
    then passed through untouched.
    """

    presentation_status: str
    binding: dict[str, Any] = field(default_factory=dict)
    assessment: dict[str, Any] = field(default_factory=dict)
    scientific: dict[str, Any] | None = None
    notices: tuple[str, ...] = ()
    source: str = "served"


def adapt_served_assessment(response: dict[str, Any]) -> AdaptedPatientPayload:
    """Reduce a served ``term1_assessment_get_response`` to a patient payload.

    The served patient projection is status-only by contract (``research_output``
    is a null type in the schema). This adapter therefore never looks for a score:
    even if a deployment returned one, it would be refused here rather than
    rendered, because the patient contract has no authorized way to carry it.
    """

    if response.get("research_output") is not None:  # pragma: no cover - contract guard
        raise PatientPresentationError(
            "the served patient response carried research_output; this build refuses to render it"
        )
    status = str(response.get("status") or "")
    review = str(response.get("review_state") or "")
    return AdaptedPatientPayload(
        presentation_status=PATIENT_STATUS_ONLY,
        binding={
            "assessment_id": response.get("assessment_id"),
            "assignment_id": response.get("assignment_id"),
            "snapshot_id": response.get("snapshot_id"),
            "snapshot_sha256": response.get("snapshot_sha256"),
        },
        assessment={
            "status": status,
            "reason_code": response.get("reason_code"),
            "review_state": review,
            "review_version": response.get("review_version"),
            "created_at": response.get("created_at"),
            "source_kind": response.get("source_kind"),
        },
        scientific=None,
        notices=(),
        source="served",
    )


def adapt_authoritative_presentation(response: dict[str, Any]) -> AdaptedPatientPayload:
    """The IBEE-R2 seam.

    Not wired to a route: the served deployment has no patient display route and
    activation is ``PATIENT_DISPLAY_B_NOT_AUTHORIZED``. The function exists so the
    renderer's input shape is fixed *before* the contract lands, and it refuses
    anything that does not declare the authorized state, so an accidental direct
    call with a fixture cannot turn into a patient-facing scientific screen.
    """

    status = str(response.get("presentation_status") or "")
    if status != PATIENT_WITH_PRESENTATION:
        raise PatientPresentationError(f"unexpected patient presentation status: {status!r}")
    return AdaptedPatientPayload(
        presentation_status=status,
        binding=dict(response.get("binding") or {}),
        assessment=dict(response.get("assessment") or {}),
        scientific=response.get("scientific"),
        notices=tuple(response.get("notices") or ()),
        source="authoritative",
    )


# --------------------------------------------------------------------- rendering
def _label(mapping: dict[str, str], key: str, fallback: str) -> str:
    message_key = mapping.get(key)
    return state.t(message_key) if message_key else fallback or "—"


def _status_badge(status: str) -> str:
    return ui.badge(
        _label(SERVED_STATUS_TO_KEY, status, status),
        STATUS_TONE.get(status, "neutral"),
        STATUS_GLYPH.get(status, "●"),
    )


def next_step_for(status: str) -> str:
    """What the patient can expect next. Wording only; no state is invented."""

    if status in ("INPUT_VALIDATED", "INFERENCE_RUNNING"):
        return state.t("connected.patient.next_waiting")
    if status in ("PENDING_REVIEW", "INFERENCE_SUCCEEDED"):
        return state.t("connected.patient.next_review")
    if status in ("INFERENCE_ABSTAINED", "INFERENCE_UNAVAILABLE", "INFERENCE_ERROR"):
        return state.t("connected.patient.next_unavailable")
    return state.t("connected.patient.next_unknown")


def render_status_card(payload: AdaptedPatientPayload, *, index: int = 0) -> None:
    """The lifecycle card: status, review state, timestamps, next step."""

    status = payload.assessment.get("status", "")
    review = payload.assessment.get("review_state", "")
    rows = [
        (state.t("common.status"), f"{_label(SERVED_STATUS_TO_KEY, status, status)} ({status or '—'})"),
        (state.t("patient.assessment.review_state"), f"{_label(SERVED_REVIEW_TO_KEY, review, review)}"),
        (state.t("patient.assessment.review_version"), str(payload.assessment.get("review_version", "—"))),
        (state.t("patient.assessment.source"), str(payload.assessment.get("source_kind") or "—")),
        (state.t("common.date"), str(payload.assessment.get("created_at") or "—")),
    ]
    ui.card(
        state.t("patient.assessment.assessment_id"),
        ui.kv([(state.t("patient.assessment.assessment_id"), str(payload.binding.get("assessment_id") or "—"))] + rows),
        eyebrow=_label(SERVED_STATUS_TO_KEY, status, status),
    )
    st.markdown(_status_badge(status), unsafe_allow_html=True)
    if payload.assessment.get("reason_code"):
        st.caption(f"reason_code = {payload.assessment['reason_code']}")
    ui.banner(next_step_for(status), tone="info", glyph="ⓘ")
    if status in ("PENDING_REVIEW", "INFERENCE_SUCCEEDED"):
        ui.banner(state.t("patient.lifecycle.pending_is_not_accepted"), tone="warn", glyph="!")


def render_status_only_notice(payload: AdaptedPatientPayload) -> None:
    """State, in both languages, that no score is shown and why."""

    ui.banner(state.t("patient.dashboard.no_score_notice"), tone="info", glyph="ⓘ")
    st.caption(state.t("connected.patient.status_only_reason"))


def render_authoritative_presentation(payload: AdaptedPatientPayload) -> None:
    """Render the IBEE-R2 patient presentation, once it exists.

    Every string and number comes from the response. The renderer groups and
    labels; it does not rank, normalise or explain. Kept deliberately small
    because the contract is not final.
    """

    scientific = payload.scientific or {}
    score = scientific.get("research_score") or {}
    if score:
        st.markdown(f"#### {state.t('doctor.scientific.score')}")
        ui.card(
            None,
            ui.kv(
                [
                    (state.t("doctor.scientific.score"), str(score.get("value"))),
                    (state.t("doctor.scientific.score_scale"), str(score.get("scale", "—"))),
                ]
            )
            + ui.paragraph(str(score.get("text") or "")),
        )
    overall = scientific.get("overall_explanation") or {}
    if overall.get("text"):
        st.markdown(f"#### {state.t('doctor.scientific.overall')}")
        ui.card(None, ui.paragraph(str(overall["text"])), eyebrow=str(overall.get("rule") or ""))
    for card in scientific.get("feature_cards") or scientific.get("feature_explanations") or []:
        with st.expander(f"{card.get('label', card.get('feature_id', ''))}"):
            for key in ("what_this_feature_means", "text", "limitations"):
                if card.get(key):
                    st.write(card[key])
    if scientific.get("limitations"):
        ui.limitation_list(list(scientific["limitations"]))
    for notice in payload.notices:
        st.caption(f"• {notice}")


def render(payload: AdaptedPatientPayload) -> None:
    """The single entry point the screens call."""

    if payload.presentation_status == PATIENT_STATUS_ONLY:
        render_status_only_notice(payload)
        render_status_card(payload)
        return
    if payload.presentation_status == PATIENT_WITH_PRESENTATION:
        # Still guarded: an authorized presentation must declare its own evidence
        # class, and the IBEE contract gates are applied before anything renders.
        scientific = payload.scientific or {}
        classification = contract.evidence_classification(scientific) if scientific else {}
        if scientific and classification.get("class") not in (
            "FABRICATED_FIXTURE",
            "GENUINE_EDUCATIONAL_INFERENCE",
        ):
            ui.banner(state.t("connected.patient.presentation_unverified"), tone="danger", glyph="✕")
            st.caption(f"evidence_class = {classification.get('class') or 'unknown'}")
            return
        render_authoritative_presentation(payload)
        return
    raise PatientPresentationError(f"unsupported presentation status: {payload.presentation_status!r}")


__all__ = [
    "AdaptedPatientPayload",
    "PATIENT_STATUS_ONLY",
    "PATIENT_WITH_PRESENTATION",
    "PatientPresentationError",
    "SERVED_REVIEW_TO_KEY",
    "SERVED_STATUS_TO_KEY",
    "adapt_authoritative_presentation",
    "adapt_served_assessment",
    "next_step_for",
    "render",
    "render_status_card",
    "render_status_only_notice",
]
