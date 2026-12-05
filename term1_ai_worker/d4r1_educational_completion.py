"""D4-R1 F03 — the real-artifact completion bridge.

Same shape as the D4-C bridge and the same non-negotiable rules — the existing
validator decides admissibility, the existing atomic completion performs the
write, no direct SQL, no caller-supplied digest, no caller-built receipt — with
three D4-R1 differences:

* the trusted calibration and the authenticated identity come from the ADMITTED
  REAL artifact (F01), not from a synthetic fixture capture;
* freshness is proven through the in-process provenance ledger (F03) rather than
  by refusing numerical coincidence;
* the receipt is produced from THIS execution's envelope, and the envelope must
  still be the live object the executor produced.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any, Final

from term1_ai_worker.d4r1_execution_provenance import (
    LEDGER,
    ProvenanceRefused,
    assert_not_historical_projection,
    canonical_request_sha256,
)
from term1_ai_worker.synthetic_ipc_harness import (
    BINDING_FIELDS,
    SIBLINGS,
    canonical,
    reconstructed_result_digest,
)

EXPECTED_LANDING_STATUS: Final[str] = "PENDING_REVIEW"

AUTHENTICATED_IDENTITY_KEYS: Final[tuple[str, ...]] = (
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
)


#: The exact identity surface the wire contract pins (``IDENTITY`` in the
#: proposed-response contract). The stored/digested mapping is rebuilt from these
#: keys, and the validator is handed exactly this set.
IDENTITY_SURFACE_KEYS: Final[tuple[str, ...]] = (
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "serving_eligibility",
    "clinical_use_authorized",
)


class CompletionBridgeRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise CompletionBridgeRefused(code)


def build_stored_mapping(
    *, execution: Any, expected_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive the 37-key stored mapping with the EXISTING validator."""
    from term1_ai_worker.d4r1_educational_executor import EducationalExecution

    _require(type(execution) is EducationalExecution, "educational_execution_required")
    binding = execution.binding
    envelope = execution.envelope
    projection = execution.projection

    # 1. provenance: these must be the LIVE objects this execution produced
    LEDGER.reassert(
        result=execution.result, projection=execution.projection,
        provenance=execution.provenance,
    )
    assert_not_historical_projection(projection)

    # 2. the executed request is still exactly the dispatched one
    _require(
        canonical_request_sha256(binding.request)
        == execution.provenance.dispatched_request_sha256,
        "executed_request_differs_from_dispatch",
    )

    # 3. governance is re-asserted from the envelope
    governance = envelope.get("governance") or {}
    _require(governance.get("serving_eligibility") == "RESEARCH_ONLY",
             "educational_scope_not_research_only")
    _require(governance.get("clinical_use_authorized") is False,
             "educational_scope_claims_clinical_use")
    _require(governance.get("approved_for_serving") is False,
             "educational_scope_claims_serving")

    identity = _authenticated_identity(execution, expected_identity)
    siblings = {
        name: execution.sibling_sha256s[name] for name in SIBLINGS
    }

    # The wire document carries the FULL authenticated identity (including the
    # two governance literals), plus the scientific projection. The validator is
    # handed the exact IDENTITY surface it pins.
    wire_document = {key: binding.request[key] for key in BINDING_FIELDS}
    wire_surface = _wire_identity_surface(execution, identity)
    wire_document.update({key: wire_surface[key] for key in IDENTITY_SURFACE_KEYS})
    wire_document.update(dict(projection))
    wire_document["sibling_sha256s"] = dict(siblings)
    wire_document["status"] = EXPECTED_LANDING_STATUS
    wire_document["reason_code"] = None
    wire_document["result_sha256"] = reconstructed_result_digest(
        binding.request, wire_document, siblings
    )

    # 4. the EXISTING validator decides admissibility
    from backend.app.term1_c2.proposed_response import (
        validate_synthetic_response_against_expected_identity,
    )

    response_bytes = canonical(wire_document)
    if isinstance(response_bytes, str):
        response_bytes = response_bytes.encode("utf-8")
    validated = validate_synthetic_response_against_expected_identity(
        dict(binding.request), response_bytes,
        trusted_sibling_sha256s=dict(siblings),
        trusted_calibration=dict(execution.trusted_calibration),
        # the reconciled surface (identity + authenticated governance), which is
        # exactly what the validator pins — never the 7-key identity alone
        expected_identity={key: wire_surface[key] for key in IDENTITY_SURFACE_KEYS},
    )

    # 5. re-derive the digest from the returned mapping
    stored = dict(validated)
    digest = hashlib.sha256(canonical(stored)).hexdigest()
    _require(digest == wire_document["result_sha256"], "result_digest_mismatch")
    _require(
        digest == reconstructed_result_digest(binding.request, wire_document, siblings),
        "result_digest_mismatch",
    )
    return {
        "stored_mapping": stored,
        "wire_result_sha256": digest,
        "authenticated_identity": {
            # Exactly the existing 7-key authenticated boundary the completion
            # gate verifies (the two governance literals stay on the wire).
            **{key: identity[key] for key in AUTHENTICATED_IDENTITY_KEYS},
            "sibling_sha256s": {
                stored_key: siblings[source]
                for source, stored_key in SIBLINGS.items()
            },
        },
        "validated_wire": wire_document,
    }


def _authenticated_identity(
    execution: Any, expected_identity: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """The authenticated identity, cross-checked if pinned.

    Returns EXACTLY the seven-key completion boundary
    (:data:`AUTHENTICATED_IDENTITY_KEYS`) and nothing else.
    """
    identity = dict(execution.artifact_identity)
    for key in AUTHENTICATED_IDENTITY_KEYS:
        _require(key in identity, f"authenticated_identity_missing:{key}")
        value = identity[key]
        _require(isinstance(value, str) and value, f"authenticated_identity_invalid:{key}")
    if expected_identity is not None:
        for key in AUTHENTICATED_IDENTITY_KEYS:
            _require(expected_identity.get(key) == identity[key],
                     f"authenticated_identity_mismatch:{key}")
    return {key: identity[key] for key in AUTHENTICATED_IDENTITY_KEYS}


def _wire_identity_surface(
    execution: Any, identity: Mapping[str, Any],
) -> dict[str, Any]:
    """Reconcile the wire identity surface from identity + authenticated governance.

    D4-R3-R1. :data:`IDENTITY_SURFACE_KEYS` is the EXISTING wire contract the
    validator pins: the seven authenticated identity fields plus the two
    governance literals ``serving_eligibility`` and ``clinical_use_authorized``.
    Those two are not identity — they are the governance projection the executor
    carried from the same authenticated manifest — so they are read from
    ``execution.artifact_governance``, never defaulted, never invented, and never
    taken from the caller. The seven-key completion boundary is untouched.
    """
    surface = {key: identity[key] for key in AUTHENTICATED_IDENTITY_KEYS}
    governance = getattr(execution, "artifact_governance", None)
    _require(isinstance(governance, Mapping) and bool(governance),
             "artifact_governance_unavailable")
    for key in IDENTITY_SURFACE_KEYS:
        if key in surface:
            continue
        _require(key in governance, f"artifact_governance_missing:{key}")
        surface[key] = governance[key]
    # the reconciled surface must be exactly the pinned wire contract
    _require(set(surface) == set(IDENTITY_SURFACE_KEYS),
             "identity_surface_shape_invalid")
    # and the governance literals must be the accepted research-only values
    _require(surface["serving_eligibility"] == "RESEARCH_ONLY",
             "identity_surface_not_research_only")
    _require(surface["clinical_use_authorized"] is False,
             "identity_surface_claims_clinical_use")
    return surface


def complete_educational(
    *,
    session: Any,
    clock: Any,
    execution: Any,
    activation: Any = None,
    expected_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist one genuine educational result through the EXISTING completion.

    Must be called inside the caller's ``write_transaction``. On a default
    database (or with a revoked activation) the completion refuses and the
    caller's transaction rolls back: no ``inference_result`` row, no audit row,
    no assessment transition, no doctor projection.

    D5-D §2: this execution's D3 receipt travels with the completion and the
    completion builds the durable evidence row from it, in the SAME transaction.
    The receipt is built inside the executor from that execution's own envelope,
    so it cannot be supplied by a caller; what this function passes is
    ``execution.receipt``, which only an actual execution produces.
    """
    from backend.app.term1 import actual_integration

    if activation is not None:
        activation.assert_active()

    prepared = build_stored_mapping(
        execution=execution, expected_identity=expected_identity
    )
    request = execution.binding.request
    return actual_integration.complete_success(
        session,
        clock=clock,
        attempt_id=request["attempt_id"],
        worker_id=request["worker_id"],
        fence_token=request["fence_token"],
        stored_mapping=prepared["stored_mapping"],
        wire_result_sha256=prepared["wire_result_sha256"],
        authenticated_identity=prepared["authenticated_identity"],
        execution_receipt=dict(execution.receipt),
        execution_id=execution.provenance.execution_id,
        dispatched_request_sha256=execution.provenance.dispatched_request_sha256,
        # D5-D §3: the full in-process provenance, so the durable row retains every
        # field IBEE-R2's typed descriptor requires. ``as_dict()`` deliberately
        # omits the two live object ids; they are process-local and meaningless
        # outside the execution.
        execution_provenance=execution.provenance.as_dict(),
    )


def assert_result_is_research_only(result_row: Mapping[str, Any]) -> None:
    """Post-persistence assertion on the ACTUAL row."""
    _require(result_row.get("serving_eligibility") == "RESEARCH_ONLY",
             "persisted_result_not_research_only")
    _require(result_row.get("clinical_use_authorized") in (False, 0),
             "persisted_result_claims_clinical_use")


def doctor_projection(session: Any, *, assessment: Any) -> dict[str, Any] | None:
    """The ONLY authorized read of a persisted result (existing gate)."""
    from backend.app.term1 import actual_integration

    return actual_integration.result_view(session, assessment=assessment)


__all__ = [
    "AUTHENTICATED_IDENTITY_KEYS",
    "EXPECTED_LANDING_STATUS",
    "IDENTITY_SURFACE_KEYS",
    "CompletionBridgeRefused",
    "ProvenanceRefused",
    "assert_result_is_research_only",
    "build_stored_mapping",
    "complete_educational",
    "doctor_projection",
]
