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
"""
from __future__ import annotations

import math
import uuid
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import constants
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


def _activation_row(session: Session) -> A3ActivationState | None:
    return session.execute(
        select(A3ActivationState).where(A3ActivationState.singleton == 1)
    ).scalar_one_or_none()


def _activation_active(session: Session) -> bool:
    """Exact persisted grant state; anything other than a fully pinned,
    unrevoked, epoch-1, reviewed-commit/tree ACTIVE row fails closed."""
    row = _activation_row(session)
    if row is None or row.state != "ACTIVE":
        return False
    return (
        row.grant_id is not None
        and row.grant_sha256 is not None
        and row.reviewed_commit is not None
        and row.reviewed_tree is not None
        and row.deployment_id is not None
        and row.revocation_epoch == REQUIRED_ACTIVATION_EPOCH
    )


# ---------------------------------------------------------------------------
# Activation-gated inference-result read (D — actual API read integration)
# ---------------------------------------------------------------------------


def result_view(session: Session, *, assessment: Assessment) -> dict[str, Any] | None:
    """The ONLY activation-gated research projection of a persisted result.

    Returns ``None`` — never a refusal, never a partial payload — unless all
    of the following hold inside the caller's transaction:

    * the persisted activation row is ACTIVE with the exact grant pin set and
      ``revocation_epoch == 1``;
    * ``assessment.status`` is a durable post-completion state —
      ``INFERENCE_SUCCEEDED`` (immediately after completion) or
      ``PENDING_REVIEW`` (after the C3 review CAS) — with a verified
      ``current_result_id``; every other status (including any terminal
      failure state and ``INFERENCE_RUNNING``) returns ``None``;
    * ``current_result_id`` resolves to a result whose composite bindings
      (assessment/attempt/generation/snapshot) match the persisted rows
      exactly, including a terminal ``INFERENCE_SUCCEEDED`` attempt;
    * the persisted scientific payload carries the exact
      ``RESEARCH_ONLY`` limitations vocabulary of the accepted wire contract.

    Every served field is ``RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK``;
    ``clinical_use_authorized`` is the literal ``False``; no threshold flag,
    raw training-background row or key material exists anywhere in this
    projection.

    C3 ARENA 2 EXPLICIT CONTRACT (version 1):

    * C3 owns the C3-only ``review_state`` CAS and the schema-admitted
      ``INFERENCE_SUCCEEDED`` -> ``PENDING_REVIEW`` status transition (the
      transition ``tr_assessment_pointer_update`` admits). This candidate
      completes at ``INFERENCE_SUCCEEDED`` and never reads or writes
      ``review_state``/``review_version`` and never performs the review
      transition.
    * The projection is available in BOTH durable post-completion states
      (``INFERENCE_SUCCEEDED`` at completion and ``PENDING_REVIEW`` after
      the C3 CAS). The patient-serving rule of the C2 spec (PENDING_REVIEW
      only) is a patient-projection-layer rule enforced at the endpoint
      boundary; the patient projection layer remains strictly status-only in
      this checkpoint (B NOT_AUTHORIZED), so no patient can ever reach this
      projection.
    * The shared migration dependency is pinned: the prepared delta
      (reserved revision ``20261202_11``) chains from the operative C3
      revision ``20261202_10``, which itself chains from ``20261201_09``. It
      must be dropped into the revision graph only by the authorized
      publication, never in parallel with a divergent head. The identifier was
      renumbered from ``20261202_10`` to ``20261202_11`` when Central
      Engineering assigned ``20261202_10`` to the C3 revision; not one line of
      the delta's DDL changed. Shared-head reconciliation stays ordered by
      Central Engineering; no merges either direction.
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
    if not _activation_active(session):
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


def complete_success(
    session: Session,
    *,
    clock: Clock,
    attempt_id: str,
    worker_id: str,
    fence_token: str,
    stored_mapping: Mapping[str, Any],
    wire_result_sha256: str,
    actor_user_id: str | None = None,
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

    Transaction shape (mirrors the accepted TX-R1/TX-R2 invariants on the
    REAL schema, executed inside the CALLER's ``BEGIN IMMEDIATE`` scope —
    typically ``backend.app.term1.tx.write_transaction``; the caller must give
    this completion a transaction whose entire unit of work is the completion,
    because any failure rolls the transaction back):

    1. activation gate (persisted ``a3_activation_state``; fails closed);
    2. exact fence check — the actual ``inference_lifecycle._fenced``
       (pointer/generation/worker/fence/lease/state; zero writes on refusal);
    3. snapshot integrity — exact patient/assessment/profile binding of the
       persisted immutable snapshot;
    4. live authorization — the actual
       ``inference_lifecycle._authorization_is_active`` consent+assignment
       pins, re-sampled inside the write lock;
    5. the scientific-triple pre-checks and the full 37-key stored-mapping
       inventory re-verification, including the recomputed digest binding;
    6. exactly-once completion eligibility (no result row for this attempt or
       for this (assessment, snapshot));
    7. ATOMIC persistence in one transaction: ``inference_result`` insert,
       assessment ``INFERENCE_RUNNING -> INFERENCE_SUCCEEDED`` pointer
       transition (the transition ``tr_assessment_pointer_update`` admits;
       C3 owns the later review CAS to ``PENDING_REVIEW``), attempt
       ``INFERENCE_SUCCEEDED`` terminalization (gated by
       ``tr_attempt_transition_guard``), and the single publication audit
       row;
    8. the mandatory PRECOMMIT recheck (lease + authorization re-sample)
       before the caller commits; any unexpected exception rolls back and is
       projected as a safe refusal.

    The production barrier ``tr_result_insert_forbidden`` refuses this insert
    on every currently migrated database; on such a database step 7 raises
    and the whole transaction (including the audit row) rolls back — this
    module has no bypass and needs none.

    Workflow ownership on the unified Term 1 candidate (§4, A2/C3 boundary):

    THIS function is the **inference completion writer**, and it is the only
    writer of ``INFERENCE_RUNNING -> INFERENCE_SUCCEEDED``. It does not, and
    must not, advance an assessment to ``PENDING_REVIEW``:

    * the C3 review transaction owns exactly one further transition,
      ``INFERENCE_SUCCEEDED -> PENDING_REVIEW``, performed by the review CAS
      together with ``review_state``/``review_version`` (and admitted by the
      same ``tr_assessment_pointer_update`` guard this completion widens);
    * completing straight to ``PENDING_REVIEW`` here would make the C3 CAS
      unreachable (its ``WHERE review_state = 'NOT_REVIEWED' AND
      review_version = 0`` predicate would already be false), and it would
      claim a review that no reviewer performed;
    * the returned ``status`` therefore reads ``INFERENCE_SUCCEEDED``; a
      demonstration workflow reaches ``PENDING_REVIEW`` / ``NOT_REVIEWED`` only
      after the reviewer submits, and never before D3.

    Consequence for integrated verification: the C3 workflow suite must drive
    review submission through the C3 route (or the C3 adapter) after a real
    completion, and must not assume this completion leaves the assessment in
    ``PENDING_REVIEW``. The completion writer stays A1's; the integration does
    not duplicate or independently activate it.
    """
    # -- gate 1: persisted activation state (fails closed; no row -> refuse) --
    if not _activation_active(session):
        raise ActualIntegrationRefusal(REFUSAL_INTEGRATION_DISABLED, 403)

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

    # -- gate 3: exact snapshot integrity on the real rows -------------------
    snapshot = session.execute(
        select(AssessmentSnapshot).where(
            AssessmentSnapshot.snapshot_id == assessment.snapshot_id
        )
    ).scalar_one_or_none()
    if (
        snapshot is None
        or snapshot.patient_id != assessment.patient_id
        or snapshot.health_profile_id != assessment.health_profile_id
        or snapshot.panel_contract_sha256 != constants.PANEL_CONTRACT_SHA256
        or snapshot.source_contract_version != constants.SOURCE_CONTRACT_VERSION
        or not isinstance(snapshot.snapshot_sha256, str)
        or len(snapshot.snapshot_sha256) != 64
    ):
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
    ):
        raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)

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
        result_id = str(uuid.uuid4())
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
        # must still be RUNNING with an unexpired lease at this statement);
        # the attempt transition trigger (tr_attempt_transition_guard) then
        # requires the assessment to be INFERENCE_SUCCEEDED/PENDING_REVIEW
        # with the same generation before the attempt may terminalize as
        # SUCCEEDED. C3 owns the later INFERENCE_SUCCEEDED -> PENDING_REVIEW
        # review CAS; this candidate never performs it. This order is
        # mandatory.
        assessment.status = constants.ASSESSMENT_INFERENCE_SUCCEEDED
        assessment.active_attempt_id = None
        assessment.current_result_id = result_id
        assessment.updated_at = now
        session.flush()
        attempt.state = constants.ATTEMPT_STATE_SUCCEEDED
        attempt.reason_code = None
        attempt.completed_at = now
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
        # TX-R1-04: mandatory PRECOMMIT RECHECK — wall-clock is not
        # transactional; the lease and the authorization are re-sampled
        # immediately before the caller's COMMIT. A lapse refuses; the
        # caller's transaction rolls back atomically.
        recheck = clock.now_iso()
        if not (attempt.lease_until > recheck) or not _authorization_is_active(
            session, assessment
        ):
            raise ActualIntegrationRefusal(REFUSAL_NOT_AVAILABLE, 503)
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
        "created_at": assessment.created_at,
        "updated_at": assessment.updated_at,
    }