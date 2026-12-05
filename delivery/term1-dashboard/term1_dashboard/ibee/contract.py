"""Presentation-contract validation and the patient display boundary.

Two independent mechanisms, both dependency-free:

1. :func:`validate_presentation` -- a small JSON-Schema *subset* validator that
   covers exactly the keywords the pinned ``presentation.schema.json`` uses
   (``type``, ``required``, ``properties``, ``additionalProperties``,
   ``enum``, ``const``, ``pattern``, ``minimum``, ``maximum``, ``minItems``,
   ``maxItems``, ``items``, ``anyOf``, ``allOf``/``if``/``then``, ``$ref``,
   ``not``). Using a subset instead of pulling in ``jsonschema`` keeps the
   dashboard dependency-light, and
   ``tests/term1_dashboard/test_contract.py`` cross-checks it against the real
   ``jsonschema`` implementation whenever that library is installed.

2. :func:`assert_patient_safe` / :func:`assert_doctor_payload` -- the runtime
   guards the renderers must pass before drawing anything. They are the
   enforcement of ``PATIENT_DISPLAY_UNAUTHORIZED`` and of the "no doctor-only
   leakage" rule, and they are tested directly.

Neither function recomputes a scientific value; they only *reject* payloads.
"""
from __future__ import annotations

import re
from typing import Any, Final

from . import fixtures

PATIENT_STATE: Final[str] = fixtures.PATIENT_STATE
PATIENT_DISPLAY: Final[str] = fixtures.PATIENT_DISPLAY

#: Keys that must never reach the patient-role renderer.
DOCTOR_ONLY_TOP_LEVEL: Final[tuple[str, ...]] = ("scientific", "overall_explanation", "result_binding")

#: Strings that must never appear in a rendered patient-role screen.
DOCTOR_ONLY_TOKENS: Final[tuple[str, ...]] = (
    "shap_value",
    "absolute_shap_value",
    "relative_magnitude",
    "calibrated_log_odds",
    "calibrated_research_score",
    "raw_model_score",
    "raw_model_log_odds",
    "lime_weights",
    "model_identity",
    "bundle_dir_name",
    "fold_dispersion",
    "development_prevalence",
)


class ContractError(ValueError):
    """A payload does not satisfy the pinned presentation contract."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors[:5]) + (" …" if len(self.errors) > 5 else ""))


class BoundaryViolation(RuntimeError):
    """A payload would cross the patient display boundary."""


# ------------------------------------------------------------------ schema engine
_TYPE_MAP: Final[dict[str, tuple[type, ...]]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def _type_matches(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    expected = _TYPE_MAP[name]
    if name in {"object", "array", "string", "null"}:
        return isinstance(value, expected)
    return isinstance(value, expected)


def _resolve(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ContractError([f"unsupported $ref: {ref}"])
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _validate(value: Any, schema: dict[str, Any], root: dict[str, Any], path: str, errors: list[str]) -> None:
    if "$ref" in schema:
        _validate(value, _resolve(schema["$ref"], root), root, path, errors)
        return

    for combinator in ("allOf",):
        for sub in schema.get(combinator, []):
            _validate(value, sub, root, path, errors)

    if "anyOf" in schema:
        subs = schema["anyOf"]
        ok = False
        local: list[list[str]] = []
        for sub in subs:
            branch: list[str] = []
            _validate(value, sub, root, path, branch)
            local.append(branch)
            if not branch:
                ok = True
                break
        if not ok:
            errors.append(f"{path}: does not match anyOf ({len(subs)} branches)")

    if "not" in schema:
        probe: list[str] = []
        _validate(value, schema["not"], root, path, probe)
        if not probe:
            errors.append(f"{path}: matches a forbidden 'not' schema")

    if "if" in schema:
        probe = []
        _validate(value, schema["if"], root, path, probe)
        if not probe and "then" in schema:
            _validate(value, schema["then"], root, path, errors)

    if "type" in schema:
        declared = schema["type"]
        names = [declared] if isinstance(declared, str) else list(declared)
        if not any(_type_matches(value, name) for name in names):
            errors.append(f"{path}: expected type {names}, found {type(value).__name__}")
            return

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, found {value!r}")

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} is not one of {schema['enum']}")

    if isinstance(value, str):
        pattern = schema.get("pattern")
        if pattern is not None and re.search(pattern, value) is None:
            errors.append(f"{path}: {value!r} does not match pattern {pattern}")
        minimum = schema.get("minLength")
        if minimum is not None and len(value) < minimum:
            errors.append(f"{path}: shorter than minLength {minimum}")
        maximum = schema.get("maxLength")
        if maximum is not None and len(value) > maximum:
            errors.append(f"{path}: longer than maxLength {maximum}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                _validate(item, properties[key], root, f"{path}.{key}", errors)
            else:
                extra = schema.get("additionalProperties", True)
                if extra is False:
                    errors.append(f"{path}: unexpected key {key!r}")
                elif isinstance(extra, dict):
                    _validate(item, extra, root, f"{path}.{key}", errors)

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems {schema['maxItems']} (found {len(value)})")
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                _validate(item, items, root, f"{path}[{index}]", errors)


def validate_presentation(payload: Any, schema: dict[str, Any] | None = None) -> list[str]:
    """Return a list of contract violations (empty when the payload is valid)."""
    contract = schema if schema is not None else fixtures.presentation_schema()
    errors: list[str] = []
    _validate(payload, contract, contract, "$", errors)
    return errors


def require_valid_presentation(payload: Any) -> None:
    errors = validate_presentation(payload)
    if errors:
        raise ContractError(errors)


# ----------------------------------------------------------------- patient guards
def assert_patient_safe(payload: dict[str, Any]) -> None:
    """Fail closed unless ``payload`` is a contract-valid STATUS_ONLY patient projection.

    This is the single gate every patient-role renderer call goes through.
    """
    require_valid_presentation(payload)
    if payload.get("role") != "patient":
        raise BoundaryViolation(f"patient renderer received role={payload.get('role')!r}")
    if payload.get("presentation_status") != PATIENT_STATE:
        raise BoundaryViolation(
            f"patient renderer received presentation_status={payload.get('presentation_status')!r}"
        )
    if payload.get("patient_display_state") != PATIENT_DISPLAY:
        raise BoundaryViolation(
            f"patient renderer received patient_display_state={payload.get('patient_display_state')!r}"
        )
    if payload.get("feature_explanations"):
        raise BoundaryViolation("patient renderer received feature explanations")
    problems = evidence_problems(payload) + binding_problems(payload)
    if problems:
        raise BoundaryViolation("; ".join(problems))
    for key in DOCTOR_ONLY_TOP_LEVEL:
        if payload.get(key) is not None:
            raise BoundaryViolation(f"patient renderer received non-null {key!r}")


def find_doctor_only_tokens(text: str) -> tuple[str, ...]:
    """Doctor-only identifiers present in a rendered patient screen."""
    return tuple(token for token in DOCTOR_ONLY_TOKENS if token in text)


def assert_no_doctor_only_text(text: str) -> None:
    found = find_doctor_only_tokens(text)
    if found:
        raise BoundaryViolation(f"doctor-only identifiers leaked into a patient screen: {found}")


# -------------------------------------------------- doctor render-safety layer
# ------------------------------------------------------------- R1 additions
#: IBEE-R1 made ``status.evidence_classification`` mandatory: a presentation must
#: say whether its content is a repository fixture, a genuine educational
#: inference backed by a trusted D3 receipt, or unverified upstream material.
#: The dashboard never infers that classification; it only refuses to draw a
#: payload whose declared class it cannot label.
EVIDENCE_CLASSES: Final[tuple[str, ...]] = (
    "FABRICATED_FIXTURE",
    "GENUINE_EDUCATIONAL_INFERENCE",
    "UNVERIFIED_UPSTREAM_PROVENANCE",
)
EVIDENCE_BASIS: Final[dict[str, str]] = {
    "FABRICATED_FIXTURE": "repository_pinned_fabricated_presentation_fixture",
    "GENUINE_EDUCATIONAL_INFERENCE": "trusted_D3_execution_receipt_and_persisted_result_boundary",
    "UNVERIFIED_UPSTREAM_PROVENANCE": "no_trusted_upstream_provenance_supplied",
}


def evidence_classification(payload: dict[str, Any]) -> dict[str, Any]:
    """The payload's declared evidence classification, or a refusing ``None``.

    A missing or unknown classification is *not* defaulted to a benign value:
    the caller must render an explicit "unavailable" state instead.
    """
    status = payload.get("status")
    if not isinstance(status, dict):
        return {"class": None, "trusted_upstream": None, "basis": None}
    evidence = status.get("evidence_classification")
    if not isinstance(evidence, dict):
        return {"class": None, "trusted_upstream": None, "basis": None}
    return evidence


def evidence_problems(payload: dict[str, Any]) -> list[str]:
    """Render-safety violations in the declared evidence classification."""
    evidence = evidence_classification(payload)
    classification = evidence.get("class")
    if classification is None:
        return ["$.status.evidence_classification is absent (IBEE-R1 requires it)"]
    problems: list[str] = []
    if classification not in EVIDENCE_CLASSES:
        problems.append(f"$.status.evidence_classification.class {classification!r} is not a known class")
        return problems
    if evidence.get("basis") != EVIDENCE_BASIS[classification]:
        problems.append(
            f"$.status.evidence_classification.basis does not match class {classification}"
        )
    trusted = evidence.get("trusted_upstream")
    if classification == "GENUINE_EDUCATIONAL_INFERENCE" and trusted is not True:
        problems.append("$.status.evidence_classification claims a genuine inference without trusted upstream")
    if classification != "GENUINE_EDUCATIONAL_INFERENCE" and trusted is not False:
        problems.append(
            f"$.status.evidence_classification class {classification} must declare trusted_upstream=false"
        )
    return problems


def evidence_message_key(classification: str | None) -> str:
    """UI catalog key for an evidence class (never a scientific statement)."""
    return {
        "FABRICATED_FIXTURE": "evidence.class_fabricated",
        "GENUINE_EDUCATIONAL_INFERENCE": "evidence.class_genuine",
        "UNVERIFIED_UPSTREAM_PROVENANCE": "evidence.class_unverified",
    }.get(classification or "", "evidence.class_unknown")


#: R1 names the recorded categories, so the patient binding is now redacted to an
#: empty object instead of carrying the identifiers. The renderers must therefore
#: stop reading ``binding`` and treat any redacted projection as identifier-free.
PATIENT_BINDING_KEYS: Final[tuple[str, ...]] = ()


def binding_problems(payload: dict[str, Any]) -> list[str]:
    """A patient projection must not carry identifiers or digests (IBEE-R1 redaction)."""
    problems: list[str] = []
    binding = payload.get("binding")
    if not isinstance(binding, dict):
        return ["$.binding is not an object"]
    if payload.get("role") == "patient" and binding:
        problems.append("$.binding is not redacted: the patient projection must not carry identifiers")
    if payload.get("role") == "doctor":
        for key in ("assessment_id", "snapshot_id", "snapshot_sha256"):
            if not isinstance(binding.get(key), str):
                problems.append(f"$.binding.{key} is missing from the doctor projection")
    return problems


def status_lifecycle(payload: dict[str, Any]) -> dict[str, Any]:
    """The declared lifecycle slice of ``status`` (R1 ``assessment_status``/``inference_text``)."""
    status = payload.get("status") or {}
    return {
        "assessment_status": status.get("assessment_status"),
        "inference_text": status.get("inference_text"),
        "code": status.get("code"),
        "text": status.get("text"),
    }


#: The pinned contract deliberately leaves ``scientific`` opaque: in
#: ``presentation.schema.json`` it is only ``{"type": ["object", "null"]}``. That
#: is correct for the engine (which owns the scientific semantics) but it means a
#: renderer cannot rely on the schema alone to know that a payload is *drawable*.
#: This layer therefore states the invariants the dashboard depends on when it
#: draws a bar, a dial or a table. It never recomputes a value: every check is a
#: range, an identity or a presence test on what the payload already declares.
PANEL_ORDER: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")
DIRECTIONS: Final[tuple[str, ...]] = ("positive", "negative", "neutral")
LIME_AVAILABILITIES: Final[tuple[str, ...]] = ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET")


def scientific_invariants(payload: dict[str, Any]) -> list[str]:
    """Render-safety violations in the doctor projection's scientific section."""
    problems: list[str] = []
    scientific = payload.get("scientific")
    if scientific is None:
        return problems
    if not isinstance(scientific, dict):
        return ["$.scientific is not an object"]

    score = scientific.get("research_score") or {}
    value = score.get("value")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        problems.append("$.scientific.research_score.value is not numeric")
    elif not 0.0 <= float(value) <= 1.0:
        problems.append("$.scientific.research_score.value is outside the declared zero_to_one scale")
    if score.get("scale") != {"name": "zero_to_one", "minimum": 0, "maximum": 1}:
        problems.append("$.scientific.research_score.scale is not the pinned zero_to_one scale")
    if score.get("interpretation") != "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK":
        problems.append("$.scientific.research_score.interpretation is not the pinned research-only value")

    shap = scientific.get("shap") or {}
    if shap.get("scale") != "calibrated_log_odds":
        problems.append("$.scientific.shap.scale is not calibrated_log_odds")
    if (shap.get("visualization") or {}).get("definition") != RELATIVE_MAGNITUDE_DEFINITION:
        problems.append("$.scientific.shap.visualization.definition is not the pinned definition")
    attributions = shap.get("attributions")
    if not isinstance(attributions, list) or len(attributions) != 5:
        problems.append("$.scientific.shap.attributions does not have exactly five panel features")
    else:
        if [item.get("feature_id") for item in attributions] != list(PANEL_ORDER):
            problems.append("$.scientific.shap.attributions is not in authoritative panel order")
        for item in attributions:
            if item.get("direction") not in DIRECTIONS:
                problems.append(f"$.scientific.shap.attributions[{item.get('feature_id')}].direction is invalid")
            magnitude = item.get("relative_magnitude")
            if not isinstance(magnitude, (int, float)) or isinstance(magnitude, bool):
                problems.append(f"$.scientific.shap.attributions[{item.get('feature_id')}].relative_magnitude is not numeric")
            elif not 0.0 <= float(magnitude) <= 1.0:
                problems.append(
                    f"$.scientific.shap.attributions[{item.get('feature_id')}].relative_magnitude is outside 0..1"
                )

    lime = scientific.get("lime")
    if lime is not None:
        availability = lime.get("availability")
        if availability not in LIME_AVAILABILITIES:
            problems.append("$.scientific.lime.availability is not a known availability")
        if availability == "CERTIFIED":
            weights = lime.get("weights")
            if not isinstance(weights, list) or len(weights) != 5:
                problems.append("$.scientific.lime.weights is missing for a CERTIFIED payload")
            elif [item.get("feature_id") for item in weights] != list(PANEL_ORDER):
                problems.append("$.scientific.lime.weights is not in authoritative panel order")
            quality = (lime.get("quality") or {}).get("quality_status")
            if quality != "ACCEPTABLE_LOCAL_APPROXIMATION":
                problems.append("$.scientific.lime.quality_status contradicts CERTIFIED")
        elif availability == "WITHHELD_QUALITY_NOT_MET":
            if lime.get("weights") is not None:
                problems.append("$.scientific.lime.weights must be absent when the weights are withheld")
            quality = (lime.get("quality") or {}).get("quality_status")
            if quality == "ACCEPTABLE_LOCAL_APPROXIMATION":
                problems.append("$.scientific.lime.quality_status contradicts WITHHELD")

    cards = payload.get("feature_explanations") or []
    if scientific is not None:
        if len(cards) != 5:
            problems.append("$.feature_explanations does not have exactly five cards")
        elif [card.get("feature_id") for card in cards] != list(PANEL_ORDER):
            problems.append("$.feature_explanations is not in authoritative panel order")

    return problems


def validate_doctor_presentation(payload: Any) -> list[str]:
    """Pinned-contract validation **plus** the render-safety layers above."""
    if not isinstance(payload, dict):  # pragma: no cover - defensive
        return ["$ is not an object"]
    return (
        validate_presentation(payload)
        + scientific_invariants(payload)
        + evidence_problems(payload)
        + binding_problems(payload)
    )


# ----------------------------------------------------------------- doctor guards
def assert_doctor_payload(payload: dict[str, Any]) -> None:
    """Fail closed unless ``payload`` is a contract-valid doctor projection.

    A patient payload is *not* accepted here: the doctor screen must never be
    able to fabricate the scientific section from the status-only projection,
    and the patient screen must never be fed the doctor payload.
    """
    problems = validate_doctor_presentation(payload)
    if problems:
        raise ContractError(problems)
    if payload.get("role") != "doctor":
        raise BoundaryViolation(f"doctor renderer received role={payload.get('role')!r}")
    if payload.get("patient_display_state", "absent") != "absent":
        raise BoundaryViolation("doctor payload carries a patient_display_state")
    if payload.get("presentation_status") == PATIENT_STATE:
        raise BoundaryViolation("doctor renderer received the patient projection")


#: Exactly the definition the assignment and the pinned payload require.
RELATIVE_MAGNITUDE_DEFINITION: Final[str] = (
    "abs(shap_value) / sum(abs(shap_value) for all five panel features)"
)


def relative_magnitudes(payload: dict[str, Any]) -> dict[str, float]:
    """Recompute ``abs(shap)/sum(abs(shap))`` from the payload's own SHAP values.

    Used only to *check* the payload (and to draw a chart whose bar lengths are
    these numbers). It never invents an attribution and never feeds a value
    back into the payload.
    """
    shap = payload["scientific"]["shap"]
    values = {item["feature_id"]: float(item["value"]) for item in shap["attributions"]}
    total = sum(abs(value) for value in values.values())
    if total == 0:
        return {feature: 0.0 for feature in values}
    return {feature: abs(value) / total for feature, value in values.items()}


def magnitude_check(payload: dict[str, Any], tolerance: float = 1e-12) -> bool:
    """True when every ``relative_magnitude`` equals the definition recomputed here."""
    shap = payload["scientific"]["shap"]
    recomputed = relative_magnitudes(payload)
    for item in shap["attributions"]:
        declared = float(item["relative_magnitude"])
        if abs(declared - recomputed[item["feature_id"]]) > tolerance:
            return False
    return True


def additivity_check(payload: dict[str, Any], tolerance: float = 1e-9) -> bool:
    """True when the payload's base + sum(SHAP) equals its declared target."""
    shap = payload["scientific"]["shap"]
    total = sum(float(item["value"]) for item in shap["attributions"])
    return abs((float(shap["base_value"]) + total) - float(shap["target"])) <= tolerance


def lime_state(payload: dict[str, Any]) -> str:
    """``"CERTIFIED"``, ``"WITHHELD_QUALITY_NOT_MET"`` or ``"NONE"`` for this payload."""
    scientific = payload.get("scientific")
    if not scientific or scientific.get("lime") is None:
        return "NONE"
    return scientific["lime"]["availability"]
