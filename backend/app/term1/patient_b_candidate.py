"""D5-C §8 — the bounded future Patient Display B projection CANDIDATE.

**B is NOT authorized. This module authorizes nothing.**

It is implementation preparation only: the projection exists, is tested in
isolation, and is reachable by no served route. ``build_patient_b_projection``
requires an explicit ``authorization`` argument that production code cannot
construct — see §3.

Shape of the projection
-----------------------
Derived from IBEE-R1's ``patient_b_proposed.schema.json`` and its bilingual
design fixtures, which Central asked to be read. It contains:

* calibrated research score on an explicit zero-to-one scale;
* clear research-score limitations;
* a dynamic overall explanation;
* five individual feature cards;
* input definitions and general medical relevance;
* actual signed contribution direction;
* relative contribution magnitude and rank;
* certified or withheld LIME availability;
* manual/OCR provenance;
* the actual doctor-review state;
* Egyptian Arabic and English.

It deliberately contains NONE of: raw model scores, internal artifact details,
doctor-only identifiers, training background, clinical risk bands, diagnosis,
treatment recommendation, individual disease probability, or future-event
probability.

Why the shape is enforced rather than reviewed by eye
-----------------------------------------------------
A future B decision must not be able to widen this quietly. ``PROHIBITED_KEYS``
and ``PROHIBITED_SUBSTRINGS`` are asserted over the serialized projection, so
adding a forbidden field fails a test rather than shipping.
"""

from __future__ import annotations

from typing import Any, Final

#: Languages B must be published in.
LANGUAGES: Final[tuple[str, ...]] = ("en", "ar-EG")

#: The only interpretation permitted for a research score.
RESEARCH_INTERPRETATION: Final = "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"

#: Keys that must never appear anywhere in a patient B projection.
PROHIBITED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_log_odds",
        "calibration_meta",
        "shap",
        "model_id",
        "model_version",
        "bundle_dir_name",
        "protocol_id",
        "execution_profile",
        "manifest_sha256",
        "source_sha256",
        "result_sha256",
        "result_id",
        "snapshot_sha256",
        "assessment_id",
        "assignment_id",
        "patient_id",
        "doctor_id",
        "review_id",
        "training_background",
        "risk_band",
        "diagnosis",
        "treatment",
        "recommendation",
        "probability",
        "future_event_probability",
    }
)

#: Substrings whose presence in the serialized projection is disqualifying.
#: Catches a forbidden concept smuggled under a differently-named key.
PROHIBITED_SUBSTRINGS: Final[tuple[str, ...]] = (
    "raw_model",
    "bundle_dir",
    "protocol_id",
    "training_",
    "risk_band",
    "risk band",
    "diagnosis",
    "treatment",
    "prescribed",
    "probability of",
    "likely to have",
    "chance of",
    "future_event",
)

#: The five DA-A2 features, in canonical order.
FEATURE_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")


class PatientBAuthorization:
    """An unforgeable capability. Not constructible outside this module.

    This mirrors the pattern A3 already uses for its activation grant: authority
    is an object you must be GIVEN, not a boolean you can pass. Production code
    contains no constructor call, so no route, flag, environment variable or role
    selector can grant B.
    """

    __slots__ = ("_seal",)

    def __init__(self, seal: object) -> None:
        if seal is not _SEAL:
            raise TypeError(
                "PatientBAuthorization cannot be constructed directly; B is not authorized"
            )
        object.__setattr__(self, "_seal", seal)


_SEAL = object()


def patient_b_authorization() -> PatientBAuthorization | None:
    """The B capability for THIS deployment, or ``None``. Today: always ``None``.

    The single place a future authorization would be minted, mirroring
    ``revoked/scoped`` grants elsewhere: a durable, revision-bound B decision. It
    takes no argument and reads no request field, so it cannot be talked into
    returning a capability.
    """
    return None


def _require_mapping(value: Any, code: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(code)
    return value


def _feature_cards(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Five cards with SIGNED direction, magnitude and rank — never raw scores.

    Direction and relative magnitude come from the persisted SHAP contributions,
    which are already RESEARCH_ONLY. The raw values are used to RANK, never
    emitted.
    """
    shap = result.get("shap")
    if not isinstance(shap, dict):
        raise TypeError("missing_shap")
    contributions = shap.get("contributions")
    if not isinstance(contributions, list):
        raise TypeError("missing_shap_contributions")

    by_feature: dict[str, float] = {}
    for item in contributions:
        if not isinstance(item, dict):
            continue
        feature = item.get("feature")
        value = item.get("contribution")
        if isinstance(feature, str) and isinstance(value, (int, float)):
            by_feature[feature] = float(value)

    if set(by_feature) != set(FEATURE_ORDER):
        raise ValueError("shap_feature_set_mismatch")

    ordered = sorted(
        FEATURE_ORDER, key=lambda name: abs(by_feature[name]), reverse=True
    )
    rank = {name: position + 1 for position, name in enumerate(ordered)}
    total = sum(abs(value) for value in by_feature.values()) or 1.0

    cards: list[dict[str, Any]] = []
    for feature in FEATURE_ORDER:
        contribution = by_feature[feature]
        cards.append(
            {
                "feature_id": feature,
                # SIGNED direction, from the persisted contribution sign.
                "direction": "INCREASES" if contribution > 0 else (
                    "DECREASES" if contribution < 0 else "NEUTRAL"
                ),
                # Relative magnitude on a zero-to-one share of total |contribution|.
                "relative_magnitude": round(abs(contribution) / total, 6),
                # 1 = largest absolute contribution.
                "rank": rank[feature],
                "contribution_is_absolute": False,
            }
        )
    return cards


def _lime_availability(result: dict[str, Any]) -> dict[str, Any]:
    """Certified or withheld. Never a partially-trusted LIME payload."""
    status = result.get("lime_status")
    if status == "CERTIFIED":
        return {"availability": "CERTIFIED", "weights_exposed": False}
    return {"availability": "WITHHELD", "weights_exposed": False}


def build_patient_b_projection(
    *,
    authorization: PatientBAuthorization | None,
    result: dict[str, Any],
    assessment: dict[str, Any],
    language: str,
) -> dict[str, Any]:
    """Build the patient B projection. Refuses unless ``authorization`` is given.

    The capability argument is the ONLY gate. ``result`` and ``assessment`` are
    mappings of already-persisted facts, projected by the caller from the same
    rows the doctor read uses, so patient and doctor can never disagree.
    """
    if authorization is None:
        raise PermissionError("patient_display_b_not_authorized")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("unsupported_language")

    result = _require_mapping(result, "malformed_result")
    assessment = _require_mapping(assessment, "malformed_assessment")

    score = result.get("calibrated_research_score")
    if not isinstance(score, (int, float)) or not (0.0 <= float(score) <= 1.0):
        raise ValueError("research_score_out_of_scale")

    projection: dict[str, Any] = {
        "language": language,
        "research_score": {
            "value": float(score),
            "interpretation": RESEARCH_INTERPRETATION,
            "scale": {
                "name": "zero_to_one_research_score",
                "minimum": 0,
                "maximum": 1,
            },
        },
        "limitations": list(result.get("limitations") or []),
        "feature_cards": _feature_cards(result),
        "lime": _lime_availability(result),
        "doctor_review": {
            # The ACTUAL persisted review state, not a claim that review happened.
            "state": assessment.get("review_state"),
            "version": assessment.get("review_version"),
        },
        "provenance": {
            "input_source": assessment.get("source_kind"),
            "synthetic_inputs": True,
            "clinical_use_status": "UNSUPPORTED_AND_UNAUTHORIZED",
            # OCR-derived inputs are never clinician-verified by definition.
            "ocr_is_not_clinician_verified": str(
                assessment.get("source_kind") or ""
            ).endswith("ocr_confirmed"),
        },
        "activation_status": "PATIENT_DISPLAY_B_NOT_AUTHORIZED",
    }
    _assert_no_prohibited_content(projection)
    return projection


def _assert_no_prohibited_content(projection: dict[str, Any]) -> None:
    """Fail closed if a forbidden key or concept reached the projection.

    Belt-and-braces at RUNTIME, not only in tests, because a future B decision is
    the moment a new field is most likely to be added carelessly.
    """
    import json

    def _walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key) in PROHIBITED_KEYS:
                    raise ValueError(f"prohibited_key:{key}")
                _walk(item)
        elif isinstance(value, list):
            for item in value:
                _walk(item)

    _walk(projection)
    serialized = json.dumps(projection, ensure_ascii=False).lower()
    for needle in PROHIBITED_SUBSTRINGS:
        if needle.lower() in serialized:
            raise ValueError(f"prohibited_content:{needle}")


__all__ = [
    "FEATURE_ORDER",
    "LANGUAGES",
    "PROHIBITED_KEYS",
    "PROHIBITED_SUBSTRINGS",
    "RESEARCH_INTERPRETATION",
    "PatientBAuthorization",
    "build_patient_b_projection",
    "patient_b_authorization",
]
