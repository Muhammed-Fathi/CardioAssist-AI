"""ACTUAL-APPLICATION INFERENCE INTEGRATION — disabled-by-default candidate.

Status (binding; restated in every publication derived from this module):

* This module is the ACTUAL APPLICATION INTEGRATION candidate for the Term 1
  inference chain. It persists through the REAL application stack: the actual
  SQLAlchemy models, the actual migrated schema (triggers included), the
  actual ``inference_lifecycle`` fence semantics, the actual audit vocabulary,
  the actual scientific wire validator
  (``backend.app.term1_c2.proposed_response``) and the actual worker-client
  binding contract (``backend.app.term1_c2.worker_client``).
* It is DISABLED BY DEFAULT and CANNOT be enabled by configuration: it reads
  no environment variable, exposes no CLI, holds no global switch and no
  endpoint imports it. Publication additionally requires an explicit
  owner-granted activation grant that does not exist (A3 NOT_AUTHORIZED; the
  ``a3_activation_state`` scaffold row remains the seeded ``DISABLED`` row).
* On a currently migrated application database the production publication
  barrier (``tr_result_insert_forbidden``, revision ``20261128_07``) refuses
  every ``inference_result`` insert, so this module can only ever refuse
  there. The prepared migration delta
  (``backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py``)
  installs the reviewed conditional guard when, and only when, a future
  authorized publication drops it into the revision graph; the currently
  operative barrier remains byte-exact and untouched until then.
* NOTHING here authorizes A2, A3, B, inference activation, patient-visible
  scores or merge. ``HISTORICAL_ADMISSION`` remains CLOSED; the owner's
  historical artifact and real key are never touched. There is NO operational
  mock fallback and NO test-only bypass reachable through any public surface:
  the only success path is the single ``complete_success`` function below,
  every gate of which is evaluated inside the caller's write transaction.
* Positive-path tests run ONLY on isolated disposable databases carrying
  fabricated trained development artifacts. ``RESEARCH_ONLY`` and
  ``clinical_use_authorized = false`` are hard constants, asserted against the
  persisted rows after every run.

Completion lifecycle landing (Central Engineering directive, 2026-12-02):

* The successful inference lifecycle reaches ``PENDING_REVIEW`` with
  ``review_state='NOT_REVIEWED'`` / ``review_version=0`` BEFORE any doctor
  review is submitted. Central Engineering assigns the
  ``INFERENCE_SUCCEEDED -> PENDING_REVIEW`` landing to THIS completion
  lifecycle — not to the doctor's review transaction. The schema CHECK
  constraints pin ``review_state``/``review_version`` to ``NOT_REVIEWED``/0
  on the current schema; this module never writes those columns. The C3
  review CAS (Arena 2 ``record_review``) consumes the ``NOT_REVIEWED``/0
  state; Arena 2's frozen receipt admission
  (``term1_c3_doctor_workflow.completion.admit_completion`` at
  ``18fc9e285a037aeb9f3c9939b0944798cff909bd``) accepts the ``PENDING_REVIEW``
  receipt as the READY path of ``pointer_state``.
* The mandatory in-transaction write order is: result insert -> assessment
  ``INFERENCE_RUNNING -> INFERENCE_SUCCEEDED`` -> attempt terminalization
  ``SUCCEEDED`` -> assessment ``INFERENCE_SUCCEEDED -> PENDING_REVIEW`` ->
  audit -> precommit recheck. ``INFERENCE_SUCCEEDED`` is an admitted
  intermediate state inside the transaction; the durable landing is
  ``PENDING_REVIEW``.

Completion integrity (Central Engineering findings, 2026-12-02 — all closed):

* The persisted immutable snapshot binding is re-verified COMPLETELY and the
  ACTUAL persisted snapshot digest is RECOMPUTED from the persisted snapshot
  JSON and compared (``_snapshot_integrity``; ``assessments.snapshot_digest``
  — the same function the C2 submission path uses).
* The exact SOURCE KIND and source-contract binding are validated against
  the closed ``constants.SOURCE_KINDS`` vocabulary and the persisted rows.
* The model identity and scientific-payload provenance are bound to an
  INDEPENDENTLY AUTHENTICATED artifact identity supplied by the caller from
  the authenticated artifact boundary (``authenticated_identity``: the seven
  identity keys + the six sibling digests). The wire document's own identity
  fields are NEVER trusted as the authentication source; a digest-consistent
  mapping whose identity is not the authenticated boundary identity refuses
  ``artifact_identity_not_bound``.
* The activation grant and the publication grant are bound to the SAME grant
  identity, digest, deployment, reviewed source and authorized epoch
  (``_publication_grant_bound``). Non-null grant columns alone are NEVER
  sufficient authorization: every pin must be present, exactly shaped and
  cross-matched across both persisted rows.
* Durable freshness and revocation are enforced: the activation state is
  durably re-read from the database at every transaction (never cached), its
  revocation epoch is pinned to the single-use epoch, and the precommit
  recheck RE-SAMPLES the activation row and the publication-grant binding
  immediately before the caller's commit.
* Rollback protection (every post-BEGIN operation inside one transaction;
  any failure rolls back atomically with zero residue) and independently
  observed uncertain-outcome reconciliation (``reconcile_completion``: a
  read-only classification path, never an auto-repair, never a success
  conversion) are preserved.
"""
from __future__ import annotations

import math
import uuid
from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..term1_c2_documents.models import AssessmentDocument
from . import constants, ocr_inference_authorization
from . import execution_evidence as execution_evidence_module
from .assessments import snapshot_digest
from .audit import record
from .crypto import sha256_hex
from .errors import ApiError
from .idempotency import canonical_public
from .inference_lifecycle import _authorization_is_active, _fenced
from .models import (
    A3ActivationState,
    Assessment,
    AssessmentSnapshot,
    InferenceAttempt,
    InferenceResult,
)
from .timeutil import Clock

#: Single-use activation epoch for the grant vocabulary. Any grant with any
#: other epoch must be amended and re-ratified before it could be considered;
#: this candidate refuses it. The epoch exists so a future A3 amendment can
#: never silently reuse a previously granted token.
REQUIRED_ACTIVATION_EPOCH = 1

#: Public refusal codes (safe, non-enumerating). ``actual_integration``
#: carries no secret material and no internal identifier.
REFUSAL_INTEGRATION_DISABLED = "actual_integration_disabled"
REFUSAL_NOT_AVAILABLE = "actual_inference_not_available"
REFUSAL_FENCED = "stale_attempt_fenced"
REFUSAL_GRANT_NOT_BOUND = "publication_grant_not_bound"
#: URC-R2 F01 — an OCR-sourced completion whose applicable live OCR scope is gone.
#: Distinct from the publication code on purpose: they are different authorities.
REFUSAL_OCR_SCOPE_NOT_BOUND = "ocr_scope_not_bound"
REFUSAL_ARTIFACT_IDENTITY = "artifact_identity_not_bound"
#: D5-D §2: the evidence table exists but this completion carried no verified
#: execution provenance. Distinct from ``REFUSAL_NOT_AVAILABLE`` so an operator
#: can tell "evidence missing" from "scientific content refused".
REFUSAL_EVIDENCE_REQUIRED = "execution_evidence_required"

#: The seven independently authenticated artifact identity keys the caller
#: must supply from the authenticated artifact boundary (never from the wire
#: document itself).
AUTHENTICATED_IDENTITY_KEYS = (
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
)

#: The six sibling-digest keys bound to the same authenticated boundary.
AUTHENTICATED_SIBLING_KEYS = (
    "model_joblib_sha256",
    "preprocessing_json_sha256",
    "calibration_json_sha256",
    "shap_background_sha256",
    "evaluation_summary_sha256",
    "protocol_md_sha256",
)

#: The prepared candidate delta's grant table (created ONLY by the
#: out-of-graph candidate delta; absent on every currently migrated
#: database, where the operative unconditional barrier governs).
GRANT_TABLE = "a3_publication_grant"


class ActualIntegrationRefusal(ApiError):
    """Fail-closed refusal with a stable public code.

    Every refusal path (including any unexpected exception inside the
    completion transaction) is mapped to one of these codes; nothing is
    converted into a success and no internal identifier leaks through the
    public surface. ``ActualIntegrationRefusal`` IS an ``ApiError``, so the
    application's existing safe error rendering (``errors.error_response``)
    is the only projection path.
    """

    def __init__(self, code: str, status: int) -> None:
        super().__init__(status, code, code)


def _is_lower_hex(value: Any, length: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) == length
        and all(character in "0123456789abcdef" for character in value)
    )


def _is_canonical_uuid(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 36:
        return False
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        return False
    return str(parsed) == value


def _activation_row(session: Session) -> A3ActivationState | None:
    return session.execute(
        select(A3ActivationState).where(A3ActivationState.singleton == 1)
    ).scalar_one_or_none()


def _activation_pinned_row(session: Session) -> A3ActivationState | None:
    """The durably persisted activation row ONLY when it is a fully pinned,
    exactly shaped, unrevoked, epoch-1 ACTIVE row.

    Non-null grant columns alone are NEVER sufficient: every pin (grant
    identity, grant digest, reviewed commit, reviewed tree, deployment id)
    must carry its exact canonical shape and the revocation epoch must equal
    the single-use epoch. The row is re-read from the database on every call
    (durable freshness; never cached in process state).
    """
    row = _activation_row(session)
    if row is None or row.state != "ACTIVE":
        return None
    if not (
        _is_canonical_uuid(row.grant_id)
        and _is_lower_hex(row.grant_sha256, 64)
        and _is_lower_hex(row.reviewed_commit, 40)
        and _is_lower_hex(row.reviewed_tree, 40)
        and _is_canonical_uuid(row.deployment_id)
        and row.revocation_epoch == REQUIRED_ACTIVATION_EPOCH
    ):
        return None
    return row


def _activation_active(session: Session) -> bool:
    return _activation_pinned_row(session) is not None


def _publication_grant_bound(
    session: Session, activation: A3ActivationState
) -> bool | None:
    """Cross-bind the publication grant to the activation row.

    Returns ``None`` when the grant table is absent (the prepared delta was
    never applied; the operative unconditional production barrier governs
    and refuses the result insert, rolling the transaction back). Otherwise:

    * ``True`` — a non-revoked ``GRANTED`` singleton row exists bound EXACTLY
      to the activation row: same grant identity (``grant_id``), same grant
      digest (``grant_sha256``), same deployment (``deployment_id``), same
      reviewed source (``reviewed_commit``/``reviewed_tree``) and the same
      authorized epoch (``epoch == revocation_epoch``).
    * ``False`` — anything else (no row, revoked, mismatched pin). A
      non-null grant row alone is NEVER sufficient authorization.
    """
    if not sa_inspect(session.get_bind()).has_table(GRANT_TABLE):
        return None
    row = session.execute(
        text(
            "SELECT state, grant_id, grant_sha256, epoch, deployment_id, "
            "reviewed_commit, reviewed_tree, revoked_at "
            "FROM a3_publication_grant WHERE singleton = 1"
        )
    ).first()
    if row is None:
        return False
    state, grant_id, grant_sha, epoch, deployment, commit, tree, revoked = row
    return (
        state == "GRANTED"
        and revoked is None
        and grant_id == activation.grant_id
        and grant_sha == activation.grant_sha256
        and deployment == activation.deployment_id
        and commit == activation.reviewed_commit
        and tree == activation.reviewed_tree
        and epoch == activation.revocation_epoch
    )


#: Read-side publication-authorization status, returned by
#: :func:`_read_publication_status`. Distinct values because a caller may need to
#: tell "this deployment never carried a grant table" (the accepted operative
#: head) apart from "a grant table exists but does not authorize this row".
READ_GRANT_BOUND: Final = "GRANT_BOUND"
READ_GRANT_UNBOUND: Final = "GRANT_UNBOUND"
READ_GRANT_TABLES_ABSENT: Final = "GRANT_TABLES_ABSENT"


def _read_publication_status(
    session: Session, activation: A3ActivationState
) -> str:
    """Publication-grant binding as it applies to a READ (D5-A-R1).

    The write path (:func:`complete_success`) uses :func:`_publication_grant_bound`
    and refuses on ``False``. It deliberately tolerates ``None`` (grant table
    absent) because at the accepted operative head the *write* is already barred
    by the unconditional ``tr_result_insert_forbidden`` barrier, so no result can
    be produced there.

    The read path has no such barrier. ``result_view`` is reachable at the
    accepted head — both tables are absent there, but a caller could also present
    a database carrying an activation row and a stale or mismatched grant — so
    "grant table absent" MUST NOT be read as "authorized". This function is
    therefore fail-closed and never returns a servable status for ``None``:

    * ``GRANT_BOUND`` — the grant table exists AND a non-revoked ``GRANTED``
      singleton row is bound to this activation row on every pin (grant id,
      grant digest, deployment, reviewed commit, reviewed tree, epoch). This is
      the only status :func:`result_view` will serve.
    * ``GRANT_UNBOUND`` — the table exists but the row is absent, revoked,
      mismatched, or bound to a different deployment/reviewed revision.
    * ``GRANT_TABLES_ABSENT`` — the grant table does not exist (the accepted
      operative head). Nothing can bind, so nothing is served.

    This closes the gap Central identified: ``result_view`` previously called
    only ``_activation_active``, which proves the activation row's canonical pin
    *shape* but says nothing about the durable publication grant. Canonical shape
    is not authorization.

    NOTE on the running revision: neither this function nor the activation row
    can establish that the *process now running* is the reviewed revision. The
    activation row's ``reviewed_commit``/``reviewed_tree`` are authenticated
    against the grant, so they bind the REVIEWED source, but the repository
    deliberately has no runtime-revision self-report to compare against, and
    inventing one would be an unauthenticated assertion. See
    ``docs/term1/d5_b/REVISION_BOUND_READ_POLICY.md``.
    """
    if not sa_inspect(session.get_bind()).has_table(GRANT_TABLE):
        return READ_GRANT_TABLES_ABSENT
    if _publication_grant_bound(session, activation) is True:
        return READ_GRANT_BOUND
    return READ_GRANT_UNBOUND


def _persisted_inputs_digest(snapshot: AssessmentSnapshot) -> str | None:
    """The normalized-inputs digest of the PERSISTED snapshot inputs, or ``None``.

    Used to check a receipt's input binding against the values the assessment
    actually recorded. ``None`` (an unreadable envelope) never matches a receipt,
    so an unreadable snapshot refuses rather than silently accepting.
    """
    from term1_ai_worker.d3_execution_binding import normalized_inputs_digest

    try:
        envelope = snapshot.snapshot_json
        return normalized_inputs_digest(
            dict(envelope["inputs"]),
            # the accepted panel's ordered features, as the executor pins them
            ["age", "sex", "cp", "trestbps", "restecg"],
        )
    except (KeyError, TypeError, ValueError):
        return None


def _snapshot_integrity(
    snapshot: AssessmentSnapshot | None, assessment: Assessment | None
) -> bool:
    """The COMPLETE immutable snapshot binding + digest recomputation.

    Every binding field of the persisted snapshot row must match the
    assessment and the frozen contract constants, and the ACTUAL persisted
    snapshot digest must be recomputed from the persisted snapshot JSON with
    the real ``assessments.snapshot_digest`` and equal the persisted
    ``snapshot_sha256``. A non-recomputable (non-JSON-canonicalizable)
    envelope fails closed.
    """
    if snapshot is None or assessment is None:
        return False
    if snapshot.patient_id != assessment.patient_id:
        return False
    if snapshot.health_profile_id != assessment.health_profile_id:
        return False
    if snapshot.panel_id != assessment.panel_id:
        return False
    if snapshot.panel_version != assessment.panel_version:
        return False
    if snapshot.panel_contract_sha256 != constants.PANEL_CONTRACT_SHA256:
        return False
    if snapshot.schema_version != constants.SNAPSHOT_SCHEMA_VERSION:
        return False
    if not _is_lower_hex(snapshot.schema_sha256, 64):
        return False
    if snapshot.source_contract_version != constants.SOURCE_CONTRACT_VERSION:
        return False
    if snapshot.source_kind != assessment.source_kind:
        return False
    if assessment.source_kind not in constants.SOURCE_KINDS:
        return False
    if assessment.source_contract_version != constants.SOURCE_CONTRACT_VERSION:
        return False
    if not isinstance(snapshot.created_at, str) or not snapshot.created_at:
        return False
    if not _is_lower_hex(snapshot.snapshot_sha256, 64):
        return False
    try:
        recomputed = snapshot_digest(snapshot.snapshot_json)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return False
    return recomputed == snapshot.snapshot_sha256


def _authenticated_identity_bound(
    stored_mapping: Mapping[str, Any], authenticated_identity: Any
) -> bool:
    """Bind the validated stored mapping to the independently authenticated
    artifact identity supplied by the caller.

    ``authenticated_identity`` must carry exactly the seven identity keys
    plus ``sibling_sha256s`` (exactly the six sibling digests), every digest
    in exact lowercase-hex shape, and every identity field must equal the
    corresponding ``stored_mapping`` field. The wire document's identity is
    never the authentication source: this gate is what makes the persisted
    model identity and scientific-payload provenance traceable to the
    authenticated artifact boundary instead of to the response body.
    """
    if not isinstance(authenticated_identity, Mapping):
        return False
    if set(authenticated_identity) != set(AUTHENTICATED_IDENTITY_KEYS) | {
        "sibling_sha256s"
    }:
        return False
    siblings = authenticated_identity.get("sibling_sha256s")
    if not isinstance(siblings, Mapping) or set(siblings) != set(
        AUTHENTICATED_SIBLING_KEYS
    ):
        return False
    for key in ("manifest_sha256", "source_sha256"):
        if not _is_lower_hex(authenticated_identity.get(key), 64):
            return False
        if stored_mapping.get(key) != authenticated_identity.get(key):
            return False
    for key in AUTHENTICATED_SIBLING_KEYS:
        if not _is_lower_hex(siblings.get(key), 64):
            return False
        if stored_mapping.get(key) != siblings.get(key):
            return False
    for key in (
        "bundle_dir_name",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
    ):
        value = authenticated_identity.get(key)
        if not isinstance(value, str) or not value:
            return False
        if stored_mapping.get(key) != value:
            return False
    return True


# ---------------------------------------------------------------------------
# Activation-gated inference-result read (D — actual API read integration)
# ---------------------------------------------------------------------------


def result_view(session: Session, *, assessment: Assessment) -> dict[str, Any] | None:
    """The ONLY activation-gated research projection of a persisted result.

    Returns ``None`` — never a refusal, never a partial payload — unless all
    of the following hold inside the caller's transaction:

    * the persisted activation row is ACTIVE with the exact pinned grant set
      and ``revocation_epoch == 1`` (re-read durably from the database);
    * ``assessment.status`` is a durable post-completion state —
      ``PENDING_REVIEW`` (the completion landing per the Central Engineering
      directive) or ``INFERENCE_SUCCEEDED`` (the admitted intermediate state,
      accepted defensively) — with a verified ``current_result_id``; every
      other status (including any terminal failure state and
      ``INFERENCE_RUNNING``) returns ``None``;
    * ``current_result_id`` resolves to a result whose composite bindings
      (assessment/attempt/generation/snapshot) match the persisted rows
      exactly, including a terminal ``INFERENCE_SUCCEEDED`` attempt;
    * the persisted scientific payload carries the exact
      ``RESEARCH_ONLY`` limitations vocabulary of the accepted wire contract.

    Every served field is ``RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK``;
    ``clinical_use_authorized`` is the literal ``False``; no threshold flag,
    raw training-background row or key material exists anywhere in this
    projection.

    C3 ARENA 2 EXPLICIT CONTRACT (version 2 — Central Engineering directive
    2026-12-02):

    * The completion lifecycle (``complete_success``) lands the assessment at
      ``PENDING_REVIEW`` / ``NOT_REVIEWED`` / version 0 in the completion
      transaction itself. Central Engineering assigns that transition to the
      inference completion lifecycle, NOT to the doctor's review transaction.
      ``PENDING_REVIEW`` does not mean a doctor has reviewed the assessment.
      This module never writes ``review_state``/``review_version``/
      ``current_review_id`` (the schema pins ``NOT_REVIEWED``/0 by CHECK
      constraint); the independent C3 review CAS owns those three columns and
      consumes that state.
    * Arena 2's frozen receipt admission (``completion.admit_completion`` at
      ``18fc9e28``) accepts exactly ``INFERENCE_SUCCEEDED`` and
      ``PENDING_REVIEW``; the ``PENDING_REVIEW`` receipt is its READY path.
      The C3 review CAS is unchanged: it still requires
      ``NOT_REVIEWED``/version 0 and still transitions only
      ``review_state``/``review_version``/``current_review_id``.
    * The projection is available in BOTH durable post-completion states.
      The patient-serving rule of the C2 spec is a patient-projection-layer
      rule enforced at the endpoint boundary; the patient projection layer
      remains strictly status-only in this checkpoint (B NOT_AUTHORIZED), so
      no patient can ever reach this projection. The frozen B contract
      requires the patient educational result to be available in
      ``PENDING_REVIEW`` after B authorization, while awaiting doctor review;
      nothing here grants B.
    * The shared migration ordering is pinned by Central Engineering:
      ``20261201_09 -> C3 20261202_10 -> future A3 20261202_11``. The
      prepared delta for this candidate is ``20261202_11`` and chains after
      the C3 revision; it remains OUTSIDE the operative revision graph and
      unauthorized. Shared-head reconciliation stays ordered by Central
      Engineering; no merges either direction.
    * The final result projection interface is this function's returned
      dictionary: keys ``contract_version``, ``result_id``,
      ``assessment_id``, ``snapshot_id``, ``panel_id``, ``panel_version``,
      ``serving_eligibility``, ``clinical_use_authorized``,
      ``score_interpretation``, ``raw_model_score``, ``raw_model_log_odds``,
      ``calibrated_research_score``, ``calibrated_log_odds``,
      ``calibration_meta``, ``shap``, ``lime_status``, ``lime``,
      ``lime_meta``, ``fold_dispersion``, ``limitations``, ``result_sha256``,
      ``published_at``, ``model_id``, ``model_version``, ``protocol_id``,
      ``execution_profile``, ``bundle_dir_name``. Additive fields only may
      arrive later; no existing key may change meaning.
    * Patient output stays STATUS-ONLY until B is ratified (B NOT_AUTHORIZED):
      this projection is a doctor/administrative-side interface at all times;
      ``assessments.get_assessment`` patient projection remains untouched and
      continues to project ``research_output: None``.
    """
    activation = _activation_pinned_row(session)
    if activation is None:
        return None
    # D5-A-R1: the durable publication grant is cross-bound to the activation row
    # BEFORE any assessment or result is read. Canonical pin SHAPE alone is not
    # authorization, and an absent grant table is not authorization either.
    if _read_publication_status(session, activation) != READ_GRANT_BOUND:
        return None
    # D5-C: the grant proves the ACTIVATION names this reviewed revision. It does
    # not prove the code executing now IS that revision. A new revision running
    # against an old activation+grant would otherwise serve a scientific result
    # because the two old rows agree with each other. Fail closed unless the
    # checkout in use matches the activation's pins exactly.
    from . import running_revision

    if running_revision.running_revision_status(session) != running_revision.REVISION_BOUND:
        return None
    if assessment.status not in (
        constants.ASSESSMENT_INFERENCE_SUCCEEDED,
        constants.ASSESSMENT_PENDING_REVIEW,
    ):
        return None
    if assessment.current_result_id is None:
        return None
    result = session.execute(
        select(InferenceResult).where(
            InferenceResult.result_id == assessment.current_result_id
        )
    ).scalar_one_or_none()
    if result is None:
        return None
    # Exact composite binding re-verification against the persisted rows.
    if (
        result.assessment_id != assessment.assessment_id
        or result.snapshot_id != assessment.snapshot_id
        or result.panel_id != assessment.panel_id
        or result.panel_version != assessment.panel_version
        or result.panel_contract_sha256 != constants.PANEL_CONTRACT_SHA256
        or result.source_contract_version != assessment.source_contract_version
        or result.source_kind != assessment.source_kind
        or result.serving_eligibility != "RESEARCH_ONLY"
        or result.clinical_use_authorized is not False
    ):
        return None
    attempt = session.execute(
        select(InferenceAttempt).where(
            InferenceAttempt.attempt_id == result.attempt_id
        )
    ).scalar_one_or_none()
    if (
        attempt is None
        or attempt.assessment_id != result.assessment_id
        or attempt.generation != result.generation
        or attempt.state != constants.ATTEMPT_STATE_SUCCEEDED
    ):
        return None
    # Persisted scientific payload integrity: the exact accepted limitations
    # vocabulary must be present (a hand-fabricated or truncated payload fails
    # closed rather than serving a partial projection). The read-time digest
    # recheck reproduces the §5.3 digest from the persisted columns; any
    # non-JSON-persistable value fails closed to None.
    if (
        result.limitations_json != list(constants.RESULT_LIMITATIONS)
        or not isinstance(result.shap_json, dict)
        or not isinstance(result.lime_meta_json, dict)
        or not isinstance(result.calibration_meta_json, dict)
    ):
        return None
    try:
        persisted_digest = sha256_hex(
            canonical_public(_stored_digest_view(result))
        )
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None
    if persisted_digest != result.result_sha256:
        return None
    return {
        "contract_version": "term1.actual_integration.result/v1",
        "result_id": result.result_id,
        "assessment_id": result.assessment_id,
        "snapshot_id": result.snapshot_id,
        "panel_id": result.panel_id,
        "panel_version": result.panel_version,
        "serving_eligibility": "RESEARCH_ONLY",
        "clinical_use_authorized": False,
        "score_interpretation": "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
        "raw_model_score": result.raw_model_score,
        "raw_model_log_odds": result.raw_model_log_odds,
        "calibrated_research_score": result.calibrated_research_score,
        "calibrated_log_odds": result.calibrated_log_odds,
        "calibration_meta": result.calibration_meta_json,
        "shap": result.shap_json,
        "lime_status": result.lime_status,
        "lime": result.lime_json,
        "lime_meta": result.lime_meta_json,
        "fold_dispersion": result.fold_dispersion_json,
        "limitations": list(constants.RESULT_LIMITATIONS),
        "result_sha256": result.result_sha256,
        "published_at": result.published_at,
        "model_id": result.model_id,
        "model_version": result.model_version,
        "protocol_id": result.protocol_id,
        "execution_profile": result.execution_profile,
        "bundle_dir_name": result.bundle_dir_name,
    }


def _provenance_field(
    provenance: Mapping[str, Any] | None, supplied: str | None, name: str
) -> str:
    """Resolve one field from the provenance, refusing a contradictory extra.

    The completion accepts ``execution_id``/``dispatched_request_sha256`` as
    keywords for historical callers, AND receives the full provenance from the
    D4 completion path. Both describe the same execution. Silently preferring
    one would let a caller assert an execution identity the executing process
    never produced; so they must agree, and a lone keyword is passed through
    unchanged for the pre-D5-D callers.
    """
    if provenance is None:
        return supplied or ""
    value = str(provenance.get(name, "") or "")
    if supplied and value and supplied != value:
        raise ActualIntegrationRefusal(REFUSAL_EVIDENCE_REQUIRED, 503)
    return supplied or value


def _stored_digest_view(result: InferenceResult) -> dict[str, Any]:
    """Rebuild the canonical §5.3 stored mapping from persisted columns.

    The digest of the persisted scientific payload must equal the persisted
    ``result_sha256`` — the exact independently trusted result binding,
    re-verified at read time from the real columns (never from a stored
    blob). The key set mirrors ``constants.RESULT_STORED_KEYS``.
    """
    return {
        "assessment_id": result.assessment_id,
        "snapshot_id": result.snapshot_id,
        "snapshot_sha256": result.snapshot_sha256,
        "attempt_id": result.attempt_id,
        "generation": result.generation,
        "schema_version": result.schema_version,
        "panel_id": result.panel_id,
        "panel_version": result.panel_version,
        "panel_contract_sha256": result.panel_contract_sha256,
        "source_contract_version": result.source_contract_version,
        "source_kind": result.source_kind,
        "model_id": result.model_id,
        "model_version": result.model_version,
        "protocol_id": result.protocol_id,
        "execution_profile": result.execution_profile,
        "bundle_dir_name": result.bundle_dir_name,
        "manifest_sha256": result.manifest_sha256,
        "source_sha256": result.source_sha256,
        "model_joblib_sha256": result.model_joblib_sha256,
        "preprocessing_json_sha256": result.preprocessing_json_sha256,
        "calibration_json_sha256": result.calibration_json_sha256,
        "shap_background_sha256": result.shap_background_sha256,
        "evaluation_summary_sha256": result.evaluation_summary_sha256,
        "protocol_md_sha256": result.protocol_md_sha256,
        "serving_eligibility": result.serving_eligibility,
        "clinical_use_authorized": bool(result.clinical_use_authorized),
        "raw_model_score": result.raw_model_score,
        "raw_model_log_odds": result.raw_model_log_odds,
        "calibrated_research_score": result.calibrated_research_score,
        "calibrated_log_odds": result.calibrated_log_odds,
        "calibration_meta_json": result.calibration_meta_json,
        "shap_json": result.shap_json,
        "lime_status": result.lime_status,
        "lime_json": result.lime_json,
        "lime_meta_json": result.lime_meta_json,
        "fold_dispersion_json": result.fold_dispersion_json,
        "limitations_json": result.limitations_json,
    }


# ---------------------------------------------------------------------------
# A — the actual successful-completion transaction candidate
# ---------------------------------------------------------------------------


def _live_ocr_scope_bound(session: Session, assessment: Assessment) -> bool:
    """URC-R2 F01 — the applicable LIVE OCR scope, re-sampled from durable rows.

    Completion is the boundary where a result becomes durable, so an OCR-sourced
    assessment must still satisfy its OCR scope HERE and not only at intake. A
    scope revoked between dispatch and completion therefore refuses, and the whole
    completion transaction rolls back: no result, no execution evidence, no
    publication audit row.

    The provenance is the PERSISTED ``assessment.source_kind`` and the PERSISTED
    ``assessment_document`` binding written by intake -- never a request value. A
    caller cannot relabel an OCR assessment as manual, and a manual assessment is
    never made dependent on the OCR scope: for a manual source kind this returns
    ``True`` without consulting the scope at all, so manual authorization remains
    exactly the independent publication authority it was.

    The decision reuses :func:`ocr_inference_authorization.ocr_inference_decision`,
    the same helper intake uses. No second policy, no bypass, no cached verdict.
    """
    source_kind = getattr(assessment, "source_kind", None)
    if source_kind == constants.SOURCE_KIND_MANUAL:
        return True
    if source_kind != constants.SOURCE_KIND_OCR_CONFIRMED:
        # An unknown source kind is not manual. ``_snapshot_integrity`` refuses it
        # before this point on a real row; this is the fail-closed default.
        return False

    binding = session.execute(
        select(
            AssessmentDocument.extraction_id,
            AssessmentDocument.extraction_version,
        ).where(
            AssessmentDocument.assessment_id == assessment.assessment_id,
            AssessmentDocument.attachment_role == "OCR_SOURCE_REPORT",
        )
    ).first()
    if binding is None:
        return False
    decision = ocr_inference_authorization.ocr_inference_decision(
        session,
        document_id=None,
        extraction_id=binding[0],
        extraction_version=binding[1],
    )
    return ocr_inference_authorization.is_permitted(decision)


def complete_success(
    session: Session,
    *,
    clock: Clock,
    attempt_id: str,
    worker_id: str,
    fence_token: str,
    stored_mapping: Mapping[str, Any],
    wire_result_sha256: str,
    authenticated_identity: Mapping[str, Any],
    actor_user_id: str | None = None,
    execution_receipt: Mapping[str, Any] | None = None,
    execution_id: str | None = None,
    dispatched_request_sha256: str | None = None,
    execution_provenance: Mapping[str, Any] | None = None,
    result_id: str | None = None,
) -> dict[str, Any]:
    """Actual successful-completion transaction candidate (DISABLED by default).

    Contract:

    * ``stored_mapping`` — the §5.3 stored mapping produced by the ACTUAL
      scientific wire validator
      (``proposed_response.validate_synthetic_response[_against_expected_identity]``)
      from independently authenticated artifact bindings: exactly the 37 keys
      of ``constants.RESULT_STORED_KEYS`` (the wire document's
      ``result_sha256`` is NOT part of the stored mapping; it is the digest
      of it). This module NEVER builds, repairs or re-derives scientific
      content; an absent, extra, mismatched or digest-inconsistent mapping
      refuses ``actual_inference_not_available``.
    * ``wire_result_sha256`` — the wire-validated result digest; it must equal
      ``sha256(canonical(stored_mapping))`` recomputed here (all-or-nothing
      triple: mapping + digest, nothing partially trusted).
    * ``authenticated_identity`` — the INDEPENDENTLY AUTHENTICATED artifact
      identity supplied by the caller from the authenticated artifact
      boundary (the acceptance capture/binding, never the wire document):
      exactly the seven keys of ``AUTHENTICATED_IDENTITY_KEYS`` plus
      ``sibling_sha256s`` carrying exactly the six sibling digests. Every
      identity and sibling digest of the stored mapping must equal it, or the
      transaction refuses ``artifact_identity_not_bound``. This is the gate
      that makes the persisted model identity and scientific-payload
      provenance traceable to an independently authenticated boundary.

    Transaction shape (mirrors the accepted TX-R1/TX-R2 invariants on the
    REAL schema, executed inside the CALLER's ``BEGIN IMMEDIATE`` scope —
    typically ``backend.app.term1.tx.write_transaction``; the caller must give
    this completion a transaction whose entire unit of work is the completion,
    because any failure rolls the transaction back):

    1. activation gate (persisted ``a3_activation_state``: fully pinned,
      exactly shaped, unrevoked, epoch-1 ACTIVE row; fails closed);
    1b. publication-grant cross-binding (when the prepared delta's grant
      table exists: a non-revoked GRANTED row bound EXACTLY to the activation
      row — same grant identity, digest, deployment, reviewed source and
      authorized epoch; non-null grant columns alone are never sufficient);
    2. exact fence check — the actual ``inference_lifecycle._fenced``
       (pointer/generation/worker/fence/lease/state; zero writes on refusal);
    3. COMPLETE immutable snapshot binding + ACTUAL persisted snapshot digest
       recomputation (``_snapshot_integrity``) including the exact source-kind
       and source-contract validation;
    4. live authorization — the actual
       ``inference_lifecycle._authorization_is_active`` consent+assignment
       pins, re-sampled inside the write lock;
    5. the scientific-triple pre-checks and the full 37-key stored-mapping
       inventory re-verification, including the recomputed digest binding and
       the exact source-kind binding;
    5b. the independently authenticated artifact-identity binding
       (``_authenticated_identity_bound``);
    6. exactly-once completion eligibility (no result row for this attempt or
       for this (assessment, snapshot));
    7. ATOMIC persistence in one transaction, in the mandatory order:
       ``inference_result`` insert; assessment ``INFERENCE_RUNNING ->
       INFERENCE_SUCCEEDED`` pointer transition (the transition
       ``tr_assessment_pointer_update`` admits); attempt ``INFERENCE_SUCCEEDED``
       terminalization (gated by ``tr_attempt_transition_guard``); assessment
       ``INFERENCE_SUCCEEDED -> PENDING_REVIEW`` landing (Central Engineering
       assigns this transition to the completion lifecycle; the review state
       stays ``NOT_REVIEWED``/0 — the schema pins it and the C3 review CAS
       consumes it); and the single publication audit row;
    8. the mandatory PRECOMMIT recheck (lease + authorization + activation
       row re-sample + publication-grant binding re-check) before the caller
       commits; any unexpected exception rolls back and is projected as a
       safe refusal.

    The production barrier ``tr_result_insert_forbidden`` refuses this insert
    on every currently migrated database; on such a database step 7 raises
    and the whole transaction (including the audit row) rolls back — this
    module has no bypass and needs none.

    Workflow ownership on the unified Term 1 candidate (Central Engineering
    directive, binding):

    * THIS function is the inference completion lifecycle and it owns the
      normal ``INFERENCE_SUCCEEDED -> PENDING_REVIEW`` landing (step 7 above).
      The durable post-completion state is ``PENDING_REVIEW`` with
      ``review_state='NOT_REVIEWED'`` and ``review_version=0``.
    * ``PENDING_REVIEW`` is NOT a review: no doctor has decided anything here.
      The C3 review CAS (``record_review``) remains independently responsible
      for ``review_state``, ``review_version`` and ``current_review_id``; it
      consumes the ``NOT_REVIEWED``/0 state this transaction leaves behind.
    * The mandatory in-transaction order is proven by the real triggers and is
      not reorderable: result insert -> assessment ``INFERENCE_SUCCEEDED`` ->
      attempt ``SUCCEEDED`` -> assessment ``PENDING_REVIEW`` -> audit ->
      precommit recheck. ``INFERENCE_SUCCEEDED`` is an admitted intermediate
      state inside the transaction only.

    The return value is the identity-only completion receipt bound by Arena 2's
    frozen C3 admission contract (``completion.receipt_from``/
    ``admit_completion`` at ``18fc9e28``): ``contract_version`` ``"v1"``,
    ``assessment_id``, ``attempt_id``, ``result_id``, ``result_sha256`` and
    ``status`` (the durable landing ``PENDING_REVIEW``). It carries NO
    scientific field, never a second digest protocol, and is not a patient
    projection.
    """
    # -- gate 1: persisted activation state (fails closed; no row -> refuse) --
    activation = _activation_pinned_row(session)
    if activation is None:
        raise ActualIntegrationRefusal(REFUSAL_INTEGRATION_DISABLED, 403)

    # -- gate 1b: publication-grant cross-binding (delta-applied databases) --
    if _publication_grant_bound(session, activation) is False:
        raise ActualIntegrationRefusal(REFUSAL_GRANT_NOT_BOUND, 403)


    # -- gate 2: the actual lifecycle fence (zero writes on refusal) ---------
    try:
        attempt, assessment = _fenced(
            session,
            clock=clock,
            attempt_id=attempt_id,
            worker_id=worker_id,
            fence_token=fence_token,
        )
    except ApiError:
        raise ActualIntegrationRefusal(REFUSAL_FENCED, 409) from None

    # -- gate 2b (URC-R2 F01): the applicable LIVE OCR scope ----------------
    # Placed immediately after the fence, which is itself zero-writes, and well
    # before any result row can be written. An OCR-sourced assessment whose scope
    # was revoked after dispatch therefore refuses with no residue at all.
    # Manual source kinds are never dependent on the OCR scope.
    if not _live_ocr_scope_bound(session, assessment):
        raise ActualIntegrationRefusal(REFUSAL_OCR_SCOPE_NOT_BOUND, 403)

    # -- gate 3: COMPLETE immutable snapshot binding + digest recomputation --
    snapshot = session.execute(
        select(AssessmentSnapshot).where(
            AssessmentSnapshot.snapshot_id == assessment.snapshot_id
        )
    ).scalar_one_or_none()
    if not _snapshot_integrity(snapshot, assessment):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

    # -- gate 4: live authorization re-sampled inside the write lock --------
    if not _authorization_is_active(session, assessment):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

    # -- gate 5: scientific-triple all-or-nothing pre-checks ----------------
    if not isinstance(stored_mapping, dict) or set(stored_mapping) != set(
        constants.RESULT_STORED_KEYS
    ):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
    try:
        recomputed_digest = sha256_hex(canonical_public(stored_mapping))
    except (TypeError, ValueError, OverflowError, RecursionError):
        # Non-finite constants, non-JSON values: the same fail-closed
        # inventory the wire validator applies (never a success conversion).
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503) from None
    if (
        not isinstance(wire_result_sha256, str)
        or len(wire_result_sha256) != 64
        or wire_result_sha256 != recomputed_digest
    ):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
    if (
        stored_mapping.get("serving_eligibility") != "RESEARCH_ONLY"
        or stored_mapping.get("clinical_use_authorized") is not False
        or stored_mapping.get("lime_status") not in ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET")
        or (stored_mapping.get("lime_status") == "CERTIFIED")
        != (stored_mapping.get("lime_json") is not None)
        or stored_mapping.get("limitations_json") != list(constants.RESULT_LIMITATIONS)
    ):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
    for score in (
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_research_score",
        "calibrated_log_odds",
    ):
        value = stored_mapping.get(score)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

    # Exact binding between the validated mapping and the real rows.
    if (
        stored_mapping.get("assessment_id") != assessment.assessment_id
        or stored_mapping.get("snapshot_id") != assessment.snapshot_id
        or stored_mapping.get("snapshot_sha256") != snapshot.snapshot_sha256
        or stored_mapping.get("attempt_id") != attempt.attempt_id
        or stored_mapping.get("generation") != attempt.generation
        or stored_mapping.get("panel_id") != assessment.panel_id
        or stored_mapping.get("panel_version") != assessment.panel_version
        or stored_mapping.get("panel_contract_sha256")
        != constants.PANEL_CONTRACT_SHA256
        or stored_mapping.get("schema_version") != constants.RESULT_SCHEMA_VERSION
        or stored_mapping.get("source_kind") != assessment.source_kind
    ):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

    # -- gate 5b: independently authenticated artifact identity binding -----
    if not _authenticated_identity_bound(stored_mapping, authenticated_identity):
        raise ActualIntegrationRefusal(REFUSAL_ARTIFACT_IDENTITY, 503)

    # -- gate 5c: durable execution evidence (D5-D §2) -----------------------
    # When the prepared evidence table exists, a completion MUST carry verified
    # execution provenance: an authorized-looking result with no durable evidence
    # would be indistinguishable from one whose execution cannot be proven, and
    # Central requires that a failure to persist evidence never leaves an
    # apparently authorized result. On a database without the table (every
    # ordinary SAFE_SCOPE database) this gate is inert and the unconditional
    # barrier refuses the insert anyway.
    evidence_present = sa_inspect(session.get_bind()).has_table(
        execution_evidence_module.EVIDENCE_TABLE
    )
    if evidence_present and execution_receipt is None:
        raise ActualIntegrationRefusal(REFUSAL_EVIDENCE_REQUIRED, 503)
    # D5-D §3: execution_provenance is OPTIONAL, and its absence is not
    # authority. The D4-R1 worker supplies the full in-process
    # ``ExecutionProvenance``; the older D4-B executor has no equivalent (its
    # "provenance" is an in-process object-identity guard, not an execution
    # identity), and refusing it here would silently delete accepted D4-B
    # behaviour. So the completion accepts either:
    #
    #   * with provenance  -> the row carries the D4 execution identity and
    #     ``execution_evidence.r2_provenance_descriptor`` can issue IBEE-R2's
    #     typed descriptor from it;
    #   * without provenance -> the row still binds the receipt, the result and
    #     the activation, but the D4 columns keep their ""/0 defaults and the
    #     descriptor producer REFUSES it (``d4_provenance_incomplete``).
    #
    # The asymmetry is deliberate and is the safe direction: omitting provenance
    # can only ever make the evidence WEAKER. It cannot grant a patient
    # explanation, because the descriptor — the only material IBEE-R2 accepts —
    # is unreachable without it. Nothing is relabelled.

    # -- gate 6: exactly-once completion eligibility -------------------------
    existing = session.execute(
        select(InferenceResult).where(
            InferenceResult.attempt_id == attempt.attempt_id
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
    duplicate = session.execute(
        select(InferenceResult).where(
            InferenceResult.assessment_id == assessment.assessment_id,
            InferenceResult.snapshot_id == assessment.snapshot_id,
        )
    ).first()
    if duplicate is not None:
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

    # -- gates 7-8: ATOMIC persistence inside the caller's transaction ------
    try:
        now = clock.now_iso()
        # D5-D §2: the caller may RESERVE the result identity when it must bind
        # the evidence row to it in the same transaction. A caller-supplied id
        # grants nothing: every gate above has already passed, and the id is
        # still checked for the exactly-once condition below (it is a PRIMARY
        # KEY, so a collision refuses rather than overwrites).
        if result_id is None:
            result_id = str(uuid.uuid4())
        elif not isinstance(result_id, str) or len(result_id) != 36:
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
        session.add(
            InferenceResult(
                result_id=result_id,
                assessment_id=assessment.assessment_id,
                attempt_id=attempt.attempt_id,
                generation=attempt.generation,
                snapshot_id=assessment.snapshot_id,
                snapshot_sha256=snapshot.snapshot_sha256,
                schema_version=constants.RESULT_SCHEMA_VERSION,
                panel_id=assessment.panel_id,
                panel_version=assessment.panel_version,
                panel_contract_sha256=constants.PANEL_CONTRACT_SHA256,
                source_contract_version=assessment.source_contract_version,
                source_kind=assessment.source_kind,
                model_id=stored_mapping["model_id"],
                model_version=stored_mapping["model_version"],
                protocol_id=stored_mapping["protocol_id"],
                execution_profile=stored_mapping["execution_profile"],
                bundle_dir_name=stored_mapping["bundle_dir_name"],
                manifest_sha256=stored_mapping["manifest_sha256"],
                source_sha256=stored_mapping["source_sha256"],
                model_joblib_sha256=stored_mapping["model_joblib_sha256"],
                preprocessing_json_sha256=stored_mapping["preprocessing_json_sha256"],
                calibration_json_sha256=stored_mapping["calibration_json_sha256"],
                shap_background_sha256=stored_mapping["shap_background_sha256"],
                evaluation_summary_sha256=stored_mapping["evaluation_summary_sha256"],
                protocol_md_sha256=stored_mapping["protocol_md_sha256"],
                serving_eligibility="RESEARCH_ONLY",
                clinical_use_authorized=False,
                raw_model_score=stored_mapping["raw_model_score"],
                raw_model_log_odds=stored_mapping["raw_model_log_odds"],
                calibrated_research_score=stored_mapping["calibrated_research_score"],
                calibrated_log_odds=stored_mapping["calibrated_log_odds"],
                calibration_meta_json=stored_mapping["calibration_meta_json"],
                shap_json=stored_mapping["shap_json"],
                lime_status=stored_mapping["lime_status"],
                lime_json=stored_mapping["lime_json"],
                lime_meta_json=stored_mapping["lime_meta_json"],
                fold_dispersion_json=stored_mapping["fold_dispersion_json"],
                limitations_json=stored_mapping["limitations_json"],
                result_sha256=wire_result_sha256,
                published_at=now,
            )
        )
        session.flush()
        # The migration-07 pointer trigger (tr_assessment_pointer_update)
        # requires the result row to exist and bind exactly BEFORE the
        # assessment may carry current_result_id; its admitted success
        # transition is INFERENCE_RUNNING -> INFERENCE_SUCCEEDED (the attempt
        # must still be RUNNING with an unexpired lease at this statement).
        # The attempt transition trigger (tr_attempt_transition_guard) then
        # requires the assessment to be INFERENCE_SUCCEEDED/PENDING_REVIEW
        # with the same generation before the attempt may terminalize as
        # SUCCEEDED. The pointer trigger then admits
        # INFERENCE_SUCCEEDED -> PENDING_REVIEW only when the attempt is
        # already terminal SUCCEEDED, the generation and current_result_id are
        # unchanged and reason_code is NULL. Central Engineering assigns this
        # PENDING_REVIEW landing to the completion lifecycle (NOT to the
        # doctor's review transaction); the review state stays
        # NOT_REVIEWED/0 — the schema CHECKs pin it and the C3 review CAS
        # consumes it. This order is mandatory.
        assessment.status = constants.ASSESSMENT_INFERENCE_SUCCEEDED
        assessment.active_attempt_id = None
        assessment.current_result_id = result_id
        assessment.updated_at = now
        session.flush()
        attempt.state = constants.ATTEMPT_STATE_SUCCEEDED
        attempt.reason_code = None
        attempt.completed_at = now
        session.flush()
        assessment.status = constants.ASSESSMENT_PENDING_REVIEW
        assessment.updated_at = now
        session.flush()
        record(
            session,
            clock=clock,
            event_type=constants.EVENT_INFERENCE_RESULT_PUBLISHED,
            outcome=constants.OUTCOME_SUCCESS,
            subject_type=constants.SUBJECT_INFERENCE_ATTEMPT,
            subject_id=attempt.attempt_id,
            actor_user_id=actor_user_id,
            payload={
                "assessment_id": assessment.assessment_id,
                "result_id": result_id,
                "generation": attempt.generation,
                "result_sha256": wire_result_sha256,
            },
        )
        # D5-D §2: the durable execution-evidence row, written in THIS
        # transaction. If anything below refuses, this row rolls back with the
        # result — there is no window in which an authorized-looking result is
        # committed without the evidence that its execution really happened.
        #
        # The row is CONSTRUCTED HERE, not supplied pre-built. That is deliberate:
        # every binding value (the result identity, the result digest, the
        # activation pins) is one this transaction has just verified, so the
        # evidence cannot disagree with the rows it describes. The caller
        # contributes only the receipt itself and the execution identity from the
        # process that ran the inference.
        if evidence_present:
            # A receipt that carries no activation binding cannot be bound to
            # this activation: it would assert an execution under some other (or
            # no) authorization. Refuse it as missing evidence rather than
            # writing a row with a null pin.
            if not execution_receipt.get("activation_commit_sha") or not (
                execution_receipt.get("scope_id")
            ):
                raise ActualIntegrationRefusal(REFUSAL_EVIDENCE_REQUIRED, 503)
            try:
                evidence_row = execution_evidence_module.build_evidence_row(
                    receipt=dict(execution_receipt),
                    result_id=result_id,
                    result_sha256=wire_result_sha256,
                    assessment_id=assessment.assessment_id,
                    attempt_id=attempt.attempt_id,
                    snapshot_id=assessment.snapshot_id,
                    generation=attempt.generation,
                    snapshot_sha256=snapshot.snapshot_sha256,
                    # D5-D §3: the provenance is AUTHORITATIVE for the fields it
                    # carries. ``execution_id`` and ``dispatched_request_sha256``
                    # also arrive as separate keywords; when both are supplied
                    # they must agree, because two independent claims about one
                    # execution identity mean at least one of them is wrong.
                    execution_id=_provenance_field(
                        execution_provenance, execution_id, "execution_id"
                    ),
                    dispatched_request_sha256=_provenance_field(
                        execution_provenance,
                        dispatched_request_sha256,
                        "dispatched_request_sha256",
                    ),
                    executed_request_sha256=(
                        execution_provenance or {}
                    ).get("executed_request_sha256", ""),
                    fence_token_sha256=(
                        execution_provenance or {}
                    ).get("fence_token_sha256", ""),
                    worker_id=(
                        execution_provenance or {}
                    ).get("worker_id", ""),
                    admission_scope_id=(
                        execution_provenance or {}
                    ).get("admission_scope_id", ""),
                    admission_deployment_id=(
                        execution_provenance or {}
                    ).get("admission_deployment_id", ""),
                    artifact_manifest_sha256=(
                        execution_provenance or {}
                    ).get("artifact_manifest_sha256", ""),
                    process_id=int(
                        (execution_provenance or {}).get("process_id", 0) or 0
                    ),
                    projected_at_monotonic_ns=int(
                        (execution_provenance or {}).get(
                            "projected_at_monotonic_ns", 0
                        ) or 0
                    ),
                    scope_id=execution_receipt["scope_id"],
                    reviewed_commit=activation.reviewed_commit,
                    reviewed_tree=activation.reviewed_tree,
                    deployment_id=activation.deployment_id,
                    publication_grant_id=activation.grant_id,
                    publication_grant_sha256=activation.grant_sha256,
                    bundle_dir_name=stored_mapping["bundle_dir_name"],
                    manifest_sha256=stored_mapping["manifest_sha256"],
                    source_sha256=stored_mapping["source_sha256"],
                    model_id=stored_mapping["model_id"],
                    model_version=stored_mapping["model_version"],
                    protocol_id=stored_mapping["protocol_id"],
                    execution_profile=stored_mapping["execution_profile"],
                    created_at=now,
                )
            except (KeyError, TypeError, ValueError, execution_evidence_module.EvidenceRefused):
                # An incomplete or malformed receipt is not evidence. Refusing
                # here rolls the whole unit of work back.
                raise ActualIntegrationRefusal(
                    REFUSAL_EVIDENCE_REQUIRED, 503
                ) from None
            # D5-D §2: independently re-derive the normalized-inputs digest from
            # the values ACTUALLY PERSISTED in the snapshot, and require the
            # receipt to agree. The receipt's ``envelope_sha256`` cannot be
            # re-derived here — the scientific envelope is not persisted, and the
            # executor verified it against the LIVE envelope before the receipt
            # left that process — but the INPUT binding can be, and it is the
            # binding that says "this receipt describes the inputs this assessment
            # actually recorded". A receipt carrying a digest for other inputs is
            # refused even if its shape is perfect.
            if evidence_row["normalized_inputs_sha256"] != _persisted_inputs_digest(
                snapshot
            ):
                raise ActualIntegrationRefusal(REFUSAL_EVIDENCE_REQUIRED, 503)
            # The receipt must agree with THIS completion on its own identity echo.
            #
            # This check is load-bearing and was nearly missed: ``build_evidence_row``
            # fills the row's identity columns from the TRANSACTION, so without this
            # a receipt issued for a different assessment would be silently
            # re-bound to this one — the row would look correct while describing
            # somebody else's execution. The receipt's OWN echo fields are the
            # evidence of which execution it came from, so they are compared to
            # the rows directly, never overwritten.
            if (
                execution_receipt.get("assessment_id") != assessment.assessment_id
                or execution_receipt.get("attempt_id") != attempt.attempt_id
                or execution_receipt.get("snapshot_id") != assessment.snapshot_id
                or execution_receipt.get("generation") != attempt.generation
                or execution_receipt.get("snapshot_sha256")
                != snapshot.snapshot_sha256
            ):
                raise ActualIntegrationRefusal(REFUSAL_EVIDENCE_REQUIRED, 503)
            session.execute(
                text(
                    "INSERT INTO a3_execution_evidence ("
                    + ", ".join(execution_evidence_module.EVIDENCE_COLUMNS)
                    + ") VALUES ("
                    + ", ".join(
                        f":{name}"
                        for name in execution_evidence_module.EVIDENCE_COLUMNS
                    )
                    + ")"
                ),
                {name: evidence_row[name]
                 for name in execution_evidence_module.EVIDENCE_COLUMNS},
            )
            session.flush()
        # TX-R1-04: mandatory PRECOMMIT RECHECK — wall-clock is not
        # transactional; the lease, the authorization, the activation row and
        # the publication-grant binding are re-sampled immediately before the
        # caller's COMMIT (durable freshness; never cached state). A lapse or
        # any drift refuses; the caller's transaction rolls back atomically.
        recheck = clock.now_iso()
        rechecked_activation = _activation_pinned_row(session)
        if not (attempt.lease_until > recheck) or not _authorization_is_active(
            session, assessment
        ):
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
        if rechecked_activation is None or (
            rechecked_activation.grant_id != activation.grant_id
            or rechecked_activation.grant_sha256 != activation.grant_sha256
            or rechecked_activation.deployment_id != activation.deployment_id
            or rechecked_activation.reviewed_commit != activation.reviewed_commit
            or rechecked_activation.reviewed_tree != activation.reviewed_tree
            or rechecked_activation.revocation_epoch
            != activation.revocation_epoch
        ):
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
        if _publication_grant_bound(session, rechecked_activation) is False:
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
        # URC-R2 F01: the OCR scope is re-sampled here too, in the same precommit
        # window as the activation and publication grants. A revocation that lands
        # after the entry gate but before COMMIT still refuses.
        if not _live_ocr_scope_bound(session, assessment):
            raise ActualIntegrationRefusal(REFUSAL_OCR_SCOPE_NOT_BOUND, 403)
        session.flush()
    except ActualIntegrationRefusal:
        raise
    except Exception:
        # Any unexpected failure (including the production barrier refusing
        # the result insert on a currently migrated database) rolls the whole
        # unit of work back and projects one safe refusal. No partial state,
        # no internal identifier leakage.
        session.rollback()
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503) from None

    return {
        "contract_version": "v1",
        "assessment_id": assessment.assessment_id,
        "attempt_id": attempt.attempt_id,
        "result_id": result_id,
        "result_sha256": wire_result_sha256,
        "status": assessment.status,
        "review_state": assessment.review_state,
        "review_version": assessment.review_version,
        "created_at": assessment.created_at,
        "updated_at": assessment.updated_at,
    }


# ---------------------------------------------------------------------------
# Independently observed uncertain-outcome reconciliation (read-only)
# ---------------------------------------------------------------------------

RECONCILE_COMPLETED = "COMPLETED"
RECONCILE_CLEAN_PENDING = "CLEAN_PENDING"
RECONCILE_LEASE_EXPIRED_PENDING = "LEASE_EXPIRED_PENDING"
RECONCILE_ATTEMPT_TERMINAL_NO_RESULT = "ATTEMPT_TERMINAL_NO_RESULT"
RECONCILE_AMBIGUOUS = "AMBIGUOUS"
RECONCILE_ATTEMPT_NOT_FOUND = "ATTEMPT_NOT_FOUND"


def reconcile_completion(
    session: Session, *, attempt_id: str, clock: Clock
) -> dict[str, Any]:
    """Read-only uncertain-outcome reconciliation for one attempt.

    Classifies the durably observed state of an attempt WITHOUT writing
    anything, WITHOUT auto-repair and WITHOUT ever converting a state into a
    success. The caller should observe through an INDEPENDENT session /
    connection (the tests do) so the observation is independent of the
    transaction that produced it. Classes:

    * ``COMPLETED`` — exactly one result row exists for the attempt and every
      binding agrees: terminal SUCCEEDED attempt with a completion timestamp,
      assessment in a durable post-completion state pointing at the result,
      generation/snapshot bindings exact, and the persisted §5.3 digest
      recomputed from the persisted columns reproduces ``result_sha256``.
      Carries identity fields only (never the scientific payload).
    * ``CLEAN_PENDING`` — no result row; attempt still RUNNING; lease unexpired
      at the observed clock: the completion may still be in flight; nothing to
      repair.
    * ``LEASE_EXPIRED_PENDING`` — no result row; attempt still RUNNING; lease
      expired: the generation-bump recovery path (lifecycle-owned) applies;
      never auto-repaired here.
    * ``ATTEMPT_TERMINAL_NO_RESULT`` — the attempt is terminal without any
      result row (refused/failed completion): no result exists to reconcile.
    * ``AMBIGUOUS`` — any partial, duplicated, digest-inconsistent or
      mutually contradictory persisted state. Requires owner/operator review;
      this function never resolves it, never deletes residue and never
      retries the completion.
    * ``ATTEMPT_NOT_FOUND`` — no such attempt.
    """
    attempt = session.execute(
        select(InferenceAttempt).where(InferenceAttempt.attempt_id == attempt_id)
    ).scalar_one_or_none()
    if attempt is None:
        return {"outcome": RECONCILE_ATTEMPT_NOT_FOUND, "attempt_id": attempt_id}
    assessment = session.execute(
        select(Assessment).where(
            Assessment.assessment_id == attempt.assessment_id
        )
    ).scalar_one_or_none()
    results = session.execute(
        select(InferenceResult).where(
            InferenceResult.attempt_id == attempt.attempt_id
        )
    ).scalars().all()
    if len(results) != 1:
        if len(results) == 0:
            if attempt.state == constants.ATTEMPT_STATE_RUNNING:
                observed = clock.now_iso()
                if attempt.lease_until > observed:
                    return {
                        "outcome": RECONCILE_CLEAN_PENDING,
                        "attempt_id": attempt.attempt_id,
                        "assessment_id": attempt.assessment_id,
                        "generation": attempt.generation,
                    }
                return {
                    "outcome": RECONCILE_LEASE_EXPIRED_PENDING,
                    "attempt_id": attempt.attempt_id,
                    "assessment_id": attempt.assessment_id,
                    "generation": attempt.generation,
                }
            return {
                "outcome": RECONCILE_ATTEMPT_TERMINAL_NO_RESULT,
                "attempt_id": attempt.attempt_id,
                "assessment_id": attempt.assessment_id,
                "generation": attempt.generation,
                "attempt_state": attempt.state,
            }
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "multiple_result_rows",
        }
    result = results[0]
    if assessment is None:
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "assessment_missing",
        }
    snapshot = session.execute(
        select(AssessmentSnapshot).where(
            AssessmentSnapshot.snapshot_id == assessment.snapshot_id
        )
    ).scalar_one_or_none()
    consistent = (
        result.assessment_id == attempt.assessment_id
        and result.generation == attempt.generation
        and attempt.state == constants.ATTEMPT_STATE_SUCCEEDED
        and isinstance(attempt.completed_at, str)
        and attempt.completed_at != ""
        and snapshot is not None
        and result.snapshot_sha256 == snapshot.snapshot_sha256
        and assessment.current_result_id == result.result_id
        and assessment.current_generation == result.generation
        and assessment.active_attempt_id is None
        and assessment.status in (
            constants.ASSESSMENT_INFERENCE_SUCCEEDED,
            constants.ASSESSMENT_PENDING_REVIEW,
        )
    )
    if not consistent:
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "binding_inconsistent",
        }
    # The immutable snapshot binding is re-verified by RECOMPUTING its digest
    # from the persisted JSON (independent observation, never the stored
    # column alone).
    try:
        snapshot_digest_value = snapshot_digest(snapshot.snapshot_json)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "snapshot_digest_not_recomputable",
        }
    if snapshot_digest_value != snapshot.snapshot_sha256:
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "snapshot_digest_mismatch",
        }
    try:
        persisted_digest = sha256_hex(canonical_public(_stored_digest_view(result)))
    except (TypeError, ValueError, OverflowError, RecursionError):
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "digest_not_recomputable",
        }
    if persisted_digest != result.result_sha256:
        return {
            "outcome": RECONCILE_AMBIGUOUS,
            "attempt_id": attempt.attempt_id,
            "reason": "digest_mismatch",
        }
    return {
        "outcome": RECONCILE_COMPLETED,
        "attempt_id": attempt.attempt_id,
        "assessment_id": assessment.assessment_id,
        "result_id": result.result_id,
        "result_sha256": result.result_sha256,
        "generation": result.generation,
        "snapshot_id": result.snapshot_id,
        "status": assessment.status,
        "review_state": assessment.review_state,
        "review_version": assessment.review_version,
        "digest_verified": True,
    }