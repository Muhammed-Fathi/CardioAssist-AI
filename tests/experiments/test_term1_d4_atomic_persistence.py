"""D4-C — genuine validated result persisted atomically through the EXISTING stack.

This suite runs the whole chain on DISPOSABLE databases only:

    real seeded clinical chain (real models, real lifecycle, real triggers)
      -> D4-B genuine execution (real trained synthetic model, real loader)
      -> D4-C bridge -> 37-key validator -> actual_integration.complete_success
      -> inference_result row, assessment -> PENDING_REVIEW, audit row

Evidence class: **Arena-side fabricated fixture execution**. The model is a
fabricated but genuinely trained synthetic package; the input is a synthetic
five-field panel. No historical observation is replayed and no owner artifact is
touched. The owner-local genuine run remains a SEPARATE, unclaimed category.

Two database states are exercised:

* the DEFAULT operative schema (unconditional ``tr_result_insert_forbidden``)
  — nothing may be persisted, ever;
* the disposable schema with the PREPARED CANDIDATE delta applied plus
  fabricated activation/grant pins — the only state where completion can land.
"""

from __future__ import annotations

import importlib.util
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import constants as C
from backend.app.term1.assessments import build_snapshot_envelope, snapshot_digest
from backend.app.term1.health_profile import profile_sha256
from backend.app.term1.inference_lifecycle import begin_attempt
from backend.app.term1.models import (
    Assessment,
    AssessmentSnapshot,
    ConsentRecord,
    DoctorPatientAssignment,
    DoctorProfile,
    HealthProfile,
    InferenceResult,
    PatientIdentity,
    PatientProfile,
    UserAccount,
)
from backend.app.term1.panel import normalize_panel_fields
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction

# The C3 doctor-workflow tables live in their own metadata module; the
# application registers them explicitly (see Database.verify_schema). A test
# that ORM-flushes the C3-owned assessment_review FK must do the same.
from backend.app.term1_c3_doctor_workflow import sqlalchemy_models as _c3_models  # noqa: F401
from term1_ai_worker import d4_educational_completion as completion
from term1_ai_worker import d4_educational_executor as executor
from term1_ai_worker import synthetic_ipc_harness as harness

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_DELTA = ROOT / "backend" / "migrations" / "candidates" / (
    "20261202_11_a3_actual_integration_candidate.py"
)

# Fabricated pins for a DISPOSABLE actiated row (test-side fixture manipulation
# only; no application path writes a3_activation_state / publication grant).
ACTIVATION_GRANT_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ACTIVATION_GRANT_SHA = "e" * 64
ACTIVATION_COMMIT = "a" * 40
ACTIVATION_TREE = "b" * 40
ACTIVATION_DEPLOYMENT = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BASE = datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)
NOW = "2026-12-02T12:00:00Z"

# deliberately NOT the historical observation's inputs
INPUTS = {"age": 61, "sex": 0, "cp": 2, "trestbps": 152, "restecg": 1}
UNITS = {"age": "years", "trestbps": "mmHg"}


# --------------------------------------------------------------------------- #
# database + package fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    root = tmp_path_factory.mktemp("d4c_package")
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope="module")
def loaded(package):
    captured = harness.capture_development_inventory(package.bundle_dir)
    manifest_sha = harness.capture_sha256(captured, "manifest.json")
    harness.authenticate_synthetic_development_capture(
        captured, signing_key=package.signing_key,
        expected_manifest_sha256=manifest_sha,
    )
    predictor = harness.load_artifact_predictor(
        package.bundle_dir, captured, signing_key=package.signing_key,
        trusted_root=package.trusted_root, manifest_sha256=manifest_sha,
    )
    return {
        "predictor": predictor,
        "trusted_calibration": harness.trusted_calibration_from_capture(captured),
        "sibling_sha256s": harness.trusted_sibling_digests_from_capture(captured),
        "expected_identity": {
            **harness.artifact_identity_from_capture(
                package.bundle_dir.name, captured
            ),
            # D5-D §2: the D3 receipt echoes the activation this execution ran
            # under. The authenticated capture does not carry it (it is an
            # authorization fact, not an artifact fact), so the fixture supplies
            # the SAME activation commit this database is activated with. Without
            # a binding the receipt would be missing evidence and the completion
            # now refuses it — correctly.
            "activation_commit_sha": ACTIVATION_COMMIT,
        },
    }


@pytest.fixture()
def app_db(tmp_path):
    path = tmp_path / "d4c.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return path, url


@pytest.fixture()
def migrated(app_db):
    return app_db[1]


@pytest.fixture()
def db_path(app_db):
    return app_db[0]


@pytest.fixture()
def database(app_db):
    db = Database(app_db[1])
    try:
        yield db
    finally:
        db.dispose()


def _fixed_clock() -> Clock:
    return Clock(source=lambda: BASE)


def _apply_delta(url: str):
    """Apply the PREPARED candidate delta's EXACT upgrade() to a disposable db.

    The file never enters the revision graph; the operative head stays 20261202_10.
    """
    spec = importlib.util.spec_from_file_location("d4c_delta", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                module.upgrade()
    finally:
        engine.dispose()
    return module


def _activate(path: Path, *, epoch: int = 1) -> None:
    """Fabricate a fully pinned ACTIVE row + matching GRANTED publication grant.

    Disposable fixtures only. The pair is cross-bound by the existing guard.
    """
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, "
            "deployment_id=?, revocation_epoch=?, updated_at=? WHERE singleton=1",
            (ACTIVATION_GRANT_ID, ACTIVATION_GRANT_SHA, ACTIVATION_COMMIT,
             ACTIVATION_TREE, ACTIVATION_DEPLOYMENT, epoch, NOW),
        )
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (ACTIVATION_GRANT_ID, ACTIVATION_GRANT_SHA, ACTIVATION_DEPLOYMENT,
             ACTIVATION_COMMIT, ACTIVATION_TREE, epoch, NOW),
        )
        db.commit()
    finally:
        db.close()


def _seed_chain(database, *, clock: Clock) -> SimpleNamespace:
    """Seed the REAL clinical chain ending in a genuine INFERENCE_RUNNING attempt."""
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
        dict(INPUTS), dict(UNITS), {}, allow_absent_mandatory=False,
        strict_reasons=True,
    )
    now = clock.now_iso()
    with write_transaction(database) as session:
        session.add(UserAccount(
            user_id=ids.doctor_user_id,
            email_norm=f"doctor-{uuid.uuid4().hex[:12]}@example.test",
            role=C.ROLE_DOCTOR, status="ACTIVE", password_alg="pbkdf2_sha256",
            password_version=1, password_iterations=1000,
            password_salt_b64="c2FsdA==", password_verifier_b64="dmVyaWZpZXI=",
            password_change_required=False, created_at=now,
        ))
        session.add(UserAccount(
            user_id=ids.patient_user_id,
            email_norm=f"patient-{uuid.uuid4().hex[:12]}@example.test",
            role=C.ROLE_PATIENT, status="ACTIVE", password_alg="pbkdf2_sha256",
            password_version=1, password_iterations=1000,
            password_salt_b64="c2FsdA==", password_verifier_b64="dmVyaWZpZXI=",
            password_change_required=False, created_at=now,
        ))
        session.flush()
        session.add(DoctorProfile(
            doctor_id=ids.doctor_id, user_id=ids.doctor_user_id,
            display_name="Dr Synthetic D4", active=True, created_at=now,
        ))
        session.add(PatientIdentity(
            identity_id=ids.identity_id, identifier_key_id="a" * 64,
            identifier_hmac=uuid.uuid4().hex + uuid.uuid4().hex,
            canonical_subject_id=uuid.uuid4().hex + uuid.uuid4().hex,
            subject_label="DEMO-SUBJECT-D4", created_at=now,
        ))
        session.flush()
        session.add(PatientProfile(
            patient_id=ids.patient_id, user_id=ids.patient_user_id,
            patient_identity_id=ids.identity_id,
            display_label="Patient Synthetic D4", created_at=now,
        ))
        session.add(ConsentRecord(
            consent_id=ids.consent_id, patient_id=ids.patient_id,
            kind=C.CONSENT_KIND_SYNTHETIC_DEMO,
            scope=C.CONSENT_SCOPE_PATIENT_WIDE, acknowledged_at=now,
            revoked_at=None, revoked_reason=None,
            contract_version=C.CONSENT_CONTRACT_VERSION,
        ))
        session.add(DoctorPatientAssignment(
            assignment_id=ids.assignment_id, doctor_id=ids.doctor_id,
            patient_id=ids.patient_id, assigned_at=now, revoked_at=None,
            revoked_by_user_id=None, revoked_by_role=None, reason_code=None,
        ))
        session.flush()
        fields_json = {"inputs": inputs, "units": units, "missing_reasons": missing}
        provenance_json = {
            "source_contract_version": C.SOURCE_CONTRACT_VERSION,
            "source_kind": C.SOURCE_KIND_MANUAL,
        }
        digest = profile_sha256(
            panel_id=C.PANEL_ID, panel_version=C.PANEL_VERSION,
            schema_version=C.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json, provenance_json=provenance_json,
        )
        profile = HealthProfile(
            health_profile_id=ids.health_profile_id, patient_id=ids.patient_id,
            version_number=1, status=C.HEALTH_PROFILE_COMPLETE, superseded_at=None,
            panel_id=C.PANEL_ID, panel_version=C.PANEL_VERSION,
            schema_version=C.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json, provenance_json=provenance_json,
            profile_sha256=digest, actor_user_id=ids.doctor_user_id, created_at=now,
        )
        session.add(profile)
        session.flush()
        envelope = build_snapshot_envelope(
            assessment_id=ids.assessment_id, patient_id=ids.patient_id,
            assignment_id=ids.assignment_id, consent_id=ids.consent_id,
            health_profile=profile, inputs=inputs, units=units,
            missing_reasons=missing, source_kind=C.SOURCE_KIND_MANUAL,
            attached_documents=[],
        )
        sha = snapshot_digest(envelope)
        session.add(AssessmentSnapshot(
            snapshot_id=ids.snapshot_id, patient_id=ids.patient_id,
            health_profile_id=ids.health_profile_id, panel_id=C.PANEL_ID,
            panel_version=C.PANEL_VERSION,
            panel_contract_sha256=C.PANEL_CONTRACT_SHA256,
            schema_version=C.SNAPSHOT_SCHEMA_VERSION,
            schema_sha256=envelope["schema_sha256"],
            source_contract_version=C.SOURCE_CONTRACT_VERSION,
            source_kind=C.SOURCE_KIND_MANUAL, snapshot_json=envelope,
            snapshot_sha256=sha, created_at=now,
        ))
        session.flush()
        assessment = Assessment(
            assessment_id=ids.assessment_id, patient_id=ids.patient_id,
            health_profile_id=ids.health_profile_id, snapshot_id=ids.snapshot_id,
            assignment_id=ids.assignment_id, consent_id=ids.consent_id,
            reassessment_of_id=None, reassessment_reason=None,
            panel_id=C.PANEL_ID, panel_version=C.PANEL_VERSION,
            source_contract_version=C.SOURCE_CONTRACT_VERSION,
            source_kind=C.SOURCE_KIND_MANUAL, stage_complete=stage,
            status=C.ASSESSMENT_INPUT_VALIDATED, reason_code=None,
            active_attempt_id=None, current_generation=0, current_result_id=None,
            review_state=C.REVIEW_NOT_REVIEWED, review_version=0,
            created_at=now, updated_at=now,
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
    return ids


def _execute(loaded, ids, **overrides):
    kwargs = {
        "predictor": loaded["predictor"],
        "trusted_calibration": loaded["trusted_calibration"],
        "sibling_sha256s": loaded["sibling_sha256s"],
        "expected_identity": loaded["expected_identity"],
        "inputs": INPUTS, "units": UNITS, "missing_reasons": {},
        "ids": {"assessment_id": ids.assessment_id,
                "attempt_id": ids.attempt_id,
                "snapshot_id": ids.snapshot_id},
        "generation": ids.generation,
        "fence_token": ids.fence_token,
        "worker_id": ids.worker_id,
        "snapshot_sha256": ids.snapshot_sha256,
        "source_kind": C.SOURCE_KIND_MANUAL,
        "consent_synthetic": True,
    }
    kwargs.update(overrides)
    return executor.execute_educational(**kwargs)


def _counts(path: Path) -> dict[str, int]:
    db = sqlite3.connect(path)
    try:
        return {
            "results": db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0],
        }
    finally:
        db.close()


def _assessment_state(path: Path, assessment_id: str) -> tuple:
    db = sqlite3.connect(path)
    try:
        return db.execute(
            "SELECT status, review_state, review_version, current_result_id "
            "FROM assessment WHERE assessment_id=?", (assessment_id,)
        ).fetchone()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# 1 — default operative schema: nothing can ever be persisted
# --------------------------------------------------------------------------- #


def test_default_schema_head_is_unchanged(migrated):
    from alembic.migration import MigrationContext

    engine = create_engine(migrated)
    try:
        with engine.connect() as connection:
            heads = MigrationContext.configure(connection).get_current_heads()
    finally:
        engine.dispose()
    assert tuple(heads) == ("20261202_10",)


def test_default_schema_keeps_the_unconditional_barrier(migrated, db_path):
    db = sqlite3.connect(db_path)
    try:
        sql = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_forbidden'"
        ).fetchone()[0]
    finally:
        db.close()
    assert "WHEN" not in sql.upper()
    assert "inference_result_publication_not_authorized" in sql


def test_genuine_execution_then_completion_is_refused_on_default_schema(
    migrated, database, db_path, loaded
):
    """The science runs; persistence is refused; NOTHING is left behind."""
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        # the executor genuinely produced science ...
        assert execution["projection"]["calibrated_research_score"] > 0.0
        before = _counts(db_path)
        with pytest.raises(Exception) as excinfo:
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=execution,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        # the OPERATIVE barrier refuses: integration is disabled by default
        assert getattr(excinfo.value, "code", "") == "actual_integration_disabled"
        after = _counts(db_path)
        assert after["results"] == before["results"] == 0
        status, review_state, _, current_result_id = _assessment_state(
            db_path, ids.assessment_id
        )
        assert current_result_id is None
        assert status in {C.ASSESSMENT_INFERENCE_RUNNING, C.ASSESSMENT_INPUT_VALIDATED}


# --------------------------------------------------------------------------- #
# 2 — candidate delta applied but NOT activated: still refuses
# --------------------------------------------------------------------------- #


def test_delta_applied_without_activation_still_refuses(
    migrated, database, db_path, loaded
):
    _apply_delta(migrated)
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        with pytest.raises(ai.ActualIntegrationRefusal):
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=execution,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 0


# --------------------------------------------------------------------------- #
# 3 — activated disposable database: the result lands atomically
# --------------------------------------------------------------------------- #


@pytest.fixture
def activated(migrated, db_path):
    _apply_delta(migrated)
    _activate(db_path)
    return migrated


def test_activated_completion_persists_one_research_only_result(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        with write_transaction(database) as session:
            outcome = completion.complete_educational(
                session=session, clock=clock, execution=execution,
                trusted_calibration=loaded["trusted_calibration"],
                expected_identity=loaded["expected_identity"],
            )
        assert outcome  # completion returned a receipt/outcome mapping

        assert _counts(db_path)["results"] == 1
        status, review_state, review_version, current_result_id = _assessment_state(
            db_path, ids.assessment_id
        )
        assert status == C.ASSESSMENT_PENDING_REVIEW
        assert review_state == C.REVIEW_NOT_REVIEWED
        assert review_version == 0
        assert current_result_id is not None


def test_persisted_row_is_research_only_and_matches_the_execution(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        with write_transaction(database) as session:
            completion.complete_educational(
                session=session, clock=clock, execution=execution,
                trusted_calibration=loaded["trusted_calibration"],
                expected_identity=loaded["expected_identity"],
            )
        with read_transaction(database) as session:
            row = session.query(InferenceResult).one()
            completion.assert_result_is_research_only({c.name: getattr(row, c.name)
                                                       for c in row.__table__.columns})
            # the persisted score IS the one this execution computed
            assert row.calibrated_research_score == pytest.approx(
                execution["projection"]["calibrated_research_score"], abs=0.0
            )
            assert row.raw_model_score == execution["projection"]["raw_model_score"]


def test_second_completion_for_the_same_attempt_is_refused(
    activated, database, db_path, loaded
):
    """Exactly-once: a replay cannot create a second result row."""
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        with write_transaction(database) as session:
            completion.complete_educational(
                session=session, clock=clock, execution=execution,
                trusted_calibration=loaded["trusted_calibration"],
                expected_identity=loaded["expected_identity"],
            )
        with pytest.raises(ai.ActualIntegrationRefusal):
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=execution,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 1


# --------------------------------------------------------------------------- #
# 4 — the bridge refuses forged / mismatched material
# --------------------------------------------------------------------------- #


def test_bridge_refuses_a_receipt_that_is_not_the_executors(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        forged = dict(execution)
        forged_receipt = dict(execution["receipt"])
        forged_receipt["normalized_inputs_sha256"] = "0" * 64
        forged["receipt"] = forged_receipt
        with pytest.raises(Exception) as excinfo:
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=forged,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert "input_mismatch" in str(excinfo.value) or "execution_receipt" in str(excinfo.value)
        assert _counts(db_path)["results"] == 0


def test_bridge_refuses_a_foreign_observation(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        foreign = dict(execution)
        swapped = dict(execution["observation"])
        swapped["records"] = [dict(execution["record"])]
        swapped["records"][0]["scores"] = dict(executor.HISTORICAL_D2_SCORES)
        foreign["observation"] = swapped
        with pytest.raises(Exception) as excinfo:
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=foreign,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 0


def test_bridge_refuses_replayed_historical_scores(
    activated, database, db_path, loaded
):
    """Even with a valid receipt, historical numbers may never be persisted."""
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        forged = dict(execution)
        record = dict(execution["record"])
        record["scores"] = dict(executor.HISTORICAL_D2_SCORES)
        forged["record"] = record
        with pytest.raises(Exception) as excinfo:
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=forged,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 0
        assert "envelope_mismatch" in str(excinfo.value) or "execution" in str(excinfo.value)


def test_bridge_refuses_wrong_trusted_calibration(
    activated, database, db_path, loaded
):
    """Calibration must come from the authenticated bytes, not the caller."""
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        tampered = dict(loaded["trusted_calibration"])
        tampered["slope"] = tampered["slope"] * 1.5
        with pytest.raises(Exception), write_transaction(database) as session:
            completion.complete_educational(
                session=session, clock=clock, execution=execution,
                trusted_calibration=tampered,
                expected_identity=loaded["expected_identity"],
            )
        assert _counts(db_path)["results"] == 0


# --------------------------------------------------------------------------- #
# 5 — rollback on failure leaves nothing
# --------------------------------------------------------------------------- #


def test_rollback_after_activation_revoke_leaves_no_result(
    activated, database, db_path, loaded
):
    """Revoking activation before completion refuses and persists nothing."""
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        db = sqlite3.connect(db_path)
        try:
            db.execute("UPDATE a3_activation_state SET state='REVOKED' WHERE singleton=1")
            db.commit()
        finally:
            db.close()
        with pytest.raises(ai.ActualIntegrationRefusal):
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=execution,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 0
        status, _, _, current_result_id = _assessment_state(db_path, ids.assessment_id)
        assert status != C.ASSESSMENT_PENDING_REVIEW
        assert current_result_id is None


def test_rollback_on_grant_revocation(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        db = sqlite3.connect(db_path)
        try:
            db.execute(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=? "
                "WHERE singleton=1", (NOW,)
            )
            db.commit()
        finally:
            db.close()
        with pytest.raises(ai.ActualIntegrationRefusal):
            with write_transaction(database) as session:
                completion.complete_educational(
                    session=session, clock=clock, execution=execution,
                    trusted_calibration=loaded["trusted_calibration"],
                    expected_identity=loaded["expected_identity"],
                )
        assert _counts(db_path)["results"] == 0


def test_wrong_fence_token_is_refused(
    activated, database, db_path, loaded
):
    clock = _fixed_clock()
    if True:
        ids = _seed_chain(database, clock=clock)
        execution = _execute(loaded, ids)
        forged = dict(execution)
        request = dict(execution["request"])
        request["fence_token"] = "9" * 64
        forged["request"] = request
        with pytest.raises(Exception), write_transaction(database) as session:
            completion.complete_educational(
                session=session, clock=clock, execution=forged,
                trusted_calibration=loaded["trusted_calibration"],
                expected_identity=loaded["expected_identity"],
            )
        assert _counts(db_path)["results"] == 0
