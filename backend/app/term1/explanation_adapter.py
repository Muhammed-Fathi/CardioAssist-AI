"""D5-A02 — the thin adapter from the persisted Term 1 projection to IBEE.

This module contains NO explanation algorithm. It does exactly three things:

1. project the **persisted** ``assessment_snapshot`` row into IBEE's ``snapshot``
   object, mapping the real nested provenance to IBEE's flat per-field map;
2. project the assessment's status/review pointers into IBEE's ``assessment``;
3. pass the authorized ``actual_integration.result_view`` payload through
   unchanged as IBEE's ``result``.

Everything scientific — SHAP sign and magnitude, LIME quality, score semantics,
bilingual text — is IBEE's, imported unmodified from the pinned package. Nothing
here recomputes, rescales, rounds or invents a value.

Two real-shape facts this adapter exists to encode (both verified against the
persisted snapshot builder, ``backend/app/term1/assessments.py``):

* the snapshot's provenance is NESTED — ``provenance.provenance_fields`` is the
  per-field map, while ``provenance`` also carries the contract version, source
  kind, health-profile identity and the confirmed-values digest. IBEE's contract
  wants only the flat per-field map. Passing the nested object would fail
  IBEE's exact-key check; inventing fields would violate the no-invention rule.
* ``panel_contract_sha256`` is NOT carried in the snapshot envelope. It is a
  constant of the accepted panel (``constants.PANEL_CONTRACT_SHA256``), and IBEE
  re-checks it against its own pinned value, so it is projected from the server
  constant rather than read from a field that does not exist.

Role separation is enforced here, not delegated: this adapter NEVER renders the
patient projection. Patient scientific display is Decision B and stays
NOT_AUTHORIZED; ``render_patient_status`` exists only to prove the status-only
shape and receives no scientific payload at all.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.term1 import constants

#: Provenance values the snapshot builder is allowed to emit per field.
ALLOWED_PROVENANCE_VALUES = frozenset({"patient_manual", "ocr_confirmed"})

#: Statuses at which a persisted scientific result may exist.
RESULT_READY_STATUSES = frozenset({"INFERENCE_SUCCEEDED", "PENDING_REVIEW"})

LANGUAGES = ("en", "ar-EG")


class AdapterRefused(Exception):
    """Fail-closed projection refusal. Never leaks internals to the client."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise AdapterRefused(code)


def project_snapshot(
    *,
    assessment: Any,
    snapshot: Any,
) -> dict[str, Any]:
    """Project the PERSISTED snapshot envelope into IBEE's ``snapshot`` object.

    Reads only what the row actually stores. Raises ``AdapterRefused`` rather
    than substituting anything that is absent.
    """
    envelope = snapshot.snapshot_json
    _require(isinstance(envelope, Mapping), "snapshot_envelope_invalid")

    # The snapshot's own declared identity must agree with the row and with the
    # assessment before any of it is presented.
    _require(envelope.get("schema_version") == constants.SNAPSHOT_SCHEMA_VERSION,
             "snapshot_schema_version_mismatch")

    source_kind = envelope.get("source_kind")
    _require(source_kind in constants.SOURCE_KINDS, "snapshot_source_kind_unknown")
    # The ONLY admissible sources here are the synthetic demo ones. A real
    # dataset claim must never reach a presentation boundary.
    _require(str(source_kind).startswith("synthetic_demo_"), "non_synthetic_source_refused")

    provenance_block = envelope.get("provenance")
    _require(isinstance(provenance_block, Mapping), "snapshot_provenance_absent")
    _require(
        provenance_block.get("source_kind") == source_kind,
        "snapshot_provenance_disagrees_with_source_kind",
    )
    _require(
        provenance_block.get("source_contract_version")
        == constants.SOURCE_CONTRACT_VERSION,
        "snapshot_provenance_contract_mismatch",
    )
    fields = provenance_block.get("provenance_fields")
    _require(isinstance(fields, Mapping) and bool(fields), "snapshot_provenance_fields_absent")

    # NESTED -> FLAT, value-checked. No field is added, moved or defaulted.
    flat_provenance: dict[str, str] = {}
    for feature, value in fields.items():
        _require(isinstance(feature, str), "snapshot_provenance_key_invalid")
        _require(value in ALLOWED_PROVENANCE_VALUES, "snapshot_provenance_value_invalid")
        flat_provenance[feature] = value

    return {
        "assessment_id": assessment.assessment_id,
        "snapshot_id": snapshot.snapshot_id,
        "snapshot_sha256": snapshot.snapshot_sha256,
        "panel": {
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            # a server constant, NOT a snapshot field — see the module docstring
            "panel_contract_sha256": constants.PANEL_CONTRACT_SHA256,
        },
        "source_contract_version": envelope["source_contract_version"],
        "source_kind": source_kind,
        # The persisted source kind is the synthetic-demo family by the check
        # above; this restates it explicitly for IBEE's mandatory flag.
        "synthetic_demo": True,
        "inputs": dict(envelope["inputs"]),
        "units": dict(envelope["units"]),
        "missing_reasons": dict(envelope["missing_reasons"]),
        "provenance": flat_provenance,
    }


def project_assessment(assessment: Any) -> dict[str, Any]:
    """Project assessment pointers into IBEE's ``assessment`` object.

    Two record shapes reach this function: the C2 ORM ``Assessment`` row, which
    carries ``reason_code``, and the C3 ``AssessmentRecord`` dataclass, which does
    not. The key is always present because IBEE validates the key SET: omitting
    it would be indistinguishable from a null value, and a shape-dependent key
    set would make the two callers silently diverge. A record without the column
    therefore contributes ``None`` rather than raising ``AttributeError``.
    """
    return {
        "assessment_id": assessment.assessment_id,
        "snapshot_id": assessment.snapshot_id,
        "status": assessment.status,
        "reason_code": getattr(assessment, "reason_code", None),
        "review_state": assessment.review_state,
        "review_version": assessment.review_version,
        "current_result_id": assessment.current_result_id,
    }


def build_doctor_presentation_input(
    *,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Assemble IBEE's input from an AUTHORIZED persisted projection.

    ``result`` must be the ``actual_integration.result_view`` payload the caller
    already obtained after its own activation/assignment/identity checks. A
    ``None`` result is legitimate (status-only assessment) and is passed as
    ``None``; nothing is fabricated in its place.
    """
    _require(result is None or isinstance(result, Mapping), "result_projection_invalid")
    return {
        "snapshot": project_snapshot(assessment=assessment, snapshot=snapshot),
        "assessment": project_assessment(assessment),
        # IBEE's contract requires EXACTLY these three keys, so ``result`` is
        # always present. ``None`` is a real state (status-only assessment) and
        # selects IBEE's own status-only path; a dict is passed through
        # unchanged. Nothing is fabricated in either case.
        "result": None if result is None else dict(result),
    }


def evidence_provenance(
    *,
    session: Any,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
) -> Any:
    """The D4 evidence descriptor this adapter may assert, from DURABLE evidence.

    D5-C measured that the D4 execution built a D3 receipt and discarded it, so this
    function could only ever return ``None`` and IBEE withheld the scientific
    payload. D5-D §2 made the receipt durable; D5-D §3 added the execution identity
    the D3 receipt never carried.

    **IBEE-R2 is now the issuer.** R2's ``trusted_d4_educational_provenance``
    accepts a typed *D4* envelope — 20 exact keys, bound to the assessment, snapshot,
    result and their digests — and issues a descriptor carrying a
    ``binding_fingerprint``. The older ``trusted_educational_provenance`` took the
    D3 receipt and issued a different descriptor that R2's Patient B renderer
    REFUSES (``patient_b_requires_trusted_d4_provenance``). So the doctor path must
    use the D4 issuer too, or the doctor and the patient would be reading the same
    result under two different, inconsistent provenances.

    This function therefore:

    1. reads the PERSISTED evidence row for this result (never builds one);
    2. re-verifies that row against the persisted result, assessment and activation;
    3. projects it into R2's exact D4 descriptor
       (:func:`execution_evidence.r2_provenance_descriptor`), which itself refuses a
       row whose execution-identity fields are the builder's ``""``/``0`` defaults;
    4. hands the descriptor to IBEE-R2, which applies its own pinned-shape,
       D-047 identity and binding-fingerprint checks.

    Every failure returns ``None``. That is the honest answer and it is what keeps
    the scientific payload withheld: IBEE classifies ``None`` as
    ``UNVERIFIED_UPSTREAM_PROVENANCE``. It could not be expressed as a fabricated
    unverified descriptor, because ``classify_provenance`` accepts only descriptors
    IBEE issued itself.

    Note what this does NOT establish: a verified row proves an execution happened
    and that the mechanism bound it correctly. It does not prove the real D-047
    model produced the numbers. R2 still pins that identity, so a fabricated
    artifact yields ``None`` here rather than a genuine classification.
    """
    if result is None:
        return None
    # No session means no durable evidence is reachable.
    if session is None or assessment is None or snapshot is None:
        return None
    from backend.app.term1 import actual_integration, execution_evidence

    row = execution_evidence.persisted_evidence(
        session, result_id=result["result_id"]
    )
    if row is None:
        # No durable evidence: the honest answer, and the D5-C behaviour.
        return None

    activation = actual_integration._activation_pinned_row(session)
    if activation is None:
        return None
    activation_row = {
        "grant_id": activation.grant_id,
        "grant_sha256": activation.grant_sha256,
        "reviewed_commit": activation.reviewed_commit,
        "reviewed_tree": activation.reviewed_tree,
        "deployment_id": activation.deployment_id,
    }
    assessment_row = {
        "assessment_id": assessment.assessment_id,
        "snapshot_id": assessment.snapshot_id,
        "status": assessment.status,
        "current_result_id": assessment.current_result_id,
    }
    try:
        # Re-verify the PERSISTED row against the PERSISTED rows it binds.
        execution_evidence.verify_evidence_row(
            row,
            result=dict(result),
            assessment=assessment_row,
            activation=activation_row,
        )
        # Project to R2's exact D4 envelope. This refuses an incomplete identity.
        descriptor = execution_evidence.r2_provenance_descriptor(row)
    except execution_evidence.EvidenceRefused:
        # A row that exists but does not verify, or cannot describe an execution,
        # is not evidence. Withhold.
        return None

    # IBEE-R2 is the sole issuer of the genuine classification.
    from term1_explanations.provenance import (
        ExplanationRefusal,
        trusted_d4_educational_provenance,
    )

    try:
        return trusted_d4_educational_provenance(
            provenance=descriptor,
            snapshot=project_snapshot(assessment=assessment, snapshot=snapshot),
            assessment=assessment_row,
            result=dict(result),
        )
    except ExplanationRefusal:
        return None


def render_doctor_explanation(
    *,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
    language: str,
    session: Any = None,
) -> dict[str, Any]:
    """Call the PINNED IBEE renderer once for the requested language.

    Pure presentation: no inference, no model, no network. Changing ``language``
    re-renders the same persisted facts and cannot execute inference, because
    this function has no access to an executor.

    The evidence descriptor comes from DURABLE evidence (D5-D §2) when a session
    is available. Without one — or without a verified evidence row — IBEE
    receives ``None`` and withholds the scientific payload. The adapter never
    asserts genuineness on its own authority.
    """
    from term1_explanations import render_explanation

    _require(language in LANGUAGES, "unsupported_language")
    payload = build_doctor_presentation_input(
        assessment=assessment, snapshot=snapshot, result=result
    )
    provenance = None
    if session is not None:
        provenance = evidence_provenance(
            session=session,
            assessment=assessment,
            snapshot=snapshot,
            result=result,
        )
    return render_explanation(
        payload, role="doctor", language=language, provenance=provenance
    )


def render_doctor_explanation_pair(
    *,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
    session: Any = None,
) -> dict[str, Any]:
    """Both languages from ONE projection of the same persisted facts."""
    payload = build_doctor_presentation_input(
        assessment=assessment, snapshot=snapshot, result=result
    )
    from term1_explanations import render_explanation

    # IBEE-R1: both languages from ONE projection AND one evidence descriptor, so
    # the two renderings can never disagree about provenance — and, since D5-D
    # §2, so the two languages either both see the verified durable evidence or
    # both withhold.
    evidence = None
    if session is not None:
        evidence = evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot, result=result
        )
    return {
        "en": render_explanation(
            payload, role="doctor", language="en", provenance=evidence
        ),
        "ar-EG": render_explanation(
            payload, role="doctor", language="ar-EG", provenance=evidence
        ),
    }


def render_patient_status(
    *, assessment: Any, snapshot: Any, language: str,
) -> dict[str, Any]:
    """The status-only patient shape. Takes NO scientific result by design.

    There is no parameter that could carry a result here, so no caller flag,
    role switch or doctor-payload reuse can turn this into a scientific display.
    """
    from term1_explanations import render_explanation

    _require(language in LANGUAGES, "unsupported_language")
    projection = project_assessment(assessment)
    # IBEE validates result PRESENCE against the assessment status before it
    # dispatches on role, so a status-only patient projection of a result-ready
    # assessment is impossible under its current contract even though the
    # patient document itself would carry no scientific value. Refuse instead of
    # passing a result this function deliberately cannot receive. Reported in
    # docs/term1/d5_a/IBEE_PATIENT_STATUS_FINDING.md.
    _require(
        projection["status"] not in RESULT_READY_STATUSES,
        "ibee_patient_status_requires_result_validation",
    )
    payload = {
        "snapshot": project_snapshot(assessment=assessment, snapshot=snapshot),
        "assessment": projection,
        # IBEE's contract requires the key to be PRESENT; ``None`` is what makes
        # the patient projection status-only. It can never carry a result here:
        # this function has no parameter that could supply one.
        "result": None,
    }
    return render_explanation(payload, role="patient", language=language)


__all__ = [
    "ALLOWED_PROVENANCE_VALUES",
    "LANGUAGES",
    "RESULT_READY_STATUSES",
    "AdapterRefused",
    "build_doctor_presentation_input",
    "evidence_provenance",
    "project_assessment",
    "project_snapshot",
    "render_doctor_explanation",
    "render_doctor_explanation_pair",
    "render_patient_status",
]
