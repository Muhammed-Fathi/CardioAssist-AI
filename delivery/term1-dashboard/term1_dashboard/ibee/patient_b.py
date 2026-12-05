"""Proposed Patient B contract: validation and render-safety, **design only**.

IBEE-R1 ships ``schema/patient_b_proposed.schema.json`` and two fabricated
examples so that the client teams can design a richer patient explanation
*before* Patient Display B is authorized. This module is the dashboard's
read-only view of that proposal. It is not an activation path:

* the payload's own ``activation_status`` must be
  ``PATIENT_DISPLAY_B_NOT_AUTHORIZED`` and its ``fixture_status`` must be
  ``SYNTHETIC_DESIGN_TEST_ARTIFACT``, or nothing is returned;
* the module is only reachable from ``views/patient_b_study.py``, which lives
  in the separate reviewer area behind an explicit acknowledgement gate;
* no ordinary patient route, and no frontend switch, can reach it
  (``state.PATIENT_SCREENS`` is a closed tuple and is asserted in the tests);
* it never imports the doctor projection and never reads a persisted result.

Nothing here computes a scientific value. The schema is validated with the same
documented subset validator the presentation contract uses, and
:func:`render_problems` only *rejects* a payload whose declared content would be
misleading to draw.
"""
from __future__ import annotations

from typing import Any, Final

from . import contract, fixtures

#: Content the proposed contract forbids at the root (``allOf``/``not``).
FORBIDDEN_ROOT_KEYS: Final[tuple[str, ...]] = (
    "raw_model_score",
    "raw_model_log_odds",
    "calibrated_log_odds",
    "diagnostic_threshold",
    "risk_band",
    "personal_risk_percentage",
    "model_identity",
    "private_artifacts",
    "result_id",
    "result_sha256",
    "snapshot_id",
    "assessment_id",
)

#: Strings that must never appear in a Patient B design screen.
FORBIDDEN_TEXT_TOKENS: Final[tuple[str, ...]] = (
    "diagnostic_threshold",
    "personal_risk_percentage",
    "risk_band",
    "raw_model_score",
    "private_artifacts",
)

DIRECTIONS: Final[tuple[str, ...]] = ("positive", "negative", "neutral")
LIME_STATES: Final[tuple[str, ...]] = ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET", "UNAVAILABLE")
REVIEW_STATES: Final[tuple[str, ...]] = ("NOT_REVIEWED", "ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED")
PANEL_ORDER: Final[tuple[str, ...]] = contract.PANEL_ORDER
#: The proposed Patient B contract states the same ratio over ``signed_value``
#: while the served doctor contract states it over ``shap_value``. That is a real
#: vocabulary difference between the two contracts, so the two constants are kept
#: apart on purpose and the divergence is asserted in
#: ``tests/term1_dashboard/test_patient_b_design.py``. They are never unified in
#: the client, because doing so would silently rewrite a pinned contract.
PATIENT_B_MAGNITUDE_DEFINITION: Final[str] = (
    "abs(signed_value) / sum(abs(signed_value) for all five panel features)"
)
DOCTOR_MAGNITUDE_DEFINITION: Final[str] = contract.RELATIVE_MAGNITUDE_DEFINITION


class PatientBRefused(RuntimeError):
    """The proposed Patient B example is not drawable as a design artifact."""


def load(language: str) -> dict[str, Any]:
    """Return one validated, design-only Patient B example."""
    payload = fixtures.patient_b_design_example(language)
    problems = validate(payload)
    if problems:
        raise PatientBRefused("; ".join(problems[:5]))
    return payload


def validate(payload: Any) -> list[str]:
    """Schema validation plus the design-only render-safety layer."""
    if not isinstance(payload, dict):  # pragma: no cover - defensive
        return ["$ is not an object"]
    return contract.validate_presentation(payload, fixtures.patient_b_schema()) + render_problems(payload)


def activation_problems(payload: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if payload.get("activation_status") != fixtures.PATIENT_B_ACTIVATION:
        problems.append("$ declares an activation status other than PATIENT_DISPLAY_B_NOT_AUTHORIZED")
    if payload.get("fixture_status") != fixtures.PATIENT_B_FIXTURE_STATUS:
        problems.append("$ is not a SYNTHETIC_DESIGN_TEST_ARTIFACT")
    if (payload.get("provenance") or {}).get("evidence_class") != "FABRICATED_FIXTURE":
        problems.append("$ does not declare FABRICATED_FIXTURE provenance")
    if payload.get("role") != "patient":
        problems.append("$ is not a patient-role proposal")
    return problems


def render_problems(payload: dict[str, Any]) -> list[str]:
    """The invariants a Patient B *screen* needs. Never recomputes a value."""
    problems = activation_problems(payload)

    for key in FORBIDDEN_ROOT_KEYS:
        if key in payload:
            problems.append(f"$ carries forbidden key {key!r}")

    score = payload.get("research_score") or {}
    value = score.get("value")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        problems.append("$.research_score.value is not numeric")
    elif not 0.0 <= float(value) <= 1.0:
        problems.append("$.research_score.value is outside the declared zero_to_one scale")
    if score.get("interpretation") != "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK":
        problems.append("$.research_score.interpretation is not the research-only interpretation")
    if (score.get("scale") or {}).get("name") != "zero_to_one_research_score":
        problems.append("$.research_score.scale is not the zero_to_one_research_score scale")

    cards = payload.get("feature_cards")
    if not isinstance(cards, list) or len(cards) != 5:
        problems.append("$.feature_cards does not have exactly five cards")
        cards = []
    if cards and [card.get("feature_id") for card in cards] != list(PANEL_ORDER):
        problems.append("$.feature_cards is not in the authoritative panel order")
    for card in cards:
        feature_id = card.get("feature_id")
        relevance = card.get("general_medical_relevance") or {}
        if relevance.get("is_model_attribution") is not False:
            problems.append(f"$.feature_cards[{feature_id}].general_medical_relevance claims model attribution")
        contribution = card.get("model_contribution")
        if contribution is None:
            continue
        if contribution.get("attribution_method") != "SHAP":
            problems.append(f"$.feature_cards[{feature_id}].model_contribution is not SHAP")
        if contribution.get("scale") != "calibrated_log_odds":
            problems.append(f"$.feature_cards[{feature_id}].model_contribution scale is not calibrated_log_odds")
        if contribution.get("direction") not in DIRECTIONS:
            problems.append(f"$.feature_cards[{feature_id}].model_contribution direction is invalid")
        if contribution.get("relative_magnitude_definition") != PATIENT_B_MAGNITUDE_DEFINITION:
            problems.append(f"$.feature_cards[{feature_id}] relative-magnitude definition drifted")
        magnitude = contribution.get("relative_magnitude")
        if not isinstance(magnitude, (int, float)) or isinstance(magnitude, bool):
            problems.append(f"$.feature_cards[{feature_id}].relative_magnitude is not numeric")
        elif not 0.0 <= float(magnitude) <= 1.0:
            problems.append(f"$.feature_cards[{feature_id}].relative_magnitude is outside 0..1")

    overall = payload.get("overall_explanation") or {}
    if overall.get("attribution_boundary") != "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION":
        problems.append("$.overall_explanation.attribution_boundary is not the model-relative boundary")
    for item in overall.get("contributor_summary") or []:
        if item.get("feature_id") not in PANEL_ORDER:
            problems.append("$.overall_explanation.contributor_summary names a non-panel feature")
        if item.get("direction") not in DIRECTIONS:
            problems.append("$.overall_explanation.contributor_summary has an invalid direction")

    lime = payload.get("lime") or {}
    if lime.get("availability") not in LIME_STATES:
        problems.append("$.lime.availability is not a known state")
    if lime.get("weights_exposed") is not False:
        problems.append("$.lime.weights_exposed must stay false in the proposed patient contract")

    review = payload.get("doctor_review") or {}
    if review.get("state") not in REVIEW_STATES:
        problems.append("$.doctor_review.state is not a known review state")

    parity = payload.get("semantic_parity") or {}
    if parity.get("feature_order") != list(PANEL_ORDER):
        problems.append("$.semantic_parity.feature_order is not the authoritative panel order")
    if parity.get("parity_status") != "ENGLISH_EGYPTIAN_ARABIC_SEMANTIC_PARITY_REQUIRED":
        problems.append("$.semantic_parity.parity_status is not the bilingual parity requirement")

    provenance = payload.get("provenance") or {}
    if provenance.get("clinical_use_status") != "UNSUPPORTED_AND_UNAUTHORIZED":
        problems.append("$.provenance.clinical_use_status is not UNSUPPORTED_AND_UNAUTHORIZED")
    if provenance.get("synthetic_inputs") is not True:
        problems.append("$.provenance.synthetic_inputs must be true for a design artifact")

    return problems


def severity_tone(direction: str) -> str:
    """Chart tone for a *model-relative* direction (never a clinical colour)."""
    return {"positive": "warn", "negative": "info", "neutral": "neutral"}.get(direction, "neutral")


def relative_magnitude_total(payload: dict[str, Any]) -> float:
    """Sum of the declared relative magnitudes (a sanity check, not a computation)."""
    total = 0.0
    for card in payload.get("feature_cards") or []:
        contribution = card.get("model_contribution")
        if contribution:
            total += float(contribution.get("relative_magnitude") or 0.0)
    return total
