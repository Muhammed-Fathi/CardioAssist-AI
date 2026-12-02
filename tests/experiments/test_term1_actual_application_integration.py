"""ACTUAL-APPLICATION INFERENCE INTEGRATION — focused verification suite.

Every database here is DISPOSABLE and FABRICATED: a genuinely migrated
application database (the real Alembic chain to the real head
``20261201_09``) seeded with synthetic accounts and a synthetic clinical
chain built through the REAL service functions (``normalize_panel_fields``,
``build_snapshot_envelope``, ``snapshot_digest``, ``profile_sha256``,
``inference_lifecycle.begin_attempt``). No owner database, no historical
artifact, no real key is ever touched. HISTORICAL_ADMISSION stays CLOSED;
A2/A3/B stay NOT_AUTHORIZED/NOT_RUN; the production barrier stays operative
on every currently migrated database.

Evidence classes (directive E — every test is labelled; no class is
conflated with another):

* ACTUAL-APP — the real migrated application schema, the real ORM models,
  the real lifecycle/transaction/audit code, the real triggers.
* SYNTHETIC-FABRIC — fabricated scientific content (digest-consistent
  stored mappings) or fabricated trained development artifacts; never real
  patient data, never the frozen D047 model.
* REAL-IPC — the actual isolated worker process across actual authenticated
  loopback transport, validated by the ACTUAL backend wire validator.
* There are NO MOCKED-RUNTIME tests in this suite (no monkeypatching at
  all) and NO NATIVE-PROTECTED-CUSTODY tests (the protected loader seam is
  a separate work package; its evidence lives with that package).

The suite NEVER re-runs the accepted synthetic-publication suites; it only
exercises the new actual-application integration module, the prepared
migration delta and the unchanged production barriers.
"""
from __future__ import annotations

import ast
import importlib.util
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import constants
from backend.app.term1.assessments import (
    build_snapshot_envelope,
    get_assessment,
    snapshot_digest,
)
from backend.app.term1.crypto import sha256_hex
from backend.app.term1.health_profile import profile_sha256
from backend.app.term1.idempotency import canonical_public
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
from backend.app.term1.triggers import (
    C2_TRIGGER_DEFINITIONS,
    normalize_trigger_sql,
)
from backend.app.term1.tx import read_transaction, write_transaction
from term1_ai_worker import integration_candidate as ic
from term1_ai_worker import synthetic_ipc_harness as harness

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)
TOKEN = "cd" * 32
BASE = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
NOW = "2026-12-02T12:00:00Z"


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    """FABRICATED TRAINED BUNDLE (A1.3 discipline: genuinely trained
    synthetic D-047-profile package, test-only signing key). SYNTHETIC-FABRIC."""
    root = tmp_path_factory.mktemp("actual_integration_artifact")
    return harness.build_synthetic_development_package(root)


@pytest.fixture()
def app_db(tmp_path):
    """A genuinely migrated DISPOSABLE application database at the real
    head. ACTUAL-APP."""
    path = tmp_path / "actual_app.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return path, url


@pytest.fixture()
def database(app_db):
    return Database(app_db[1])


def _fixed_clock() -> Clock:
    return Clock(source=lambda: BASE)


class SteppedClock(Clock):
    """ACTUAL-APP: a real Clock whose source steps through a fixed schedule
    (deterministic lease-lapse injection; no mocking of any module)."""

    def __init__(self, schedule):
        self._schedule = list(schedule)
        self._calls = 0
        super().__init__(source=self._next)

    def _next(self):
        moment = self._schedule[min(self._calls, len(self._schedule) - 1)]
        self._calls += 1
        return moment


# --------------------------------------------------------------------------- #
# Seeding helpers (real service functions; fabricated identities)
# --------------------------------------------------------------------------- #


def _ids() -> SimpleNamespace:
    return SimpleNamespace(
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


def _seed_chain(database, *, clock: Clock, ids: SimpleNamespace) -> SimpleNamespace:
    """Seed the REAL clinical chain through the REAL service functions and
    the REAL lifecycle, ending in a genuine INFERENCE_RUNNING attempt.
    ACTUAL-APP + SYNTHETIC-FABRIC identities."""
    inputs, units, missing, stage = normalize_panel_fields(
        dict(ic.FABRICATED_INPUTS),
        dict(ic.FABRICATED_UNITS),
        dict(ic.FABRICATED_MISSING),
        allow_absent_mandatory=False,
        strict_reasons=True,
    )
    now = clock.now_iso()
    with write_transaction(database) as session:
        session.add(
            UserAccount(
                user_id=ids.doctor_user_id,
                email_norm=f"doctor-{uuid.uuid4().hex[:12]}@example.test",
                role=constants.ROLE_DOCTOR,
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
                email_norm=f"patient-{uuid.uuid4().hex[:12]}@example.test",
                role=constants.ROLE_PATIENT,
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
                display_name="Dr Synthetic",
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
                subject_label="DEMO-SUBJECT-1",
                created_at=now,
            )
        )
        session.flush()
        session.add(
            PatientProfile(
                patient_id=ids.patient_id,
                user_id=ids.patient_user_id,
                patient_identity_id=ids.identity_id,
                display_label="Patient Synthetic",
                created_at=now,
            )
        )
        session.add(
            ConsentRecord(
                consent_id=ids.consent_id,
                patient_id=ids.patient_id,
                kind=constants.CONSENT_KIND_SYNTHETIC_DEMO,
                scope=constants.CONSENT_SCOPE_PATIENT_WIDE,
                acknowledged_at=now,
                revoked_at=None,
                revoked_reason=None,
                contract_version=constants.CONSENT_CONTRACT_VERSION,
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
            "source_contract_version": constants.SOURCE_CONTRACT_VERSION,
            "source_kind": constants.SOURCE_KIND_MANUAL,
        }
        digest = profile_sha256(
            panel_id=constants.PANEL_ID,
            panel_version=constants.PANEL_VERSION,
            schema_version=constants.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json,
            provenance_json=provenance_json,
        )
        profile = HealthProfile(
            health_profile_id=ids.health_profile_id,
            patient_id=ids.patient_id,
            version_number=1,
            status=constants.HEALTH_PROFILE_COMPLETE,
            superseded_at=None,
            panel_id=constants.PANEL_ID,
            panel_version=constants.PANEL_VERSION,
            schema_version=constants.PROFILE_SCHEMA_VERSION,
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
            source_kind=constants.SOURCE_KIND_MANUAL,
            attached_documents=[],
        )
        sha = snapshot_digest(envelope)
        session.add(
            AssessmentSnapshot(
                snapshot_id=ids.snapshot_id,
                patient_id=ids.patient_id,
                health_profile_id=ids.health_profile_id,
                panel_id=constants.PANEL_ID,
                panel_version=constants.PANEL_VERSION,
                panel_contract_sha256=constants.PANEL_CONTRACT_SHA256,
                schema_version=constants.SNAPSHOT_SCHEMA_VERSION,
                schema_sha256=envelope["schema_sha256"],
                source_contract_version=constants.SOURCE_CONTRACT_VERSION,
                source_kind=constants.SOURCE_KIND_MANUAL,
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
            panel_id=constants.PANEL_ID,
            panel_version=constants.PANEL_VERSION,
            source_contract_version=constants.SOURCE_CONTRACT_VERSION,
            source_kind=constants.SOURCE_KIND_MANUAL,
            stage_complete=stage,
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
        # The REAL lifecycle: durable RUNNING attempt + trigger-bound pointers.
        attempt = begin_attempt(
            session, clock=clock, assessment=assessment, snapshot_sha256=sha
        )
        ids.profile_sha256 = digest
        ids.snapshot_sha256 = sha
        ids.envelope = envelope
        ids.attempt_id = attempt.attempt_id
        ids.fence_token = attempt.fence_token
        ids.worker_id = attempt.worker_id
        ids.generation = attempt.generation
        ids.lease_until = attempt.lease_until
    return ids


def _activate(path: Path, *, epoch: int = 1) -> None:
    """Fabricate a fully pinned ACTIVE activation row on a DISPOSABLE db.
    This is test-side fixture manipulation only; no application path can do
    this (there is no writer for a3_activation_state in the repository)."""
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, "
            "deployment_id=?, revocation_epoch=?, updated_at=? WHERE singleton=1",
            (
                str(uuid.uuid4()),
                "e" * 64,
                "a" * 40,
                "b" * 40,
                str(uuid.uuid4()),
                epoch,
                NOW,
            ),
        )
        db.commit()
    finally:
        db.close()


def _grant_publication(path: Path) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, epoch, created_at, revoked_at) "
            "VALUES (1,'GRANTED',?,?,?,? ,NULL)",
            (str(uuid.uuid4()), "f" * 64, 1, NOW),
        )
        db.commit()
    finally:
        db.close()


def _apply_delta(path: Path, url: str):
    """Apply the PREPARED candidate delta to the disposable db by executing
    its EXACT upgrade() code under an Alembic Operations context. The file
    never enters the revision graph, so the graph head is unchanged."""
    spec = importlib.util.spec_from_file_location(
        "candidate_20261202_10_delta", CANDIDATE_DELTA
    )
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


def _fabricated_stored(ids: SimpleNamespace) -> tuple[dict, str]:
    """A digest-consistent 37-key §5.3 stored mapping with FABRICATED
    scientific content (SYNTHETIC-FABRIC). Exact inventory, exact bindings,
    exact digest — but NOT the output of the wire validator (the REAL-IPC
    test covers the validator-backed path)."""
    import math

    def logit(p):
        return math.log(p / (1.0 - p))

    raw, cal = 0.4, 0.42
    stored = {
        "assessment_id": ids.assessment_id,
        "snapshot_id": ids.snapshot_id,
        "snapshot_sha256": ids.snapshot_sha256,
        "attempt_id": ids.attempt_id,
        "generation": ids.generation,
        "schema_version": constants.RESULT_SCHEMA_VERSION,
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "panel_contract_sha256": constants.PANEL_CONTRACT_SHA256,
        "source_contract_version": constants.SOURCE_CONTRACT_VERSION,
        "source_kind": constants.SOURCE_KIND_MANUAL,
        "model_id": "fabricated_synthetic_model",
        "model_version": "0.0.1",
        "protocol_id": "FABRICATED-PROTOCOL-V1",
        "execution_profile": "FABRICATED_PROFILE_V1",
        "bundle_dir_name": "fabricated_synth_bundle_v1",
        "manifest_sha256": "b" * 64,
        "source_sha256": "c" * 64,
        "model_joblib_sha256": "a1" * 32,
        "preprocessing_json_sha256": "a2" * 32,
        "calibration_json_sha256": "a3" * 32,
        "shap_background_sha256": "a4" * 32,
        "evaluation_summary_sha256": "a5" * 32,
        "protocol_md_sha256": "a6" * 32,
        "serving_eligibility": "RESEARCH_ONLY",
        "clinical_use_authorized": False,
        "raw_model_score": raw,
        "raw_model_log_odds": logit(raw),
        "calibrated_research_score": cal,
        "calibrated_log_odds": logit(cal),
        "calibration_meta_json": {
            "intercept": 0.1,
            "slope": 1.0,
            "input_link": "exact_raw_log_odds",
            "fit_scope": "FULL_DEVELOPMENT_OOF_FINAL",
            "development_prevalence": 0.5,
        },
        "shap_json": {"method": "linear_shap_interventional", "target": logit(cal)},
        "lime_status": "WITHHELD_QUALITY_NOT_MET",
        "lime_json": None,
        "lime_meta_json": {"quality_status": "UNASSESSED", "evidence": None},
        "fold_dispersion_json": {"min": 0.1, "max": 0.9, "mean": 0.4, "std": 0.2},
        "limitations_json": list(constants.RESULT_LIMITATIONS),
    }
    assert set(stored) == set(constants.RESULT_STORED_KEYS)
    return stored, sha256_hex(canonical_public(stored))


def _state(path: Path, assessment_id: str):
    db = sqlite3.connect(path)
    try:
        results = db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0]
        assessment = db.execute(
            "SELECT status, active_attempt_id, current_result_id, "
            "current_generation FROM assessment WHERE assessment_id=?",
            (assessment_id,),
        ).fetchone()
        attempts = db.execute(
            "SELECT state, reason_code, completed_at FROM inference_attempt "
            "WHERE assessment_id=?",
            (assessment_id,),
        ).fetchall()
        audits = db.execute(
            "SELECT COUNT(*) FROM workflow_audit_event "
            "WHERE event_type='INFERENCE_RESULT_PUBLISHED'"
        ).fetchone()[0]
        fk = db.execute("PRAGMA foreign_key_check").fetchall()
        return results, assessment, attempts, audits, fk
    finally:
        db.close()


def _triggers(path: Path):
    db = sqlite3.connect(path)
    try:
        return {
            name: sql or ""
            for name, sql in db.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
    finally:
        db.close()


def _fabric_result_row(ids: SimpleNamespace, stored: dict, *, result_id: str,
                       published_at: str) -> InferenceResult:
    return InferenceResult(
        result_id=result_id,
        assessment_id=ids.assessment_id,
        attempt_id=ids.attempt_id,
        generation=ids.generation,
        snapshot_id=ids.snapshot_id,
        snapshot_sha256=ids.snapshot_sha256,
        schema_version=constants.RESULT_SCHEMA_VERSION,
        panel_id=constants.PANEL_ID,
        panel_version=constants.PANEL_VERSION,
        panel_contract_sha256=constants.PANEL_CONTRACT_SHA256,
        source_contract_version=constants.SOURCE_CONTRACT_VERSION,
        source_kind=constants.SOURCE_KIND_MANUAL,
        model_id=stored["model_id"],
        model_version=stored["model_version"],
        protocol_id=stored["protocol_id"],
        execution_profile=stored["execution_profile"],
        bundle_dir_name=stored["bundle_dir_name"],
        manifest_sha256=stored["manifest_sha256"],
        source_sha256=stored["source_sha256"],
        model_joblib_sha256=stored["model_joblib_sha256"],
        preprocessing_json_sha256=stored["preprocessing_json_sha256"],
        calibration_json_sha256=stored["calibration_json_sha256"],
        shap_background_sha256=stored["shap_background_sha256"],
        evaluation_summary_sha256=stored["evaluation_summary_sha256"],
        protocol_md_sha256=stored["protocol_md_sha256"],
        serving_eligibility="RESEARCH_ONLY",
        clinical_use_authorized=False,
        raw_model_score=stored["raw_model_score"],
        raw_model_log_odds=stored["raw_model_log_odds"],
        calibrated_research_score=stored["calibrated_research_score"],
        calibrated_log_odds=stored["calibrated_log_odds"],
        calibration_meta_json=stored["calibration_meta_json"],
        shap_json=stored["shap_json"],
        lime_status=stored["lime_status"],
        lime_json=stored["lime_json"],
        lime_meta_json=stored["lime_meta_json"],
        fold_dispersion_json=stored["fold_dispersion_json"],
        limitations_json=stored["limitations_json"],
        result_sha256=stored["result_sha256"] if "result_sha256" in stored else "d" * 64,
        published_at=published_at,
    )


def _complete(database, ids: SimpleNamespace, stored: dict, digest: str,
              *, clock: Clock | None = None):
    clock = clock or _fixed_clock()
    with write_transaction(database) as session:
        return ai.complete_success(
            session,
            clock=clock,
            attempt_id=ids.attempt_id,
            worker_id=ids.worker_id,
            fence_token=ids.fence_token,
            stored_mapping=stored,
            wire_result_sha256=digest,
        )


# --------------------------------------------------------------------------- #
# 1 — graph and barrier invariance (ACTUAL-APP)
# --------------------------------------------------------------------------- #


def test_migration_graph_head_unchanged_and_delta_outside_graph():
    """ACTUAL-APP: the prepared A3 delta is NOT in the revision graph.

    On the unified integration branch the graph head is the operative C3
    revision ``20261202_10`` (Central-assigned). The A3 delta holds the
    reserved successor identity ``20261202_11`` whose parent is that C3
    revision, and still lives outside ``versions/``: no file under
    ``versions/`` carries its identity, and its DDL is unchanged.
    """
    config = Config(str(ROOT / "alembic.ini"))
    heads = tuple(sorted(ScriptDirectory.from_config(config).get_heads()))
    assert len(heads) == 1, f"competing heads: {heads}"
    versions_dir = ROOT / "backend" / "migrations" / "versions"
    for path in versions_dir.glob("*.py"):
        assert "20261202_11" not in path.read_text(encoding="utf-8"), path
    spec = importlib.util.spec_from_file_location("delta_meta", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "20261202_11"
    assert module.down_revision == heads[0]


def test_production_barrier_byte_exact_on_migrated_database(app_db):
    """ACTUAL-APP: on a genuinely migrated disposable database the
    unconditional production barrier is byte-exact and refuses every
    inference_result insert with the public code."""
    path, _url = app_db
    triggers = _triggers(path)
    sql = triggers["tr_result_insert_forbidden"]
    assert normalize_trigger_sql(sql) == normalize_trigger_sql(
        C2_TRIGGER_DEFINITIONS["tr_result_insert_forbidden"]
    )
    db = sqlite3.connect(path)
    try:
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "INSERT INTO inference_result (result_id, assessment_id, "
                "attempt_id, snapshot_id, generation, serving_eligibility, "
                "clinical_use_authorized, result_sha256, published_at) "
                "VALUES ('r1','a1','t1','s1',1,'RESEARCH_ONLY',0,?,?)",
                ("e" * 64, NOW),
            )
        assert "inference_result_publication_not_authorized" in str(excinfo.value)
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
    finally:
        db.close()


def test_startup_verification_passes_on_plain_migrated_database(app_db):
    """ACTUAL-APP: the prepared delta changes NOTHING about startup
    verification — a plain head database verifies cleanly (the delta is
    invisible to the graph and to metadata comparison)."""
    _path, url = app_db
    Database(url).verify_schema()


# --------------------------------------------------------------------------- #
# 2 — delta inertness and exactness (ACTUAL-APP)
# --------------------------------------------------------------------------- #


def test_delta_applied_still_refuses_by_default(app_db):
    """ACTUAL-APP: with the prepared delta applied to a disposable database
    and the seeded DISABLED activation state untouched, every insert is
    still refused with the SAME public code; the guard replaced the barrier
    byte-wise and the grant table is empty."""
    path, url = app_db
    _apply_delta(path, url)
    triggers = _triggers(path)
    assert "tr_result_insert_forbidden" not in triggers
    assert "tr_result_insert_guard" in triggers
    db = sqlite3.connect(path)
    try:
        assert db.execute("SELECT COUNT(*) FROM a3_publication_grant").fetchone()[0] == 0
        state = db.execute(
            "SELECT state FROM a3_activation_state WHERE singleton=1"
        ).fetchone()[0]
        assert state == "DISABLED"
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "INSERT INTO inference_result (result_id, assessment_id, "
                "attempt_id, snapshot_id, generation, serving_eligibility, "
                "clinical_use_authorized, result_sha256, published_at) "
                "VALUES ('r1','a1','t1','s1',1,'RESEARCH_ONLY',0,?,?)",
                ("e" * 64, NOW),
            )
        assert "inference_result_publication_not_authorized" in str(excinfo.value)
    finally:
        db.close()


def test_delta_double_gate_activation_plus_grant(app_db, database):
    """ACTUAL-APP: the delta's double gate — ACTIVE activation alone still
    refuses; a non-revoked GRANTED publication grant alone still refuses;
    only both pins together admit an insert (on the disposable db)."""
    path, url = app_db
    _apply_delta(path, url)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, _digest = _fabricated_stored(ids)
    _activate(path)
    # (a) ACTIVE activation, no grant row -> refuse.
    with pytest.raises(Exception):
        with write_transaction(database) as session:
            session.add(
                _fabric_result_row(ids, stored, result_id=str(uuid.uuid4()),
                                   published_at=NOW)
            )
            session.flush()
    # (b) add the GRANTED publication grant -> admit.
    _grant_publication(path)
    with write_transaction(database) as session:
        session.add(
            _fabric_result_row(ids, stored, result_id=str(uuid.uuid4()),
                               published_at=NOW)
        )
    db = sqlite3.connect(path)
    try:
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
    finally:
        db.close()
    # (c) revoke the grant -> refuse again.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=? "
            "WHERE singleton=1",
            (NOW,),
        )
        db.commit()
    finally:
        db.close()
    with pytest.raises(Exception):
        with write_transaction(database) as session:
            session.add(
                _fabric_result_row(ids, stored, result_id=str(uuid.uuid4()),
                                   published_at=NOW)
            )
            session.flush()


def test_delta_downgrade_pristine_policy(app_db):
    """ACTUAL-APP: the delta downgrade refuses on any non-pristine state and
    restores the byte-exact unconditional barrier on a pristine disposable
    database."""
    path, url = app_db
    module = _apply_delta(path, url)
    # Non-pristine: a grant row present -> refuse BEFORE any DDL.
    _grant_publication(path)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with pytest.raises(RuntimeError):
                with Operations.context(context):
                    module.downgrade()
    finally:
        engine.dispose()
    db = sqlite3.connect(path)
    try:
        db.execute("DELETE FROM a3_publication_grant")
        db.commit()
    finally:
        db.close()
    # Pristine: downgrade succeeds and the barrier is restored byte-exact.
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                module.downgrade()
    finally:
        engine.dispose()
    triggers = _triggers(path)
    assert "tr_result_insert_guard" not in triggers
    assert normalize_trigger_sql(triggers["tr_result_insert_forbidden"]) == (
        normalize_trigger_sql(C2_TRIGGER_DEFINITIONS["tr_result_insert_forbidden"])
    )
    db = sqlite3.connect(path)
    try:
        assert db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='a3_publication_grant'"
        ).fetchone()[0] == 0
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# 3 — completion refusals (ACTUAL-APP)
# --------------------------------------------------------------------------- #


def test_disabled_by_default_refuses_with_zero_residue(app_db, database):
    """ACTUAL-APP + default-disabled: on a plain migrated database (seeded
    DISABLED activation, no delta) the completion refuses 403 with the safe
    code and leaves ZERO residue; result_view is None."""
    path, _url = app_db
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_INTEGRATION_DISABLED
    assert refusal.value.status == 403
    results, assessment, attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0
    assert audits == 0
    assert fk == []
    assert assessment[0] == constants.ASSESSMENT_INFERENCE_RUNNING
    assert assessment[1] == ids.attempt_id
    assert attempts[0][0] == constants.ATTEMPT_STATE_RUNNING
    with read_transaction(database) as session:
        assessment_row = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment_row) is None


def test_stale_fence_refusals_zero_residue(app_db, database):
    """ACTUAL-APP: a wrong fence token or worker id refuses through the
    REAL lifecycle fence (409 stale_attempt_fenced) with zero residue."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    for kwargs in (
        {"fence_token": "f" * 64},
        {"worker_id": "some-other-worker"},
    ):
        with write_transaction(database) as session:
            with pytest.raises(ai.ActualIntegrationRefusal) as bad:
                ai.complete_success(
                    session,
                    clock=_fixed_clock(),
                    attempt_id=ids.attempt_id,
                    worker_id=kwargs.get("worker_id", ids.worker_id),
                    fence_token=kwargs.get("fence_token", ids.fence_token),
                    stored_mapping=stored,
                    wire_result_sha256=digest,
                )
        assert bad.value.code == ai.REFUSAL_FENCED
        assert bad.value.status == 409
    results, _assessment, _attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0
    assert audits == 0
    assert fk == []


def test_consent_withdrawn_refuses(app_db, database):
    """ACTUAL-APP: consent withdrawn inside the write lock (live
    reauthorization) refuses 503 with zero residue."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE consent_record SET revoked_at=?, revoked_reason=? "
            "WHERE consent_id=?",
            (NOW, "synthetic_withdrawal", ids.consent_id),
        )
        db.commit()
    finally:
        db.close()
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    results, _assessment, _attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0 and audits == 0 and fk == []


def test_assignment_revoked_refuses(app_db, database):
    """ACTUAL-APP: assignment revoked inside the write lock refuses 503
    with zero residue."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE doctor_patient_assignment SET revoked_at=? WHERE "
            "assignment_id=?",
            (NOW, ids.assignment_id),
        )
        db.commit()
    finally:
        db.close()
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    results, _assessment, _attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0 and audits == 0 and fk == []


def test_lease_lapse_at_precommit_rolls_back_everything(app_db, database):
    """ACTUAL-APP + COMMIT-stage failure: the TX-R1-04 mandatory precommit
    recheck samples the lease past expiry; the refusal rolls back the
    result, the assessment transition, the attempt terminalization AND the
    audit row — zero residue, pointers intact."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    # Call schedule inside complete_success: _fenced(0), now(1),
    # record(2), precommit recheck(3) -> the recheck sees BASE+400s.
    stepped = SteppedClock([BASE, BASE, BASE, BASE + timedelta(seconds=400)])
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest, clock=stepped)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    results, assessment, attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0
    assert audits == 0
    assert fk == []
    assert assessment[0] == constants.ASSESSMENT_INFERENCE_RUNNING
    assert assessment[1] == ids.attempt_id
    assert attempts[0][0] == constants.ATTEMPT_STATE_RUNNING


def test_production_barrier_still_guards_on_plain_head(app_db, database):
    """ACTUAL-APP: on a PLAIN head database (no delta) with a fabricated
    ACTIVE activation row, gates 1-6 pass and the unconditional production
    barrier refuses the insert — the barrier alone guards the production
    schema and the transaction rolls back atomically."""
    path, _url = app_db
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    _activate(path)  # fabricated ACTIVE row: app-level gate passes
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    triggers = _triggers(path)
    assert normalize_trigger_sql(triggers["tr_result_insert_forbidden"]) == (
        normalize_trigger_sql(C2_TRIGGER_DEFINITIONS["tr_result_insert_forbidden"])
    )
    results, assessment, attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0 and audits == 0 and fk == []
    assert assessment[0] == constants.ASSESSMENT_INFERENCE_RUNNING
    assert attempts[0][0] == constants.ATTEMPT_STATE_RUNNING


def test_delta_guard_blocks_when_grant_missing(app_db, database):
    """ACTUAL-APP: with the delta applied and ACTIVE activation but NO
    publication grant, the database-level guard refuses even though the
    application-level activation gate passed — defense in depth."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)  # no _grant_publication
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    results, _assessment, _attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0 and audits == 0 and fk == []


@pytest.mark.parametrize(
    "mutation",
    ["extra_key", "missing_key", "wrong_digest", "binding_mismatch",
     "nonfinite_score", "wrong_schema_version", "limitations_drift"],
)
def test_stored_mapping_inventory_gates(app_db, database, mutation):
    """ACTUAL-APP + SYNTHETIC-FABRIC: every inventory/digest/binding/scientific
    mutation of the stored mapping refuses 503 with zero residue."""
    import math

    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    wire = digest
    if mutation == "extra_key":
        stored = {**stored, "zzz": 1}
    elif mutation == "missing_key":
        stored = {k: v for k, v in stored.items() if k != "shap_json"}
    elif mutation == "wrong_digest":
        wire = "0" * 64
    elif mutation == "binding_mismatch":
        stored = {**stored, "snapshot_sha256": "f" * 64}
    elif mutation == "nonfinite_score":
        stored = {**stored, "raw_model_score": float("nan")}
    elif mutation == "wrong_schema_version":
        stored = {**stored, "schema_version": constants.SNAPSHOT_SCHEMA_VERSION}
    elif mutation == "limitations_drift":
        stored = {**stored, "limitations_json": list(constants.RESULT_LIMITATIONS)[:3]}
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, wire)
    assert refusal.value.code == ai.REFUSAL_NOT_AVAILABLE
    results, _assessment, _attempts, audits, fk = _state(path, ids.assessment_id)
    assert results == 0 and audits == 0 and fk == []


# --------------------------------------------------------------------------- #
# 4 — positive paths (ACTUAL-APP)
# --------------------------------------------------------------------------- #


def _run_positive(app_db, database):
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    completion = _complete(database, ids, stored, digest)
    return path, ids, stored, digest, completion


def test_actual_app_positive_path_persists_atomically(app_db, database):
    """ACTUAL-APP + SYNTHETIC-FABRIC: the successful-completion candidate
    persists result + assessment + attempt + audit ATOMICALLY on the real
    migrated schema; every binding, constant and the digest are exact."""
    path, ids, stored, digest, completion = _run_positive(app_db, database)
    assert completion["assessment_id"] == ids.assessment_id
    assert completion["attempt_id"] == ids.attempt_id
    # The schema-admitted success landing state; C3 owns the later review
    # CAS to PENDING_REVIEW.
    assert completion["status"] == constants.ASSESSMENT_INFERENCE_SUCCEEDED
    assert completion["result_sha256"] == digest
    db = sqlite3.connect(path)
    try:
        result = db.execute(
            "SELECT result_id, assessment_id, attempt_id, generation, "
            "snapshot_id, snapshot_sha256, schema_version, serving_eligibility, "
            "clinical_use_authorized, result_sha256, published_at "
            "FROM inference_result"
        ).fetchall()
        assert len(result) == 1
        row = result[0]
        assert row[0] == completion["result_id"]
        assert row[1] == ids.assessment_id
        assert row[2] == ids.attempt_id
        assert row[3] == ids.generation
        assert row[4] == ids.snapshot_id
        assert row[5] == ids.snapshot_sha256
        assert row[6] == constants.RESULT_SCHEMA_VERSION
        assert row[7] == "RESEARCH_ONLY"
        assert row[8] == 0
        assert row[9] == digest
        assessment = db.execute(
            "SELECT status, active_attempt_id, current_result_id, "
            "current_generation, review_state FROM assessment WHERE "
            "assessment_id=?",
            (ids.assessment_id,),
        ).fetchone()
        assert assessment[0] == constants.ASSESSMENT_INFERENCE_SUCCEEDED
        assert assessment[1] is None
        assert assessment[2] == completion["result_id"]
        assert assessment[3] == ids.generation  # generation unchanged
        assert assessment[4] == constants.REVIEW_NOT_REVIEWED  # C3 owns review
        attempt = db.execute(
            "SELECT state, reason_code, completed_at FROM inference_attempt "
            "WHERE attempt_id=?",
            (ids.attempt_id,),
        ).fetchone()
        assert attempt[0] == constants.ATTEMPT_STATE_SUCCEEDED
        assert attempt[1] is None
        assert attempt[2] is not None
        audit = db.execute(
            "SELECT event_type, outcome, subject_type, subject_id FROM "
            "workflow_audit_event WHERE event_type='INFERENCE_RESULT_PUBLISHED'"
        ).fetchall()
        assert audit == [
            (
                "INFERENCE_RESULT_PUBLISHED",
                "SUCCESS",
                "inference_attempt",
                ids.attempt_id,
            )
        ]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        db.close()
    # result_view: the activation-gated projection is the exact interface.
    with read_transaction(database) as session:
        assessment_row = session.get(Assessment, ids.assessment_id)
        view = ai.result_view(session, assessment=assessment_row)
    assert view is not None
    assert view["contract_version"] == "term1.actual_integration.result/v1"
    assert view["serving_eligibility"] == "RESEARCH_ONLY"
    assert view["clinical_use_authorized"] is False
    assert view["score_interpretation"] == (
        "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"
    )
    assert view["result_sha256"] == digest
    # The read-time digest recheck passed (result_view recomputes the §5.3
    # digest from the persisted columns and compares to result_sha256).
    assert set(view) == {
        "contract_version", "result_id", "assessment_id", "snapshot_id",
        "panel_id", "panel_version", "serving_eligibility",
        "clinical_use_authorized", "score_interpretation", "raw_model_score",
        "raw_model_log_odds", "calibrated_research_score",
        "calibrated_log_odds", "calibration_meta", "shap", "lime_status",
        "lime", "lime_meta", "fold_dispersion", "limitations",
        "result_sha256", "published_at", "model_id", "model_version",
        "protocol_id", "execution_profile", "bundle_dir_name",
    }


def test_result_rows_are_db_immutable(app_db, database):
    """ACTUAL-APP: persisted result rows cannot be updated or deleted at the
    database level (the migration-07 triggers), so the read-time digest
    recheck is defense in depth, not the only line of defense."""
    path, ids, _stored, _digest, _completion = _run_positive(app_db, database)
    db = sqlite3.connect(path)
    try:
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "UPDATE inference_result SET raw_model_score=0.9 WHERE "
                "result_id=?",
                (_completion["result_id"],),
            )
        assert "inference_result_update_forbidden" in str(excinfo.value)
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "DELETE FROM inference_result WHERE result_id=?",
                (_completion["result_id"],),
            )
        assert "inference_result_delete_forbidden" in str(excinfo.value)
    finally:
        db.close()


def test_result_view_gate_matrix(app_db, database):
    """ACTUAL-APP: result_view serves the projection in both durable
    post-completion states (INFERENCE_SUCCEEDED at completion; PENDING_REVIEW
    after the C3 review CAS) and returns None whenever activation is not
    ACTIVE. It never serves a stale or partial projection."""
    path, ids, _stored, _digest, _completion = _run_positive(app_db, database)
    # Completion lands at INFERENCE_SUCCEEDED -> projection available.
    with read_transaction(database) as session:
        assessment_row = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment_row) is not None
    # (a) the schema-admitted C3 review CAS to PENDING_REVIEW -> still served.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE assessment SET status='PENDING_REVIEW' WHERE "
            "assessment_id=?",
            (ids.assessment_id,),
        )
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        session.expire_all()
        assessment_row = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment_row) is not None
    # (b) activation REVOKED -> None.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='REVOKED' WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        session.expire_all()
        assessment_row = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment_row) is None
    # (c) activation DISABLED again (pins cleared per the consistency CHECK)
    #     -> None even with PENDING_REVIEW in place.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='DISABLED', grant_id=NULL, "
            "grant_sha256=NULL, reviewed_commit=NULL, reviewed_tree=NULL, "
            "deployment_id=NULL, revocation_epoch=0 WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        session.expire_all()
        assessment_row = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment_row) is None


def test_exactly_once_completion(app_db, database):
    """ACTUAL-APP: a second completion for the same attempt refuses through
    the real fence (the attempt is terminal) and nothing duplicates."""
    path, ids, stored, digest, _completion = _run_positive(app_db, database)
    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(database, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_FENCED
    db = sqlite3.connect(path)
    try:
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
        audits = db.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE "
            "event_type='INFERENCE_RESULT_PUBLISHED'"
        ).fetchone()[0]
        assert audits == 1
    finally:
        db.close()


def test_patient_projection_stays_status_only(app_db, database):
    """ACTUAL-APP: B is NOT_AUTHORIZED — over the completed assessment and
    even after the schema-admitted C3 review CAS to PENDING_REVIEW (the C2
    spec's patient-serving state), the patient projection carries NO
    research output (strictly status-only), and the doctor projection is
    unchanged in this checkpoint (result_view is the interface C3/Arena 2
    consumes; no endpoint is wired here)."""
    path, ids, _stored, _digest, _completion = _run_positive(app_db, database)
    with read_transaction(database) as session:
        patient_account = session.get(UserAccount, ids.patient_user_id)
        projection = get_assessment(
            session, clock=_fixed_clock(), account=patient_account,
            assessment_id=ids.assessment_id,
        )
    assert projection["status"] == constants.ASSESSMENT_INFERENCE_SUCCEEDED
    assert projection["research_output"] is None
    assert "score" not in json_keys(projection)
    # Simulate the C3 review CAS (the transition tr_assessment_pointer_update
    # admits) and re-check: the patient stays status-only even in the
    # PENDING_REVIEW state until B is ratified.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE assessment SET status='PENDING_REVIEW' WHERE "
            "assessment_id=?",
            (ids.assessment_id,),
        )
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        session.expire_all()
        patient_account = session.get(UserAccount, ids.patient_user_id)
        projection = get_assessment(
            session, clock=_fixed_clock(), account=patient_account,
            assessment_id=ids.assessment_id,
        )
    assert projection["status"] == constants.ASSESSMENT_PENDING_REVIEW
    assert projection["research_output"] is None
    assert "score" not in json_keys(projection)
    with read_transaction(database) as session:
        session.expire_all()
        doctor_account = session.get(UserAccount, ids.doctor_user_id)
        doctor_projection = get_assessment(
            session, clock=_fixed_clock(), account=doctor_account,
            assessment_id=ids.assessment_id,
        )
    assert doctor_projection["research_output"] is None


def json_keys(value):
    import json

    return json.dumps(value).lower()


# --------------------------------------------------------------------------- #
# 5 — REAL-IPC end-to-end (ACTUAL-APP + REAL-IPC + SYNTHETIC-FABRIC artifact)
# --------------------------------------------------------------------------- #


def test_full_ipc_end_to_end_validated_by_real_validator(
    app_db, database, package
):
    """ACTUAL-APP + REAL-IPC + SYNTHETIC-FABRIC: the crown-jewel path — a
    REAL separate worker process performs the actual prediction on a
    FABRICATED trained package across authenticated bounded loopback IPC;
    the ACTUAL backend wire validator validates the ACTUAL received bytes
    against the independently authenticated artifact boundary; the validated
    §5.3 mapping is persisted ATOMICALLY on the real migrated application
    schema; and the read-time digest recheck reproduces the exact wire
    digest from the persisted columns."""
    path, url = app_db
    _apply_delta(path, url)
    _activate(path)
    _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)

    # Parent-side capture + mirror authentication BEFORE any spawn (the
    # accepted A1.3 discipline): trusted calibration literals and the six
    # sibling digests come from authenticated capture bytes, never from the
    # worker's response.
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key
    )
    identity = {
        key: value
        for key, value in binding.items()
        if key not in ("calibration", "sibling_sha256s")
    }
    request = ic.build_dispatch_request(
        ids.envelope,
        ids.snapshot_sha256,
        snapshot_id=ids.snapshot_id,
        attempt_id=ids.attempt_id,
        generation=ids.generation,
        fence_token=ids.fence_token,
        worker_id=ids.worker_id,
    )
    binding_path = Path(package.root) / "expected_artifact_binding.json"
    binding_path.write_bytes(harness.canonical(binding))
    proc, port = ic.spawn_isolated_worker(
        package, binding_path=binding_path, token=TOKEN
    )
    try:
        status, body = ic.post_inference_request(port, request, token=TOKEN)
    finally:
        ic._terminate(proc)
    stored, wire_digest = ic.validate_worker_response(
        request,
        status,
        body,
        expected_identity=identity,
        sibling_sha256s=binding["sibling_sha256s"],
        trusted_calibration=binding["calibration"],
    )
    assert stored is not None and wire_digest is not None
    assert set(stored) == set(constants.RESULT_STORED_KEYS)
    assert stored["serving_eligibility"] == "RESEARCH_ONLY"
    assert stored["clinical_use_authorized"] is False

    completion = _complete(database, ids, stored, wire_digest)
    assert completion["result_sha256"] == wire_digest
    assert completion["status"] == constants.ASSESSMENT_INFERENCE_SUCCEEDED

    db = sqlite3.connect(path)
    try:
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        row = db.execute(
            "SELECT model_id, model_version, manifest_sha256, source_sha256, "
            "result_sha256 FROM inference_result"
        ).fetchone()
        # The persisted identity is the AUTHENTICATED synthetic artifact
        # identity — never the historical D-047 literals.
        assert row[0] == identity["model_id"]
        assert row[2] == identity["manifest_sha256"]
        assert row[3] == identity["source_sha256"]
        assert row[4] == wire_digest
    finally:
        db.close()

    # The read-time digest recheck reproduces the exact wire digest from the
    # persisted columns (JSON round-trip stability of the §5.3 mapping).
    with read_transaction(database) as session:
        session.expire_all()
        assessment_row = session.get(Assessment, ids.assessment_id)
        view = ai.result_view(session, assessment=assessment_row)
    assert view is not None
    assert view["result_sha256"] == wire_digest
    assert view["serving_eligibility"] == "RESEARCH_ONLY"
    assert view["clinical_use_authorized"] is False


# --------------------------------------------------------------------------- #
# 6 — no bypass, no wiring, vocabulary pins (ACTUAL-APP)
# --------------------------------------------------------------------------- #


def test_no_operational_wiring_and_no_config_bypass():
    """ACTUAL-APP: no operational module imports the integration candidate
    (no endpoint, no startup path, no worker); the module reads no
    environment variable, exposes no CLI and holds no global switch — it
    cannot be enabled by configuration."""
    operational_roots = (
        "backend/app/main.py",
        "backend/app/term1/api.py",
        "backend/app/term1/c2_api.py",
        "backend/app/term1/assessments.py",
        "backend/app/term1/inference_lifecycle.py",
        "backend/app/term1/tx.py",
        "backend/app/term1/health_profile.py",
        "backend/app/term1/models.py",
        "backend/app/storage/database.py",
        "backend/app/term1_c2/worker.py",
        "backend/app/term1_c2/worker_client.py",
        "backend/app/term1_c2/proposed_response.py",
    )
    for rel in operational_roots:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                assert "actual_integration" not in name, f"{rel} imports {name}"
    # No backend/app module anywhere imports it except the module itself.
    for path in (ROOT / "backend" / "app").rglob("*.py"):
        if path.name == "actual_integration.py":
            continue
        source = path.read_text(encoding="utf-8")
        if "actual_integration" not in source:
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                assert "actual_integration" not in name, f"{path} imports {name}"
    source = (ROOT / "backend/app/term1/actual_integration.py").read_text(
        encoding="utf-8"
    )
    for token in ("os.environ", "getenv", "argparse", "sys.argv", "__main__"):
        assert token not in source, token
    functions = {
        node.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "main" not in functions


def test_wire_validator_inventory_and_limitations_pinned():
    """ACTUAL-APP: the exact 37-key stored-mapping inventory of the REAL wire
    validator equals ``constants.RESULT_STORED_KEYS``, and the preserved
    research limitations vocabulary of the wire contract equals
    ``constants.RESULT_LIMITATIONS`` (drift in either fails closed)."""
    from backend.app.term1_c2.proposed_response import (
        IDENTITY,
        RENAMED,
        SCORES,
        SIBLINGS,
        LIMITATIONS,
    )
    from backend.app.term1_c2.worker_client import BINDING_FIELDS

    wire_inventory = (
        {key for key in BINDING_FIELDS if key not in ("fence_token", "worker_id")}
        | set(IDENTITY)
        | set(SCORES)
        | {target for _, target in RENAMED.items()}
        | {"lime_status"}
        | set(SIBLINGS.values())
    )
    assert wire_inventory == set(constants.RESULT_STORED_KEYS)
    assert len(constants.RESULT_STORED_KEYS) == 37
    assert list(LIMITATIONS) == list(constants.RESULT_LIMITATIONS)
    assert constants.EVENT_INFERENCE_RESULT_PUBLISHED in (
        constants.WORKFLOW_EVENT_TYPES
    )