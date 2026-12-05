"""Frozen, presentation-only constants for the Term 1 IBEE candidate.

This package deliberately duplicates only the public scientific identity needed
for a bounded presentation contract. It does not import or change the backend,
AI, worker, migration, or activation implementations.
"""
from __future__ import annotations

from types import MappingProxyType
from typing import Final

PACKAGE_VERSION: Final[str] = "cardioassist.term1.explanations/v1"
KNOWLEDGE_BASE_VERSION: Final[str] = "cardioassist.term1.explanation_knowledge_base/v1"
MESSAGE_CATALOG_VERSION: Final[str] = "cardioassist.term1.explanation_messages/v1"
PRESENTATION_SCHEMA_VERSION: Final[str] = "cardioassist.term1.explanation_presentation/v1"

LANGUAGE_EN: Final[str] = "en"
LANGUAGE_AR_EG: Final[str] = "ar-EG"
LANGUAGES: Final[tuple[str, ...]] = (LANGUAGE_EN, LANGUAGE_AR_EG)
DIRECTION_BY_LANGUAGE: Final[dict[str, str]] = {
    LANGUAGE_EN: "ltr",
    LANGUAGE_AR_EG: "rtl",
}

PANEL_ID: Final[str] = "da_a2_resting_v1"
PANEL_VERSION: Final[str] = "1.0.0"
PANEL_CONTRACT_SHA256: Final[str] = (
    "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
)
FEATURE_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")
NUMERIC_FEATURES: Final[frozenset[str]] = frozenset(("age", "trestbps"))
CATEGORICAL_FEATURES: Final[frozenset[str]] = frozenset(("sex", "cp", "restecg"))
UNITS: Final[dict[str, str]] = {"age": "years", "trestbps": "mmHg"}
CODES: Final[dict[str, tuple[int, ...]]] = {
    "sex": (0, 1),
    "cp": (1, 2, 3, 4),
    "restecg": (0, 1, 2),
}

SOURCE_CONTRACT_VERSION: Final[str] = "term1.c2.intake/v1"
SOURCE_KIND_MANUAL: Final[str] = "synthetic_demo_patient_manual"
SOURCE_KIND_OCR: Final[str] = "synthetic_demo_ocr_confirmed"
SOURCE_KINDS: Final[tuple[str, ...]] = (SOURCE_KIND_MANUAL, SOURCE_KIND_OCR)
PROVENANCE_MANUAL: Final[str] = "patient_manual"
PROVENANCE_OCR: Final[str] = "ocr_confirmed"
PROVENANCE_BY_SOURCE_KIND: Final[dict[str, str]] = {
    SOURCE_KIND_MANUAL: PROVENANCE_MANUAL,
    SOURCE_KIND_OCR: PROVENANCE_OCR,
}
MISSING_REASONS: Final[tuple[str, ...]] = (
    "not_measured",
    "not_available_at_time",
    "unknown",
    "not_provided",
)
OPTIONAL_FEATURES: Final[frozenset[str]] = frozenset(("trestbps", "restecg"))

ASSESSMENT_STATUSES: Final[tuple[str, ...]] = (
    "DRAFT",
    "INPUT_VALIDATED",
    "INFERENCE_RUNNING",
    "INFERENCE_SUCCEEDED",
    "PENDING_REVIEW",
    "INFERENCE_ABSTAINED",
    "INFERENCE_UNAVAILABLE",
    "INFERENCE_ERROR",
)
RESULT_READY_STATUSES: Final[frozenset[str]] = frozenset(
    ("INFERENCE_SUCCEEDED", "PENDING_REVIEW")
)
REVIEW_STATES: Final[tuple[str, ...]] = (
    "NOT_REVIEWED",
    "ACCEPTED",
    "REJECTED",
    "REASSESSMENT_REQUESTED",
)

RESULT_CONTRACT_VERSION: Final[str] = "term1.actual_integration.result/v1"
RESEARCH_ONLY: Final[str] = "RESEARCH_ONLY"
SCORE_INTERPRETATION: Final[str] = "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"
SHAP_SCALE: Final[str] = "calibrated_log_odds"
SHAP_EXPLAINED_QUANTITY: Final[str] = "calibrated_log_odds"
LIME_CERTIFIED: Final[str] = "CERTIFIED"
LIME_WITHHELD: Final[str] = "WITHHELD_QUALITY_NOT_MET"
LIME_QUALITY_ACCEPTED: Final[str] = "ACCEPTABLE_LOCAL_APPROXIMATION"

MODEL_ID: Final[str] = "cai_real_da-a2_da_a2_resting_v1"
MODEL_VERSION: Final[str] = "0.2.0"
PROTOCOL_ID: Final[str] = "CAI-D047-CLEVELAND-EXPLORATORY-V1"
EXECUTION_PROFILE: Final[str] = "CLEVELAND_D047_FROZEN_V1"
BUNDLE_DIR_NAME: Final[str] = "cai_real_cleveland_d047_20261027T070610Z_deffa577"

# Exact scientific limitation vocabulary preserved from the accepted result
# contract. The explanation engine displays these; it does not rewrite them.
LIMITATIONS: Final[tuple[str, ...]] = (
    "RESEARCH_ONLY output: not approved for clinical diagnosis, triage, treatment, or patient self-assessment.",
    "Do NOT interpret calibrated_research_score as a clinically reliable individual CAD risk; formal Gate PT (P-1/P-3), external transportability validation, and clinician sign-off (P-4) remain required.",
    "SHAP attributions are NEVER additive in calibrated probability units: for l2_logistic_regression they sum to calibrated_log_odds = logit(calibrated_research_score); for constrained_random_forest they sum to uncalibrated raw_model_score.",
    "Outer-fold dispersion reports descriptive CV split sensitivity only—NOT validated patient-specific epistemic uncertainty or a coverage interval.",
    "Target construct is cross-sectional angiographic CAD presence in a referral cohort—NEVER a 30-day or future cardiovascular event horizon.",
    "Track B wearable/monitoring observations are not valid predictors for this model and are rejected.",
    "LIME weights are local weighted-linear surrogate approximations of the declared model output, NOT exact Shapley values: they satisfy no efficiency/local-accuracy guarantee, may differ from SHAP in magnitude and sign, and are never causal or clinical claims. Every LIME payload carries an explicit quality status; when it is not ACCEPTABLE_LOCAL_APPROXIMATION the weights must not be relied upon at all.",
)

NON_CLAIMS: Final[tuple[str, ...]] = (
    "not a diagnosis",
    "not a treatment recommendation",
    "not a clinical decision",
    "not a personal probability of having coronary artery disease",
    "not a future heart attack or cardiovascular-event prediction",
    "not a validated patient confidence interval",
    "not a causal effect of any individual feature",
)

# The catalog is intentionally read-only to callers.
DIRECTION_BY_SIGN: Final[dict[str, str]] = MappingProxyType(
    {"positive": "positive", "negative": "negative", "zero": "neutral"}
)

__all__ = [name for name in globals() if name.isupper()]
