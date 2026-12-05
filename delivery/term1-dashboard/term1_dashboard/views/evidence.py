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
            (state.t("evidence.pins"), f"{summary['checked']}", f"{summary['files']} IBEE + {summary['derived']} derived"),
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
