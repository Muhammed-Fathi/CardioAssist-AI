"""D4-C — the educational completion bridge (candidate; inert by import).

This is the ONLY module that turns a D4-B execution into a persisted result. It
is deliberately thin: all real work is done by machinery that already exists and
is already accepted.

    D4-B executor (this repository, d4_educational_executor)
        -> scientific envelope + execution receipt (produced by that execution)
    this module
        -> 37-key stored mapping by the EXISTING validator
           (``proposed_response.validate_synthetic_response_against_expected_identity``)
        -> independently authenticated artifact identity
        -> EXISTING atomic completion (``actual_integration.complete_success``)

What this module deliberately does NOT do:

* it does not insert into ``inference_result`` itself (no direct SQL, no
  seeding) — the guarded completion owns that, behind the activation/grant
  double gate and the publication barrier;
* it does not build the receipt (the executor did, from the request it
  executed) and it refuses any receipt that is not the executor's;
* it does not accept a caller-supplied "stored mapping" or digest as truth: it
  re-derives both from the envelope it is given and requires every byte of the
  envelope to be bound by the verified receipt;
* it does not activate anything. On a default database the completion refuses
  and NOTHING is persisted.

Scope: synthetic educational only. ``RESEARCH_ONLY`` and
``clinical_use_authorized = false`` are re-asserted here and asserted against
the persisted row by the tests.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Final

from term1_ai_worker import d3_execution_binding as binding
from term1_ai_worker import d4_educational_executor as executor
from term1_ai_worker.synthetic_ipc_harness import (
    BINDING_FIELDS,
    SIBLINGS,
    canonical,
    reconstructed_result_digest,
)

#: The completion lands the assessment here (Central Engineering directive).
EXPECTED_LANDING_STATUS: Final[str] = "PENDING_REVIEW"

#: The seven identity keys the completion gate binds to the authenticated
#: artifact boundary (``actual_integration.AUTHENTICATED_IDENTITY_KEYS``).
AUTHENTICATED_IDENTITY_KEYS: Final[tuple[str, ...]] = (
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
)


class BridgeRefusal(Exception):
    """Fail-closed refusal with a stable machine-readable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise BridgeRefusal(code)


def _identity_from_envelope(
    envelope: Mapping[str, Any], *, expected_identity: Mapping[str, Any],
) -> dict[str, Any]:
    """The independently authenticated artifact identity for the completion.

    Rendered from the AUTHENTICATED CAPTURE section of the envelope (the bytes
    the executor admitted), and cross-checked field-by-field against the
    identity the executor was started with. The wire document's own identity
    text is never the authentication source.
    """
    from term1_ai_worker.synthetic_ipc_harness import IDENTITY

    bundle = envelope["bundle"]
    rendered = {
        "bundle_dir_name": bundle["bundle_dir_name"],
        "manifest_sha256": bundle["manifest_sha256"],
        "source_sha256": bundle["source_sha256"],
        "model_id": bundle["model_id"],
        "model_version": bundle["model_version"],
        "protocol_id": bundle["protocol_id"],
        "execution_profile": bundle["execution_profile"],
        "serving_eligibility": bundle["serving_eligibility"],
        "clinical_use_authorized": bundle["clinical_use_authorized"],
    }
    _require(set(rendered) == set(IDENTITY), "authenticated_identity_shape_invalid")
    for key in IDENTITY:
        _require(rendered[key] == expected_identity[key],
                 f"authenticated_identity_mismatch:{key}")
    _require(rendered["serving_eligibility"] == executor.SERVING_ELIGIBILITY,
             "educational_scope_not_synthetic")
    _require(rendered["clinical_use_authorized"] is executor.CLINICAL_USE_AUTHORIZED,
             "educational_scope_not_synthetic")
    return rendered


def _siblings_for_validator(envelope: Mapping[str, Any]) -> dict[str, str]:
    """The six captured sibling digests, keyed by filename (wire contract)."""
    from term1_ai_worker.synthetic_ipc_harness import SIBLINGS

    captured = dict(envelope["bundle"]["verified_artifact_hashes"])
    missing = [name for name in SIBLINGS if name not in captured]
    _require(not missing, f"artifact_sibling_missing:{','.join(sorted(missing))}")
    return {name: captured[name] for name in SIBLINGS}


def build_stored_mapping(
    *, execution: Mapping[str, Any], trusted_calibration: Mapping[str, Any],
    expected_identity: Mapping[str, Any],
) -> dict[str, Any]:
    """Derive the 37-key stored mapping with the EXISTING validator.

    The envelope must be bound by the executor's verified receipt, and the
    scientific content must pass the existing validator before a mapping exists.
    """
    _require(type(execution) is dict, "execution_result_invalid")
    request = execution.get("request")
    envelope = execution.get("observation")
    _require(type(request) is dict and type(envelope) is dict,
             "execution_result_invalid")

    # 1. the receipt must be the executor's, for THIS request and envelope
    receipt = executor.build_receipt_for_result(execution=execution)
    _require(receipt["envelope_sha256"] == binding.envelope_digest(envelope),
             "execution_receipt_envelope_mismatch")

    # 1b. the record must BE one of the envelope's own records and must agree
    #     with the bound projection it summarizes (a record edited after the
    #     execution cannot ride along with a valid projection)
    record = execution.get("record")
    records = envelope.get("records") or []
    _require(isinstance(record, Mapping) and any(record is item for item in records),
             "execution_record_not_bound")
    _require(_record_agrees_with_projection(record, envelope.get("projection") or {}),
             "execution_record_projection_mismatch")

    # 2. scope re-assertion (educational/synthetic only)
    governance = envelope.get("governance") or {}
    _require(governance.get("serving_eligibility") == executor.SERVING_ELIGIBILITY,
             "educational_scope_not_synthetic")
    _require(governance.get("clinical_use_authorized")
             is executor.CLINICAL_USE_AUTHORIZED, "educational_scope_not_synthetic")
    _require(governance.get("approved_for_serving") is False,
             "educational_scope_not_synthetic")

    # 3. the wire/persisted document, built from the BOUND record + request
    identity = _identity_from_envelope(envelope, expected_identity=expected_identity)
    siblings = _siblings_for_validator(envelope)
    wire_document = {key: request[key] for key in BINDING_FIELDS}
    wire_document.update(identity)
    wire_document.update(_record_projection(envelope))
    wire_document["sibling_sha256s"] = dict(siblings)
    wire_document["status"] = EXPECTED_LANDING_STATUS
    wire_document["reason_code"] = None

    wire_document["result_sha256"] = reconstructed_result_digest(
        request, wire_document, siblings
    )

    # 4. the EXISTING validator decides whether the science is admissible
    from backend.app.term1_c2.proposed_response import (
        validate_synthetic_response_against_expected_identity,
    )

    # The validator canonicalises the request itself (it must therefore receive
    # the request MAPPING); the response document is validated from its
    # canonical BYTES.
    response_bytes = canonical(wire_document)
    if type(response_bytes) is str:
        response_bytes = response_bytes.encode("utf-8")

    validated = validate_synthetic_response_against_expected_identity(
        dict(request), response_bytes,
        trusted_sibling_sha256s=siblings,
        trusted_calibration=dict(trusted_calibration),
        expected_identity=dict(identity),
    )

    # 5. the validator RETURNS the stored mapping; the digest is re-derived
    #    here from those bytes, never taken from the caller or the wire text
    stored = dict(validated)
    digest = hashlib.sha256(canonical(stored)).hexdigest()
    _require(digest == wire_document["result_sha256"], "result_digest_mismatch")
    _require(digest == reconstructed_result_digest(request, wire_document, siblings),
             "result_digest_mismatch")
    return {
        "stored_mapping": stored,
        "wire_result_sha256": digest,
        # EXACTLY the seven authenticated identity keys + the six STORED
        # sibling digests, which is the shape the completion gate requires.
        "authenticated_identity": {
            **{key: identity[key] for key in AUTHENTICATED_IDENTITY_KEYS},
            "sibling_sha256s": {
                stored_key: siblings[source]
                for source, stored_key in SIBLINGS.items()
            },
        },
        "validated_wire": wire_document,
    }


def _record_agrees_with_projection(
    record: Mapping[str, Any], projection: Mapping[str, Any],
) -> bool:
    """Every score the record reports must be the projection's own value."""
    scores = record.get("scores") or {}
    for key in ("raw_model_score", "raw_model_log_odds",
                "calibrated_research_score", "calibrated_log_odds"):
        if key not in projection or scores.get(key) != projection[key]:
            return False
    return True


def _record_projection(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """The wire-visible scientific projection, taken from the bound envelope.

    The envelope carries the projection exactly as ``project_scientific``
    emitted it (``shap``/``lime``/``lime_meta``/``calibration_meta``/
    ``fold_dispersion``/``limitations``); the persisted 37-key contract renames
    these (``shap_json`` and friends) inside ``stored_mapping``. Nothing here is
    recomputed or invented.
    """
    projection = envelope.get("projection")
    _require(type(projection) is dict, "scientific_projection_unavailable")
    projected = dict(projection)
    required = (
        "raw_model_score", "raw_model_log_odds", "calibrated_research_score",
        "calibrated_log_odds", "shap", "lime_status", "lime", "lime_meta",
        "calibration_meta", "fold_dispersion", "limitations",
    )
    missing = [key for key in required if key not in projected]
    _require(not missing, f"scientific_projection_incomplete:{','.join(missing)}")
    return projected


def complete_educational(
    *, session: Any, clock: Any, execution: Mapping[str, Any],
    trusted_calibration: Mapping[str, Any],
    expected_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist one genuine educational result through the EXISTING completion.

    Must be called inside the caller's ``write_transaction``: the completion's
    atomicity contract is that its entire unit of work is the completion.

    On a default database this raises the completion's refusal and the caller's
    transaction rolls back — no ``inference_result`` row, no audit row, no
    assessment transition.
    """
    from backend.app.term1 import actual_integration

    if expected_identity is None:
        expected_identity = execution.get("expected_identity")
    _require(type(expected_identity) is dict, "authenticated_identity_required")
    prepared = build_stored_mapping(
        execution=execution, trusted_calibration=trusted_calibration,
        expected_identity=expected_identity,
    )
    request = execution["request"]
    # D5-D §2: the D4-B executor produces its receipt in-process and re-proves it
    # in ``build_receipt_for_result``. Carrying it here means the completion
    # persists durable evidence in the SAME transaction, and a database whose
    # prepared evidence table exists can no longer complete a result that has no
    # verified provenance.
    return actual_integration.complete_success(
        session,
        clock=clock,
        attempt_id=request["attempt_id"],
        worker_id=request["worker_id"],
        fence_token=request["fence_token"],
        stored_mapping=prepared["stored_mapping"],
        wire_result_sha256=prepared["wire_result_sha256"],
        authenticated_identity=prepared["authenticated_identity"],
        execution_receipt=execution.get("receipt"),
    )


def assert_result_is_research_only(result_row: Mapping[str, Any]) -> None:
    """Post-persistence assertion on the ACTUAL row (never on the envelope)."""
    _require(result_row.get("serving_eligibility") == "RESEARCH_ONLY",
             "persisted_result_not_research_only")
    _require(result_row.get("clinical_use_authorized") in (False, 0),
             "persisted_result_claims_clinical_use")


def result_summary(result_row: Mapping[str, Any]) -> dict[str, Any]:
    """The patient/doctor-visible identity of a persisted educational result."""
    return {
        "result_id": result_row.get("result_id"),
        "assessment_id": result_row.get("assessment_id"),
        "model_id": result_row.get("model_id"),
        "model_version": result_row.get("model_version"),
        "calibrated_research_score": result_row.get("calibrated_research_score"),
        "serving_eligibility": result_row.get("serving_eligibility"),
        "clinical_use_authorized": result_row.get("clinical_use_authorized"),
        "limitations": json.loads(result_row.get("limitations_json") or "[]"),
    }
