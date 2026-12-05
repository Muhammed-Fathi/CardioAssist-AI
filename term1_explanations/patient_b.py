"""IBEE-R2's separately gated future Patient B scientific renderer.

This module is a pure, presentation-only transformation over the same validated
snapshot and persisted result contract used by the accepted R1 doctor renderer.
It does not run inference, load a model, recompute a score, issue a receipt, or
change the ordinary patient renderer. The public function has no ``role`` or
boolean gate: an Arena 2 trusted boundary must supply a typed capability object
whose assertion is bound to the exact assessment, snapshot, and result.

Patient B remains unauthorized in this deployment. The implementation is a
future contract seam only; the capability type is intentionally owned/issued by
the caller's trusted Arena 2 authorization boundary, not by IBEE.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Final, Protocol, runtime_checkable

from .constants import (
    DIRECTION_BY_LANGUAGE,
    FEATURE_ORDER,
    KNOWLEDGE_BASE_VERSION,
    LANGUAGES,
    MESSAGE_CATALOG_VERSION,
    RESULT_READY_STATUSES,
    SCORE_INTERPRETATION,
)
from .engine import (
    _feature_cards,
    _format_number,
    _production_identity,
    canonical_json,
    _validate_presentation_input_with_identity,
    _source_projection,
    _review_projection,
)
from .errors import ExplanationRefusal
from .messages import message, messages
from .provenance import (
    D4_PROVENANCE_BASIS,
    EvidenceDescriptor,
    GENUINE_EDUCATIONAL_INFERENCE,
    classify_provenance,
)

PATIENT_B_SCHEMA_VERSION: Final[str] = "cardioassist.term1.explanation_patient_b/v2"
PATIENT_B_PRESENTATION_STATUS: Final[str] = "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"
PATIENT_B_DISPLAY_STATE: Final[str] = "SCIENTIFIC_RESEARCH_ONLY"
REFERENCE_BACKGROUND: Final[str] = "MODEL_REFERENCE_BACKGROUND"
ATTRIBUTION_BOUNDARY: Final[str] = "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION"
RELATIVE_MAGNITUDE_DEFINITION: Final[str] = (
    "absolute model-attribution magnitude / sum of absolute model-attribution magnitudes for all five panel features"
)

# These are the fields that are unsafe on a patient surface. The values in the
# R1 result are validated and used internally, but are never copied to B.
_FORBIDDEN_KEYS: Final[frozenset[str]] = frozenset(
    {
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_log_odds",
        "model_identity",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
        "bundle_dir_name",
        "result_id",
        "result_sha256",
        "snapshot_id",
        "snapshot_sha256",
        "assessment_id",
        "attempt_id",
        "execution_id",
        "scope_id",
        "manifest_sha256",
        "source_sha256",
        "semantic_id",
        "result_binding",
        "activation_status",
        "fixture_status",
        "authorization",
        "patient_id",
        "doctor_id",
        "training_background",
        "diagnostic_threshold",
        "risk_band",
        "personal_risk_percentage",
        "future_event_probability",
        "calibration_meta",
        "shap_value",
        "absolute_shap_value",
        "log_odds",
    }
)
_FORBIDDEN_TOKENS: Final[tuple[str, ...]] = (
    "raw_model",
    "calibrated_log_odds",
    "log_odds",
    "bundle_dir",
    "protocol_id",
    "training_",
    "risk_band",
    "risk band",
    "diagnostic_threshold",
    "personal_risk_percentage",
    "future_event_probability",
)


@runtime_checkable
class PatientBAuthorization(Protocol):
    """The capability contract Arena 2 must implement and supply.

    The method is an assertion boundary, not a boolean decision passed to IBEE:
    successful trusted implementations return ``None`` and refuse by raising.
    The caller owns issuance, expiry, assignment/consent checks, and the
    operational authorization decision. IBEE has no constructor, factory, route,
    role switch, environment flag, or minting helper for this capability.
    """

    def assert_patient_b_scope(
        self, *, assessment_id: str, snapshot_id: str, result_id: str
    ) -> None:
        """Raise unless the trusted boundary permits this exact binding."""
        ...


def _fail(code: str) -> None:
    raise ExplanationRefusal(code)


def _mapping(value: Any, code: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail(code)
    return value


def _assert_trusted_capability(
    authorization: Any, *, assessment_id: str, snapshot_id: str, result_id: str
) -> None:
    """Require the Arena 2 assertion object without accepting a caller flag."""
    if not isinstance(authorization, PatientBAuthorization):
        _fail("patient_display_b_not_authorized")
    try:
        decision = authorization.assert_patient_b_scope(
            assessment_id=assessment_id,
            snapshot_id=snapshot_id,
            result_id=result_id,
        )
    except Exception as exc:
        # Do not leak upstream authorization internals through the pure renderer.
        raise ExplanationRefusal("patient_display_b_not_authorized") from exc
    # A trusted assertion is intentionally void-returning. A returned boolean,
    # role, or label is not an authorization mechanism accepted by IBEE.
    if decision is not None:
        _fail("invalid_patient_b_authorization")


def _validate_source(value: Any) -> dict[str, Any]:
    """Use the exact production R1 validator; never create a second result shape."""
    return _validate_presentation_input_with_identity(
        value, expected_identity=_production_identity()
    )


def _require_d4_evidence(
    value: Any,
    *,
    snapshot: Mapping[str, Any],
    assessment: Mapping[str, Any],
    result: Mapping[str, Any],
) -> EvidenceDescriptor:
    evidence = classify_provenance(value)
    if (
        evidence.classification != GENUINE_EDUCATIONAL_INFERENCE
        or evidence.basis != D4_PROVENANCE_BASIS
    ):
        _fail("patient_b_requires_trusted_d4_provenance")
    expected_binding_fingerprint = hashlib.sha256(
        canonical_json(
            {
                "assessment_id": assessment["assessment_id"],
                "snapshot_id": snapshot["snapshot_id"],
                "snapshot_sha256": snapshot["snapshot_sha256"],
                "result_id": result["result_id"],
                "result_sha256": result["result_sha256"],
            }
        )
    ).hexdigest()
    if evidence.binding_fingerprint != expected_binding_fingerprint:
        _fail("patient_b_provenance_binding_mismatch")
    return evidence


def _submitted_value(card: Mapping[str, Any]) -> dict[str, Any]:
    """Project the R1 submitted-value semantics into the patient-safe contract."""
    submitted = _mapping(card.get("submitted_value"), "malformed_patient_b_submitted_value")
    raw = submitted.get("raw")
    feature = card.get("feature_id")
    is_categorical = feature in {"sex", "cp", "restecg"}
    return {
        "state": submitted.get("state"),
        "display": submitted.get("display"),
        "value": raw,
        "unit": submitted.get("unit"),
        "verified_category_description": submitted.get("display") if is_categorical else None,
        "missing_reason": submitted.get("missing_reason"),
        "provenance": submitted.get("provenance"),
    }


def _direction_text(direction: str, language: str) -> str:
    key = {
        "positive": "patient_b_direction_positive",
        "negative": "patient_b_direction_negative",
        "neutral": "patient_b_direction_neutral",
    }.get(direction)
    if key is None:
        _fail("invalid_patient_b_direction")
    return message(key, language)


def _feature_cards_r2(
    snapshot: Mapping[str, Any], result: Mapping[str, Any], language: str
) -> list[dict[str, Any]]:
    """Whitelist five complete cards from the shared R1 doctor card builder.

    ``_feature_cards`` reads the persisted ``shap.attributions`` mapping and
    applies the accepted sign, zero/small-value, tie, and rank semantics. This
    adapter discards doctor-only numeric SHAP fields before returning the patient
    contract; it never reads an alternate contribution-list field.
    """
    shared_cards = _feature_cards(snapshot, result["shap"], language)
    if len(shared_cards) != len(FEATURE_ORDER):
        _fail("patient_b_feature_card_count")
    cards: list[dict[str, Any]] = []
    for card in shared_cards:
        feature_id = card["feature_id"]
        contribution = _mapping(card.get("model_contribution"), "patient_b_contribution_missing")
        direction = contribution.get("direction")
        if direction not in ("positive", "negative", "neutral"):
            _fail("invalid_patient_b_direction")
        rank = contribution.get("rank_among_nonzero_contributions")
        if rank is not None and (type(rank) is not int or rank < 1):
            _fail("invalid_patient_b_rank")
        if contribution.get("strength") not in ("zero", "very_small", "nonzero"):
            _fail("invalid_patient_b_strength")
        tie_group = contribution.get("tie_group")
        if tie_group is not None and (type(tie_group) is not int or tie_group < 1):
            _fail("invalid_patient_b_tie_group")
        share = contribution.get("relative_magnitude")
        if not isinstance(share, (int, float)) or isinstance(share, bool) or not 0.0 <= float(share) <= 1.0:
            _fail("invalid_patient_b_relative_magnitude")
        rank_text = str(rank) if rank is not None else message("patient_b_not_ranked", language)
        share_text = (
            message("patient_b_relative_share_zero", language)
            if float(share) == 0.0 and rank is None
            else message(
                "patient_b_relative_share",
                language,
                share=f"{float(share):.12g}",
                rank=rank_text,
            )
        )
        general = card.get("general_medical_relevance")
        body = card.get("heart_relationship")
        if not isinstance(general, str) or not isinstance(body, str):
            _fail("patient_b_feature_knowledge_missing")
        cards.append(
            {
                "feature_id": feature_id,
                "label": card["label"],
                "what_this_feature_means": card["what_this_feature_means"],
                "submitted_value": _submitted_value(card),
                "general_medical_relevance": {
                    "text": general,
                    "is_model_attribution": False,
                },
                "cardiovascular_body_relevance": {
                    "text": body,
                    "is_model_attribution": False,
                },
                "model_contribution": {
                    "attribution_method": "SHAP",
                    "direction": direction,
                    "direction_text": _direction_text(direction, language),
                    "relative_magnitude": float(share),
                    "relative_absolute_attribution_share": float(share),
                    "relative_magnitude_definition": RELATIVE_MAGNITUDE_DEFINITION,
                    "rank_among_nonzero_contributions": rank,
                    "tie_group": contribution.get("tie_group"),
                    "strength": contribution.get("strength"),
                    "reference_background": REFERENCE_BACKGROUND,
                    "relative_share_text": share_text,
                },
                "limitations": [card["limitations"]],
                "knowledge_references": card["knowledge_references"],
            }
        )
    return cards


def _overall_r2(cards: list[Mapping[str, Any]], language: str) -> dict[str, Any]:
    contributors = [
        card
        for card in cards
        if card["model_contribution"]["rank_among_nonzero_contributions"] is not None
    ]
    contributors.sort(
        key=lambda card: card["model_contribution"]["rank_among_nonzero_contributions"]
    )
    summary = [
        {
            "feature_id": card["feature_id"],
            "direction": card["model_contribution"]["direction"],
            "rank": card["model_contribution"]["rank_among_nonzero_contributions"],
        }
        for card in contributors[:3]
    ]
    if not summary:
        text = message("patient_b_overall_none", language)
    else:
        parts = []
        for card in contributors[:3]:
            direction = card["model_contribution"]["direction"]
            direction_word = message(f"patient_b_direction_word_{direction}", language)
            parts.append(
                message(
                    "patient_b_summary_item",
                    language,
                    label=card["label"],
                    direction=direction_word,
                )
            )
        text = message("patient_b_overall_top", language, contributors=", ".join(parts))
    return {
        "text": text,
        "contributor_summary": summary,
        "attribution_boundary": ATTRIBUTION_BOUNDARY,
    }


def _lime_r2(result: Mapping[str, Any], language: str) -> dict[str, Any]:
    status = result["lime_status"]
    if status == "CERTIFIED":
        return {
            "availability": "CERTIFIED",
            "status_text": message("lime_certified", language),
            "weights_exposed": False,
        }
    if status == "WITHHELD_QUALITY_NOT_MET":
        return {
            "availability": "WITHHELD_QUALITY_NOT_MET",
            "status_text": message("lime_withheld", language),
            "weights_exposed": False,
        }
    _fail("invalid_lime_status")


def _assert_no_patient_forbidden_content(document: Mapping[str, Any]) -> None:
    def walk(value: Any) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                if str(key) in _FORBIDDEN_KEYS:
                    _fail(f"patient_b_prohibited_key:{key}")
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(document)
    encoded = json.dumps(document, ensure_ascii=False, sort_keys=True).lower()
    for token in _FORBIDDEN_TOKENS:
        if token in encoded:
            _fail(f"patient_b_prohibited_content:{token}")


def validate_patient_b_presentation(value: Any) -> dict[str, Any]:
    """Validate the safe shape of an already-rendered future-B document.

    This is a narrow output guard for callers/tests; it is not an activation
    function and does not accept an input result or authorization label.
    """
    document = _mapping(value, "malformed_patient_b_output")
    required = {
        "schema_version", "language", "direction", "knowledge_base_version",
        "message_catalog_version", "role", "presentation_status",
        "patient_display_state", "semantic_parity", "attribution_semantics",
        "research_score", "overall_explanation", "feature_cards", "limitations",
        "lime", "provenance", "source", "doctor_review", "notices",
    }
    if set(document) != required:
        _fail("malformed_patient_b_output")
    if document["schema_version"] != PATIENT_B_SCHEMA_VERSION:
        _fail("patient_b_schema_version_mismatch")
    if document["knowledge_base_version"] != KNOWLEDGE_BASE_VERSION or document["message_catalog_version"] != MESSAGE_CATALOG_VERSION:
        _fail("patient_b_catalog_version_mismatch")
    if document["language"] not in LANGUAGES or document["direction"] != DIRECTION_BY_LANGUAGE[document["language"]]:
        _fail("patient_b_language_mismatch")
    if document["role"] != "patient":
        _fail("patient_b_role_mismatch")
    if document["presentation_status"] != PATIENT_B_PRESENTATION_STATUS:
        _fail("patient_b_status_mismatch")
    if document["patient_display_state"] != PATIENT_B_DISPLAY_STATE:
        _fail("patient_b_state_mismatch")
    cards = document["feature_cards"]
    if not isinstance(cards, list) or [card.get("feature_id") for card in cards] != list(FEATURE_ORDER):
        _fail("patient_b_feature_order_mismatch")
    score = _mapping(document["research_score"], "malformed_patient_b_score")
    if not isinstance(score.get("value"), (int, float)) or isinstance(score.get("value"), bool) or not 0.0 <= float(score["value"]) <= 1.0:
        _fail("patient_b_score_out_of_scale")
    if score.get("interpretation") != SCORE_INTERPRETATION:
        _fail("patient_b_score_interpretation_mismatch")
    if _mapping(score.get("scale"), "malformed_patient_b_score").get("name") != "zero_to_one_research_score":
        _fail("patient_b_score_scale_mismatch")
    if not isinstance(document["limitations"], list) or not document["limitations"]:
        _fail("patient_b_limitations_missing")
    for card in cards:
        contribution = _mapping(card.get("model_contribution"), "malformed_patient_b_contribution")
        share = contribution.get("relative_magnitude")
        explicit_share = contribution.get("relative_absolute_attribution_share")
        if not isinstance(share, (int, float)) or not isinstance(explicit_share, (int, float)) or float(share) != float(explicit_share):
            _fail("patient_b_relative_share_mismatch")
    provenance = _mapping(document["provenance"], "malformed_patient_b_provenance")
    if provenance.get("evidence_class") != GENUINE_EDUCATIONAL_INFERENCE or provenance.get("upstream_verified") is not True:
        _fail("patient_b_provenance_mismatch")
    if provenance.get("clinical_use_status") != "UNSUPPORTED_AND_UNAUTHORIZED":
        _fail("patient_b_clinical_use_status_mismatch")
    _assert_no_patient_forbidden_content(document)
    return json.loads(json.dumps(document, ensure_ascii=False))


def build_patient_b_presentation(
    value: Any,
    *,
    authorization: PatientBAuthorization | None = None,
    language: str = "en",
    provenance: EvidenceDescriptor | None = None,
) -> dict[str, Any]:
    """Render future Patient B after Arena 2's trusted exact-binding assertion.

    The normal patient function remains :func:`build_patient_presentation` and
    is not dispatched here. This function accepts no role selector and no
    authorization boolean. It only transforms the already persisted result;
    changing ``language`` never reruns inference.
    """
    if language not in LANGUAGES:
        _fail("unsupported_language")
    source = _validate_source(value)
    result = source["result"]
    if result is None or source["assessment"]["status"] not in RESULT_READY_STATUSES:
        _fail("patient_b_result_unavailable")
    evidence = _require_d4_evidence(
        provenance,
        snapshot=source["snapshot"],
        assessment=source["assessment"],
        result=result,
    )
    _assert_trusted_capability(
        authorization,
        assessment_id=source["assessment"]["assessment_id"],
        snapshot_id=source["snapshot"]["snapshot_id"],
        result_id=result["result_id"],
    )

    cards = _feature_cards_r2(source["snapshot"], result, language)
    document: dict[str, Any] = {
        "schema_version": PATIENT_B_SCHEMA_VERSION,
        "language": language,
        "direction": DIRECTION_BY_LANGUAGE[language],
        "knowledge_base_version": KNOWLEDGE_BASE_VERSION,
        "message_catalog_version": MESSAGE_CATALOG_VERSION,
        "role": "patient",
        "presentation_status": PATIENT_B_PRESENTATION_STATUS,
        "patient_display_state": PATIENT_B_DISPLAY_STATE,
        "semantic_parity": {
            "catalog_version": MESSAGE_CATALOG_VERSION,
            "feature_order": list(FEATURE_ORDER),
            "numeric_values_are_locale_invariant": True,
            "attribution_directions_are_locale_invariant": True,
            "direction_vocabulary": ["positive", "negative", "neutral"],
            "parity_status": "ENGLISH_EGYPTIAN_ARABIC_SEMANTIC_PARITY_REQUIRED",
        },
        "attribution_semantics": {
            "reference_background": REFERENCE_BACKGROUND,
            "direction_boundary": ATTRIBUTION_BOUNDARY,
            "share_definition": RELATIVE_MAGNITUDE_DEFINITION,
            "text": message("patient_b_reference_background", language),
        },
        "research_score": {
            "value": result["calibrated_research_score"],
            "scale": {
                "name": "zero_to_one_research_score",
                "minimum": 0,
                "maximum": 1,
            },
            "interpretation": SCORE_INTERPRETATION,
            "accessible_explanation": message(
                "patient_b_score_explanation",
                language,
                value=_format_number(result["calibrated_research_score"]),
            ),
        },
        "overall_explanation": _overall_r2(cards, language),
        "feature_cards": cards,
        "limitations": messages("patient_b_limitations", language),
        "lime": _lime_r2(result, language),
        "provenance": {
            "evidence_class": evidence.classification,
            "upstream_verified": True,
            "synthetic_inputs": True,
            "input_source": source["snapshot"]["source_kind"],
            "ocr_is_not_clinician_verified": source["snapshot"]["source_kind"] == "synthetic_demo_ocr_confirmed",
            "clinical_use_status": "UNSUPPORTED_AND_UNAUTHORIZED",
            "text": message("patient_b_evidence", language),
        },
        "source": _source_projection(source["snapshot"], language),
        "doctor_review": _review_projection(source["assessment"], language),
        "notices": [message("patient_b_ready_notice", language), message("content_review", language)],
    }
    return validate_patient_b_presentation(document)


__all__ = [
    "ATTRIBUTION_BOUNDARY",
    "PATIENT_B_DISPLAY_STATE",
    "PATIENT_B_PRESENTATION_STATUS",
    "PATIENT_B_SCHEMA_VERSION",
    "PatientBAuthorization",
    "build_patient_b_presentation",
    "validate_patient_b_presentation",
]
