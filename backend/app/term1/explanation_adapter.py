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


def evidence_provenance() -> Any:
    """The evidence descriptor this adapter may assert. Today: nothing.

    IBEE-R1's ``trusted_educational_provenance`` mints
    ``GENUINE_EDUCATIONAL_INFERENCE`` only from a D3 execution receipt, verified
    upstream, carrying ``activation_commit_sha``, ``record_index``,
    ``normalized_inputs_sha256`` and ``ordered_feature_names``.

    The actual D4 application execution **does not persist that receipt**: the
    worker builds one, uses it to bind the completion, and discards it. The
    persisted ``inference_result`` row has 41 columns and no receipt, receipt
    digest or evidence column at all. Verified by measurement, not assumption:
    see ``docs/term1/d5_c/IBEE_R1_PROVENANCE_COMPATIBILITY.md`` §2.

    So this returns ``None`` and IBEE classifies the material as
    ``UNVERIFIED_UPSTREAM_PROVENANCE``, which WITHHOLDS the scientific payload.
    That is the correct, honest outcome. Returning any hand-built descriptor here
    would assert an execution that cannot be proven — precisely what Central
    prohibited.

    When a real trusted execution boundary starts handing a verified receipt to
    this process, this function becomes the single place that mints the
    descriptor from it. It deliberately takes NO argument, so no caller can pass
    in a fabricated receipt or an ``evidence_class`` string.
    """
    return None


def render_doctor_explanation(
    *,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
    language: str,
) -> dict[str, Any]:
    """Call the PINNED IBEE renderer once for the requested language.

    Pure presentation: no inference, no model, no network. Changing ``language``
    re-renders the same persisted facts and cannot execute inference, because
    this function has no access to an executor.
    """
    from term1_explanations import render_explanation

    _require(language in LANGUAGES, "unsupported_language")
    payload = build_doctor_presentation_input(
        assessment=assessment, snapshot=snapshot, result=result
    )
    # IBEE-R1 requires an explicit evidence descriptor. The adapter NEVER asserts
    # genuineness: the actual D4 application execution does not persist a D3
    # execution receipt, so no descriptor can be issued here (see
    # docs/term1/d5_c/IBEE_R1_PROVENANCE_COMPATIBILITY.md). Passing None makes
    # IBEE classify the material as UNVERIFIED and WITHHOLD the scientific
    # payload rather than assert an execution that cannot be proven.
    return render_explanation(
        payload, role="doctor", language=language, provenance=evidence_provenance()
    )


def render_doctor_explanation_pair(
    *,
    assessment: Any,
    snapshot: Any,
    result: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Both languages from ONE projection of the same persisted facts."""
    payload = build_doctor_presentation_input(
        assessment=assessment, snapshot=snapshot, result=result
    )
    from term1_explanations import render_explanation

    # IBEE-R1: both languages from ONE projection AND one evidence descriptor, so
    # the two renderings can never disagree about provenance.
    evidence = evidence_provenance()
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
