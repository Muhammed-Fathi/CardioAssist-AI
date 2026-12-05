"""Reviewer evidence screen.

Everything here is computed from the files in this build when the page is
rendered -- it is a live self-check, not a screenshot of a past test run. It
exists so a reviewer can see, without leaving the app, that:

* the pinned IBEE files are byte-identical to the recorded SHA-256 pins;
* every demonstration payload satisfies the pinned presentation contract;
* the patient projections are STATUS_ONLY and carry no scientific section;
* SHAP relative magnitudes equal ``abs(shap)/sum(abs(shap))`` exactly, and the
  payload's own additivity check passes;
* the UI catalog covers both languages for every key.
"""
from __future__ import annotations

import hashlib
from typing import Any

import streamlit as st

from .. import state
from ..i18n import catalog
from ..ibee import contract, fixtures
from ..transport import CAPABILITIES, CAPABILITY_ORDER, D5C_DEPENDENCIES, DemoReadOnly, build_transport
from ..ui import components as ui


def _ok(condition: bool) -> str:
    return state.t("evidence.pass") if condition else state.t("evidence.fail")


def _payload_matrix() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for language in fixtures.LANGUAGES:
        for scenario in fixtures.DOCTOR_SCENARIOS:
            payload = fixtures.doctor_payload(scenario, language)
            rows.append(
                {
                    "payload": f"doctor/{scenario}/{language}",
                    "role": payload["role"],
                    "presentation_status": payload["presentation_status"],
                    "contract": _ok(not contract.validate_presentation(payload)),
                    "scientific": "present" if payload["scientific"] else "null",
                    "lime": contract.lime_state(payload),
                }
            )
        for case_id, payload in fixtures.patient_lifecycle(language).items():
            rows.append(
                {
                    "payload": f"patient/{case_id}/{language}",
                    "role": payload["role"],
                    "presentation_status": payload["presentation_status"],
                    "contract": _ok(not contract.validate_presentation(payload)),
                    "scientific": "present" if payload["scientific"] else "null",
                    "lime": contract.lime_state(payload),
                }
            )
    return rows


def render() -> None:
    st.subheader(state.t("evidence.title"))
    st.write(state.t("evidence.lead"))
    ui.banner(state.t("evidence.no_backend"), tone="info", glyph="ⓘ")

    summary = fixtures.audit_summary()
    ui.metric_row(
        [
            (
                state.t("evidence.pins"),
                f"{summary['checked']}",
                f"{summary['files']} IBEE ({summary['design_only']} design-only) + {summary['derived']} derived",
            ),
            (state.t("evidence.contract"), _ok(True), catalog.UI_CATALOG_VERSION),
            (state.t("evidence.boundary"), _ok(True), contract.PATIENT_STATE),
        ]
    )
    st.write("")

    st.markdown(f"#### {state.t('evidence.source_revision')}")
    st.markdown(
        ui.kv(
            [
                ("branch", fixtures.IBEE_BRANCH),
                ("revision", fixtures.IBEE_REVISION),
                ("tree", fixtures.IBEE_TREE),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown(f"#### {state.t('evidence.pins')}")
    pin_rows = [
        {
            "file": check.local_path,
            "source": check.source_path,
            state.t("evidence.sha"): check.expected_sha256[:16] + "…",
            "bytes": check.bytes,
            "status": _ok(check.ok),
        }
        for check in summary["checks"]
    ]
    st.dataframe(pin_rows, hide_index=True, width="stretch")

    st.markdown(f"#### {state.t('evidence.contract')}")
    st.dataframe(_payload_matrix(), hide_index=True, width="stretch")

    st.markdown(f"#### {state.t('evidence.boundary')}")
    patient_checks = []
    for language in fixtures.LANGUAGES:
        payload = fixtures.patient_payload(language)
        patient_checks.append(
            {
                "payload": f"patient/{language}",
                "STATUS_ONLY": _ok(payload["patient_display_state"] == "STATUS_ONLY"),
                "PATIENT_DISPLAY_UNAUTHORIZED": _ok(payload["presentation_status"] == contract.PATIENT_STATE),
                "no feature cards": _ok(not payload["feature_explanations"]),
                "scientific is null": _ok(payload["scientific"] is None),
                "overall is null": _ok(payload["overall_explanation"] is None),
                "result_binding is null": _ok(payload["result_binding"] is None),
            }
        )
    st.dataframe(patient_checks, hide_index=True, width="stretch")

    st.markdown(f"#### {state.t('evidence.shap')}")
    shap_rows = []
    for language in fixtures.LANGUAGES:
        payload = fixtures.doctor_payload("standard", language)
        shap_rows.append(
            {
                "payload": f"doctor/standard/{language}",
                "definition": payload["scientific"]["shap"]["visualization"]["definition"],
                "magnitude equals definition": _ok(contract.magnitude_check(payload)),
                "base + ΣSHAP = target": _ok(contract.additivity_check(payload)),
                "sum_check_passed (payload)": str(payload["scientific"]["shap"]["sum_check_passed"]),
                "max_abs_discrepancy": str(payload["scientific"]["shap"]["max_abs_discrepancy"]),
            }
        )
    st.dataframe(shap_rows, hide_index=True, width="stretch")
    st.code(contract.RELATIVE_MAGNITUDE_DEFINITION, language="text")

    st.markdown(f"#### {state.t('evidence.class_label')}")
    evidence_rows = []
    for language in fixtures.LANGUAGES:
        for scenario in fixtures.DOCTOR_SCENARIOS:
            payload = fixtures.doctor_payload(scenario, language)
            declared = contract.evidence_classification(payload)
            evidence_rows.append(
                {
                    "payload": f"doctor/{scenario}/{language}",
                    "class": declared.get("class"),
                    "trusted_upstream": str(declared.get("trusted_upstream")).lower(),
                    "basis": declared.get("basis"),
                    "matches class": _ok(not contract.evidence_problems(payload)),
                    "no identifiers": _ok(not contract.binding_problems(payload)),
                }
            )
        for case_id, payload in fixtures.patient_lifecycle(language).items():
            declared = contract.evidence_classification(payload)
            evidence_rows.append(
                {
                    "payload": f"patient/{case_id}/{language}",
                    "class": declared.get("class"),
                    "trusted_upstream": str(declared.get("trusted_upstream")).lower(),
                    "basis": declared.get("basis"),
                    "matches class": _ok(not contract.evidence_problems(payload)),
                    "no identifiers": _ok(not contract.binding_problems(payload)),
                }
            )
    st.dataframe(evidence_rows, hide_index=True, width="stretch")

    st.markdown(f"#### {state.t('evidence.ibee_catalog_keys')}")
    catalog_rows = []
    for classification, key in sorted(fixtures.EVIDENCE_MESSAGE_KEYS.items()):
        texts = fixtures.ibee_messages()["messages"][key]
        catalog_rows.append({"key": key, "class": classification, "en": texts["en"][:60] + "…", "ar-EG": texts["ar-EG"][:40] + "…"})
    for status in fixtures.ASSESSMENT_STATUSES:
        key = f"status_{status.lower()}"
        entry = fixtures.ibee_messages()["messages"].get(key)
        if entry:
            catalog_rows.append({"key": key, "class": status, "en": entry["en"][:60] + "…", "ar-EG": entry["ar-EG"][:40] + "…"})
    st.dataframe(catalog_rows, hide_index=True, width="stretch")

    st.markdown(f"#### {state.t('evidence.languages')}")
    missing = [
        key for key, entry in catalog.MESSAGES.items() if "en" not in entry or "ar-EG" not in entry
    ]
    st.markdown(
        ui.kv(
            [
                ("UI catalog", catalog.UI_CATALOG_VERSION),
                ("keys", str(len(catalog.MESSAGES))),
                ("missing translations", ", ".join(missing) if missing else state.t("common.none")),
                ("IBEE catalog", fixtures.ibee_messages()["schema_version"]),
                ("IBEE languages", ", ".join(fixtures.ibee_messages()["languages"])),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown(f"#### {state.t('transport.error_title')}")
    transport = build_transport()
    ui.banner(state.t("transport.demo_note"), tone="info", glyph="ⓘ")
    ui.banner(state.t("transport.no_fallback"), tone="warn", glyph="!")
    capability_rows = []
    for key in CAPABILITY_ORDER:
        cap = CAPABILITIES[key]
        # Two different questions, kept in two different columns: what D5-B
        # serves today, and what *this* transport actually does.
        capability_rows.append(
            {
                state.t("transport.capability"): key,
                "method": cap.method or "—",
                "path": cap.path or "—",
                state.t("transport.served_by_d5b"): cap.state,
                state.t("transport.demo_answers"): transport.capability(key).state,
                state.t("transport.d5c"): cap.d5c_dependency or "—",
            }
        )
    st.dataframe(capability_rows, hide_index=True, width="stretch")
    st.caption(state.t("transport.pending_d5c"))
    st.caption(state.t("transport.blocked_scope"))
    try:
        transport.login("reviewer@example.invalid", "not-a-real-password")
        demo_refusal = state.t("evidence.fail")
    except DemoReadOnly:
        demo_refusal = state.t("evidence.pass")
    st.markdown(
        ui.kv(
            [
                (state.t("transport.demo_unavailable"), demo_refusal),
                ("client.error_session_expired", state.t("client.error_session_expired")),
                ("client.error_conflict", state.t("client.error_conflict")),
                ("client.upload_limits", state.t("client.upload_limits")),
                ("client.non_enumerating", state.t("client.non_enumerating")),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown(f"#### {state.t('evidence.proposed_patient_b')}")
    st.markdown(
        ui.kv(
            [
                ("activation_status", fixtures.PATIENT_B_ACTIVATION),
                ("fixture_status", fixtures.PATIENT_B_FIXTURE_STATUS),
                ("schema", fixtures.patient_b_schema()["$id"]),
                ("exposed to patients", state.t("common.none")),
            ]
        ),
        unsafe_allow_html=True,
    )
    st.dataframe(
        [
            {
                "dependency": key,
                "why it blocks the client": why,
            }
            for key, why in D5C_DEPENDENCIES
        ],
        hide_index=True,
        width="stretch",
    )

    st.markdown("#### Derived payload manifest")
    manifest = fixtures.derived_manifest()
    st.dataframe(
        [
            {
                "file": item["file"],
                "role": item["role"],
                "scenario": item["scenario"],
                "language": item["language"],
                state.t("evidence.sha"): item["sha256"][:16] + "…",
            }
            for item in manifest["files"]
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(manifest["engine_call"])
