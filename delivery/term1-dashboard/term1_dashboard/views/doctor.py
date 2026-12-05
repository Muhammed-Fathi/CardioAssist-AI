"""Doctor experience (UI02).

The scientific screen renders the **pinned IBEE doctor fixture** (or the pinned
engine's exact derived output) and never recomputes a scientific value. The only
arithmetic performed here is:

* recomputing ``abs(shap)/sum(abs(shap))`` from the payload's own values in
  order to *verify* the payload before it is drawn (``contract.magnitude_check``),
* the same recomputation to size a bar, using the payload's declared
  ``relative_magnitude`` for the number that is displayed.

Review and prescription interactions are simulated; the screen states that the
live operations are ``BLOCKED-AI``.
"""
from __future__ import annotations

import copy
from typing import Any, Final

import streamlit as st

from .. import state
from ..i18n import catalog
from ..ibee import contract, fixtures
from ..ui import components as ui



# --------------------------------------------------------------------- helpers
def doctor_projection(scenario: str | None = None, language: str | None = None) -> dict[str, Any]:
    scenario = scenario or st.session_state.get("doctor_scenario", "standard")
    payload = fixtures.doctor_payload(scenario, language or state.language())
    contract.assert_doctor_payload(payload)
    return payload


def evidence_block(payload: dict[str, Any]) -> None:
    """Render the IBEE-R1 evidence classification exactly as the payload declares it."""
    evidence = contract.evidence_classification(payload)
    classification = evidence.get("class")
    lifecycle = contract.status_lifecycle(payload)
    rows = [
        (state.t("doctor.scientific.evidence_class"), classification or state.t("common.not_available")),
        (state.t("evidence.trusted_upstream"), str(evidence.get("trusted_upstream")).lower()),
        (state.t("evidence.basis"), evidence.get("basis") or state.t("common.not_available")),
        (state.t("doctor.scientific.lifecycle_state"), lifecycle.get("assessment_status") or "—"),
    ]
    ui.card(state.t("evidence.class_label"), ui.kv(rows), eyebrow=state.t("app.synthetic_tag"))
    st.caption(state.t(contract.evidence_message_key(classification)))
    if lifecycle.get("inference_text"):
        st.caption(f"{state.t('doctor.scientific.inference_text')}: {lifecycle['inference_text']}")


def scenario_label(scenario: str, language: str) -> str:
    meta = fixtures.DOCTOR_SCENARIOS[scenario]
    return meta["label_ar"] if language == "ar-EG" else meta["label_en"]


def _score_block(payload: dict[str, Any]) -> None:
    scientific = payload["scientific"]
    if scientific is None:
        return
    score = scientific["research_score"]
    value = float(score["value"])
    sub = (
        ui.paragraph(score["text"])
        + ui.kv(
            [
                (state.t("doctor.scientific.score_scale"), state.t("doctor.scientific.score_scale_zero_one")),
                (state.t("doctor.scientific.raw_score"), f"{scientific['raw_model_score']:.6f}"),
                (state.t("doctor.scientific.raw_log_odds"), f"{scientific['raw_model_log_odds']:+.6f}"),
                (state.t("doctor.scientific.calibrated_log_odds"), f"{scientific['calibrated_log_odds']:+.6f}"),
                ("score_interpretation", score["interpretation"]),
            ]
        )
    )
    ui.score_dial(value, "0.0 – 1.0", sub)
    ui.linear_scale(value, "0.0", "1.0")
    ui.banner(state.t("doctor.scientific.score_not_percent"), tone="warn", glyph="!")
    st.caption(score["doctor_note"])


def _shap_block(payload: dict[str, Any]) -> None:
    scientific = payload["scientific"]
    shap = scientific["shap"]
    language = state.language()

    st.markdown(f"### {state.t('doctor.scientific.shap_title')}")
    st.caption(state.t("doctor.scientific.shap_scale"))
    st.caption(state.t("doctor.scientific.shap_definition"))
    st.caption(shap["reference_text"])

    labels = {card["feature_id"]: card["label"] for card in payload["feature_explanations"]}
    rows = []
    for item in shap["attributions"]:
        magnitude = float(item["relative_magnitude"])
        rank = item.get("rank")
        rank_text = (
            f"{state.t('doctor.scientific.shap_rank')}: {rank}" if rank is not None else state.t("doctor.scientific.shap_none")
        )
        rows.append(
            {
                "label": labels.get(item["feature_id"], item["feature_id"]),
                "value": float(item["value"]),
                "magnitude": magnitude,
                "direction": item["direction"],
                "value_text": f"{item['value']:+.6f}",
                "scale_text": shap["scale"],
                "rank_text": rank_text,
                "magnitude_text": f"{magnitude:.4f}",
                "zero_text": state.t("doctor.scientific.shap_legend_zero"),
            }
        )
    ui.shap_bars(
        rows,
        {
            "positive": state.t("doctor.scientific.shap_legend_positive"),
            "negative": state.t("doctor.scientific.shap_legend_negative"),
            "zero": state.t("doctor.scientific.shap_legend_zero"),
        },
    )

    magnitude_ok = contract.magnitude_check(payload)
    additivity_ok = contract.additivity_check(payload)
    ok_text = state.t("doctor.scientific.shap_check_pass")
    fail_text = state.t("doctor.scientific.shap_check_fail")
    ui.banner(
        state.t(
            "doctor.scientific.shap_check",
            result=ok_text if magnitude_ok else fail_text,
        )
        + " · "
        + state.t("doctor.scientific.shap_sum_check", result=ok_text if additivity_ok else fail_text),
        tone="ok" if (magnitude_ok and additivity_ok) else "danger",
        glyph="✓" if (magnitude_ok and additivity_ok) else "✕",
    )

    with st.expander(state.t("doctor.scientific.shap_table")):
        table = []
        cards = {card["feature_id"]: card for card in payload["feature_explanations"]}
        for item in shap["attributions"]:
            contribution = cards[item["feature_id"]]["model_contribution"]
            table.append(
                {
                    state.t("doctor.scientific.feature_submitted"): labels[item["feature_id"]],
                    state.t("doctor.scientific.shap_value"): f"{item['value']:+.6f}",
                    "|SHAP|": f"{item['absolute_value']:.6f}",
                    state.t("doctor.scientific.shap_relative"): f"{item['relative_magnitude']:.6f}",
                    state.t("doctor.scientific.shap_rank"): str(item["rank"]) if item["rank"] is not None else "—",
                    state.t("doctor.scientific.shap_tie"): contribution["tie_group"] if contribution else "—",
                    "scale": item["direction"],
                }
            )
        st.dataframe(table, hide_index=True, width="stretch")
        st.caption(f"visualization.measure = {shap['visualization']['measure']}")
        st.caption(f"visualization.definition = {shap['visualization']['definition']}")
        st.caption(f"base_value = {shap['base_value']} · target = {shap['target']} · max_abs_discrepancy = {shap['max_abs_discrepancy']}")


def _features_block(payload: dict[str, Any]) -> None:
    st.markdown(f"### {state.t('doctor.scientific.features_title')}")
    for card in payload["feature_explanations"]:
        contribution = card["model_contribution"]
        submitted = card["submitted_value"]
        if submitted["state"] == "present":
            value_line = f"{submitted['display']}" + (f" ({submitted['unit']})" if submitted.get("unit") else "")
        else:
            value_line = submitted["display"] or state.t("common.missing")
        title = f"{card['label']} — {value_line}"
        summary_bits = []
        if contribution:
            summary_bits.append(f"SHAP {contribution['shap_value']:+.6f}")
            summary_bits.append(f"{state.t('doctor.scientific.shap_relative')} {contribution['relative_magnitude']:.4f}")
        with st.expander(title + ("  ·  " + " · ".join(summary_bits) if summary_bits else ""), expanded=False):
            body = ui.kv(
                [
                    (state.t("doctor.scientific.feature_meaning"), card["what_this_feature_means"]),
                    (state.t("doctor.scientific.feature_relevance"), card["general_medical_relevance"]),
                    (state.t("doctor.scientific.feature_heart"), card["heart_relationship"]),
                    (state.t("doctor.scientific.feature_submitted"), value_line),
                ]
            )
            st.markdown(body, unsafe_allow_html=True)
            if contribution:
                st.markdown(f"**{state.t('doctor.scientific.feature_contribution')}**")
                st.write(card["model_contribution_text"])
                st.caption(
                    f"scale={contribution['scale']} · direction={contribution['direction']} · "
                    f"strength={contribution['strength']} · rank={contribution['rank_among_nonzero_contributions']} · "
                    f"tie_group={contribution['tie_group']}"
                )
                st.caption(contribution["relative_magnitude_definition"])
            else:
                st.info(card["model_contribution_text"])
            st.markdown(f"**{state.t('doctor.scientific.feature_limitations')}**")
            st.write(card["limitations"])
            refs = card.get("knowledge_references") or []
            if refs:
                st.markdown(f"**{state.t('doctor.scientific.feature_references')}**")
                for ref in refs:
                    st.caption(
                        f"{ref['organization']} — {ref['title']} ({ref['accessed']}) · "
                        f"{ref['content_review_status']} · {ref['url']}"
                    )


def _overall_block(payload: dict[str, Any]) -> None:
    overall = payload.get("overall_explanation")
    if not overall:
        return
    st.markdown(f"### {state.t('doctor.scientific.overall')}")
    ui.card(None, ui.paragraph(overall["text"]), eyebrow=state.t("doctor.scientific.overall_rule"))
    st.caption(overall["selection_rule"])
    contributors = ", ".join(
        f"{item['feature_id']} ({item['shap_value']:+.6f}, {item['direction']})" for item in overall["contributors"]
    )
    st.caption(contributors)


def _lime_block(payload: dict[str, Any]) -> None:
    scientific = payload["scientific"]
    lime = scientific.get("lime")
    st.markdown(f"### {state.t('doctor.scientific.lime_title')}")
    if lime is None:
        ui.banner(state.t("doctor.scientific.lime_withheld_note"), tone="warn", glyph="⊘")
        st.caption(state.t("doctor.scientific.lime_not_accuracy"))
        return

    availability = lime["availability"]
    if availability == "CERTIFIED":
        st.markdown(
            ui.badge(state.t("doctor.scientific.lime_certified"), "ok", "✓"),
            unsafe_allow_html=True,
        )
        st.write(lime["text"])
        st.caption(state.t("doctor.scientific.lime_not_accuracy"))
        labels = {card["feature_id"]: card["label"] for card in payload["feature_explanations"]}
        weights = lime["weights"]
        max_abs = max((abs(float(item["weight"])) for item in weights), default=0.0) or 1.0
        rows = "".join(
            f'<div class="cai-shap-row"><div class="cai-shap-head">'
            f'<span>{ui.esc(labels.get(item["feature_id"], item["feature_id"]))}</span>'
            f'<span class="mag">{float(item["weight"]):+.6f}</span></div>'
            f'<div class="cai-shap-track"><div class="cai-shap-fill '
            f'{"positive" if item["weight"] > 0 else ("negative" if item["weight"] < 0 else "neutral")}" '
            f'style="inset-inline-start:0;width:{abs(float(item["weight"])) / max_abs * 100:.3f}%"></div></div>'
            f"</div>"
            for item in weights
        )
        ui.render(
            f'<div class="cai-card">{rows}'
            f'<div class="cai-shap-axis" style="margin-top:6px">'
            f'{ui.esc(state.t("doctor.scientific.lime_axis"))} · '
            f'{ui.esc(state.t("doctor.scientific.lime_scale_row", scale=lime["scale"]))}</div></div>'
        )
        quality = lime["quality"]
        with st.expander(state.t("doctor.scientific.lime_quality")):
            st.caption(f"quality_status = {quality['quality_status']}")
            evidence = quality.get("evidence", {})
            st.dataframe(
                [{"field": key, "value": str(value)} for key, value in sorted(evidence.items())],
                hide_index=True,
                width="stretch",
            )
    else:
        ui.banner(state.t("doctor.scientific.lime_withheld"), tone="warn", glyph="⊘")
        st.write(lime["text"])
        ui.banner(state.t("doctor.scientific.lime_withheld_note"), tone="danger", glyph="✕")
        quality = lime["quality"]
        st.caption(f"availability = {availability} · quality_status = {quality['quality_status']}")
        st.caption(state.t("doctor.scientific.lime_not_accuracy"))


def _calibration_block(payload: dict[str, Any]) -> None:
    scientific = payload["scientific"]
    calibration = scientific["calibration"]
    meta = calibration["metadata"]
    left, right = st.columns(2)
    with left:
        ui.card(
            state.t("doctor.scientific.calibration_title"),
            ui.kv(
                [
                    (state.t("doctor.scientific.calibration_identity"), calibration["identity"]),
                    (state.t("doctor.scientific.calibration_intercept"), f"{meta['intercept']:+.6f}"),
                    (state.t("doctor.scientific.calibration_slope"), f"{meta['slope']:+.6f}"),
                    (state.t("doctor.scientific.calibration_prevalence"), f"{meta['development_prevalence']:.4f}"),
                    (state.t("doctor.scientific.calibration_fit_scope"), meta["fit_scope"]),
                    ("input_link", meta["input_link"]),
                ]
            ),
        )
    with right:
        dispersion = scientific["fold_dispersion"]
        ui.card(
            state.t("doctor.scientific.dispersion_title"),
            ui.kv(
                [
                    ("min", f"{dispersion['min']}"),
                    ("mean", f"{dispersion['mean']}"),
                    ("max", f"{dispersion['max']}"),
                    ("std", f"{dispersion['std']}"),
                ]
            )
            + ui.paragraph(dispersion["text"]),
        )
        ui.banner(state.t("doctor.scientific.dispersion_note"), tone="warn", glyph="!")


def _model_block(payload: dict[str, Any]) -> None:
    scientific = payload["scientific"]
    identity = scientific["model_identity"]
    ui.card(
        state.t("doctor.scientific.model_identity"),
        ui.kv(
            [
                (state.t("doctor.scientific.model_id"), identity["model_id"]),
                (state.t("common.version"), identity["model_version"]),
                (state.t("doctor.scientific.protocol"), identity["protocol_id"]),
                (state.t("doctor.scientific.profile"), identity["execution_profile"]),
                (state.t("doctor.scientific.bundle"), identity["bundle_dir_name"]),
            ]
        ),
        eyebrow="RESEARCH_ONLY",
    )


def _limitations_block(payload: dict[str, Any]) -> None:
    st.markdown(f"### {state.t('doctor.scientific.limitations_title')}")
    ui.limitation_list(payload["scientific"]["limitations"])
    ui.banner(state.t("doctor.scientific.review_notice"), tone="warn", glyph="!")
    st.caption(payload["content_review_notice"])
    for notice in payload["notices"]:
        st.caption(f"• {notice}")


# --------------------------------------------------------------------- screens
def dashboard_screen() -> None:
    demo = state.demo_state()
    language = state.language()
    st.subheader(state.t("doctor.dashboard.title"))
    st.write(state.t("doctor.dashboard.lead"))
    ui.badge_row(
        [
            (state.t("app.role_doctor"), "ok", "✚"),
            ("RESEARCH_ONLY", "warn", "◆"),
            (state.t("app.synthetic_tag"), "warn", "◆"),
        ]
    )
    st.write("")
    ui.metric_row(
        [
            (state.t("doctor.dashboard.assigned"), "1", state.t("doctor.dashboard.assignment_id")),
            (state.t("doctor.dashboard.pending_count"), str(sum(1 for a in demo["assessments"] if a["status"] == "PENDING_REVIEW")), None),
            (state.t("patient.dashboard.count_documents"), str(len(demo["documents"])), None),
        ]
    )
    st.write("")
    ui.card(
        state.t("doctor.dashboard.assigned"),
        ui.kv(
            [
                ("patient_label", demo["assignment"]["patient_label"]),
                (state.t("doctor.dashboard.assignment_id"), demo["assignment"]["assignment_id"]),
                (state.t("common.status"), state.t("common.active")),
                (state.t("common.date"), demo["assignment"]["created_at"]),
            ]
        ),
        eyebrow=state.t("doctor.dashboard.demo_subject"),
    )
    ui.banner(state.t("doctor.dashboard.research_only"), tone="warn", glyph="!")

    st.markdown(f"### {state.t('doctor.nav.assessments')}")
    rows = [
        {
            state.t("common.date"): item["created_at"],
            state.t("patient.assessment.assessment_id"): item["assessment_id"],
            state.t("common.status"): item["status"],
            state.t("patient.assessment.review_state"): item["review_state"],
            state.t("patient.assessment.source"): item["source_kind"],
        }
        for item in demo["assessments"]
    ]
    st.dataframe(rows, hide_index=True, width="stretch")

    if st.button(state.t("doctor.dashboard.open"), key="doctor_open_assessment", type="primary"):
        state.set_screen("assessment")
        st.rerun()


def assessment_screen() -> None:
    demo = state.demo_state()
    scenario = st.session_state.get("doctor_scenario", "standard")
    # The immutable input snapshot is still the pinned one; the *provenance* and
    # the review state come from the selected scenario so the manual and OCR
    # cases can be inspected side by side. The scientific numbers are untouched.
    snapshot = copy.deepcopy(fixtures.presentation_input()["snapshot"])
    report = fixtures.report_scenario(scenario, state.language())
    if report["source"]["kind"] != snapshot["source_kind"]:
        snapshot["source_kind"] = report["source"]["kind"]
        snapshot["provenance"] = {
            feature: "ocr_confirmed" for feature in snapshot["provenance"]
        }
    payload = doctor_projection(scenario)
    language = state.language()

    st.subheader(state.t("doctor.assessment.title"))
    st.caption(state.t("doctor.assessment.snapshot_note"))

    left, right = st.columns([3, 2])
    with left:
        values = snapshot["inputs"]
        rows = []
        for feature_id in ("age", "sex", "cp", "trestbps", "restecg"):
            feature = fixtures.ibee_feature(feature_id)
            unit = feature["measurement"].get("unit")
            rows.append(
                (
                    feature["label"][language],
                    f"{values[feature_id]} {unit}" if unit and values[feature_id] is not None else str(values[feature_id]),
                )
            )
        ui.card(
            state.t("doctor.assessment.values"),
            ui.kv(rows)
            + f'<div class="cai-divider"></div>'
            + ui.kv(
                [
                    (state.t("doctor.assessment.snapshot_sha"), snapshot["snapshot_sha256"]),
                    ("panel_id", snapshot["panel"]["panel_id"]),
                    ("panel_version", snapshot["panel"]["panel_version"]),
                    ("panel_contract_sha256", snapshot["panel"]["panel_contract_sha256"]),
                    ("source_contract_version", snapshot["source_contract_version"]),
                    (state.t("doctor.assessment.provenance"), snapshot["source_kind"]),
                ]
            ),
            eyebrow=state.t("app.read_only_tag"),
        )
        prov_rows = [(feature, snapshot["provenance"][feature]) for feature in snapshot["provenance"]]
        ui.card(
            state.t("doctor.assessment.provenance"),
            ui.kv(prov_rows) + ui.paragraph(report["source"]["text"]),
        )
        if snapshot["source_kind"] == "synthetic_demo_ocr_confirmed":
            ui.banner(state.t("doctor.assessment.ocr_not_verified"), tone="warn", glyph="!")

    with right:
        st.caption(report["label"])
        st.caption(report["origin"])
        lines = [
            "CAI-DEMO-RESTING-CARDIAC-REPORT-V1",
            "SYNTHETIC DEMONSTRATION DOCUMENT",
            "",
            "Age: 58 years",
            "Sex code: 1",
            "Chest-pain category code: 3",
            "Resting systolic BP: 142 mmHg",
            "Resting ECG category code: not recorded",
            "",
            "This page was generated for the prototype.",
            "It is not a patient record and contains no",
            "identifiable health information.",
        ]
        ui.report_page(
            lines,
            stamp=state.t("doctor.assessment.fabricated_stamp"),
            footer=state.t("doctor.assessment.report_footer"),
        )
        st.caption(state.t("doctor.assessment.report_unavailable"))

    ui.card(
        state.t("doctor.assessment.review_state_row"),
        ui.kv(
            [
                (state.t("patient.assessment.review_state"), payload["assessment"]["review"]["state"]),
                (state.t("patient.assessment.review_version"), str(payload["assessment"]["review"]["version"])),
                (state.t("common.status"), payload["assessment"]["status"]),
            ]
        ),
    )
    if payload["assessment"]["status"] == "PENDING_REVIEW":
        ui.banner(state.t("patient.lifecycle.pending_is_not_accepted"), tone="warn", glyph="!")

    if st.button(state.t("doctor.nav.scientific"), key="goto_scientific", type="primary"):
        state.set_screen("scientific")
        st.rerun()


def scientific_screen() -> None:
    language = state.language()
    scenario = st.session_state.get("doctor_scenario", "standard")
    payload = doctor_projection(scenario)
    scientific = payload["scientific"]

    st.subheader(state.t("doctor.scientific.title"))
    ui.banner(state.t("doctor.scientific.fixture_notice"), tone="violet", glyph="◇")
    st.caption(
        f"presentation_status = {payload['presentation_status']} · role = {payload['role']} · "
        f"fixture_status = {payload.get('fixture_status', 'SYNTHETIC_DEMONSTRATION_ONLY')}"
    )

    options = list(fixtures.DOCTOR_SCENARIOS)
    option_labels = [scenario_label(key, language) for key in options]
    choice_label = st.selectbox(
        state.t("doctor.scientific.scenario"),
        options=option_labels,
        index=options.index(scenario),
        key=f"scenario_select_{scenario}",
    )
    choice = options[option_labels.index(choice_label)]
    if choice != scenario:
        st.session_state["doctor_scenario"] = choice
        st.rerun()
    origin = fixtures.DOCTOR_SCENARIOS[scenario]["origin"]
    # The origin string names a fixture file, not a mechanism: "derived from
    # pinned engine output" means captured once, not run here.
    st.caption(state.t("doctor.scientific.fixture_origin", origin=origin))
    st.caption(state.t("app.no_model_execution"))
    if contract.evidence_classification(payload).get("class") == "FABRICATED_FIXTURE":
        st.caption(state.t("doctor.scientific.fabricated_identity"))

    score_row = st.columns([2, 3])
    with score_row[0]:
        st.markdown(f"#### {state.t('doctor.scientific.score')}")
        if scientific:
            _score_block(payload)
            st.write(
                ui.badge(payload["assessment"]["review"]["state"], "pending", "◕"),
                unsafe_allow_html=True,
            )
            st.caption(payload["assessment"]["review"]["text"])
        else:
            ui.banner(state.t("doctor.scientific.no_scientific"), tone="warn", glyph="⊘")
            st.write(payload["status"]["text"])
    with score_row[1]:
        if scientific:
            _model_block(payload)
            ui.card(
                state.t("doctor.scientific.binding"),
                ui.kv(
                    [
                        ("result_id", payload["result_binding"]["result_id"]),
                        ("result_sha256", payload["result_binding"]["result_sha256"]),
                        ("snapshot_id", payload["result_binding"]["snapshot_id"]),
                        (state.t("doctor.scientific.contract_version"), payload["result_binding"]["contract_version"]),
                    ]
                ),
            )
            evidence_block(payload)
            ui.card(
                state.t("common.source"),
                ui.kv(
                    [
                        ("source_kind", payload["source"]["kind"]),
                        ("input_mode", payload["source"]["mode"]),
                        (
                            "ocr_is_not_clinician_verified",
                            str(payload["source"]["ocr_is_not_clinician_verified"]).lower(),
                        ),
                    ]
                )
                + ui.paragraph(payload["source"]["text"]),
            )

    if not scientific:
        _limitations_block_no_science(payload)
        return

    ui.divider()
    _shap_block(payload)
    ui.divider()
    _features_block(payload)
    ui.divider()
    _overall_block(payload)
    ui.divider()
    _lime_block(payload)
    ui.divider()
    _calibration_block(payload)
    ui.divider()
    _limitations_block(payload)


def _limitations_block_no_science(payload: dict[str, Any]) -> None:
    st.markdown(f"### {state.t('doctor.scientific.notices_title')}")
    for notice in payload["notices"]:
        st.caption(f"• {notice}")
    st.caption(payload["content_review_notice"])
    if payload["status"].get("text"):
        ui.banner(payload["status"]["text"], tone="info", glyph="ⓘ")
    ui.banner(state.t("doctor.scientific.review_notice"), tone="warn", glyph="!")


def review_screen() -> None:
    demo = state.demo_state()
    language = state.language()
    payload = doctor_projection()
    st.subheader(state.t("doctor.review.title"))
    ui.banner(state.t("doctor.review.lead"), tone="danger", glyph="⊘")
    st.caption(state.t("doctor.review.blocked_live"))

    left, right = st.columns([3, 2])
    with left:
        st.markdown(f"**{state.t('doctor.review.decision')}**")
        decision_keys = ["ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"]
        decision_labels = [
            state.t("doctor.review.accepted"),
            state.t("doctor.review.rejected"),
            state.t("doctor.review.reassess"),
        ]
        decision_label = st.radio(
            state.t("doctor.review.decision"),
            options=decision_labels,
            label_visibility="collapsed",
            key="review_decision_radio",
        )
        decision = decision_keys[decision_labels.index(decision_label)]
        reason = st.text_input(state.t("doctor.review.reason_code"), key="review_reason_input", placeholder="e.g. DEMO_REVIEW_COMPLETE")
        rationale = st.text_area(
            state.t("doctor.review.rationale"),
            key="review_rationale_input",
            placeholder=state.t("doctor.review.prescription_placeholder"),
            height=110,
        )
        st.caption(state.t("doctor.review.clinician_text_original"))
        st.caption(
            f"{state.t('doctor.review.expected_state')}: {payload['assessment']['review']['state']} / "
            f"v{payload['assessment']['review']['version']}"
        )
        if st.button(state.t("doctor.review.submit"), key="submit_review", type="primary"):
            st.session_state["review_decision"] = decision
            st.session_state["review_rationale"] = rationale
            st.session_state["review_reason_code"] = reason
        if st.session_state.get("review_decision"):
            st.success(state.t("doctor.review.recorded", decision=st.session_state["review_decision"]))
            st.caption(state.t("doctor.review.not_diagnosis"))
            if st.session_state.get("review_rationale"):
                st.markdown(f"**{state.t('doctor.review.rationale')}**")
                st.write(st.session_state["review_rationale"])
    with right:
        st.markdown(f"**{state.t('doctor.review.prescription_title')}**")
        st.caption(state.t("doctor.review.prescription_note"))
        rx_text = st.text_area(
            state.t("doctor.review.prescription_title"),
            value=demo["messages"][0]["body_en"],
            height=120,
            key="rx_text",
            label_visibility="collapsed",
        )
        prescription = demo["messages"][0]["prescription_json"]
        for item in prescription["items"]:
            st.markdown(f"- {item['text_en'] if language == 'en' else item['text_ar']}")
        st.caption(prescription["disclaimer_en"] if language == "en" else prescription["disclaimer_ar"])
        ui.banner(state.t("common.simulated_action"), tone="info", glyph="ⓘ")
        ui.banner(state.t("doctor.review.prescription_note"), tone="warn", glyph="!")


def notifications_screen() -> None:
    demo = state.demo_state()
    st.subheader(state.t("doctor.notif.title"))
    ui.banner(state.t("doctor.notif.lead"), tone="warn", glyph="⊘")
    rows = [
        {
            "type": item["type"],
            state.t("common.status"): item["delivery_state"],
            state.t("common.date"): item["created_at"],
            "notification_id": item["notification_id"],
        }
        for item in demo["notifications"]
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    ui.card(
        state.t("patient.messages.from_doctor"),
        ui.quoted_markup(demo["messages"][0]["body_en"]),
        eyebrow=state.t("app.synthetic_tag"),
    )
    st.caption(state.t("patient.messages.durable_history_note"))


def history_screen() -> None:
    demo = state.demo_state()
    st.subheader(state.t("doctor.history.title"))
    st.write(state.t("doctor.history.lead"))
    rows = []
    for item in demo["doctor_history"]:
        rows.append(
            {
                "kind": item["kind"],
                state.t("common.date"): item.get("created_at") or item.get("recorded_at"),
                state.t("patient.assessment.assessment_id"): item.get("assessment_id"),
                state.t("common.status"): item.get("status") or item.get("decision"),
                "simulated": state.t("common.tag_simulated_yes") if item.get("simulated") else "—",
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(state.t("patient.messages.durable_history_note"))


SCREENS = {
    "dashboard": dashboard_screen,
    "assessment": assessment_screen,
    "scientific": scientific_screen,
    "review": review_screen,
    "notifications": notifications_screen,
    "history": history_screen,
}


def render() -> None:
    key = state.screen_key()
    screen = SCREENS.get(key)
    if screen is None:  # pragma: no cover - guarded by state.nav_options
        st.error(f"unknown doctor screen: {key}")
        return
    screen()
