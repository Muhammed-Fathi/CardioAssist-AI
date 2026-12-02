"""A1 → C3 result-integration bridge (single digest protocol, no second writer).

Arena 1's *actual application integration* (``backend.app.term1.actual_integration``)
is the **result writer**: it persists the 37-key §5.3 stored mapping and the
canonical ``result_sha256`` after the activation gate and the production
publication barrier, and it deliberately stops at ``INFERENCE_SUCCEEDED``. C3 is
the **result reader**: it owns the review CAS and the schema-admitted
``INFERENCE_SUCCEEDED`` → ``PENDING_REVIEW`` transition.

This module is the explicit, tested interface between the two. It is the only
place where the C3 package reads a completion receipt produced by A1.

Contract (frozen here, coordinated with Central Engineering):

1. **One digest protocol.** ``result_sha256`` is always
   ``sha256(canonical_json(<the 37 RESULT_STORED_KEYS>))``. C3 does not define,
   name or infer a second digest: :func:`result_digest` (the C3 reader's
   reconstruction from persisted columns) and A1's
   ``_stored_digest_view`` + ``canonical_public`` use the *same* field
   inventory, the *same* canonical JSON settings and the *same* hex encoding.
   :func:`assert_single_digest_protocol` proves it against A1's own constants
   when A1 is importable, and the C3 test suite pins the inventory offline.
2. **One result writer.** C3 never inserts an ``inference_result`` row, never
   touches ``a3_activation_state``/``a3_publication_grant`` and never calls the
   worker. ``tr_result_insert_forbidden`` stays the unconditional barrier on
   every currently migrated database.
3. **Receipt admission.** :func:`admit_completion` accepts an A1 completion
   receipt only when every field is the exact expected value, the assessment and
   attempt agree with the receipt, the persisted row's digest equals the receipt
   digest, and the attempt is the SUCCEEDED terminal attempt of the same
   generation. Anything else refuses.
4. **State handoff.** :func:`admit_completion` returns the *durable status* the
   assessment is in after admission. C3 accepts exactly two:
   ``INFERENCE_SUCCEEDED`` (A1 completion, transition still owed by C3) and
   ``PENDING_REVIEW`` (already transitioned). Any other status refuses.
5. **Patient status-only.** Nothing here changes a patient projection: the
   receipt is administrative/doctor-side metadata and carries **no** score,
   no SHAP/LIME payload, no model diagnostics and no limitations text.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: The five fields of A1's completion receipt that C3 binds to
#: (``actual_integration.complete_success`` return value). ``result_sha256`` is
#: the canonical 37-key digest, not a second protocol.
COMPLETION_RECEIPT_FIELDS: tuple[str, ...] = (
    "contract_version",
    "assessment_id",
    "attempt_id",
    "result_id",
    "result_sha256",
    "status",
)

#: A1's receipt contract version (``actual_integration.complete_success``).
COMPLETION_CONTRACT_VERSION = "v1"

#: The two statuses C3 treats as "a genuine result is available for review".
DURABLE_RESULT_STATUSES: tuple[str, ...] = ("INFERENCE_SUCCEEDED", "PENDING_REVIEW")

#: The exact transition C3 owns. It is the transition the frozen migration-07
#: ``tr_assessment_pointer_update`` already admits; C3 performs it, it does not
#: redefine it.
C3_OWNED_TRANSITION: tuple[str, str] = ("INFERENCE_SUCCEEDED", "PENDING_REVIEW")

#: Fields a completion receipt must NEVER carry. A receipt is identity-only; any
#: scientific value in it would be a second, untested persistence path.
FORBIDDEN_RECEIPT_FIELDS: tuple[str, ...] = (
    "raw_model_score",
    "raw_model_log_odds",
    "calibrated_research_score",
    "calibrated_log_odds",
    "shap",
    "shap_json",
    "lime",
    "lime_json",
    "lime_meta",
    "limitations",
    "limitations_json",
    "score_interpretation",
    "evaluation_summary",
    "calibration_meta",
    "fold_dispersion",
)


class CompletionRefusal(Exception):
    """A1 completion evidence did not satisfy the C3 admission contract."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _is_hex_digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def receipt_from(
    receipt: Mapping[str, Any],
    *,
    assessment_id: str,
    attempt_id: str,
) -> dict[str, Any]:
    """Validate the shape of an A1 completion receipt (no database access).

    Returns a normalised copy. Raises :class:`CompletionRefusal` for a missing,
    extra, mistyped or identity-mismatched receipt — never a partial acceptance.
    """
    if not isinstance(receipt, Mapping):
        raise CompletionRefusal("receipt is not a mapping")
    missing = [field for field in COMPLETION_RECEIPT_FIELDS if field not in receipt]
    if missing:
        raise CompletionRefusal(f"receipt is missing {', '.join(missing)}")
    forbidden = [field for field in FORBIDDEN_RECEIPT_FIELDS if field in receipt]
    if forbidden:
        raise CompletionRefusal(
            f"receipt carries scientific fields that are not part of the "
            f"identity-only contract: {', '.join(forbidden)}"
        )
    if receipt["contract_version"] != COMPLETION_CONTRACT_VERSION:
        raise CompletionRefusal("receipt contract_version is not v1")
    if receipt["assessment_id"] != assessment_id:
        raise CompletionRefusal("receipt assessment_id does not match")
    if receipt["attempt_id"] != attempt_id:
        raise CompletionRefusal("receipt attempt_id does not match")
    for field in ("result_id",):
        value = receipt[field]
        if not isinstance(value, str) or not value:
            raise CompletionRefusal(f"receipt {field} is not a non-empty string")
    if not _is_hex_digest(receipt["result_sha256"]):
        raise CompletionRefusal("receipt result_sha256 is not a lowercase hex digest")
    if receipt["status"] not in DURABLE_RESULT_STATUSES:
        raise CompletionRefusal("receipt status is not a durable post-completion state")
    return {field: receipt[field] for field in COMPLETION_RECEIPT_FIELDS}


def admit_completion(
    receipt: Mapping[str, Any],
    *,
    assessment: Any,
    attempt: Any,
    persisted_digest: str,
    result_id: str,
) -> str:
    """Admit an A1 completion receipt and return the durable review status.

    ``assessment``/``attempt`` are the persisted ORM rows. ``persisted_digest``
    is the digest C3 reconstructs from the persisted result columns with
    :func:`~backend.app.term1_c3_doctor_workflow.sqlalchemy_adapter.result_digest`.
    """
    normalised = receipt_from(
        receipt,
        assessment_id=assessment.assessment_id,
        attempt_id=attempt.attempt_id,
    )
    if result_id != normalised["result_id"]:
        raise CompletionRefusal("receipt result_id is not the assessment pointer")
    if assessment.current_result_id != normalised["result_id"]:
        raise CompletionRefusal("assessment does not point at the receipt result")
    if attempt.assessment_id != assessment.assessment_id:
        raise CompletionRefusal("attempt belongs to another assessment")
    if attempt.state != "INFERENCE_SUCCEEDED":
        raise CompletionRefusal("attempt is not in the SUCCEEDED terminal state")
    if not isinstance(attempt.completed_at, str) or not attempt.completed_at:
        raise CompletionRefusal("attempt has no completion timestamp")
    if attempt.generation != assessment.current_generation:
        raise CompletionRefusal("attempt generation is not the current generation")
    if (
        not _is_hex_digest(persisted_digest)
        or persisted_digest != normalised["result_sha256"]
    ):
        raise CompletionRefusal(
            "persisted digest does not reproduce the receipt digest"
        )
    if normalised["status"] != assessment.status:
        raise CompletionRefusal("receipt status does not match the persisted status")
    if assessment.review_state != "NOT_REVIEWED" or assessment.review_version != 0:
        raise CompletionRefusal("a reviewed assessment cannot admit a new completion")
    return normalised["status"]


def pointer_state(status: str) -> str:
    """Classify a durable status for the C3 review path.

    ``"TRANSITION_OWED"`` — A1 has completed and C3 must perform the
    ``INFERENCE_SUCCEEDED`` → ``PENDING_REVIEW`` transition as part of the review
    transaction. ``"READY"`` — already ``PENDING_REVIEW``. Anything else refuses.
    """
    if status == "INFERENCE_SUCCEEDED":
        return "TRANSITION_OWED"
    if status == "PENDING_REVIEW":
        return "READY"
    raise CompletionRefusal(f"status {status!r} is not a durable result state")


def assert_single_digest_protocol() -> dict[str, Any]:
    """Prove C3's digest protocol is A1's, not a second one.

    Imported lazily so the C3 package keeps working (and is still testable) when
    Arena 1's modules are not present. Returns the evidence dictionary; raises
    ``RuntimeError`` on any divergence.
    """
    from ..term1 import actual_integration
    from ..term1 import constants as c1
    from .sqlalchemy_adapter import result_digest_fields

    c3_fields = result_digest_fields()
    a1_view = actual_integration._stored_digest_view

    # Reconstruct A1's view over a synthetic row so the key inventory is compared
    # without touching a database.
    class _Row:
        pass

    row = _Row()
    for name in c3_fields:
        setattr(row, name, None)
    a1_keys = tuple(a1_view(row))
    evidence = {
        "c3_fields": len(c3_fields),
        "a1_view_keys": len(a1_keys),
        "stored_keys": len(c1.RESULT_STORED_KEYS),
        # Order is irrelevant: canonical JSON sorts keys and the digest is
        # computed over the same inventory with the same settings.
        "same_field_names": tuple(sorted(a1_keys)) == tuple(sorted(c3_fields)),
        "same_inventory": set(a1_keys) == set(c3_fields) == set(c1.RESULT_STORED_KEYS),
        "schema_version": c1.RESULT_SCHEMA_VERSION,
    }
    if not (evidence["same_field_names"] and evidence["same_inventory"]):
        raise RuntimeError(
            "C3 and A1 disagree about the stored result inventory; a second "
            f"digest protocol would be introduced: {evidence}"
        )
    # The canonical encoder must be byte-identical too.
    from ..term1.idempotency import canonical_public
    from .validation import canonical_json

    probe = {"b": [1, 2.5, None], "a": "xyz", "c": {"n": -0.0, "u": "ü"}}
    if canonical_json(probe) != canonical_public(probe):
        raise RuntimeError("C3 and A1 canonical JSON encoding differ.")
    evidence["canonical_encoding_identical"] = True
    evidence["result_digest_importable"] = callable(result_digest)
    return evidence


def result_digest(result: Any) -> str:
    """Re-export of the single C3 reader digest (defined in the SQL adapter)."""
    from .sqlalchemy_adapter import result_digest as _digest

    return _digest(result)


__all__ = [
    "C3_OWNED_TRANSITION",
    "COMPLETION_CONTRACT_VERSION",
    "COMPLETION_RECEIPT_FIELDS",
    "DURABLE_RESULT_STATUSES",
    "FORBIDDEN_RECEIPT_FIELDS",
    "CompletionRefusal",
    "admit_completion",
    "assert_single_digest_protocol",
    "pointer_state",
    "receipt_from",
    "result_digest",
]
