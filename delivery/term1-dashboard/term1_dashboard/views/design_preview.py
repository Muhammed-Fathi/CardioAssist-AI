"""Design-only preview of a *future* patient explanation (UI01 future design).

This module is the most tightly constrained surface in the build. It exists so
the React/Flutter teams can see the intended layout for a richer patient
explanation **after** patient display B is authorized.

Its guarantees, each covered by a test:

1. it reads ``data/design_preview/patient_future_example.json`` and nothing
   else -- never a persisted result, never the doctor projection;
2. it cannot import ``doctor_payload`` (checked by an AST test);
3. it is reachable only from the separate ``design`` reviewer area, never from
   a patient-role or doctor-role screen (:func:`term1_dashboard.state.nav_options`);
4. it requires an explicit acknowledgement that the content is fabricated;
5. feature *labels*, *meaning*, *relevance* and *limitations* come from the
   pinned IBEE knowledge base, but the numeric content is fabricated and every
   screen says so;
6. the research score is displayed on a zero-to-one research scale with the
   pinned not-an-individual-risk interpretation, and no band, threshold,
   diagnosis or treatment text is produced.
"""
from __future__ import annotations

from typing import Any, Final

import streamlit as st

from .. import state
from ..ibee import fixtures
from ..ui import components as ui

PANEL_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")

DIRECTION_KEY: Final[dict[str, str]] = {
    "positive": "design.direction_up",
    "negative": "design.direction_down",
    "neutral": "design.direction_flat",
}


def example() -> dict[str, Any]:
    return fixtures.design_preview_example()


def _label(feature_id: str, language: str) -> str:
    return fixtures.ibee_feature(feature_id)["label"][language]


def _codebook_label(feature_id: str, code: int, language: str) -> str:
    feature = fixtures.ibee_feature(feature_id)
    for entry in feature["measurement"].get("codebook") or []:
        if entry["code"] == code:
            return entry["label"][language]
    return str(code)


def _submitted(feature: dict[str, Any], language: str) -> str:
    feature_id = feature["feature_id"]
    unit = fixtures.ibee_feature(feature_id)["measurement"].get("unit")
    if unit:
        return f"{feature['raw']} {unit}"
    return _codebook_label(feature_id, int(feature["raw"]), language)


def gate() -> None:
    st.subheader(state.t("design.gate_title"))
    ui.banner(state.t("design.banner"), tone="violet", glyph="◇")
    st.write(state.t("design.gate_lead"))
    ui.banner(state.t("design.no_real_result"), tone="warn", glyph="!")
    st.caption(state.t("design.not_patient_app"))
    acknowledged = st.checkbox(
        state.t("design.gate_check"),
        value=bool(st.session_state.get("design_acknowledged")),
        key="design_ack",
    )
    st.session_state["design_acknowledged"] = acknowledged
    if st.button(state.t("design.gate_open"), key="open_design_study", disabled=not acknowledged, type="primary"):
        st.session_state["design_open"] = True
        st.rerun()
    if not acknowledged:
        st.caption(state.t("design.not_patient_app"))


def render() -> None:
    if not st.session_state.get("design_open"):
        gate()
        return

    language = state.language()
    data = example()
    st.subheader(state.t("design.title"))
    ui.banner(state.t("design.banner"), tone="violet", glyph="◇")

    ui.badge_row(
        [
            (state.t("design.fabricated_tag"), "violet", "◇"),
            (state.t("app.role_design"), "violet", "◇"),
            (state.t("app.synthetic_tag"), "warn", "◆"),
        ]
    )
    st.write("")

    score = data["research_score"]
    value = float(score["value"])
    sub = (
        ui.paragraph(state.t("design.score_disclaimer"))
        + ui.kv(
            [
                (state.t("design.score_label"), f"{data['example_id']}"),
                (state.t("doctor.scientific.score_scale"), state.t("design.score_scale")),
                ("interpretation", score["interpretation"]),
            ]
        )
    )
    st.markdown(f"#### {state.t('design.score_label')}")
    ui.score_dial(value, "0.0 – 1.0", sub)
    ui.linear_scale(value, "0.0", "1.0")
    st.caption(state.t("design.limit_not_probability"))
    st.caption(state.t("design.limit_no_band"))

    st.markdown(f"### {state.t('design.overall')}")
    overall = data["overall"]
    names = "، ".join(_label(fid, language) for fid in overall["contributor_ids"]) if language == "ar-EG" else ", ".join(
        _label(fid, language) for fid in overall["contributor_ids"]
    )
    ui.card(None, ui.paragraph(names), eyebrow=state.t("design.overall"))
    # The fixture's own selection rule is English prose for the design team; the
    # patient-facing explanation of it is translated in the UI catalog.
    st.caption(state.t("design.overall_rule"))

    st.markdown(f"### {state.t('design.features')}")
    st.caption(state.t("design.magnitude_note"))
    for feature in data["features"]:
        feature_id = feature["feature_id"]
        spec = fixtures.ibee_feature(feature_id)
        magnitude = float(feature["relative_magnitude"])
        title = f"{_label(feature_id, language)} — {_submitted(feature, language)}"
        suffix = f"{magnitude:.4f}"
        with st.expander(f"{title}   ·   {suffix}"):
            st.markdown(
                ui.kv(
                    [
                        (state.t("design.feature_meaning"), spec["plain_language"][language]),
                        (state.t("design.feature_relevance"), spec["medical_relevance"][language]),
                        (state.t("design.feature_value"), _submitted(feature, language)),
                        (state.t("design.feature_direction"), state.t(DIRECTION_KEY[feature["direction"]])),
                        (state.t("design.feature_magnitude"), f"{magnitude:.6f}"),
                    ]
                ),
                unsafe_allow_html=True,
            )
            track = (
                f'<div class="cai-shap-track" style="margin-top:8px">'
                f'<div class="cai-shap-fill {ui.esc(feature["direction"])}" '
                f'style="inset-inline-start:0;width:{max(0.0, min(1.0, magnitude)) * 100:.3f}%"></div></div>'
            )
            ui.render(track)
            st.caption(state.t("design.magnitude_note"))
            st.caption(spec["limitations"][language])

    st.markdown(f"### {state.t('design.limitations')}")
    ui.limitation_list([state.t(key) for key in data["limitation_keys"]])

    st.markdown(f"### {state.t('design.status')}")
    review_key = data["review"]["text_key"]
    st.markdown(
        ui.badge(data["review"]["state"], "pending", "◕"),
        unsafe_allow_html=True,
    )
    st.write(fixtures.ibee_message(review_key, language))
    st.caption(state.t("design.limit_pending_review"))

    ui.banner(state.t("design.no_real_result"), tone="warn", glyph="!")
    if st.button(state.t("common.close"), key="close_design_study"):
        st.session_state["design_open"] = False
        st.rerun()
