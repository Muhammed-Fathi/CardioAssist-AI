"""Gated design study for the **proposed** Patient B explanation (UI-R1).

This screen replaces the independently authored future-patient study of UI01.
It renders *(b) of UI-R1*: the pinned IBEE-R1 proposed Patient B schema and its
two fabricated bilingual examples -- never a re-authored example, never a
persisted result, never the doctor projection.

Boundaries, each covered by a test:

1. it reads ``ibee.patient_b.load(language)`` and nothing else;
2. it lives in the ``design`` reviewer area: ``state.nav_options()`` never
   returns it for a patient or doctor role, and the patient screen list is a
   closed tuple the tests assert;
3. it requires an explicit acknowledgement that the content is a fabricated
   design artifact, and it re-validation-fails closed if the payload stops
   declaring ``PATIENT_DISPLAY_B_NOT_AUTHORIZED``;
4. every label, meaning, relevance sentence, limitation and reference comes
   from the pinned payload, so the screen cannot become a second explanation
   engine;
5. the research score is drawn on the declared zero-to-one research scale with
   the pinned research-only interpretation; there is no band, threshold,
   percentage, diagnosis or treatment text anywhere;
6. LIME is shown as a status only, never as weights (the proposed contract
   fixes ``weights_exposed: false``).
"""
from __future__ import annotations

from typing import Any, Final

import streamlit as st

from .. import state
from ..ibee import patient_b
from ..ui import components as ui

DIRECTION_KEY: Final[dict[str, str]] = {
    "positive": "design.direction_up",
    "negative": "design.direction_down",
    "neutral": "design.direction_flat",
}


def _number(value: Any, digits: int = 6) -> str:
    return f"{float(value):+.{digits}f}"


def gate() -> None:
    st.subheader(state.t("patient_b.gate_title"))
    ui.banner(state.t("patient_b.banner"), tone="violet", glyph="◇")
    st.write(state.t("patient_b.gate_lead"))
    ui.banner(state.t("patient_b.not_authorized"), tone="warn", glyph="!")
    st.caption(state.t("patient_b.not_patient_app"))
    acknowledged = st.checkbox(
        state.t("patient_b.gate_check"),
        value=bool(st.session_state.get("patient_b_acknowledged")),
        key="patient_b_ack",
    )
    st.session_state["patient_b_acknowledged"] = acknowledged
    if st.button(
        state.t("patient_b.gate_open"),
        key="open_patient_b_study",
        disabled=not acknowledged,
        type="primary",
    ):
        st.session_state["patient_b_open"] = True
        st.rerun()
    with st.expander(state.t("patient_b.schema_title")):
        st.caption(state.t("patient_b.schema_note"))
        st.code(patient_b.__name__, language="text")


def _score_block(payload: dict[str, Any]) -> None:
    score = payload["research_score"]
    value = float(score["value"])
    st.markdown(f"#### {state.t('design.score_label')}")
    sub = (
        ui.paragraph(score["accessible_explanation"])
        + ui.kv(
            [
                (state.t("doctor.scientific.score_scale"), score["scale"]["name"]),
                ("interpretation", score["interpretation"]),
            ]
        )
    )
    ui.score_dial(value, "0.0 – 1.0", sub)
    ui.linear_scale(value, "0.0", "1.0")
    st.caption(state.t("design.limit_not_probability"))
    st.caption(state.t("design.limit_no_band"))


def _overall_block(payload: dict[str, Any]) -> None:
    overall = payload["overall_explanation"]
    st.markdown(f"### {state.t('design.overall')}")
    ui.card(None, ui.paragraph(overall["text"]), eyebrow=state.t("design.overall"))
    rows = [
        (
            item["feature_id"],
            f"{item['direction']} · {state.t('patient_b.rank')} {item['rank'] if item['rank'] is not None else '—'}",
        )
        for item in overall["contributor_summary"]
    ]
    st.markdown(ui.kv(rows), unsafe_allow_html=True)
    st.caption(f"attribution_boundary = {overall['attribution_boundary']}")
    st.caption(state.t("design.magnitude_note"))


def _value_line(card: dict[str, Any]) -> str:
    submitted = card["submitted_value"]
    if submitted["state"] != "present":
        return submitted["display"] or state.t("common.missing")
    unit = submitted.get("unit")
    return f"{submitted['display']} ({unit})" if unit else str(submitted["display"])


def _feature_cards(payload: dict[str, Any]) -> None:
    st.markdown(f"### {state.t('design.features')}")
    st.caption(state.t("patient_b.five_cards"))
    for card in payload["feature_cards"]:
        contribution = card["model_contribution"]
        magnitude = float(contribution["relative_magnitude"]) if contribution else 0.0
        title = f"{card['label']} — {_value_line(card)}"
        suffix = (
            f"{contribution['direction']} · {magnitude:.4f}" if contribution else state.t("common.not_available")
        )
        with st.expander(f"{title}   ·   {suffix}"):
            st.markdown(
                ui.kv(
                    [
                        (state.t("design.feature_meaning"), card["what_this_feature_means"]),
                        (state.t("design.feature_relevance"), card["general_medical_relevance"]["text"]),
                        (state.t("design.feature_value"), _value_line(card)),
                        (state.t("patient_b.semantic_id"), card["semantic_id"]),
                    ]
                ),
                unsafe_allow_html=True,
            )
            if contribution:
                st.markdown(f"**{state.t('doctor.scientific.feature_contribution')}**")
                st.write(contribution["direction_text"])
                st.markdown(
                    ui.kv(
                        [
                            (
                                state.t("doctor.scientific.shap_value"),
                                f"{contribution['attribution_method']} {_number(contribution['signed_value'])}",
                            ),
                            (state.t("doctor.scientific.shap_relative"), f"{magnitude:.6f}"),
                            (
                                state.t("doctor.scientific.shap_rank"),
                                str(contribution["rank_among_nonzero_contributions"])
                                if contribution["rank_among_nonzero_contributions"] is not None
                                else "—",
                            ),
                            (state.t("design.feature_direction"), state.t(DIRECTION_KEY[contribution["direction"]])),
                            ("scale", contribution["scale"]),
                        ]
                    ),
                    unsafe_allow_html=True,
                )
                ui.render(
                    f'<div class="cai-shap-track" style="margin-top:8px">'
                    f'<div class="cai-shap-fill {ui.esc(contribution["direction"])}" '
                    f'style="inset-inline-start:0;width:{max(0.0, min(1.0, magnitude)) * 100:.3f}%"></div></div>'
                )
                st.caption(contribution["relative_magnitude_definition"])
                st.caption(state.t("design.magnitude_note"))
            else:
                st.info(state.t("common.not_available"))
            st.markdown(f"**{state.t('doctor.scientific.feature_limitations')}**")
            ui.limitation_list(card["limitations"])
            st.markdown(f"**{state.t('doctor.scientific.feature_references')}**")
            for reference in card["knowledge_references"]:
                st.caption(
                    f"{reference['organization']} — {reference['title']} ({reference['accessed']}) · "
                    f"{reference['content_review_status']} · {reference['url']}"
                )


def _lime_block(payload: dict[str, Any]) -> None:
    lime = payload["lime"]
    st.markdown(f"### {state.t('doctor.scientific.lime_title')}")
    tone = {"CERTIFIED": "ok", "WITHHELD_QUALITY_NOT_MET": "warn", "UNAVAILABLE": "muted"}.get(
        lime["availability"], "neutral"
    )
    st.markdown(ui.badge(lime["availability"], tone, "◕"), unsafe_allow_html=True)
    st.write(lime["status_text"])
    st.caption(f"weights_exposed = {str(lime['weights_exposed']).lower()}")
    ui.banner(state.t("doctor.scientific.lime_not_accuracy"), tone="warn", glyph="!")


def _provenance_block(payload: dict[str, Any]) -> None:
    provenance = payload["provenance"]
    st.markdown(f"### {state.t('patient_b.provenance')}")
    ui.card(
        None,
        ui.kv(
            [
                (state.t("evidence.class_label"), provenance["evidence_class"]),
                ("upstream_verified", str(provenance["upstream_verified"]).lower()),
                ("synthetic_inputs", str(provenance["synthetic_inputs"]).lower()),
                (state.t("patient.assessment.source"), provenance["input_source"]),
                (
                    "ocr_is_not_clinician_verified",
                    str(provenance["ocr_is_not_clinician_verified"]).lower(),
                ),
                ("clinical_use_status", provenance["clinical_use_status"]),
            ]
        )
        + ui.paragraph(provenance["text"]),
        eyebrow=state.t("app.synthetic_tag"),
    )


def _review_block(payload: dict[str, Any]) -> None:
    review = payload["doctor_review"]
    st.markdown(f"### {state.t('design.status')}")
    st.markdown(ui.badge(review["state"], "pending", "◕"), unsafe_allow_html=True)
    st.write(review["text"])
    st.caption(f"{state.t('patient.assessment.review_version')}: {review['version']}")
    st.caption(state.t("design.limit_pending_review"))


def render() -> None:
    if not st.session_state.get("patient_b_open"):
        gate()
        return

    try:
        payload = patient_b.load(state.language())
    except patient_b.PatientBRefused as refusal:
        st.subheader(state.t("patient_b.title"))
        ui.banner(state.t("patient_b.refused"), tone="danger", glyph="✕")
        st.caption(str(refusal))
        st.caption(state.t("patient_b.not_patient_app"))
        return

    st.subheader(state.t("patient_b.title"))
    ui.banner(state.t("patient_b.banner"), tone="violet", glyph="◇")
    ui.badge_row(
        [
            (state.t("design.fabricated_tag"), "violet", "◇"),
            (state.t("app.role_design"), "violet", "◇"),
            (payload["activation_status"], "warn", "!"),
        ]
    )
    st.write("")
    st.caption(
        f"schema_version = {payload['schema_version']} · fixture_status = {payload['fixture_status']} · "
        f"direction = {payload['direction']}"
    )

    _score_block(payload)
    ui.divider()
    _overall_block(payload)
    ui.divider()
    _feature_cards(payload)
    ui.divider()
    _lime_block(payload)
    ui.divider()
    _provenance_block(payload)
    ui.divider()
    _review_block(payload)

    st.markdown(f"### {state.t('design.limitations')}")
    ui.limitation_list(payload["limitations"])
    for notice in payload.get("notices") or []:
        st.caption(f"• {notice}")
    st.markdown(
        ui.kv(
            [
                ("parity_status", payload["semantic_parity"]["parity_status"]),
                ("catalog_version", payload["semantic_parity"]["catalog_version"]),
                (
                    "feature_order",
                    ", ".join(payload["semantic_parity"]["feature_order"]),
                ),
                (
                    "declared Σ relative_magnitude",
                    f"{patient_b.relative_magnitude_total(payload):.6f}",
                ),
            ]
        ),
        unsafe_allow_html=True,
    )
    ui.banner(state.t("patient_b.not_authorized"), tone="warn", glyph="!")
    if st.button(state.t("common.close"), key="close_patient_b_study"):
        st.session_state["patient_b_open"] = False
        st.rerun()
