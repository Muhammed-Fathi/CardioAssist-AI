"""C2 canonical snapshot and assessment services (S1/S2/S3).

Builds the single canonical ``term1.c2.snapshot/v1`` envelope frozen in
``docs/term1/TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md`` §3,
persists it with its SHA-256 before the assessment row (schema spec §3.2/§3.3
write order), and serves the frozen role projections of S2/S3.

SAFE_SCOPE semantics (§8): manual S1 always terminates
``INFERENCE_UNAVAILABLE / real_ai_not_authorized`` with one terminal
``inference_attempt`` row, zero ``inference_result`` rows and zero adapter or
artifact access; ``ocr_confirmed`` fails closed with
``403 ocr_inference_not_authorized`` until EXC+A3 are ratified. S2/S3 are
score-free by construction: no code path here can read a result or build a
``research_output`` payload (A3+B gate).
"""

from __future__ import annotations

import copy
import json
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import constants, inference_lifecycle
from .audit import record
from .c2_authz import (
    require_active_consent,
    require_clinical_patient,
    require_owned_assignment,
)
from .crypto import sha256_hex
from .errors import ApiError, api_error
from .health_profile import canonical_bytes, verify_profile_digest
from .idempotency import canonical_public
from .models import (
    Assessment,
    AssessmentSnapshot,
    DoctorPatientAssignment,
    DoctorProfile,
    HealthProfile,
    InferenceAttempt,
    UserAccount,
)
from .panel import normalize_panel_fields, panel_contract_ok
from .timeutil import Clock, from_iso

if TYPE_CHECKING:  # import cycle: the storage layer imports the ORM models
    from ..storage.database import Database

__all__ = [
    "canonical_bytes",
    "snapshot_schema_definition",
    "snapshot_schema_sha256",
    "build_snapshot_envelope",
    "submit_assessment",
    "get_assessment",
    "list_assessments",
]

# ---------------------------------------------------------------------------
# Frozen snapshot schema definition (shared with Track 2; checkpoint §3.4)
# ---------------------------------------------------------------------------

_SNAPSHOT_SCHEMA_DEFINITION: dict[str, Any] = {
    "schema_version": constants.SNAPSHOT_SCHEMA_VERSION,
    "kind": "canonical-assessment-snapshot-envelope",
    "canonicalization": {
        "encoding": "utf-8",
        "sort_keys": True,
        "separators": [",", ":"],
        "allow_nan": False,
    },
    "keys": {
        "schema_version": {"const": constants.SNAPSHOT_SCHEMA_VERSION},
        "schema_sha256": {"type": "sha256-hex"},
        "assessment_id": {"type": "uuid"},
        "patient_id": {"type": "uuid"},
        "assignment_id": {"type": "uuid"},
        "consent_id": {"type": "uuid"},
        "health_profile_id": {"type": "uuid"},
        "panel": {
            "keys": {
                "panel_id": {"const": constants.PANEL_ID},
                "panel_version": {"const": constants.PANEL_VERSION},
                "panel_contract_sha256": {"type": "sha256-hex"},
            }
        },
        "source_contract_version": {"const": constants.SOURCE_CONTRACT_VERSION},
        "source_kind": {"enum": list(constants.SOURCE_KINDS)},
        "inputs": {
            "type": "object",
            "required": ["age", "sex", "cp", "trestbps", "restecg"],
            "field_order": ["age", "sex", "cp", "trestbps", "restecg"],
            "nullable_fields": ["trestbps", "restecg"],
        },
        "units": {
            "type": "object",
            "allowed_fields": ["age", "trestbps"],
            "tokens": {"age": "years", "trestbps": "mmHg"},
            "present_numerical_fields_only": True,
        },
        "missing_reasons": {
            "type": "object",
            "allowed_fields": ["age", "sex", "cp", "trestbps", "restecg"],
            "enum": sorted(
                ["not_measured", "not_available_at_time", "unknown", "not_provided"]
            ),
            "explicit_null_excludes": ["not_provided"],
        },
        "provenance": {
            "keys": {
                "source_contract_version": {"const": constants.SOURCE_CONTRACT_VERSION},
                "source_kind": {"enum": list(constants.SOURCE_KINDS)},
                "health_profile_id": {"type": "uuid"},
                "health_profile_sha256": {"type": "sha256-hex"},
                "provenance_fields": {
                    "type": "map",
                    "keys": ["age", "sex", "cp", "trestbps", "restecg"],
                    "value_enum": ["patient_manual", "ocr_confirmed"],
                    "keys_match_non_null_inputs": True,
                    "value_matches_source_kind": True,
                },
                "confirmed_values_sha256": {"type": "sha256-hex"},
            }
        },
        "attached_documents": {
            "type": "array",
            "max_items": 5,
            "unique_by": ["document_id", "binding_id"],
            "sort_keys": ["document_id", "binding_id"],
            "item_keys": [
                "binding_id",
                "document_id",
                "attachment_role",
                "extraction_id",
                "extraction_version",
                "document_sha256_at_bind",
                "extraction_confirmed_at",
                "confirmed_values_sha256",
            ],
            "item": {
                "binding_id": {"type": "uuid"},
                "document_id": {"type": "uuid"},
                "attachment_role": {"enum": list(constants.ATTACHMENT_ROLES)},
                "extraction_id": {"type": ["uuid", "null"]},
                "extraction_version": {"type": ["positive-integer", "null"]},
                "document_sha256_at_bind": {"type": "sha256-hex"},
                "extraction_confirmed_at": {"type": ["utc-iso8601", "null"]},
                "confirmed_values_sha256": {"type": ["sha256-hex", "null"]},
                "extraction_pair": "both-null-or-both-present",
            },
        },
    },
}


def snapshot_schema_definition() -> dict[str, Any]:
    """The frozen canonical schema-definition document (deep copy)."""
    return copy.deepcopy(_SNAPSHOT_SCHEMA_DEFINITION)


def snapshot_schema_sha256() -> str:
    """sha256(canonical(snapshot_schema_definition()))."""
    return sha256_hex(
        json.dumps(
            _SNAPSHOT_SCHEMA_DEFINITION,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    )


def _confirmed_values_sha256(
    *,
    inputs: dict[str, Any],
    units: dict[str, Any],
    missing_reasons: dict[str, Any],
    provenance_fields: dict[str, str],
) -> str:
    """sha256(canonical({inputs, units, missing_reasons, provenance_fields})) —
    one formula for both source kinds (checkpoint §3.3)."""
    return sha256_hex(
        canonical_public(
            {
                "inputs": inputs,
                "units": units,
                "missing_reasons": missing_reasons,
                "provenance_fields": provenance_fields,
            }
        )
    )


def build_snapshot_envelope(
    *,
    assessment_id: str,
    patient_id: str,
    assignment_id: str,
    consent_id: str,
    health_profile: HealthProfile,
    inputs: dict[str, Any],
    units: dict[str, Any],
    missing_reasons: dict[str, Any],
    source_kind: str,
    attached_documents: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble the canonical envelope (checkpoint §3.2)."""
    provenance_value = (
        "patient_manual"
        if source_kind == constants.SOURCE_KIND_MANUAL
        else "ocr_confirmed"
    )
    provenance_fields = {
        field: provenance_value
        for field in sorted(inputs)
        if inputs[field] is not None
    }
    sorted_documents = sorted(
        attached_documents,
        key=lambda item: (item["document_id"], item["binding_id"]),
    )
    envelope: dict[str, Any] = {
        "schema_version": constants.SNAPSHOT_SCHEMA_VERSION,
        "schema_sha256": snapshot_schema_sha256(),
        "assessment_id": assessment_id,
        "patient_id": patient_id,
        "assignment_id": assignment_id,
        "consent_id": consent_id,
        "health_profile_id": health_profile.health_profile_id,
        "panel": {
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            "panel_contract_sha256": constants.PANEL_CONTRACT_SHA256,
        },
        "source_contract_version": constants.SOURCE_CONTRACT_VERSION,
        "source_kind": source_kind,
        "inputs": inputs,
        "units": units,
        "missing_reasons": missing_reasons,
        "provenance": {
            "source_contract_version": constants.SOURCE_CONTRACT_VERSION,
            "source_kind": source_kind,
            "health_profile_id": health_profile.health_profile_id,
            "health_profile_sha256": health_profile.profile_sha256,
            "provenance_fields": provenance_fields,
            "confirmed_values_sha256": _confirmed_values_sha256(
                inputs=inputs,
                units=units,
                missing_reasons=missing_reasons,
                provenance_fields=provenance_fields,
            ),
        },
        "attached_documents": sorted_documents,
    }
    return envelope


def snapshot_digest(envelope: dict[str, Any]) -> str:
    """snapshot_sha256 = sha256(canonical UTF-8 snapshot_json)."""
    return sha256_hex(canonical_public(envelope))


def _canonical_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def _sha256_hex(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _verify_attached_document_bindings(
    session: Session,
    *,
    assessment: Assessment,
    descriptors: Any,
    source_kind: str,
) -> None:
    """Prove the persisted immutable bindings are exactly the snapshot list."""
    from ..term1_c2_documents import constants as document_constants
    from ..term1_c2_documents.models import (
        AssessmentDocument,
        DocumentExtraction,
        ExtractionField,
        MedicalDocument,
    )
    from ..term1_c2_documents.service import _sha256_text, confirmation_envelope

    expected_keys = {
        "binding_id", "document_id", "attachment_role", "extraction_id",
        "extraction_version", "document_sha256_at_bind", "extraction_confirmed_at",
        "confirmed_values_sha256",
    }
    if not isinstance(descriptors, list) or len(descriptors) > document_constants.MAX_ATTACHMENTS_PER_ASSESSMENT:
        raise ValueError("snapshot attachment list is invalid")
    if descriptors != sorted(
        descriptors,
        key=lambda item: (item["document_id"], item["binding_id"])
        if isinstance(item, dict) and "document_id" in item and "binding_id" in item
        else ("", ""),
    ):
        raise ValueError("snapshot attachment order is not canonical")

    bindings = session.execute(
        select(AssessmentDocument).where(
            AssessmentDocument.assessment_id == assessment.assessment_id
        )
    ).scalars().all()
    if len(bindings) != len(descriptors):
        raise ValueError("snapshot and persisted binding counts differ")
    by_binding_id = {row.binding_id: row for row in bindings}
    if len(by_binding_id) != len(bindings):
        raise ValueError("duplicate persisted binding id")

    seen_documents: set[str] = set()
    for descriptor in descriptors:
        if not isinstance(descriptor, dict) or set(descriptor) != expected_keys:
            raise ValueError("snapshot attachment descriptor keys differ")
        binding_id = descriptor["binding_id"]
        document_id = descriptor["document_id"]
        role = descriptor["attachment_role"]
        extraction_id = descriptor["extraction_id"]
        extraction_version = descriptor["extraction_version"]
        digest = descriptor["document_sha256_at_bind"]
        if (
            not _canonical_uuid(binding_id)
            or not _canonical_uuid(document_id)
            or document_id in seen_documents
            or role not in document_constants.ATTACHMENT_ROLES
            or not _sha256_hex(digest)
            or (extraction_id is None) != (extraction_version is None)
            or (extraction_id is not None and not _canonical_uuid(extraction_id))
            or (extraction_version is not None and (
                not isinstance(extraction_version, int)
                or isinstance(extraction_version, bool)
                or extraction_version < 1
            ))
        ):
            raise ValueError("snapshot attachment identity is invalid")
        seen_documents.add(document_id)

        binding = by_binding_id.get(binding_id)
        if (
            binding is None
            or binding.assessment_id != assessment.assessment_id
            or binding.patient_id != assessment.patient_id
            or binding.document_id != document_id
            or binding.attachment_role != role
            or binding.extraction_id != extraction_id
            or binding.extraction_version != extraction_version
            or binding.document_sha256_at_bind != digest
        ):
            raise ValueError("persisted binding differs from snapshot descriptor")

        document = session.get(MedicalDocument, document_id)
        if (
            document is None
            or document.patient_id != assessment.patient_id
            or document.upload_status != document_constants.UPLOAD_STORED
            or document.content_sha256 != digest
            or document.fixture_file_sha256 != digest
        ):
            raise ValueError("bound document identity or digest differs")
        expected_role = (
            document_constants.ROLE_UNRELATED_LAB
            if document.document_kind == document_constants.DOC_KIND_LABS
            else document_constants.ROLE_SUPPORTING
        )
        if role == document_constants.ROLE_OCR_SOURCE:
            if (
                source_kind != constants.SOURCE_KIND_OCR_CONFIRMED
                or document.document_kind != document_constants.DOC_KIND_RESTING
            ):
                raise ValueError("OCR source role is inconsistent with snapshot provenance")
        elif role != expected_role:
            raise ValueError("manual attachment role is inconsistent with document kind")

        extraction_confirmed_at = None
        confirmed_values_sha256 = None
        if extraction_id is not None:
            extraction = session.get(DocumentExtraction, extraction_id)
            if (
                extraction is None
                or extraction.document_id != document_id
                or extraction.extraction_version != extraction_version
                or extraction.document_sha256 != digest
                or not extraction.is_confirmed
                or extraction.confirmed_at is None
                or extraction.confirmed_values_sha256 is None
            ):
                raise ValueError("bound extraction identity or confirmation differs")
            fields = session.execute(
                select(ExtractionField).where(
                    ExtractionField.extraction_id == extraction_id,
                    ExtractionField.document_id == document_id,
                )
            ).scalars().all()
            rebuilt = confirmation_envelope(fields)
            if (
                rebuilt != extraction.confirmed_envelope_json
                # C2 digests the canonical JSON text; ``sha256_hex`` expects a str
                # and raises AttributeError on the snapshot's canonical BYTES. This
                # branch was unreachable before the OCR intake existed, so the
                # mismatch never surfaced: any confirmed extraction would have
                # failed with an internal error rather than a clean refusal.
                or _sha256_text(rebuilt) != extraction.confirmed_values_sha256
            ):
                raise ValueError("confirmed extraction digest differs")
            if role == document_constants.ROLE_OCR_SOURCE:
                if extraction.template_id != document_constants.TEMPLATE_RESTING:
                    raise ValueError("OCR source is not the resting report template")
            extraction_confirmed_at = extraction.confirmed_at
            confirmed_values_sha256 = extraction.confirmed_values_sha256
        elif role == document_constants.ROLE_OCR_SOURCE:
            raise ValueError("OCR source binding lacks a confirmed extraction")

        if (
            descriptor["extraction_confirmed_at"] != extraction_confirmed_at
            or descriptor["confirmed_values_sha256"] != confirmed_values_sha256
        ):
            raise ValueError("snapshot extraction provenance differs")


def _verify_snapshot_integrity(session: Session, assessment: Assessment) -> AssessmentSnapshot:
    """Verify the full pinned envelope, row identity and canonical digests.

    This runs on every S2/S3 read and immediately before dispatch. A matching
    outer hash is not enough: all envelope identities, profile provenance,
    panel values, stage completeness and the schema-definition digest are
    checked independently so a self-consistent but wrong document fails closed.
    Every attachment descriptor is checked against the immutable binding row,
    the owned stored document and any confirmed extraction provenance.
    """
    snapshot = session.execute(
        select(AssessmentSnapshot).where(
            AssessmentSnapshot.snapshot_id == assessment.snapshot_id,
            AssessmentSnapshot.patient_id == assessment.patient_id,
        )
    ).scalar_one_or_none()
    if snapshot is None:
        raise api_error("internal_error")

    try:
        envelope = snapshot.snapshot_json
        if not isinstance(envelope, dict) or set(envelope) != {
            "schema_version",
            "schema_sha256",
            "assessment_id",
            "patient_id",
            "assignment_id",
            "consent_id",
            "health_profile_id",
            "panel",
            "source_contract_version",
            "source_kind",
            "inputs",
            "units",
            "missing_reasons",
            "provenance",
            "attached_documents",
        }:
            raise ValueError("snapshot envelope keys mismatch")
        if (
            not _canonical_uuid(assessment.assessment_id)
            or not _canonical_uuid(assessment.patient_id)
            or not _canonical_uuid(assessment.assignment_id)
            or not _canonical_uuid(assessment.consent_id)
            or not _canonical_uuid(assessment.health_profile_id)
            or not _canonical_uuid(snapshot.snapshot_id)
            or envelope["assessment_id"] != assessment.assessment_id
            or envelope["patient_id"] != assessment.patient_id
            or envelope["assignment_id"] != assessment.assignment_id
            or envelope["consent_id"] != assessment.consent_id
            or envelope["health_profile_id"] != assessment.health_profile_id
            or snapshot.health_profile_id != assessment.health_profile_id
        ):
            raise ValueError("snapshot identity mismatch")
        if (
            envelope["schema_version"] != constants.SNAPSHOT_SCHEMA_VERSION
            or not _sha256_hex(envelope["schema_sha256"])
            or envelope["schema_sha256"] != snapshot_schema_sha256()
            or snapshot.schema_version != constants.SNAPSHOT_SCHEMA_VERSION
            or snapshot.schema_sha256 != envelope["schema_sha256"]
        ):
            raise ValueError("snapshot schema mismatch")

        panel = envelope["panel"]
        if not isinstance(panel, dict) or set(panel) != {
            "panel_id",
            "panel_version",
            "panel_contract_sha256",
        }:
            raise ValueError("snapshot panel keys mismatch")
        if (
            panel["panel_id"] != constants.PANEL_ID
            or panel["panel_version"] != constants.PANEL_VERSION
            or panel["panel_contract_sha256"] != constants.PANEL_CONTRACT_SHA256
            or snapshot.panel_id != panel["panel_id"]
            or snapshot.panel_version != panel["panel_version"]
            or snapshot.panel_contract_sha256 != panel["panel_contract_sha256"]
            or assessment.panel_id != panel["panel_id"]
            or assessment.panel_version != panel["panel_version"]
        ):
            raise ValueError("snapshot panel identity mismatch")

        source_kind = envelope["source_kind"]
        if (
            source_kind not in constants.SOURCE_KINDS
            or envelope["source_contract_version"] != constants.SOURCE_CONTRACT_VERSION
            or snapshot.source_contract_version != envelope["source_contract_version"]
            or snapshot.source_kind != source_kind
            or assessment.source_contract_version != envelope["source_contract_version"]
            or assessment.source_kind != source_kind
        ):
            raise ValueError("snapshot source identity mismatch")

        inputs, units, missing_reasons, stage_complete = normalize_panel_fields(
            envelope["inputs"],
            envelope["units"],
            envelope["missing_reasons"],
            allow_absent_mandatory=False,
            strict_reasons=True,
            allow_structural_null=True,
        )
        if (
            inputs != envelope["inputs"]
            or units != envelope["units"]
            or missing_reasons != envelope["missing_reasons"]
            or bool(assessment.stage_complete) is not stage_complete
        ):
            raise ValueError("snapshot panel payload mismatch")

        profile = session.execute(
            select(HealthProfile).where(
                HealthProfile.health_profile_id == snapshot.health_profile_id,
                HealthProfile.patient_id == snapshot.patient_id,
            )
        ).scalar_one_or_none()
        if profile is None:
            raise ValueError("pinned profile missing")
        verify_profile_digest(profile)
        if (
            profile.status == constants.HEALTH_PROFILE_DRAFT
            or not all(
                profile.fields_json["inputs"].get(field) is not None
                for field in ("age", "sex", "cp")
            )
        ):
            raise ValueError("pinned profile is incomplete")

        provenance = envelope["provenance"]
        if not isinstance(provenance, dict) or set(provenance) != {
            "source_contract_version",
            "source_kind",
            "health_profile_id",
            "health_profile_sha256",
            "provenance_fields",
            "confirmed_values_sha256",
        }:
            raise ValueError("snapshot provenance keys mismatch")
        expected_source = (
            "patient_manual"
            if source_kind == constants.SOURCE_KIND_MANUAL
            else "ocr_confirmed"
        )
        expected_fields = {
            field: expected_source
            for field in sorted(inputs)
            if inputs[field] is not None
        }
        if (
            provenance["source_contract_version"] != constants.SOURCE_CONTRACT_VERSION
            or provenance["source_kind"] != source_kind
            or provenance["health_profile_id"] != profile.health_profile_id
            or provenance["health_profile_sha256"] != profile.profile_sha256
            or not _sha256_hex(provenance["health_profile_sha256"])
            or provenance["provenance_fields"] != expected_fields
            or not _sha256_hex(provenance["confirmed_values_sha256"])
            or provenance["confirmed_values_sha256"]
            != _confirmed_values_sha256(
                inputs=inputs,
                units=units,
                missing_reasons=missing_reasons,
                provenance_fields=expected_fields,
            )
        ):
            raise ValueError("snapshot provenance mismatch")

        _verify_attached_document_bindings(
            session,
            assessment=assessment,
            descriptors=envelope["attached_documents"],
            source_kind=source_kind,
        )
        if (
            not _sha256_hex(snapshot.snapshot_sha256)
            or snapshot_digest(envelope) != snapshot.snapshot_sha256
        ):
            raise ValueError("snapshot digest mismatch")
    except (ApiError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise api_error("internal_error") from None
    return snapshot


def _latest_attempt_id(session: Session, assessment_id: str) -> str:
    attempt = session.execute(
        select(InferenceAttempt)
        .where(InferenceAttempt.assessment_id == assessment_id)
        .order_by(InferenceAttempt.generation.desc(), InferenceAttempt.leased_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if attempt is None:
        # Every assessment created by S1 owns at least one attempt row.
        raise api_error("internal_error")
    return attempt.attempt_id


# ---------------------------------------------------------------------------
# D5-C — server-side read of a patient-confirmed OCR extraction
# ---------------------------------------------------------------------------


def _resolve_confirmed_ocr_inputs(
    session: Session,
    *,
    patient_id: str,
    document_id: Any,
    extraction_id: Any,
    extraction_version: Any,
) -> dict[str, Any]:
    """Read the five panel values from the durable, patient-confirmed extraction.

    This is the whole point of the OCR candidate: the values come from the
    database, not the request. The caller names an *identity*; every value is
    re-derived here and re-verified against the rows C2 already persisted.

    Verification performed, in order:
      1. the document is owned by this patient, is STORED, and its stored content
         digest equals the approved fixture digest;
      2. the extraction belongs to that exact document, at the named version, is
         confirmed, and is digest-consistent with its persisted field children;
      3. every child field carries the C2 patient-confirmation provenance (an
         extraction is never accepted as if it were manual entry);
      4. the confirmed values cover exactly the five DA-A2 fields.

    Failures are deliberately non-enumerating: a caller learns only that the
    named OCR source is not acceptable, never which check failed or whether the
    document exists.
    """
    from ..term1_c2_documents import constants as document_constants
    from ..term1_c2_documents.models import (
        DocumentExtraction,
        ExtractionField,
        MedicalDocument,
    )
    from ..term1_c2_documents.service import _sha256_text, confirmation_envelope
    from . import ocr_inference_authorization as ocr_constants

    if (
        not isinstance(document_id, str)
        or not document_id
        or not isinstance(extraction_id, str)
        or not extraction_id
        or not isinstance(extraction_version, int)
        or extraction_version < 1
    ):
        raise api_error("ocr_source_not_acceptable")

    document = session.get(MedicalDocument, document_id)
    if (
        document is None
        or document.patient_id != patient_id
        or document.upload_status != document_constants.UPLOAD_STORED
        or document.content_sha256 is None
        or document.content_sha256 != document.fixture_file_sha256
        or document.document_kind != document_constants.DOC_KIND_RESTING
        or document.fixture_template_id != document_constants.TEMPLATE_RESTING
    ):
        raise api_error("ocr_source_not_acceptable")

    extraction = session.get(DocumentExtraction, extraction_id)
    if (
        extraction is None
        or extraction.document_id != document_id
        or extraction.extraction_version != extraction_version
        or extraction.document_sha256 != document.content_sha256
        or not extraction.is_confirmed
        or extraction.confirmed_at is None
        or extraction.confirmed_values_sha256 is None
        or extraction.template_id != document_constants.TEMPLATE_RESTING
    ):
        raise api_error("ocr_source_not_acceptable")

    fields = (
        session.execute(
            select(ExtractionField).where(
                ExtractionField.extraction_id == extraction_id,
                ExtractionField.document_id == document_id,
            )
        )
        .scalars()
        .all()
    )
    # Reconstruct and verify the confirmation digest from the children BEFORE
    # trusting any value, so an altered child cannot supply a substituted input.
    rebuilt = confirmation_envelope(fields)
    if (
        rebuilt != extraction.confirmed_envelope_json
        # The confirmed digest is over C2's canonical JSON, not the snapshot's
        # canonical bytes: reusing the wrong helper silently mis-verifies.
        or _sha256_text(rebuilt) != extraction.confirmed_values_sha256
    ):
        raise api_error("ocr_source_not_acceptable")

    allowed = set(ocr_constants.SUPPORTED_FIELDS)
    for field in fields:
        if field.confirmed_value_json is not None and field.field_provenance not in (
            document_constants.PROV_OCR_CONFIRMED,
        ):
            raise api_error("ocr_source_not_acceptable")

    inputs = dict(rebuilt["confirmed_inputs"])
    units = dict(rebuilt["units"])
    missing_reasons = dict(rebuilt["missing_reasons"])
    if set(inputs) - allowed:
        raise api_error("ocr_source_not_acceptable")
    if not inputs:
        raise api_error("ocr_source_not_acceptable")
    return {"inputs": inputs, "units": units, "missing_reasons": missing_reasons}


# ---------------------------------------------------------------------------
# S1 — POST /v1/assessments
# ---------------------------------------------------------------------------


def submit_assessment(
    session: Session,
    *,
    clock: Clock,
    account: UserAccount,
    body: dict[str, Any],
    document_service_provider: Callable[[], Any] | None = None,
    pending_dispatch: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Create snapshot + assessment + terminal attempt in one transaction.

    ``pending_dispatch`` (D4-R1 F03) is an optional OUT-parameter: when an
    educational worker is configured it receives the three dispatch identifiers,
    and the CALLER must hand them to :func:`finalize_educational_dispatch` after
    this transaction commits. Until then the attempt simply stays
    ``INFERENCE_RUNNING``, exactly as a dispatched-but-unanswered attempt does.
    """
    profile = require_clinical_patient(session, account=account)
    patient_id = profile.patient_id

    # Strict input_mode XOR (also enforced by the request schema).
    #
    # D5-C: this is a real BRANCH, not a decision followed by an unconditional
    # manual rejection. D5-B asked the gate for permission and then required
    # INPUT_MODE_MANUAL anyway, so even a permitting decision fell through to
    # ``validation_failed``. The two modes now have separate intake paths and
    # converge only after each has produced the SAME canonical normalised inputs.
    input_mode = body.get("input_mode")
    ocr_bound_document_id: str | None = None
    ocr_extraction_id: str | None = None
    ocr_extraction_version: int | None = None

    if input_mode == constants.INPUT_MODE_MANUAL:
        if body.get("ocr_source") is not None:
            # Manual intake must not carry an OCR binding.
            raise api_error("validation_failed")
        panel_input = body.get("panel_input")
        if not isinstance(panel_input, dict):
            raise api_error("validation_failed")
    elif input_mode == constants.INPUT_MODE_OCR_CONFIRMED:
        # EXC-TERM1-OCR-DEMO-V1 and A3 remain PENDING. The decision reads ONLY
        # durable rows; there is no request flag, environment switch or caller
        # assertion that can produce a permitting decision, so the default answer
        # and the served refusal stay exactly as before.
        from . import ocr_inference_authorization as ocr_auth

        # AUTHORIZATION PRECEDES PAYLOAD VALIDATION, deliberately. The refusal is
        # a fixed 403 with no detail, so a caller cannot probe the OCR payload
        # rules of a feature that is not authorized. Only once the decision is
        # permitting does the shape of ``ocr_source`` matter.
        ocr_source = body.get("ocr_source")
        if isinstance(ocr_source, dict):
            ocr_bound_document_id = ocr_source.get("document_id")
            ocr_extraction_id = ocr_source.get("extraction_id")
            ocr_extraction_version = ocr_source.get("extraction_version")
        decision = ocr_auth.ocr_inference_decision(
            session,
            document_id=ocr_bound_document_id,
            extraction_id=ocr_extraction_id,
            extraction_version=ocr_extraction_version,
        )
        if not ocr_auth.is_permitted(decision):
            raise api_error("ocr_inference_not_authorized")
        if not isinstance(ocr_source, dict):
            raise api_error("validation_failed")
    else:
        raise api_error("validation_failed")

    consent = require_active_consent(session, patient_id=patient_id)
    assignment = require_owned_assignment(
        session,
        assignment_id=str(body.get("assignment_id")),
        patient_id=patient_id,
    )

    # Active COMPLETE profile pin (404 / 409 / 422 order per API spec §2.1).
    health_profile_id = body.get("health_profile_id")
    if not isinstance(health_profile_id, str):
        raise api_error("validation_failed")
    pinned = session.execute(
        select(HealthProfile).where(
            HealthProfile.health_profile_id == health_profile_id,
            HealthProfile.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    if pinned is None:
        raise api_error("health_profile_not_found")
    if pinned.superseded_at is not None:
        raise api_error("health_profile_superseded")
    if pinned.status != constants.HEALTH_PROFILE_COMPLETE:
        raise api_error("health_profile_incomplete")
    verify_profile_digest(pinned)

    if not panel_contract_ok(body.get("panel_id"), body.get("panel_version")):
        raise api_error("invalid_panel_input")

    if input_mode == constants.INPUT_MODE_OCR_CONFIRMED:
        # D5-C: the five feature values are READ FROM THE SERVER, never from the
        # caller. ``ocr_source`` names only identities; any value the caller put
        # in ``panel_input`` is ignored rather than merged, so there is no field a
        # caller could substitute.
        resolved = _resolve_confirmed_ocr_inputs(
            session,
            patient_id=patient_id,
            document_id=ocr_bound_document_id,
            extraction_id=ocr_extraction_id,
            extraction_version=ocr_extraction_version,
        )
        inputs = resolved["inputs"]
        units = resolved["units"]
        missing_reasons = resolved["missing_reasons"]
        inputs, units, missing_reasons, stage_complete = normalize_panel_fields(
            inputs,
            units,
            missing_reasons,
            allow_absent_mandatory=False,
            strict_reasons=True,
        )
    else:
        inputs, units, missing_reasons, stage_complete = normalize_panel_fields(
            panel_input.get("inputs") or {},
            panel_input.get("units") or {},
            panel_input.get("missing_reasons") or {},
            allow_absent_mandatory=False,
            strict_reasons=True,
        )

    # S1 attachment resolution is deliberately before canonical snapshot
    # construction. Allocate the immutable binding identities first, then
    # authorize the caller's exact documents and verify their stored bytes and
    # digests through Track 2's service. A manual submission only binds reports;
    # it never adopts OCR values as panel inputs (OCR inference remains denied).
    from ..term1_c2_documents import constants as document_constants
    from ..term1_c2_documents.models import MedicalDocument

    # The provenance the whole submission will carry. Decided from the AUTHORIZED
    # mode before any binding is resolved, so the binding role, the snapshot
    # envelope and the assessment row cannot disagree with each other.
    effective_source_kind = (
        constants.SOURCE_KIND_OCR_CONFIRMED
        if input_mode == constants.INPUT_MODE_OCR_CONFIRMED
        else constants.SOURCE_KIND_MANUAL
    )

    attached_document_ids = body.get("attached_document_ids", [])
    if (
        not isinstance(attached_document_ids, list)
        or len(attached_document_ids) > document_constants.MAX_ATTACHMENTS_PER_ASSESSMENT
        or any(not isinstance(document_id, str) or not document_id for document_id in attached_document_ids)
        or len(set(attached_document_ids)) != len(attached_document_ids)
    ):
        raise api_error("validation_failed")

    document_service = None
    attached_documents: list[dict[str, Any]] = []
    binding_requests = [
        {"document_id": document_id, "binding_id": str(uuid.uuid4())}
        for document_id in sorted(attached_document_ids)
    ]
    for request_binding in binding_requests:
        document = session.get(MedicalDocument, request_binding["document_id"])
        if (
            document is None
            or document.patient_id != patient_id
            or document.upload_status != document_constants.UPLOAD_STORED
            or document.content_sha256 is None
        ):
            # One non-enumerating response for missing, wrong-owner and
            # non-stored documents. The service repeats authorization before
            # reading bytes and again before inserting the binding.
            raise api_error("document_not_found")
    if binding_requests:
        if document_service_provider is None:
            raise api_error("document_not_found")
        document_service = document_service_provider()
        for request_binding in binding_requests:
            is_ocr_source = (
                input_mode == constants.INPUT_MODE_OCR_CONFIRMED
                and request_binding["document_id"] == ocr_bound_document_id
            )
            if is_ocr_source:
                attached_documents.append(
                    document_service.resolve_assessment_document_binding(
                        session,
                        patient_id=patient_id,
                        document_id=request_binding["document_id"],
                        binding_id=request_binding["binding_id"],
                        attachment_role=document_constants.ROLE_OCR_SOURCE,
                        extraction_id=ocr_extraction_id,
                        extraction_version=ocr_extraction_version,
                    )
                )
            else:
                attached_documents.append(
                    document_service.resolve_assessment_document_binding(
                        session,
                        patient_id=patient_id,
                        document_id=request_binding["document_id"],
                        binding_id=request_binding["binding_id"],
                    )
                )

    reassessment_of_id = body.get("reassessment_of_id")
    reassessment_reason = body.get("reassessment_reason")
    if reassessment_of_id is None:
        if reassessment_reason is not None:
            raise api_error("validation_failed")
    else:
        if not isinstance(reassessment_reason, str) or not (
            1 <= len(reassessment_reason) <= 128
        ):
            raise api_error("validation_failed")
        target = session.execute(
            select(Assessment).where(
                Assessment.assessment_id == reassessment_of_id,
                Assessment.patient_id == patient_id,
                Assessment.assignment_id == assignment.assignment_id,
            )
        ).scalar_one_or_none()
        if target is None:
            raise api_error("assessment_not_found")

    now = clock.now_iso()
    assessment_id = str(uuid.uuid4())
    snapshot_id = str(uuid.uuid4())
    envelope = build_snapshot_envelope(
        assessment_id=assessment_id,
        patient_id=patient_id,
        assignment_id=assignment.assignment_id,
        consent_id=consent.consent_id,
        health_profile=pinned,
        inputs=inputs,
        units=units,
        missing_reasons=missing_reasons,
        source_kind=effective_source_kind,
        attached_documents=attached_documents,
    )
    snapshot_sha256 = snapshot_digest(envelope)

    session.add(
        AssessmentSnapshot(
            snapshot_id=snapshot_id,
            patient_id=patient_id,
            health_profile_id=pinned.health_profile_id,
            panel_id=constants.PANEL_ID,
            panel_version=constants.PANEL_VERSION,
            panel_contract_sha256=constants.PANEL_CONTRACT_SHA256,
            schema_version=constants.SNAPSHOT_SCHEMA_VERSION,
            schema_sha256=envelope["schema_sha256"],
            source_contract_version=constants.SOURCE_CONTRACT_VERSION,
            source_kind=effective_source_kind,
            snapshot_json=envelope,
            snapshot_sha256=snapshot_sha256,
            created_at=now,
        )
    )
    session.flush()

    assessment = Assessment(
        assessment_id=assessment_id,
        patient_id=patient_id,
        health_profile_id=pinned.health_profile_id,
        snapshot_id=snapshot_id,
        assignment_id=assignment.assignment_id,
        consent_id=envelope["consent_id"],
        reassessment_of_id=reassessment_of_id,
        reassessment_reason=reassessment_reason,
        panel_id=constants.PANEL_ID,
        panel_version=constants.PANEL_VERSION,
        source_contract_version=constants.SOURCE_CONTRACT_VERSION,
        source_kind=effective_source_kind,
        stage_complete=stage_complete,
        status=constants.ASSESSMENT_INPUT_VALIDATED,
        reason_code=None,
        active_attempt_id=None,
        current_generation=0,
        current_result_id=None,
        review_state=constants.REVIEW_NOT_REVIEWED,
        review_version=0,
        created_at=now,
        updated_at=now,
    )
    session.add(assessment)
    session.flush()

    # Persist the exact preallocated bindings inside the same transaction as the
    # assessment and snapshot. The service repeats authorization and digest
    # verification and rejects any field that differs from the snapshot plan.
    if attached_documents:
        if document_service is None:  # defensive invariant; provider ran above
            raise api_error("internal_error")
        for descriptor in attached_documents:
            document_service.persist_assessment_document_binding(
                session,
                assessment_id=assessment_id,
                patient_id=patient_id,
                descriptor=descriptor,
            )
        session.flush()

    # Re-read and validate the persisted canonical envelope and binding rows
    # before any inference lifecycle transition. This catches serialization,
    # identity or relationship drift before SAFE_SCOPE termination commits.
    persisted_snapshot = _verify_snapshot_integrity(session, assessment)
    snapshot_sha256 = persisted_snapshot.snapshot_sha256

    # Durable attempt. Under SAFE_SCOPE the attempt is immediately terminated
    # ``INFERENCE_UNAVAILABLE`` and no artifact is ever touched. When the
    # operator has configured a local educational worker (D4-R1) the attempt is
    # left ``INFERENCE_RUNNING`` and handed to that isolated process — but only
    # AFTER this transaction commits (see ``finalize_educational_dispatch``),
    # because the worker owns its own write transaction and SQLite holds a
    # single writer. A refusal anywhere still terminates the attempt exactly as
    # before and persists NO result.
    attempt = inference_lifecycle.begin_attempt(
        session,
        clock=clock,
        assessment=assessment,
        snapshot_sha256=snapshot_sha256,
    )
    from . import educational_dispatch

    dispatch_pointer: dict[str, str] | None = None
    if not educational_dispatch.educational_execution_enabled():
        inference_lifecycle.complete_unavailable(
            session,
            clock=clock,
            attempt_id=attempt.attempt_id,
            reason_code=constants.REASON_REAL_AI_NOT_AUTHORIZED,
            worker_id=attempt.worker_id,
            fence_token=attempt.fence_token,
            actor_user_id=account.user_id,
        )
    else:
        dispatch_pointer = educational_dispatch.build_dispatch_pointer(
            assessment=assessment, attempt=attempt
        )

    record(
        session,
        clock=clock,
        event_type=constants.EVENT_ASSESSMENT_CREATED,
        outcome=constants.OUTCOME_SUCCESS,
        subject_type=constants.SUBJECT_ASSESSMENT,
        subject_id=assessment.assessment_id,
        actor_user_id=account.user_id,
        payload={
            "assignment_id": assessment.assignment_id,
            "snapshot_id": assessment.snapshot_id,
            "status": assessment.status,
            "reason_code": assessment.reason_code,
            "input_mode": input_mode,
        },
    )

    if pending_dispatch is not None and dispatch_pointer is not None:
        # An OUT-parameter filled inside the caller's transaction and acted on
        # only after it commits. No module-level state, so concurrent requests
        # cannot observe each other's pointer.
        pending_dispatch.update(dispatch_pointer)
    return {
        "contract_version": "v1",
        "assessment_id": assessment.assessment_id,
        "assignment_id": assessment.assignment_id,
        "health_profile_id": assessment.health_profile_id,
        "snapshot_id": assessment.snapshot_id,
        "snapshot_sha256": snapshot_sha256,
        "panel_id": assessment.panel_id,
        "panel_version": assessment.panel_version,
        "source_contract_version": assessment.source_contract_version,
        "source_kind": assessment.source_kind,
        "status": assessment.status,
        "reason_code": assessment.reason_code,
        "attempt_id": attempt.attempt_id,
        "review_state": assessment.review_state,
        "created_at": assessment.created_at,
    }


# ---------------------------------------------------------------------------
# S2 — GET /v1/assessments/{assessment_id}
# ---------------------------------------------------------------------------


def _patient_projection(assessment: Assessment) -> dict[str, Any]:
    return {
        "contract_version": "v1",
        "assessment_id": assessment.assessment_id,
        "status": assessment.status,
        "reason_code": assessment.reason_code,
        "created_at": assessment.created_at,
        "review_state": assessment.review_state,
        "research_output": None,
    }


def _doctor_projection(
    assessment: Assessment, snapshot: AssessmentSnapshot
) -> dict[str, Any]:
    envelope = snapshot.snapshot_json
    return {
        "contract_version": "v1",
        "assessment_id": assessment.assessment_id,
        "assignment_id": assessment.assignment_id,
        "health_profile_id": assessment.health_profile_id,
        "snapshot_id": assessment.snapshot_id,
        "snapshot_sha256": snapshot.snapshot_sha256,
        "panel_id": assessment.panel_id,
        "panel_version": assessment.panel_version,
        "source_contract_version": assessment.source_contract_version,
        "source_kind": assessment.source_kind,
        "status": assessment.status,
        "reason_code": assessment.reason_code,
        "inputs": envelope["inputs"],
        "units": envelope["units"],
        "missing_reasons": envelope["missing_reasons"],
        "attached_documents": envelope["attached_documents"],
        "review_state": assessment.review_state,
        "review_version": assessment.review_version,
        "research_output": None,
        "created_at": assessment.created_at,
        "updated_at": assessment.updated_at,
    }


def get_assessment(
    session: Session,
    *,
    clock: Clock,
    account: UserAccount,
    assessment_id: str,
) -> dict[str, Any]:
    if account.role == constants.ROLE_ADMIN:
        raise api_error("admin_clinical_content_forbidden")

    if account.role == constants.ROLE_PATIENT:
        profile = require_clinical_patient(session, account=account)
        assessment = session.execute(
            select(Assessment).where(
                Assessment.assessment_id == assessment_id,
                Assessment.patient_id == profile.patient_id,
            )
        ).scalar_one_or_none()
        if assessment is None:
            raise api_error("assessment_not_found")
        _verify_snapshot_integrity(session, assessment)
        return _patient_projection(assessment)

    if account.role == constants.ROLE_DOCTOR:
        assessment = session.execute(
            select(Assessment).where(
                Assessment.assessment_id == assessment_id
            )
        ).scalar_one_or_none()
        doctor = session.execute(
            select(DoctorProfile).where(DoctorProfile.user_id == account.user_id)
        ).scalar_one_or_none()
        if doctor is None:
            raise api_error("role_profile_mismatch")
        if assessment is None:
            raise api_error("assessment_not_found")
        assignment = session.execute(
            select(DoctorPatientAssignment).where(
                DoctorPatientAssignment.assignment_id
                == assessment.assignment_id,
                DoctorPatientAssignment.doctor_id == doctor.doctor_id,
            )
        ).scalar_one_or_none()
        # Wrong doctor, revoked assignment or unassigned access are the
        # identical non-enumerating 404 (P-14).
        if (
            assignment is None
            or assignment.revoked_at is not None
            or assignment.patient_id != assessment.patient_id
        ):
            raise api_error("assessment_not_found")
        snapshot = _verify_snapshot_integrity(session, assessment)
        return _doctor_projection(assessment, snapshot)

    raise api_error("forbidden")


# ---------------------------------------------------------------------------
# S3 — GET /v1/me/assessments
# ---------------------------------------------------------------------------


def _parse_limit(raw: str | None) -> int:
    if raw is None:
        return 20
    try:
        limit = int(raw)
    except ValueError:
        raise api_error("malformed_request") from None
    if not 1 <= limit <= 100:
        raise api_error("malformed_request")
    return limit


def _parse_cursor(raw: str | None) -> tuple[str, str] | None:
    if raw is None or raw == "":
        return None
    parts = raw.split("|")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise api_error("malformed_request")
    try:
        from_iso(parts[0])
    except ValueError:
        raise api_error("malformed_request") from None
    return parts[0], parts[1]


def list_assessments(
    session: Session,
    *,
    clock: Clock,
    account: UserAccount,
    limit_raw: str | None,
    cursor_raw: str | None,
) -> dict[str, Any]:
    profile = require_clinical_patient(session, account=account)
    limit = _parse_limit(limit_raw)
    cursor = _parse_cursor(cursor_raw)

    query = select(Assessment).where(
        Assessment.patient_id == profile.patient_id
    )
    if cursor is not None:
        created_at, assessment_id = cursor
        query = query.where(
            (Assessment.created_at < created_at)
            | (
                (Assessment.created_at == created_at)
                & (Assessment.assessment_id < assessment_id)
            )
        )
    query = query.order_by(
        Assessment.created_at.desc(), Assessment.assessment_id.desc()
    ).limit(limit + 1)
    rows = list(session.execute(query).scalars().all())

    has_more = len(rows) > limit
    rows = rows[:limit]
    items: list[dict[str, Any]] = []
    for assessment in rows:
        _verify_snapshot_integrity(session, assessment)
        items.append(
            {
                "assessment_id": assessment.assessment_id,
                "assignment_id": assessment.assignment_id,
                "panel_id": assessment.panel_id,
                "panel_version": assessment.panel_version,
                "status": assessment.status,
                "reason_code": assessment.reason_code,
                "source_kind": assessment.source_kind,
                "attempt_id": _latest_attempt_id(
                    session, assessment.assessment_id
                ),
                "review_state": assessment.review_state,
                "created_at": assessment.created_at,
            }
        )
    next_cursor = (
        f"{items[-1]['created_at']}|{items[-1]['assessment_id']}"
        if has_more and items
        else None
    )
    return {
        "contract_version": "v1",
        "items": items,
        "next_cursor": next_cursor,
    }


def finalize_educational_dispatch(
    database: Database,
    *,
    clock: Clock,
    pointer: dict[str, str],
    actor_user_id: str,
) -> dict[str, Any]:
    """Hand a committed attempt to the isolated educational worker (D4-R1 F03).

    Called AFTER the submission transaction commits, never inside it: the worker
    opens its own write transaction and SQLite permits one writer, so dispatching
    while the request transaction is open would deadlock.

    Every outcome is honest:

    * the worker persisted a ``PENDING_REVIEW`` result for THIS attempt -> report
      it, and record a success audit row;
    * anything else (no worker, refusal, invalid response) -> terminate the
      attempt ``INFERENCE_UNAVAILABLE`` with the existing SAFE_SCOPE reason and
      record a refusal audit row. No result row exists in that case.

    This function is ML-free by contract: the worker owns the ML dependencies and
    this process never imports them.
    """
    from . import educational_dispatch
    from .inference_lifecycle import complete_unavailable
    from .tx import write_transaction

    outcome = None
    refusal_code = "educational_worker_not_configured"
    try:
        # ``database`` is passed so the dispatch boundary can re-decide the LIVE
        # OCR scope from durable rows (URC-R2 F01). It is a handle, not authority:
        # every value the decision uses is read back from the committed rows.
        outcome = educational_dispatch.dispatch_educational_execution(
            assessment=_DispatchView(pointer),
            attempt=_DispatchView(pointer),
            database=database,
        )
    except educational_dispatch.EducationalDispatchUnavailable as error:
        refusal_code = error.code

    if outcome is None:
        with write_transaction(database) as session:
            attempt_row = session.execute(
                select(InferenceAttempt).where(
                    InferenceAttempt.attempt_id == pointer["attempt_id"]
                )
            ).scalar_one_or_none()
            if attempt_row is not None and attempt_row.state == "INFERENCE_RUNNING":
                complete_unavailable(
                    session,
                    clock=clock,
                    attempt_id=pointer["attempt_id"],
                    reason_code=constants.REASON_REAL_AI_NOT_AUTHORIZED,
                    worker_id=attempt_row.worker_id,
                    fence_token=attempt_row.fence_token,
                    actor_user_id=actor_user_id,
                )
            record(
                session,
                clock=clock,
                event_type=constants.EVENT_ASSESSMENT_CREATED,
                outcome=constants.OUTCOME_FAILED,
                subject_type=constants.SUBJECT_ASSESSMENT,
                subject_id=pointer["assessment_id"],
                actor_user_id=actor_user_id,
                payload={
                    "educational_dispatch": "refused",
                    "refusal_code": refusal_code,
                    "attempt_id": pointer["attempt_id"],
                },
            )
        return {"dispatched": False, "refusal_code": refusal_code}

    # Re-read the durable outcome in a fresh transaction: report success ONLY if
    # the result row and the PENDING_REVIEW assessment really exist.
    with write_transaction(database) as session:
        assessment = session.get(Assessment, pointer["assessment_id"])
        durable = (
            assessment is not None
            and assessment.status == constants.ASSESSMENT_PENDING_REVIEW
            and assessment.current_result_id == outcome.result_id
        )
        record(
            session,
            clock=clock,
            event_type=constants.EVENT_ASSESSMENT_CREATED,
            outcome=constants.OUTCOME_SUCCESS if durable else constants.OUTCOME_FAILURE,
            subject_type=constants.SUBJECT_ASSESSMENT,
            subject_id=pointer["assessment_id"],
            actor_user_id=actor_user_id,
            payload={
                "educational_dispatch": "completed" if durable else "unverified",
                "result_id": outcome.result_id,
                "execution_id": outcome.execution_id,
                "attempt_id": pointer["attempt_id"],
                "serving_eligibility": "RESEARCH_ONLY",
            },
        )
    return {
        "dispatched": durable,
        "result_id": outcome.result_id,
        "execution_id": outcome.execution_id,
        "review_state": outcome.review_state,
    }


class _DispatchView:
    """The three identifiers the worker needs, and nothing else."""

    __slots__ = ("_values",)

    def __init__(self, pointer: dict[str, str]) -> None:
        self._values = dict(pointer)

    def __getattr__(self, name: str) -> Any:
        try:
            return self._values[name]
        except KeyError:
            raise AttributeError(name) from None
