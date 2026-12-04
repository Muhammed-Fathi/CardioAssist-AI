"""D4-R1 F03 — build the dispatch request from the PERSISTED application state.

The executor must execute the request the application actually dispatched. That
request is derived here, from rows the application wrote through its own service
functions:

* ``assessment`` — the real row created by ``POST /v1/assessments``;
* ``assessment_snapshot`` — the immutable canonical envelope whose digest the
  application recomputed before ``begin_attempt``;
* ``inference_attempt`` — the durable attempt carrying generation, fence token,
  worker id and the P-16 lease.

Nothing is reconstructed from fixture helpers, and no field is invented: every
value is read from those rows and then re-verified against the snapshot digest
and the panel contract before a request exists. A caller cannot substitute
inputs, units, identifiers or a fence token.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from term1_ai_worker.d4r1_execution_provenance import canonical_request_sha256

SCHEMA_VERSION = "term1.c2.result/v1"
SOURCE_CONTRACT_VERSION = "term1.c2.intake/v1"
PANEL_ID = "da_a2_resting_v1"
PANEL_VERSION = "1.0.0"
SNAPSHOT_SCHEMA_VERSION = "term1.c2.snapshot/v1"
PANEL_CONTRACT_SHA256 = (
    "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
)
SYNTHETIC_SOURCE_KINDS = (
    "synthetic_demo_patient_manual",
    "synthetic_demo_ocr_confirmed",
)


class DispatchBindingRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise DispatchBindingRefused(code)


@dataclass(frozen=True)
class DispatchBinding:
    """The exact, persisted request one attempt is allowed to execute."""

    request: dict[str, Any]
    assessment_status: str
    snapshot_sha256: str
    inputs: dict[str, Any]
    units: dict[str, Any]
    missing_reasons: dict[str, Any]

    def request_sha256(self) -> str:
        return canonical_request_sha256(self.request)


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"),
                   ensure_ascii=True, allow_nan=False).encode("utf-8")
    ).hexdigest()


def read_dispatch_binding(
    session: Any, *, assessment_id: str, attempt_id: str,
) -> DispatchBinding:
    """Read assessment + snapshot + attempt and derive the dispatch request.

    Read-only. Refuses anything that does not prove the application wrote a
    consistent, immutable, synthetic five-field snapshot for a RUNNING attempt.
    """
    from backend.app.term1 import constants
    from backend.app.term1.assessments import snapshot_digest
    from backend.app.term1.models import (
        Assessment,
        AssessmentSnapshot,
        InferenceAttempt,
    )

    assessment = session.get(Assessment, assessment_id)
    _require(assessment is not None, "assessment_not_found")
    attempt = session.get(InferenceAttempt, attempt_id)
    _require(attempt is not None, "attempt_not_found")
    snapshot = session.get(AssessmentSnapshot, assessment.snapshot_id)
    _require(snapshot is not None, "snapshot_not_found")

    # 1. the attempt belongs to THIS assessment and generation
    _require(attempt.assessment_id == assessment.assessment_id,
             "attempt_not_for_assessment")
    _require(attempt.generation == assessment.current_generation,
             "attempt_generation_stale")
    _require(assessment.active_attempt_id == attempt.attempt_id,
             "attempt_not_the_active_one")
    _require(assessment.status == constants.ASSESSMENT_INFERENCE_RUNNING,
             "assessment_not_running")
    _require(attempt.state == constants.ATTEMPT_STATE_RUNNING,
             "attempt_not_running")

    # 2. the persisted snapshot is the immutable one the assessment pins
    _require(snapshot.snapshot_id == assessment.snapshot_id,
             "snapshot_not_pinned_by_assessment")
    _require(snapshot.panel_contract_sha256 == PANEL_CONTRACT_SHA256,
             "snapshot_panel_contract_mismatch")
    envelope = snapshot.snapshot_json
    _require(isinstance(envelope, Mapping), "snapshot_envelope_invalid")

    # 3. recompute the digest the SAME way the submission path did
    recomputed = snapshot_digest(envelope)
    _require(recomputed == snapshot.snapshot_sha256,
             "snapshot_digest_mismatch")
    # ``inference_attempt`` carries no snapshot column: the binding is the
    # attempt_idempotency_hash, which the lifecycle computed over (assessment,
    # generation, snapshot digest). Recompute it from the SAME persisted values
    # so a substituted snapshot cannot ride along with this attempt.
    from backend.app.term1.inference_lifecycle import attempt_idempotency_hash

    _require(
        attempt_idempotency_hash(
            assessment_id=assessment.assessment_id,
            generation=attempt.generation,
            snapshot_sha256=snapshot.snapshot_sha256,
            dispatch_kind=constants.DISPATCH_KIND_ASSESSMENT_SUBMIT,
        )
        == attempt.attempt_idempotency_hash,
        "attempt_snapshot_mismatch",
    )

    # 4. the closed schema and synthetic-only source declaration, read from the
    #    immutable envelope (term1.c2.snapshot/v1). The panel contract is the
    #    one the application pinned; the record is the five-field resting panel.
    _require(envelope.get("schema_version") == SNAPSHOT_SCHEMA_VERSION,
             "snapshot_schema_version_mismatch")
    inputs = dict(envelope.get("inputs") or {})
    units = dict(envelope.get("units") or {})
    missing_reasons = dict(envelope.get("missing_reasons") or {})
    source_kind = envelope.get("source_kind")
    _require(source_kind in SYNTHETIC_SOURCE_KINDS, "source_not_synthetic")
    panel = envelope.get("panel") or {}
    _require(isinstance(panel, Mapping)
             and panel.get("panel_id") == PANEL_ID
             and panel.get("panel_version") == PANEL_VERSION
             and panel.get("panel_contract_sha256") == PANEL_CONTRACT_SHA256,
             "snapshot_panel_mismatch")
    provenance = envelope.get("provenance") or {}
    _require(provenance.get("source_kind") == source_kind,
             "snapshot_source_kind_not_bound")
    _require(provenance.get("source_contract_version") == SOURCE_CONTRACT_VERSION,
             "snapshot_source_contract_mismatch")
    _require(len(inputs) == 5
             and set(inputs) == {"age", "sex", "cp", "trestbps", "restecg"},
             "snapshot_not_five_field_panel")
    # the demo pathway is synthetic by construction: the application only
    # accepts the synthetic demo source kinds and a synthetic consent record,
    # and the submission path refuses ocr_confirmed until A3 is ratified.
    _require(not any(k in provenance for k in ("patient_data", "mrn", "nhs_number")),
             "snapshot_declares_patient_identifiers")

    # 5. the attempt's own binding material, never a caller's
    fence_token = attempt.fence_token
    _require(isinstance(fence_token, str) and len(fence_token) == 64,
             "attempt_fence_token_invalid")
    worker_id = attempt.worker_id
    _require(isinstance(worker_id, str) and 1 <= len(worker_id) <= 64,
             "attempt_worker_id_invalid")

    request = {
        "assessment_id": assessment.assessment_id,
        "attempt_id": attempt.attempt_id,
        "snapshot_id": snapshot.snapshot_id,
        "schema_version": SCHEMA_VERSION,
        "generation": attempt.generation,
        "fence_token": fence_token,
        "worker_id": worker_id,
        "snapshot_sha256": snapshot.snapshot_sha256,
        "panel_id": PANEL_ID,
        "panel_version": PANEL_VERSION,
        "panel_contract_sha256": PANEL_CONTRACT_SHA256,
        "source_contract_version": SOURCE_CONTRACT_VERSION,
        "source_kind": source_kind,
        "inputs": inputs,
        "units": units,
        "missing_reasons": missing_reasons,
        "lime_seed": 20261026,
    }

    # 6. the request must survive the application's OWN wire validator
    from backend.app.term1_c2.proposed_response import canonical
    from backend.app.term1_c2.worker import validate_request

    canonical_bytes = canonical(request)
    if isinstance(canonical_bytes, str):
        canonical_bytes = canonical_bytes.encode("utf-8")
    try:
        validate_request(canonical_bytes)
    except ValueError:
        raise DispatchBindingRefused("dispatch_request_invalid") from None

    return DispatchBinding(
        request=request,
        assessment_status=assessment.status,
        snapshot_sha256=snapshot.snapshot_sha256,
        inputs=inputs,
        units=units,
        missing_reasons=missing_reasons,
    )


def dispatch_request_sha256(binding: DispatchBinding) -> str:
    """Digest recorded in the provenance ledger and the receipt."""
    return binding.request_sha256()


__all__ = [
    "PANEL_CONTRACT_SHA256",
    "PANEL_ID",
    "PANEL_VERSION",
    "SCHEMA_VERSION",
    "SNAPSHOT_SCHEMA_VERSION",
    "SOURCE_CONTRACT_VERSION",
    "DispatchBinding",
    "DispatchBindingRefused",
    "dispatch_request_sha256",
    "read_dispatch_binding",
]
