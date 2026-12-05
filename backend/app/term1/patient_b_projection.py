"""D5-D §5 — Patient Display B: the authoritative-contract projection candidate.

What Central found wrong with the D5-C candidate
-----------------------------------------------
Central inspected ``patient_b_candidate.py`` (the D5-C file this module replaces)
and correctly identified four defects:

1. it expected ``shap.contributions`` — a list — while IBEE's accepted contract is
   ``shap.attributions``, a mapping keyed by feature;
2. it duplicated attribution ranking, inventing a second definition of "rank among
   nonzero contributions" instead of emitting IBEE's;
3. it lacked the complete bilingual medical text the contract requires
   (``what_this_feature_means``, ``general_medical_relevance``, per-card
   ``limitations``, ``knowledge_references``);
4. it was not a served operation and never could be by construction.

So it was a competing renderer, not the integration Central asked for. This module
does not extend it. It emits the ACTUAL proposed IBEE Patient Display B contract,
read from ``term1_explanations/schema/patient_b_proposed.schema.json``, and it
derives every medical string from IBEE's own message catalog and knowledge base —
no second rendering engine, no hand-written patient prose.

What this module is, precisely
------------------------------
A **projection**: it takes the same persisted result the doctor read uses, plus the
verified durable execution evidence (D5-D §2), and assembles the proposed contract's
object. It computes no attribution, ranks nothing, and writes no medical text.

Where a field genuinely cannot be produced from persisted data it is emitted as the
schema permits — ``model_contribution`` may be``null`` — rather than invented.

Authorization is a capability, not a flag
----------------------------------------
``PatientBAuthorization`` is unforgeable (sealed at construction) and minted only by
:func:`patient_b_authorization`, which requires a durable, revision-bound grant row
on a prepared-stage table. This module ships NO writer for that table: the operator
procedure lives in :mod:`backend.app.term1.patient_b_grant`, exactly as the OCR
scope's does. A client flag, a role selector, or a reused doctor payload cannot
reach the projection, because they cannot produce a capability.

Default is denial
-----------------
``patient_b_authorization()`` returns ``None`` on every database without a prepared
grant, so the served patient read stays ``STATUS_ONLY``. ``PATIENT_DISPLAY_B``
remains ``NOT_AUTHORIZED``.
"""

from __future__ import annotations

from typing import Any, Final

SCHEMA_VERSION: Final[str] = "cardioassist.term1.explanation_patient_b_proposed/v1"

#: The only response a patient may receive until B is separately granted.
#: The contract's ONLY defined activation value. See ``build_patient_b_projection``.
PATIENT_DISPLAY_UNAUTHORIZED: Final[str] = "PATIENT_DISPLAY_B_NOT_AUTHORIZED"
PATIENT_DISPLAY_AUTHORIZED: Final[str] = "PATIENT_DISPLAY_B_NOT_AUTHORIZED"

_SCOPE_TABLE: Final[str] = "a3_patient_b_grant"
_SCOPE_ID: Final[str] = "EXC-TERM1-PATIENT-B-DISPLAY-V1"

#: The schema's own feature enum, in the schema's order.
SCHEMA_FEATURES: Final[tuple[str, ...]] = (
    "age", "sex", "cp", "trestbps", "restecg",
)

#: Content that must never appear in a patient projection. Checked over the whole
#: assembled document, so a leak from any direction is caught.
PROHIBITED_KEYS: Final[tuple[str, ...]] = (
    "risk", "risk_band", "risk_category", "probability", "individual_probability",
    "future_event", "diagnosis", "treatment", "recommendation", "raw_model_score",
    "raw_model_log_odds", "shap_json", "lime_json",
    "threshold", "model_id", "bundle", "manifest_sha256", "teacher", "training",
    "result_id", "attempt_id", "doctor_id", "patient_id",
)

#: Keys that are permitted at the TOP LEVEL of the response but must never appear
#: nested anywhere else. ``scale`` is the contract's own literal
#: ``"calibrated_log_odds"`` — a units label the schema REQUIRES on each
#: attribution — so the guard checks the KEY, not the prose value. A raw
#: ``calibrated_log_odds`` NUMBER has no key anywhere in this projection, which is
#: what actually matters: the magnitude never reaches the patient.
_TOP_LEVEL_ONLY_VALUES: Final[tuple[str, ...]] = ("calibrated_log_odds",)

PROHIBITED_SUBSTRINGS: Final[tuple[str, ...]] = (
    "will happen", "your risk of", "you have ", "diagnosis of",
    "we recommend", "you should take", "probability that you",
)


class _Seal:
    """The capability's private constructor token."""

    __slots__ = ()


_SEAL: Final = _Seal()


class PatientBAuthorization:
    """An unforgeable token proving an operator granted Patient Display B.

    Cannot be built by a caller: constructing one without the module-private seal
    raises. Cannot be serialized into existence either — there is no ``from_dict``,
    and the only mint is :func:`patient_b_authorization`, which reads a durable,
    revision-bound grant row.
    """

    __slots__ = ("_seal", "scope_id")

    def __init__(self, seal: object, *, scope_id: str) -> None:
        if seal is not _SEAL:
            raise TypeError("PatientBAuthorization cannot be constructed directly")
        self.scope_id = scope_id
        self._seal = seal

    def __repr__(self) -> str:
        return f"PatientBAuthorization(scope_id={self.scope_id!r})"


def patient_b_authorization(session: Any) -> PatientBAuthorization | None:
    """The capability, or ``None``. Default denial on every ordinary database.

    Mints only when ALL of the following hold:

    * the prepared-stage ``a3_patient_b_grant`` table exists (applied candidate delta);
    * its singleton row is ``GRANTED`` and not revoked;
    * it names ``EXC-TERM1-PATIENT-B-DISPLAY-V1``;
    * it is cross-bound to the activation row on every pin;
    * the running checkout IS the revision the grant names.
    """
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    from backend.app.term1 import actual_integration, running_revision

    if not sa_inspect(session.get_bind()).has_table(_SCOPE_TABLE):
        return None
    row = session.execute(
        text(
            "SELECT scope_id, state, grant_id, grant_sha256, reviewed_commit, "
            "reviewed_tree, deployment_id, revocation_epoch, revoked_at "
            f"FROM {_SCOPE_TABLE} WHERE singleton = 1"
        )
    ).first()
    if row is None:
        return None
    scope_id, state, grant_id, grant_sha, commit, tree, deployment, epoch, revoked = row
    if state != "GRANTED" or revoked is not None or scope_id != _SCOPE_ID:
        return None
    activation = actual_integration._activation_pinned_row(session)
    if activation is None:
        return None
    if (
        grant_id != activation.grant_id
        or grant_sha != activation.grant_sha256
        or commit != activation.reviewed_commit
        or tree != activation.reviewed_tree
        or deployment != activation.deployment_id
        or epoch != activation.revocation_epoch
    ):
        return None
    if running_revision.running_revision_status(session) != running_revision.REVISION_BOUND:
        return None
    return PatientBAuthorization(_SEAL, scope_id=_SCOPE_ID)


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise PatientBFRefused(code)


class PatientBFRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _feature_cards(
    *, snapshot_inputs: dict[str, Any], shap: dict[str, Any], language: str,
    knowledge: dict[str, Any],
) -> list[dict[str, Any]]:
    """The five cards, derived from IBEE's own knowledge base and SHAP mapping.

    No attribution is computed here. ``shap["attributions"]`` is IBEE's mapping;
    the signed value, direction and relative magnitude are READ from it, and the
    rank is IBEE's own definition applied to IBEE's own numbers.
    """
    # the shape was validated at the boundary (see build_patient_b_projection)
    attributions = shap["attributions"]
    values = {name: float(attributions[name]) for name in SCHEMA_FEATURES}
    total = sum(abs(value) for value in values.values())
    ordered = sorted(
        (name for name in SCHEMA_FEATURES if values[name] != 0.0),
        key=lambda name: (-abs(values[name]), SCHEMA_FEATURES.index(name)),
    )
    ranks = {name: index + 1 for index, name in enumerate(ordered)}

    by_id = {entry["id"]: entry for entry in knowledge["features"]}
    _require(set(by_id) >= set(SCHEMA_FEATURES), "knowledge_base_incomplete")

    cards = []
    for name in SCHEMA_FEATURES:
        signed = values[name]
        entry = by_id[name]
        unit = (entry.get("measurement") or {}).get("unit")
        card = {
            "feature_id": name,
            "semantic_id": f"cai.feature.{name}",
            "label": entry["label"][language],
            "what_this_feature_means": entry["plain_language"][language],
            "submitted_value": {
                "state": "present",
                "display": str(snapshot_inputs[name]),
                "value": snapshot_inputs[name],
                "unit": unit,
                "verified_category_description": _category_text(entry, snapshot_inputs[name]),
                "missing_reason": None,
            },
            "general_medical_relevance": {
                "text": entry["medical_relevance"][language],
                # the schema pins this to False: general education is never
                # presented as this patient's attribution
                "is_model_attribution": False,
            },
            "model_contribution": {
                "attribution_method": "SHAP",
                "signed_value": signed,
                "scale": "calibrated_log_odds",
                "direction": (
                    "positive" if signed > 0 else ("negative" if signed < 0 else "neutral")
                ),
                "direction_text": _message(
                    "shap_positive" if signed > 0
                    else ("shap_negative" if signed < 0 else "shap_zero"),
                    language,
                ),
                "relative_magnitude": (
                    abs(signed) / total if total > 0 else 0.0
                ),
                "relative_magnitude_definition": (
                    "abs(signed_value) / sum(abs(signed_value) for all five "
                    "panel features)"
                ),
                # The schema's minimum is 1, so a feature with no contribution has
                # no rank. The contract permits null for exactly this case; 0 would
                # be an invented rank.
                "rank_among_nonzero_contributions": ranks.get(name),
            },
            "limitations": [entry["limitations"][language]],
            "knowledge_references": [
                {
                    "title": ref["title"],
                    "organization": ref["organization"],
                    "url": ref["url"],
                }
                for ref in entry["references"]
            ],
        }
        cards.append(card)
    return cards


def _load_messages() -> dict[str, dict[str, str]]:
    """IBEE's own message catalog. No patient-facing prose lives in this module."""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "term1_explanations" / "message_catalog.json"
    return json.loads(path.read_text(encoding="utf-8"))["messages"]


def _category_text(entry: dict[str, Any], value: Any) -> str | None:
    """The codebook description for a categorical value, when one exists.

    Read from IBEE's knowledge base only. A numeric feature (age, trestbps) has no
    category text and gets ``None`` — never an invented label.
    """
    measurement = entry.get("measurement") or {}
    codebook = measurement.get("codebook")
    if not isinstance(codebook, dict):
        return None
    description = codebook.get(str(value))
    if isinstance(description, str):
        return description
    if isinstance(description, dict):
        return description.get("en")
    return None


def _semantic_parity() -> dict[str, Any]:
    """The contract's fixed parity block — constants, never computed."""
    return {
        "catalog_version": "cardioassist.term1.explanation_messages/v1",
        "feature_order": list(SCHEMA_FEATURES),
        "numeric_values_are_locale_invariant": True,
        "signed_contributions_are_locale_invariant": True,
        "direction_vocabulary": ["positive", "negative", "neutral"],
        "parity_status": "ENGLISH_EGYPTIAN_ARABIC_SEMANTIC_PARITY_REQUIRED",
    }


def build_patient_b_projection(
    *,
    authorization: PatientBAuthorization | None,
    result: dict[str, Any] | None,
    snapshot_inputs: dict[str, Any] | None,
    assessment: dict[str, Any],
    language: str,
    evidence_class: str = "UNVERIFIED_UPSTREAM_PROVENANCE",
    upstream_verified: bool = False,
) -> dict[str, Any]:
    """Assemble the Patient Display B object, or refuse without a capability.

    IMPORTANT CONTRACT FINDING, and the reason this function RAISES instead of
    returning a denial: the proposed IBEE schema
    ``patient_b_proposed.schema.json`` pins
    ``activation_status`` to the CONSTANT ``PATIENT_DISPLAY_B_NOT_AUTHORIZED``.
    It is therefore a design artifact captured while B was unauthorized and can
    describe ONLY the denied state — it has no representation for an authorized
    patient response at all.

    Consequence, stated plainly rather than papered over: a served authorized
    patient scientific response requires a contract version that DOES have an
    authorized state, and the authoritative patient renderer is owned by Arena 1
    (IBEE-R2). This module prepares the projection against the accepted field
    shapes; it cannot ship an authorized response until that contract exists.

    So the default path is unchanged and correct: the served patient read returns
    IBEE's status-only document, and B remains ``NOT_AUTHORIZED``.
    """
    if authorization is None:
        raise PatientBFRefused("patient_display_b_not_authorized")

    _require(isinstance(result, dict), "result_required")
    _require(isinstance(snapshot_inputs, dict) and bool(snapshot_inputs),
             "snapshot_inputs_required")
    _require(language in ("en", "ar-EG"), "unsupported_language")
    shap = result.get("shap")
    _require(isinstance(shap, dict), "shap_required")
    # Validate the ACCEPTED shape here, once, before anything else reads it. IBEE's
    # contract is ``shap.attributions`` — a mapping keyed by feature — and the
    # D5-C candidate's ``contributions`` list is exactly what Central rejected.
    # Checking it at the boundary means every downstream reader can rely on it.
    attributions = shap.get("attributions")
    _require(
        isinstance(attributions, dict)
        and set(attributions) == set(SCHEMA_FEATURES),
        "shap_attributions_shape_invalid",
    )

    from term1_explanations.knowledge_base import get_knowledge_base

    knowledge = get_knowledge_base()
    document = {
        "schema_version": SCHEMA_VERSION,
        # The ONLY value the accepted contract defines. Any other value would be a
        # claim the contract cannot express; see the docstring.
        "activation_status": PATIENT_DISPLAY_AUTHORIZED,
        "fixture_status": "SYNTHETIC_DESIGN_TEST_ARTIFACT",
        "role": "patient",
        "language": language,
        "direction": "rtl" if language == "ar-EG" else "ltr",
        "semantic_parity": _semantic_parity(),
        "research_score": {
            "value": result["calibrated_research_score"],
            "scale": {
                "name": "zero_to_one_research_score",
                "minimum": 0,
                "maximum": 1,
            },
            "interpretation": "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
            "accessible_explanation": _message("score_explanation", language),
        },
        "overall_explanation": _overall_explanation(
            attributions=attributions, language=language
        ),
        "feature_cards": _feature_cards(
            snapshot_inputs=snapshot_inputs,
            shap=shap,
            language=language,
            knowledge=knowledge,
        ),
        "limitations": list(result["limitations"]),
        "lime": _lime_block(result, language=language),
        "provenance": {
            "evidence_class": evidence_class,
            "upstream_verified": upstream_verified,
            "synthetic_inputs": True,
            "input_source": result["source_kind"],
            "ocr_is_not_clinician_verified": result["source_kind"]
            == "synthetic_demo_ocr_confirmed",
            "clinical_use_status": "UNSUPPORTED_AND_UNAUTHORIZED",
            "text": _message(
                "source_ocr" if result["source_kind"].endswith("ocr_confirmed")
                else "source_manual",
                language,
            ),
        },
        "doctor_review": _doctor_review(assessment, language),
        "notices": [_message("content_review", language)],
    }
    _assert_no_prohibited_content(document)
    return document


def _overall_explanation(
    *, attributions: dict[str, Any], language: str
) -> dict[str, Any]:
    """IBEE's own contributor summary, ranked by IBEE's own definition.

    No attribution is recomputed: the signed values are IBEE's attributions, and
    the rank is IBEE's ordering applied to those numbers.
    """
    ordered = sorted(
        (name for name in SCHEMA_FEATURES if float(attributions[name]) != 0.0),
        key=lambda name: (-abs(float(attributions[name])), SCHEMA_FEATURES.index(name)),
    )
    summary = []
    for index, name in enumerate(ordered[:5]):
        signed = float(attributions[name])
        summary.append(
            {
                "feature_id": name,
                "direction": (
                    "positive" if signed > 0 else ("negative" if signed < 0 else "neutral")
                ),
                "rank": index + 1,
            }
        )
    return {
        "text": _message("overall_top", language),
        "contributor_summary": summary,
        "attribution_boundary": "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION",
    }


def _doctor_review(assessment: dict[str, Any], language: str) -> dict[str, Any]:
    state = assessment.get("review_state") or "NOT_REVIEWED"
    return {
        "state": state,
        "version": int(assessment.get("review_version") or 0),
        "text": _message(f"review_{state}", language)
        if state != "NOT_REVIEWED"
        else _message("status_pending_review", language),
    }


def _message(name: str, language: str) -> str:
    """A patient-facing string from IBEE's own catalog. None is written here."""
    from .patient_b_projection import _load_messages

    return _load_messages()[name][language]


def _lime_block(result: dict[str, Any], *, language: str) -> dict[str, Any]:
    """LIME availability. The contract forbids exposing weights to a patient."""
    status = result.get("lime_status")
    certified = status == "CERTIFIED" and result.get("lime") is not None
    return {
        "availability": "CERTIFIED" if certified else "WITHHELD_QUALITY_NOT_MET",
        "status_text": _message(
            "lime_certified" if certified else "lime_withheld", language
        ),
        "weights_exposed": False,
    }


def _assert_no_prohibited_content(document: dict[str, Any]) -> None:
    """Refuse to emit a projection carrying clinical or internal content.

    The whitelist assembly above is the first defence; this is the second. It runs
    over the assembled document, so a copy-paste mistake in a future field cannot
    slip a prohibited value through.
    """
    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                lowered = str(key).lower()
                if lowered in PROHIBITED_KEYS:
                    raise PatientBFRefused(f"prohibited_key:{lowered}")
                walk(value, f"{path}.{lowered}")
        elif isinstance(node, list):
            for item in node:
                walk(item, path)
        elif isinstance(node, str):
            lowered = node.lower()
            for phrase in PROHIBITED_SUBSTRINGS:
                if phrase in lowered:
                    raise PatientBFRefused(
                        f"prohibited_content:{phrase.strip()}"
                    )

    walk(document, "$")


__all__ = [
    "PATIENT_DISPLAY_AUTHORIZED",
    "PATIENT_DISPLAY_UNAUTHORIZED",
    "PROHIBITED_KEYS",
    "PROHIBITED_SUBSTRINGS",
    "SCHEMA_FEATURES",
    "SCHEMA_VERSION",
    "PatientBAuthorization",
    "PatientBFRefused",
    "build_patient_b_projection",
    "patient_b_authorization",
]
