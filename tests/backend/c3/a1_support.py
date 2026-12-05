"""Disposable-database helpers for the Arena 1 ⇄ C3 compatibility suite.

Everything here is glue: it drives **Arena 1's own** service functions
(``actual_integration.complete_success``, the real ``begin_attempt`` lifecycle)
and **C3's own** service/adapters over a disposable migrated SQLite database.
It never fabricates a result row with SQL and never writes scientific content.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import select

from backend.app.term1 import sessions


def _a1():
    """Arena 1's actual integration module, resolved lazily.

    The module exists only on an Arena-1-joined tree; the compatibility suite is
    skipped elsewhere, so the import must not happen at collection time on the
    standalone C3 branch.
    """
    from backend.app.term1 import actual_integration

    return actual_integration


from backend.app.term1 import constants as c1
from backend.app.term1.assessments import (
    build_snapshot_envelope,
    get_assessment,
    normalize_panel_fields,
    snapshot_digest,
)
from backend.app.term1.health_profile import profile_sha256
from backend.app.term1.inference_lifecycle import begin_attempt
from backend.app.term1.models import (
    Assessment,
    AssessmentSnapshot,
    ConsentRecord,
    DoctorPatientAssignment,
    DoctorProfile,
    HealthProfile,
    InferenceAttempt,
    InferenceResult,
    PatientIdentity,
    PatientProfile,
    UserAccount,
)
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction
from backend.app.term1_c3_doctor_workflow import completion as bridge
from backend.app.term1_c3_doctor_workflow.pagination import CursorCodec
from backend.app.term1_c3_doctor_workflow.service import C3WorkflowService
from backend.app.term1_c3_doctor_workflow.sqlalchemy_adapter import (
    SQLAlchemyC3Backend,
    result_digest,
)

CURSOR_KEY = b"c3-a1-compat-cursor-key-material-32bytes"
INPUTS = {"age": 54.0, "sex": 0, "cp": 1, "trestbps": 130.0, "restecg": 0}
UNITS = {"age": "years", "trestbps": "mmHg"}
PEPPER = b"c3-a1-compat-pepper-material-32b"


def database_for(url: str):
    """The real C1 ``Database`` for a disposable URL."""
    from backend.app.storage.database import Database

    return Database(url)


def seed_chain(url: str, *, clock: Clock) -> tuple[object, SimpleNamespace]:
    """Seed the real clinical chain through real service functions (A1 parity)."""
    database = database_for(url)
    ids = SimpleNamespace(
        doctor_user_id=str(uuid.uuid4()),
        patient_user_id=str(uuid.uuid4()),
        doctor_id=str(uuid.uuid4()),
        identity_id=str(uuid.uuid4()),
        patient_id=str(uuid.uuid4()),
        assignment_id=str(uuid.uuid4()),
        consent_id=str(uuid.uuid4()),
        health_profile_id=str(uuid.uuid4()),
        assessment_id=str(uuid.uuid4()),
        snapshot_id=str(uuid.uuid4()),
    )
    inputs, units, missing, stage = normalize_panel_fields(
        dict(INPUTS), dict(UNITS), {}, allow_absent_mandatory=False, strict_reasons=True
    )
    now = clock.now_iso()
    with write_transaction(database) as session:
        session.add(
            UserAccount(
                user_id=ids.doctor_user_id,
                email_norm=f"c3doctor-{uuid.uuid4().hex[:12]}@cardioassist.local",
                role=c1.ROLE_DOCTOR,
                status="ACTIVE",
                password_alg="pbkdf2_sha256",
                password_version=1,
                password_iterations=1000,
                password_salt_b64="c2FsdA==",
                password_verifier_b64="dmVyaWZpZXI=",
                password_change_required=False,
                created_at=now,
            )
        )
        session.add(
            UserAccount(
                user_id=ids.patient_user_id,
                email_norm=f"c3patient-{uuid.uuid4().hex[:12]}@cardioassist.local",
                role=c1.ROLE_PATIENT,
                status="ACTIVE",
                password_alg="pbkdf2_sha256",
                password_version=1,
                password_iterations=1000,
                password_salt_b64="c2FsdA==",
                password_verifier_b64="dmVyaWZpZXI=",
                password_change_required=False,
                created_at=now,
            )
        )
        session.flush()
        session.add(
            DoctorProfile(
                doctor_id=ids.doctor_id,
                user_id=ids.doctor_user_id,
                display_name="Dr C3 Compatibility",
                active=True,
                created_at=now,
            )
        )
        session.add(
            PatientIdentity(
                identity_id=ids.identity_id,
                identifier_key_id="a" * 64,
                identifier_hmac=uuid.uuid4().hex + uuid.uuid4().hex,
                canonical_subject_id=uuid.uuid4().hex + uuid.uuid4().hex,
                subject_label="DEMO-SUBJECT-C3",
                created_at=now,
            )
        )
        session.flush()
        session.add(
            PatientProfile(
                patient_id=ids.patient_id,
                user_id=ids.patient_user_id,
                patient_identity_id=ids.identity_id,
                display_label="Patient C3 Compatibility",
                created_at=now,
            )
        )
        session.add(
            ConsentRecord(
                consent_id=ids.consent_id,
                patient_id=ids.patient_id,
                kind=c1.CONSENT_KIND_SYNTHETIC_DEMO,
                scope=c1.CONSENT_SCOPE_PATIENT_WIDE,
                acknowledged_at=now,
                revoked_at=None,
                revoked_reason=None,
                contract_version=c1.CONSENT_CONTRACT_VERSION,
            )
        )
        session.add(
            DoctorPatientAssignment(
                assignment_id=ids.assignment_id,
                doctor_id=ids.doctor_id,
                patient_id=ids.patient_id,
                assigned_at=now,
                revoked_at=None,
                revoked_by_user_id=None,
                revoked_by_role=None,
                reason_code=None,
            )
        )
        session.flush()
        fields_json = {"inputs": inputs, "units": units, "missing_reasons": missing}
        provenance_json = {
            "source_contract_version": c1.SOURCE_CONTRACT_VERSION,
            "source_kind": c1.SOURCE_KIND_MANUAL,
        }
        digest = profile_sha256(
            panel_id=c1.PANEL_ID,
            panel_version=c1.PANEL_VERSION,
            schema_version=c1.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json,
            provenance_json=provenance_json,
        )
        profile = HealthProfile(
            health_profile_id=ids.health_profile_id,
            patient_id=ids.patient_id,
            version_number=1,
            status=c1.HEALTH_PROFILE_COMPLETE,
            superseded_at=None,
            panel_id=c1.PANEL_ID,
            panel_version=c1.PANEL_VERSION,
            schema_version=c1.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json,
            provenance_json=provenance_json,
            profile_sha256=digest,
            actor_user_id=ids.doctor_user_id,
            created_at=now,
        )
        session.add(profile)
        session.flush()
        envelope = build_snapshot_envelope(
            assessment_id=ids.assessment_id,
            patient_id=ids.patient_id,
            assignment_id=ids.assignment_id,
            consent_id=ids.consent_id,
            health_profile=profile,
            inputs=inputs,
            units=units,
            missing_reasons=missing,
            source_kind=c1.SOURCE_KIND_MANUAL,
            attached_documents=[],
        )
        sha = snapshot_digest(envelope)
        session.add(
            AssessmentSnapshot(
                snapshot_id=ids.snapshot_id,
                patient_id=ids.patient_id,
                health_profile_id=ids.health_profile_id,
                panel_id=c1.PANEL_ID,
                panel_version=c1.PANEL_VERSION,
                panel_contract_sha256=c1.PANEL_CONTRACT_SHA256,
                schema_version=c1.SNAPSHOT_SCHEMA_VERSION,
                schema_sha256=envelope["schema_sha256"],
                source_contract_version=c1.SOURCE_CONTRACT_VERSION,
                source_kind=c1.SOURCE_KIND_MANUAL,
                snapshot_json=envelope,
                snapshot_sha256=sha,
                created_at=now,
            )
        )
        session.flush()
        assessment = Assessment(
            assessment_id=ids.assessment_id,
            patient_id=ids.patient_id,
            health_profile_id=ids.health_profile_id,
            snapshot_id=ids.snapshot_id,
            assignment_id=ids.assignment_id,
            consent_id=ids.consent_id,
            reassessment_of_id=None,
            reassessment_reason=None,
            panel_id=c1.PANEL_ID,
            panel_version=c1.PANEL_VERSION,
            source_contract_version=c1.SOURCE_CONTRACT_VERSION,
            source_kind=c1.SOURCE_KIND_MANUAL,
            stage_complete=stage,
            status=c1.ASSESSMENT_INPUT_VALIDATED,
            reason_code=None,
            active_attempt_id=None,
            current_generation=0,
            current_result_id=None,
            review_state=c1.REVIEW_NOT_REVIEWED,
            review_version=0,
            created_at=now,
            updated_at=now,
        )
        session.add(assessment)
        session.flush()
        attempt = begin_attempt(
            session, clock=clock, assessment=assessment, snapshot_sha256=sha
        )
        ids.snapshot_sha256 = sha
        ids.attempt_id = attempt.attempt_id
        ids.fence_token = attempt.fence_token
        ids.worker_id = attempt.worker_id
        ids.generation = attempt.generation
        # Real C1 bearer sessions: the C3 adapter authenticates the request
        # session, so the compatibility harness issues genuine ones.
        doctor_account = session.get(UserAccount, ids.doctor_user_id)
        patient_account = session.get(UserAccount, ids.patient_user_id)
        _, ids.doctor_token = sessions._issue_session(
            session, clock=clock, account=doctor_account
        )
        _, ids.patient_token = sessions._issue_session(
            session, clock=clock, account=patient_account
        )
    return database, ids


def authenticated_identity_for(stored: dict) -> dict:
    """The independently authenticated artifact identity for a stored mapping.

    A1's completion requires the identity to come from the authenticated
    artifact boundary, never from the wire document. The C3 compatibility
    fixture is fabricated, so the "authenticated boundary" is the fixture's own
    fabricated identity; this helper builds it from the stored mapping and is
    used ONLY here (it is not a production code path and grants nothing).
    """
    identity = {key: stored[key] for key in _a1().AUTHENTICATED_IDENTITY_KEYS}
    identity["sibling_sha256s"] = {
        key: stored[key] for key in _a1().AUTHENTICATED_SIBLING_KEYS
    }
    return identity


def execution_receipt(ids: SimpleNamespace, *, activation_commit: str) -> dict:
    """A REAL D3 receipt for this attempt (D5-D §2).

    Built by the repository's real binder from the executor's envelope shape and
    verified before it is returned, so a fixture that completes a result supplies
    exactly the material an actual execution would have produced. The scientific
    content behind it is fabricated; the mechanism is not.
    """
    from term1_ai_worker.d3_execution_binding import (
        build_execution_receipt,
        normalized_inputs_digest,
        verify_execution_receipt,
    )
    ordered = ["age", "sex", "cp", "trestbps", "restecg"]
    # The EXACT inputs this suite seeds the snapshot with. Using another fixture's
    # inputs would produce a receipt whose normalized digest does not describe
    # this snapshot — which the completion now re-derives and refuses, correctly.
    inputs = dict(INPUTS)
    envelope = {
        "scope": {
            "scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
            "activation_merge_commit_sha": activation_commit,
        },
        "bundle": {
            "panel_id": c1.PANEL_ID,
            "panel_contract_sha256": c1.PANEL_CONTRACT_SHA256,
            "ordered_feature_names": ordered,
        },
        "input": {
            "inputs": inputs,
            "normalized_inputs_sha256": normalized_inputs_digest(inputs, ordered),
        },
        "records": [{"scores": {"raw_model_score": 0.4}}],
    }
    request = {
        "assessment_id": ids.assessment_id,
        "attempt_id": ids.attempt_id,
        "snapshot_id": ids.snapshot_id,
        "generation": ids.generation,
        "snapshot_sha256": ids.snapshot_sha256,
        "panel_id": c1.PANEL_ID,
        "panel_contract_sha256": c1.PANEL_CONTRACT_SHA256,
        "inputs": inputs,
    }
    receipt = build_execution_receipt(
        observation=envelope, record_index=0, dispatch_request=request
    )
    verify_execution_receipt(
        receipt, observation=envelope, dispatch_request=request, record_index=0
    )
    return receipt


def complete(database, ids: SimpleNamespace, stored: dict, digest: str,
             *, activation_commit: str = "a" * 40) -> dict:
    """A1's own successful-completion transaction (the real result writer).

    Latest A1 signature: the caller must supply the independently authenticated
    artifact identity AND, since D5-D §2, the execution receipt the completion
    persists as durable evidence. The completion lands the assessment at
    ``PENDING_REVIEW`` with ``review_state='NOT_REVIEWED'`` /
    ``review_version=0`` (Central Engineering directive) — before any doctor
    review.

    ``activation_commit`` defaults to the placeholder the A1 compatibility
    fixture pins its activation with; a caller whose activation uses another commit
    passes it so the receipt matches the authorization actually in force.
    """
    clock = Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC))
    with write_transaction(database) as session:
        return _a1().complete_success(
            session,
            clock=clock,
            attempt_id=ids.attempt_id,
            worker_id=ids.worker_id,
            fence_token=ids.fence_token,
            stored_mapping=stored,
            wire_result_sha256=digest,
            authenticated_identity=authenticated_identity_for(stored),
            execution_receipt=execution_receipt(
                ids, activation_commit=activation_commit
            ),
            execution_provenance=execution_provenance(
                database, ids, stored=stored
            ),
        )


def execution_provenance(database, ids: SimpleNamespace, *, stored: dict) -> dict:
    """The REAL in-process D4 provenance for an A1 completion.

    D5-D §3: the frozen completion now also requires the execution identity, not
    just the D3 receipt — the receipt carries no request digest, fence token,
    worker, admission scope/deployment, artifact manifest, PID or projection
    instant. Producing it through the real ``ProvenanceLedger`` keeps the A1
    compatibility path exercising the same seam the D4 worker uses.

    The pins are read from the activation row the A1 fixture actually wrote,
    rather than guessed: that fixture generates a random deployment id, and a
    guessed pin would silently be a different admission.
    """
    from sqlalchemy import text as _text

    from term1_ai_worker.d4r1_execution_provenance import ProvenanceLedger

    with read_transaction(database) as session:
        pins = session.execute(
            _text(
                "SELECT deployment_id, reviewed_commit, reviewed_tree "
                "FROM a3_activation_state WHERE singleton=1"
            )
        ).mappings().one()

    class _Admission:
        scope_id = "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
        deployment_id = pins["deployment_id"]
        reviewed_execution_commit_sha = pins["reviewed_commit"]
        reviewed_execution_tree_sha = pins["reviewed_tree"]

    request = {
        "assessment_id": ids.assessment_id,
        "attempt_id": ids.attempt_id,
        "snapshot_id": ids.snapshot_id,
        "generation": getattr(ids, "generation", 1),
        "snapshot_sha256": ids.snapshot_sha256,
        "fence_token": ids.fence_token,
        "worker_id": ids.worker_id,
    }
    return ProvenanceLedger().observe(
        result=object(),
        projection=object(),
        dispatched_request=request,
        executed_request=request,
        admission=_Admission(),
        # The manifest digest the stored mapping claims; the evidence row and the
        # ledger must name the same artifacts.
        artifact_manifest_sha256=stored["manifest_sha256"],
    ).as_dict()


def receipt(completion: dict) -> dict:
    """The exact identity-only receipt C3 is allowed to read."""
    return {field: completion[field] for field in bridge.COMPLETION_RECEIPT_FIELDS}


def admit(url: str, receipt_payload: dict) -> str:
    """Run the C3 admission over the persisted rows (no writes)."""
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            # The persisted rows are resolved from the ASSESSMENT, never from
            # the receipt: a tampered receipt must not be able to steer the
            # lookup it is being checked against.
            assessment = session.get(Assessment, receipt_payload["assessment_id"])
            result = session.get(InferenceResult, assessment.current_result_id)
            attempt = session.execute(
                select(InferenceAttempt).where(
                    InferenceAttempt.assessment_id == assessment.assessment_id
                )
            ).scalar_one()
            return bridge.admit_completion(
                receipt_payload,
                assessment=assessment,
                attempt=attempt,
                persisted_digest=result_digest(result),
                result_id=result.result_id,
            )
    finally:
        database.dispose()


def _live_token(url: str, user_id: str) -> str:
    """Issue and COMMIT a real bearer session for a seeded account."""
    database = database_for(url)
    try:
        with write_transaction(database) as session:
            account = session.get(UserAccount, user_id)
            _, token = sessions._issue_session(
                session,
                clock=Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)),
                account=account,
            )
            return token
    finally:
        database.dispose()


def current_result_id(url: str, assessment_id: str) -> str:
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            return session.get(Assessment, assessment_id).current_result_id
    finally:
        database.dispose()


def persisted_digest(url: str, result_id: str) -> str:
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            result = session.get(InferenceResult, result_id)
            return result_digest(result)
    finally:
        database.dispose()


def result_row_count(url: str) -> int:
    connection = sqlite3.connect(url.removeprefix("sqlite:///"))
    try:
        return connection.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0]
    finally:
        connection.close()


def barrier_is_unconditional(url: str) -> bool:
    """The *barrier* must stay byte-exact; a conditional guard is A1's delta.

    On a genuine head the trigger is ``tr_result_insert_forbidden`` with no
    ``WHEN`` clause. When this suite applied A1's prepared delta (to let A1's
    own completion run on the disposable database) the barrier is legitimately
    replaced by ``tr_result_insert_guard`` — which must itself be deny-by-default
    on the seeded DISABLED activation row.
    """
    connection = sqlite3.connect(url.removeprefix("sqlite:///"))
    try:
        rows = dict(
            connection.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger' "
                "AND name LIKE 'tr_result_insert_%'"
            ).fetchall()
        )
    finally:
        connection.close()
    barrier = rows.get("tr_result_insert_forbidden")
    if barrier is not None:
        return "WHEN" not in (barrier or "").upper()
    guard = rows.get("tr_result_insert_guard") or ""
    return "a3_activation_state" in guard and "a3_publication_grant" in guard


def queue_through_c3(url: str, assignment_id: str) -> list:
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            # Direct adapter query: the read path under test is the eligibility
            # rule, not the HTTP/session layer (covered by the route suite).
            from backend.app.term1.models import DoctorProfile
            from backend.app.term1_c3_doctor_workflow.sqlalchemy_adapter import (
                SQLAlchemyC3UnitOfWork,
            )

            doctor = session.execute(select(DoctorProfile)).scalars().first()
            doctor_token = _live_token(url, doctor.user_id)
            uow = SQLAlchemyC3UnitOfWork(
                session=session,
                clock=Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)),
                pepper=PEPPER,
                bearer_token=doctor_token,
                operation="C3_D2_QUEUE",
                document_store=None,
                write=False,
            )
            return [
                assessment
                for assessment in uow.assessments_for_assignment(assignment_id)
                if uow.current_result_evidence(assessment.assessment_id) is not None
            ]
    finally:
        database.dispose()


def review_through_c3(url: str, assessment_id: str, *, expected_status: str) -> dict:
    """Record a review with C3's real service + real adapter on the real schema."""
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            assessment = session.get(Assessment, assessment_id)
            doctor = session.execute(select(DoctorProfile)).scalars().first()
            doctor_user_id = doctor.user_id
            assert doctor_user_id is not None
            evidence = None
            if assessment.current_result_id is not None:
                evidence = session.get(InferenceResult, assessment.current_result_id)
            assert assessment.status == expected_status
            assert evidence is not None
        doctor_token = _live_token(url, doctor_user_id)
        service = C3WorkflowService(
            backend=SQLAlchemyC3Backend(
                database=database,
                clock=Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)),
                pepper=PEPPER,
                bearer_token=doctor_token,
                operation="C3_D3_REVIEW",
            ),
            cursor_codec=CursorCodec(CURSOR_KEY),
            clock=Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)),
        )
        result = service.record_review(
            actor_user_id=doctor_user_id,
            assessment_id=assessment_id,
            body={
                "contract_version": "v1",
                "expected_review_state": "NOT_REVIEWED",
                "expected_review_version": 0,
                "decision": "ACCEPTED",
                "reason_code": "REVIEW_COMPLETE",
                "rationale": "Compatibility review of an A1-completed result.",
            },
            idempotency_key=f"compat-review-{uuid.uuid4()}",
        )
        return result
    finally:
        database.dispose()


def patient_projection(url: str, assessment_id: str) -> dict:
    """The real C2 patient projection (must stay status-only)."""
    database = database_for(url)
    try:
        with read_transaction(database) as session:
            profile = session.execute(select(PatientProfile)).scalars().first()
            account = session.get(UserAccount, profile.user_id)
            return get_assessment(
                session,
                clock=Clock(source=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)),
                account=account,
                assessment_id=assessment_id,
            )
    finally:
        database.dispose()


def trigger_names(url: str) -> set[str]:
    connection = sqlite3.connect(url.removeprefix("sqlite:///"))
    try:
        return {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            )
        }
    finally:
        connection.close()
