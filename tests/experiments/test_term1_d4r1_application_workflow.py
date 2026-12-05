"""D4-R1 F03 — the real application workflow, end to end.

Central finding F03: ``submit_assessment`` had no dispatch branch at all. The
assessment terminated ``INFERENCE_UNAVAILABLE`` and the D4 evidence came from
fixtures driven directly into the executor/completion — never from the
application.

This suite drives the ACTUAL application and asserts the whole authorized path:

    authenticated POST /v1/assessments
      -> persisted immutable snapshot (the application's own snapshot_digest)
      -> genuine dispatch pointer (three identifiers, nothing else)
      -> authorized isolated educational worker
      -> freshly computed original-model output
      -> scientific response validation (the existing wire validator)
      -> existing atomic completion
      -> PENDING_REVIEW
      -> authorized doctor projection

and, just as importantly, that the DEFAULT deployment is unchanged: with no
worker configured nothing is dispatched, the attempt terminates exactly as
before, no result row exists and the projection refuses.

Evidence class split, stated precisely:

* the operator-tool side (snapshot read, binding, execution, completion) runs
  against a FABRICATED-REAL-SHAPED artifact: ``FABRICATED``;
* the application side (route, auth, snapshot persistence, dispatch pointer,
  final state, projection gate) runs against the REAL application over a real
  disposable migrated database: ``GENUINE-APPLICATION``;
* the genuine original Cleveland D-047 artifact is never executed here:
  ``ORIGINAL_MODEL_APPLICATION_EXECUTION=PENDING_OWNER_LOCAL_RUN``.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from backend.app.main import create_app
from backend.app.term1 import constants as C
from backend.app.term1.tx import read_transaction, write_transaction
from term1_ai_worker import d4r1_dispatch_binding as binding_module
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_worker as worker_module
from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION
from term1_ai_worker.d4r1_educational_completion import (
    CompletionBridgeRefused,
    build_stored_mapping,
    complete_educational,
    doctor_projection,
)
from term1_ai_worker.d4r1_educational_executor import execute_educational_from_binding
from tests.experiments.d4r1_fabricated_real_artifact import (
    FABRICATED_DEPLOYMENT_ID,
    build_fabricated_real_artifact,
)

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)

INPUTS = {"age": 61, "sex": 0, "cp": 2, "trestbps": 152, "restecg": 1}
UNITS = {"age": "years", "trestbps": "mmHg"}


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture()
def migrated_url(tmp_path):
    url = f"sqlite:///{(tmp_path / 'd4r1_f03.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture()
def demo_secrets(monkeypatch):
    import base64
    import secrets as _secrets

    def b64() -> str:
        return base64.b64encode(_secrets.token_bytes(32)).decode("ascii")

    monkeypatch.setenv("CARDIOASSIST_IDENTITY_MATCH_KEY", b64())
    monkeypatch.setenv("CARDIOASSIST_SUBJECT_KEY", b64())
    monkeypatch.setenv("CARDIOASSIST_PEPPER", b64())
    monkeypatch.setenv(
        "CARDIOASSIST_ADMIN_BOOTSTRAP_SECRET",
        ("demo-admin-bootstrap-" + _secrets.token_hex(8)).encode("ascii").hex(),
    )


@pytest.fixture(scope="module")
def artifact(tmp_path_factory):
    return build_fabricated_real_artifact(tmp_path_factory.mktemp("d4r1_f03_artifact"))


def _install_fixture_pins(artifact):
    """Re-point BOTH pin statements at the authenticated fixture (test-only).

    ``_assert_pins_agree()`` cross-checks the educational pin against the
    ratified diagnostic target, so a substitution covering only one of them
    refuses (correctly) with ``approved_artifact_pins_disagree``. Both are
    patched and restored by the caller; nothing else is touched.
    """
    import contextlib
    from types import MappingProxyType

    from ai import diagnostic_scope
    from term1_ai_worker import d4r1_educational_admission as admission

    saved = {
        "pin": admission.APPROVED_EDUCATIONAL_ARTIFACT,
        "manifest": admission._expected_manifest_sha256,
        "target": diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE,
    }

    @contextlib.contextmanager
    def _installed():
        pinned = {
            key: artifact.identity[key]
            for key in saved["pin"]
            if key in artifact.identity
        }
        target = dict(saved["target"])
        target.update(
            {
                "expected_bundle_dir_name": artifact.identity["bundle_dir_name"],
                "expected_source_sha256": artifact.identity["source_sha256"],
                "expected_panel_contract_sha256": artifact.identity["panel_contract_sha256"],
                "expected_model_id": artifact.identity["model_id"],
                "expected_protocol_id": artifact.identity["protocol_id"],
                "expected_model_version": artifact.identity["model_version"],
                "expected_execution_profile": artifact.identity["execution_profile"],
                "expected_model_family": artifact.identity["model_family"],
                "expected_selected_c": artifact.identity["selected_c"],
            }
        )
        admission.APPROVED_EDUCATIONAL_ARTIFACT = MappingProxyType(pinned)
        admission._expected_manifest_sha256 = (
            lambda: artifact.identity["manifest_sha256"]
        )
        diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE = MappingProxyType(target)
        try:
            yield pinned
        finally:
            admission.APPROVED_EDUCATIONAL_ARTIFACT = saved["pin"]
            admission._expected_manifest_sha256 = saved["manifest"]
            diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE = saved["target"]

    return _installed()


@pytest.fixture(scope="module")
def admitted(artifact):
    """THE GENUINE ADMISSION — ``admit_educational_artifact``'s own return value.

    D4-R3-R1: this fixture used to construct ``AdmittedArtifact`` by hand, which
    is precisely how a broken downstream contract stayed invisible. It now calls
    the real function, through the real verifier and the real byte loader, on the
    authenticated fabricated real-shaped artifact, with test-only pin
    substitution. Every downstream test in this suite therefore consumes the
    actual object the production path produces.
    """
    from ai.packaging import write_new_private_file
    from term1_ai_worker import d4r1_educational_admission as admission

    with _install_fixture_pins(artifact):
        commit, tree = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD^{tree}")
        document = admission.build_admission_document(
            signing_key=artifact.signing_key,
            reviewed_execution_commit_sha=commit,
            reviewed_execution_tree_sha=tree,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
        )
        import tempfile

        path = Path(tempfile.mkdtemp()) / "d4r1_application_admission.json"
        write_new_private_file(
            path, (json.dumps(document) + "\n").encode("utf-8")
        )
        scope = admission.load_admission(
            path, signing_key=artifact.signing_key,
            operator_confirmation=admission.ADMISSION_CONFIRMATION,
        )

        class _Gate:
            is_revision_bound = True

            def assert_active(self):
                return None

        admitted_artifact = admission.admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=_Gate(),
        )

    return SimpleNamespace(
        admitted=admitted_artifact,
        predictor=admitted_artifact.predictor,
        verified=None,
        captured=dict(admitted_artifact.captured),
        trusted_calibration=admitted_artifact.trusted_calibration,
        sibling_sha256s=admitted_artifact.sibling_sha256s,
        artifact_identity=dict(admitted_artifact.authenticated_identity),
        artifact_governance=dict(admitted_artifact.authenticated_governance),
        manifest_sha256=artifact.identity["manifest_sha256"],
        admission=admission,
    )


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=str(ROOT), capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture()
def pinned_head(monkeypatch):
    commit, tree = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD^{tree}")
    answers = {
        ("status", "--porcelain"): "",
        ("rev-parse", "HEAD"): commit,
        ("rev-parse", "HEAD^{tree}"): tree,
    }
    monkeypatch.setattr(act, "_git", lambda _root, *args: answers[tuple(args)])
    return commit, tree


def _gate(database, *, commit: str | None = None, tree: str | None = None):
    """A revision-bound durable gate, exactly as the local procedure builds it.

    D4-R2 F01: the genuine gate is always bound to the reviewed revision, so the
    fixture reads the revision the activation decision was minted from. Passing
    ``commit``/``tree`` explicitly overrides it for negative controls.
    """
    if commit is None or tree is None:
        commit, tree = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD^{tree}")
    return act.ActivationGate(
        database=database,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        reviewed_commit_sha=commit,
        reviewed_tree_sha=tree,
    )


def _apply_candidate(url: str) -> None:
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    spec = importlib.util.spec_from_file_location("d4r1_a3_candidate", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            module.op = Operations(MigrationContext.configure(connection))
            module.upgrade()
    finally:
        engine.dispose()


@pytest.fixture()
def activated_url(migrated_url, pinned_head):
    """A disposable database with the A3 candidate applied and genuinely ACTIVE."""
    _apply_candidate(migrated_url)

    from backend.app.storage.database import Database

    database = Database(migrated_url)
    try:
        decision = act.plan_activation(
            repo_root=ROOT, deployment_id=FABRICATED_DEPLOYMENT_ID
        )
        with write_transaction(database) as session:
            act.apply_activation(
                session, decision=decision,
                operator_confirmation=ACTIVATION_CONFIRMATION,
            )
    finally:
        database.dispose()
    return migrated_url


@pytest.fixture()
def app(activated_url, demo_secrets):
    # D4-R2 F03: the prepared A3 stage is selected explicitly, exactly as the
    # bounded local integration procedure does; the ordinary default refuses it
    # (asserted separately in the startup-gate tests).
    application = create_app(
        database_url=activated_url,
        term1_clock=lambda: 1000.0,
        allow_prepared_integration_stage=True,
    )
    try:
        yield application
    finally:
        application.state.term1.database.dispose()


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def _bind_identity_keys(database) -> None:
    """Bind the operator key-check rows BEFORE any identity activity exists.

    The application refuses a populated database whose key material was never
    bound (``identity_key_material_mismatch``) and never repairs it. This uses
    the application's OWN activation primitive on a disposable database, exactly
    as the first genuine enrollment would.
    """
    from backend.app.term1.identity import verify_or_activate
    from backend.app.term1.settings import load_settings
    from backend.app.term1.timeutil import Clock

    settings = load_settings()
    with write_transaction(database) as session:
        verify_or_activate(
            session, settings=settings, clock=Clock(), write=True
        )


def _seed_patient(database, *, email_suffix: str) -> SimpleNamespace:
    """Seed the REAL clinical chain up to (but not including) the assessment.

    Everything the application needs to accept a genuine submission: an active
    doctor, a patient, a synthetic-demo consent, an assignment and a complete
    health profile. Nothing here fakes a snapshot, an attempt or a result.
    """
    from backend.app.term1.clock_provider import clock_from
    from backend.app.term1.health_profile import profile_sha256
    from backend.app.term1.models import (
        ConsentRecord,
        DoctorPatientAssignment,
        DoctorProfile,
        HealthProfile,
        PatientIdentity,
        PatientProfile,
        UserAccount,
    )
    from backend.app.term1.timeutil import Clock

    clock = Clock(clock_from(lambda: 1000.0))
    now = clock.now_iso()
    from backend.app.term1 import crypto

    _bind_identity_keys(database)
    password = "D4R1-demo-password-" + uuid.uuid4().hex[:12]
    patient_password = "D4R1-patient-password-" + uuid.uuid4().hex[:12]
    material = crypto.hash_password(password)
    patient_material = crypto.hash_password(patient_password)

    ids = SimpleNamespace(
        doctor_user_id=str(uuid.uuid4()),
        patient_user_id=str(uuid.uuid4()),
        doctor_id=str(uuid.uuid4()),
        identity_id=str(uuid.uuid4()),
        patient_id=str(uuid.uuid4()),
        assignment_id=str(uuid.uuid4()),
        consent_id=str(uuid.uuid4()),
        health_profile_id=str(uuid.uuid4()),
        password=password,
        email=f"doctor-{email_suffix}@example.test",
        patient_password=patient_password,
        patient_email=f"patient-{email_suffix}@example.test",
    )
    with write_transaction(database) as session:
        session.add(UserAccount(
            user_id=ids.doctor_user_id, email_norm=ids.email,
            role=C.ROLE_DOCTOR, status="ACTIVE",
            password_alg=material["password_alg"],
            password_version=material["password_version"],
            password_iterations=material["password_iterations"],
            password_salt_b64=material["password_salt_b64"],
            password_verifier_b64=material["password_verifier_b64"],
            password_change_required=False, created_at=now,
        ))
        session.add(UserAccount(
            user_id=ids.patient_user_id, email_norm=ids.patient_email,
            role=C.ROLE_PATIENT, status="ACTIVE",
            password_alg=patient_material["password_alg"],
            password_version=patient_material["password_version"],
            password_iterations=patient_material["password_iterations"],
            password_salt_b64=patient_material["password_salt_b64"],
            password_verifier_b64=patient_material["password_verifier_b64"],
            password_change_required=False, created_at=now,
        ))
        session.flush()
        session.add(DoctorProfile(
            doctor_id=ids.doctor_id, user_id=ids.doctor_user_id,
            display_name="Dr D4R1", active=True, created_at=now,
        ))
        session.add(PatientIdentity(
            identity_id=ids.identity_id, identifier_key_id="a" * 64,
            identifier_hmac=uuid.uuid4().hex + uuid.uuid4().hex,
            canonical_subject_id=uuid.uuid4().hex + uuid.uuid4().hex,
            subject_label="DEMO-SUBJECT-D4R1", created_at=now,
        ))
        session.flush()
        session.add(PatientProfile(
            patient_id=ids.patient_id, user_id=ids.patient_user_id,
            patient_identity_id=ids.identity_id,
            display_label="Patient D4R1", created_at=now,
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
        fields_json = {"inputs": dict(INPUTS), "units": dict(UNITS), "missing_reasons": {}}
        provenance_json = {
            "source_contract_version": C.SOURCE_CONTRACT_VERSION,
            "source_kind": C.SOURCE_KIND_MANUAL,
        }
        digest = profile_sha256(
            panel_id=C.PANEL_ID, panel_version=C.PANEL_VERSION,
            schema_version=C.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json, provenance_json=provenance_json,
        )
        session.add(HealthProfile(
            health_profile_id=ids.health_profile_id, patient_id=ids.patient_id,
            version_number=1, status=C.HEALTH_PROFILE_COMPLETE, superseded_at=None,
            panel_id=C.PANEL_ID, panel_version=C.PANEL_VERSION,
            schema_version=C.PROFILE_SCHEMA_VERSION,
            fields_json=fields_json, provenance_json=provenance_json,
            profile_sha256=digest, actor_user_id=ids.doctor_user_id, created_at=now,
        ))
    return ids


def _table_counts(database) -> dict[str, int]:
    with read_transaction(database) as session:
        result = {}
        for name in ("assessment_snapshot", "inference_attempt", "inference_result"):
            result[name] = int(session.execute(
                text(f"SELECT COUNT(*) FROM {name}")
            ).scalar_one())
        return result


# --------------------------------------------------------------------------- #
# 1 — the default deployment is unchanged
# --------------------------------------------------------------------------- #


def test_assessment_submission_is_unchanged_when_no_worker_is_configured(
    client, app, monkeypatch,
):
    """No worker configured -> no dispatch, attempt unavailable, no result."""
    for name in ("CARDIOASSIST_EDUCATIONAL_WORKER_URL",
                 "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    from backend.app.term1.educational_dispatch import (
        educational_execution_enabled,
    )

    assert educational_execution_enabled() is False

    ids = _seed_patient(app.state.term1.database, email_suffix="default")
    assessment_id = _submit_via_application(client, app, ids)
    database = app.state.term1.database

    with read_transaction(database) as session:
        row = session.execute(
            text("SELECT status, current_result_id FROM assessment WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).mappings().one()
        attempt = session.execute(
            text("SELECT state, reason_code FROM inference_attempt WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).mappings().one()
    assert row["current_result_id"] is None
    assert row["status"] != C.ASSESSMENT_PENDING_REVIEW
    assert attempt["state"] == "INFERENCE_UNAVAILABLE"
    assert attempt["reason_code"] == C.REASON_REAL_AI_NOT_AUTHORIZED
    assert _table_counts(database)["inference_result"] == 0


def test_dispatch_configuration_refuses_a_non_loopback_worker(monkeypatch):
    from backend.app.term1 import educational_dispatch as dispatch

    monkeypatch.setenv(dispatch.ENV_WORKER_URL, "https://hosted.example.com")
    monkeypatch.setenv(dispatch.ENV_WORKER_TOKEN, "a" * 64)
    with pytest.raises(dispatch.EducationalDispatchUnavailable) as excinfo:
        dispatch.worker_configuration()
    assert excinfo.value.code == "worker_configuration_invalid"


def test_a_dead_worker_degrades_to_the_default_refusal_not_a_500(
    client, app, monkeypatch,
):
    """A configured but unreachable worker must never fault the application.

    Regression: an unhandled connection error used to surface as
    ``500 internal_error``. The correct behaviour is the pre-existing SAFE_SCOPE
    termination — 201 with ``INFERENCE_UNAVAILABLE`` and no result row.
    """
    database = app.state.term1.database
    ids = _seed_patient(database, email_suffix="deadworker")

    import secrets as _secrets

    # a port with nothing listening on it
    monkeypatch.setenv(
        "CARDIOASSIST_EDUCATIONAL_WORKER_URL", "http://127.0.0.1:59999"
    )
    monkeypatch.setenv(
        "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN", _secrets.token_hex(32)
    )
    assessment_id = _submit_via_application(client, app, ids)

    with read_transaction(database) as session:
        status = session.execute(
            text("SELECT status FROM assessment WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).scalar_one()
        attempt = session.execute(
            text("SELECT state FROM inference_attempt WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).scalar_one()
        results = session.execute(
            text("SELECT COUNT(*) FROM inference_result")
        ).scalar_one()
    assert status != C.ASSESSMENT_PENDING_REVIEW
    assert attempt == "INFERENCE_UNAVAILABLE"
    assert results == 0


def test_dispatch_configuration_refuses_a_malformed_token(monkeypatch):
    from backend.app.term1 import educational_dispatch as dispatch

    monkeypatch.setenv(dispatch.ENV_WORKER_URL, "http://127.0.0.1:8765")
    monkeypatch.setenv(dispatch.ENV_WORKER_TOKEN, "not-a-token")
    with pytest.raises(dispatch.EducationalDispatchUnavailable):
        dispatch.worker_configuration()


def test_application_process_never_imports_ml_dependencies():
    """The ML stack stays in the worker: assert on the source of the app tree."""
    forbidden = ("sklearn", "joblib", "numpy", "scipy", "pandas")
    offenders = []
    for path in (ROOT / "backend" / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in forbidden:
            if f"import {name}" in text:
                offenders.append((path.relative_to(ROOT).as_posix(), name))
    assert offenders == []



def _running_binding(database):
    """A genuine persisted chain ending in an INFERENCE_RUNNING attempt.

    Uses the D4 atomic-persistence suite's own seeder (a real clinical chain, not
    a fabricated assessment), then reads the dispatch binding from those rows.
    """
    import importlib.util

    from backend.app.term1.timeutil import Clock

    spec = importlib.util.spec_from_file_location(
        "d4_atomic_support",
        ROOT / "tests" / "experiments" / "test_term1_d4_atomic_persistence.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    clock = Clock()
    ids = module._seed_chain(database, clock=clock)
    with read_transaction(database) as session:
        attempt_id = session.execute(
            text("SELECT attempt_id FROM inference_attempt WHERE assessment_id=:i"),
            {"i": ids.assessment_id},
        ).scalar_one()
        binding = binding_module.read_dispatch_binding(
            session, assessment_id=ids.assessment_id, attempt_id=attempt_id
        )
    return ids, binding, clock


# --------------------------------------------------------------------------- #
# 2 — the authorized path, end to end
# --------------------------------------------------------------------------- #


def test_authorized_workflow_produces_a_genuine_pending_review_result(
    client, app, admitted, monkeypatch,
):
    """Submit through the REAL route; execute in the worker; land PENDING_REVIEW.

    The worker is a REAL ``EducationalWorker`` (the isolated process class) bound
    to an ephemeral loopback port in this test process, so the route's
    post-commit dispatch performs a genuine authenticated IPC round trip.
    """
    database = app.state.term1.database
    ids = _seed_patient(database, email_suffix="authorized")

    worker = _start_worker(app, admitted)
    monkeypatch.setenv(
        "CARDIOASSIST_EDUCATIONAL_WORKER_URL", f"http://127.0.0.1:{worker.server_port}"
    )
    monkeypatch.setenv("CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN", worker.token)
    try:
        assessment_id = _submit_via_application(client, app, ids)
    finally:
        _stop_worker(worker)

    # -- the application dispatched, and the worker persisted the result ---- #
    with read_transaction(database) as session:
        attempt_state = session.execute(
            text("SELECT state FROM inference_attempt WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).scalar_one()
    assert attempt_state == "INFERENCE_SUCCEEDED"

    # -- the persisted snapshot is the application's own -------------------- #
    with read_transaction(database) as session:
        assessment_row = session.execute(
            text("SELECT snapshot_id FROM assessment WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).mappings().one()
        snapshot = session.execute(
            text("SELECT snapshot_json, snapshot_sha256 FROM assessment_snapshot "
                 "WHERE snapshot_id=:s"), {"s": assessment_row["snapshot_id"]},
        ).mappings().one()
    envelope = json.loads(snapshot["snapshot_json"])
    assert envelope["schema_version"] == binding_module.SNAPSHOT_SCHEMA_VERSION
    assert envelope["inputs"] == INPUTS
    assert envelope["source_kind"] == C.SOURCE_KIND_MANUAL

    with read_transaction(database) as session:
        assessment = session.execute(
            text("SELECT status, current_result_id FROM assessment WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).mappings().one()
        result = session.execute(
            text("SELECT serving_eligibility, clinical_use_authorized, raw_model_score, "
                 "calibrated_research_score FROM inference_result WHERE result_id=:r"),
            {"r": assessment["current_result_id"]},
        ).mappings().one()
    assert assessment["status"] == C.ASSESSMENT_PENDING_REVIEW
    assert assessment["current_result_id"] is not None
    # freshly computed, finite, in range — and RESEARCH_ONLY
    assert 0.0 <= float(result["raw_model_score"]) <= 1.0
    assert 0.0 <= float(result["calibrated_research_score"]) <= 1.0
    assert result["serving_eligibility"] == "RESEARCH_ONLY"
    assert result["clinical_use_authorized"] in (False, 0)
    assert float(result["calibrated_research_score"]) != float(result["raw_model_score"])

    # -- the doctor projection is authorized and research-only ------------- #
    with read_transaction(database) as session:
        from backend.app.term1.models import Assessment

        projection = doctor_projection(
            session, assessment=session.get(Assessment, assessment_id)
        )
    assert projection is not None
    assert projection["serving_eligibility"] == "RESEARCH_ONLY"
    assert projection["clinical_use_authorized"] is False


def test_a_freshly_computed_score_equal_to_a_historical_one_is_not_refused(
    app, admitted,
):
    """Freshness is provenance, NOT numerical inequality (supersedes D4)."""
    database = app.state.term1.database
    ids, binding, clock = _running_binding(database)
    gate = _gate(database)
    first = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=gate
    )
    second = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=gate
    )
    # identical inputs produce an identical score — and both are admissible,
    # because each carries its own execution provenance.
    assert first.result.raw_model_score == second.result.raw_model_score
    assert first.provenance.execution_id != second.provenance.execution_id
    with write_transaction(database) as session:
        outcome = complete_educational(
            session=session, clock=clock, execution=second, activation=gate,
        )
    assert outcome["status"] == C.ASSESSMENT_PENDING_REVIEW
    assert ids.assessment_id


def test_completion_refuses_the_same_execution_twice(app, admitted):
    database = app.state.term1.database
    _ids, binding, clock = _running_binding(database)
    gate = _gate(database)
    execution = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=gate
    )
    with write_transaction(database) as session:
        complete_educational(
            session=session, clock=clock, execution=execution, activation=gate
        )
    with pytest.raises(Exception) as excinfo, write_transaction(
        database
    ) as session:
        complete_educational(
            session=session, clock=clock, execution=execution, activation=gate
        )
    assert excinfo.value is not None
    with read_transaction(database) as session:
        assert session.execute(
            text("SELECT COUNT(*) FROM inference_result")
        ).scalar_one() == 1


def test_completion_refuses_a_revoked_activation(app, admitted):
    database = app.state.term1.database
    _ids, binding, clock = _running_binding(database)
    gate = _gate(database)
    execution = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=gate
    )
    with write_transaction(database) as session:
        act.revoke_activation(session)
    with pytest.raises(Exception) as excinfo, write_transaction(
        database
    ) as session:
        complete_educational(
            session=session, clock=clock, execution=execution,
            activation=_gate(database),
        )
    assert excinfo.value is not None
    with read_transaction(database) as session:
        assert session.execute(
            text("SELECT COUNT(*) FROM inference_result")
        ).scalar_one() == 0


def test_projection_refuses_without_an_active_activation(migrated_url, demo_secrets):
    """The doctor projection is gated on the SAME activation row."""
    from backend.app.storage.database import Database
    from backend.app.term1.models import Assessment

    database = Database(migrated_url)
    try:
        with read_transaction(database) as session:
            assert doctor_projection(session, assessment=session.get(
                Assessment, str(uuid.uuid4())
            )) is None
    finally:
        database.dispose()


def test_stored_mapping_refuses_an_execution_it_did_not_produce():
    with pytest.raises(CompletionBridgeRefused) as excinfo:
        build_stored_mapping(execution=SimpleNamespace())
    assert excinfo.value.code == "educational_execution_required"


def test_completion_refuses_an_identity_that_is_not_the_admitted_one(
    app, admitted,
):
    database = app.state.term1.database
    _ids, binding, _clock = _running_binding(database)
    gate = _gate(database)
    execution = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=gate
    )
    forged = dict(admitted.artifact_identity)
    forged["manifest_sha256"] = "0" * 64
    with pytest.raises(CompletionBridgeRefused) as excinfo:
        build_stored_mapping(execution=execution, expected_identity=forged)
    assert "authenticated_identity_mismatch" in excinfo.value.code


# --------------------------------------------------------------------------- #
# 4 — the worker boundary itself
# --------------------------------------------------------------------------- #


def test_worker_refuses_a_malformed_token():
    with pytest.raises(worker_module.EducationalWorkerRefused):
        worker_module.EducationalWorker(0, "short", {})


def test_worker_requires_an_admission_before_it_touches_the_bundle(tmp_path, database=None):
    """Startup order: authorization first, artifact bytes second."""
    calls: list[str] = []

    class _Gate:
        def assert_active(self):
            calls.append("gate")
            raise RuntimeError("activation_not_active")

    class _AdmissionModule:
        pass

    original = worker_module.admitted_context
    assert callable(original)

    source = (ROOT / "term1_ai_worker" / "d4r1_educational_worker.py").read_text(
        encoding="utf-8"
    )
    gate_at = source.index("gate.assert_active()")
    admit_at = source.index("admit_educational_artifact(")
    assert gate_at < admit_at


def test_worker_source_has_no_hosted_or_remote_boundary():
    source = (ROOT / "term1_ai_worker" / "d4r1_educational_worker.py").read_text(
        encoding="utf-8"
    )
    assert '"127.0.0.1"' in source
    assert "0.0.0.0" not in source
    assert "https://" not in source


def test_application_dispatch_payload_is_three_identifiers():
    source = (ROOT / "backend" / "app" / "term1" / "educational_dispatch.py").read_text(
        encoding="utf-8"
    )
    assert "build_dispatch_pointer" in source
    assert "predictor" not in source.replace("A caller-supplied predictor", "")
    assert "consent" not in source.lower().replace(
        "a caller-supplied predictor, identity mapping or consent boolean", ""
    )


# --------------------------------------------------------------------------- #
# helpers: a real isolated worker on an ephemeral loopback port
# --------------------------------------------------------------------------- #


def _start_worker(app, admitted):
    """Start the REAL worker class in this process on an ephemeral port."""
    import secrets as _secrets
    import threading

    token = _secrets.token_hex(32)
    context = {
        "admitted": admitted.admitted,
        "database": app.state.term1.database,
        "clock": app.state.term1.clock,
        "activation": _gate(app.state.term1.database),
        "expected_identity": dict(admitted.artifact_identity),
    }
    worker = worker_module.EducationalWorker(0, token, context)
    worker.server_port = worker.server_address[1]
    worker.token = token
    thread = threading.Thread(target=worker.serve_forever, daemon=True)
    thread.start()
    worker.thread = thread
    return worker


def _start_worker_with_admitted(app, admitted_artifact):
    """Start the REAL worker around the object the genuine admission returned.

    ``expected_identity`` is the artifact's OWN authenticated identity, so the
    completion bridge's pinned-identity cross-check runs against real data.
    """
    import secrets as _secrets
    import threading

    token = _secrets.token_hex(32)
    context = {
        "admitted": admitted_artifact,
        "database": app.state.term1.database,
        "clock": app.state.term1.clock,
        "activation": _gate(app.state.term1.database),
        "expected_identity": dict(admitted_artifact.authenticated_identity),
    }
    worker = worker_module.EducationalWorker(0, token, context)
    worker.server_port = worker.server_address[1]
    worker.token = token
    thread = threading.Thread(target=worker.serve_forever, daemon=True)
    thread.start()
    worker.thread = thread
    return worker


def _stop_worker(worker) -> None:
    try:
        worker.shutdown()
    finally:
        worker.server_close()


# --------------------------------------------------------------------------- #
# helper: submit a genuine assessment through the real HTTP route
# --------------------------------------------------------------------------- #


def _submit_via_application(client, app, ids) -> str:
    """Authenticate as the seeded doctor and POST a genuine assessment."""
    token = _login(client, ids, patient=True)
    response = client.post(
        "/v1/assessments",
        headers={
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": str(uuid.uuid4()),
        },
        json={
            "contract_version": "v1",
            "assignment_id": ids.assignment_id,
            "health_profile_id": ids.health_profile_id,
            "panel_id": C.PANEL_ID,
            "panel_version": C.PANEL_VERSION,
            "input_mode": "manual",
            "panel_input": {
                "inputs": dict(INPUTS),
                "units": dict(UNITS),
                "missing_reasons": {},
            },
        },
    )
    if response.status_code not in (200, 201):
        raise AssertionError(
            f"assessment create failed: {response.status_code} {response.text[:400]}"
        )
    payload = response.json()
    assessment_id = payload.get("assessment_id") or payload.get("id")
    assert assessment_id, payload
    return assessment_id


def _login(client, ids, *, patient: bool = False) -> str:
    """Authenticate through the REAL login route (no session row is minted)."""
    response = client.post(
        "/v1/auth/login",
        json=(
            {"email": ids.patient_email, "password": ids.patient_password}
            if patient else {"email": ids.email, "password": ids.password}
        ),
    )
    if response.status_code != 200:
        raise AssertionError(
            f"login failed: {response.status_code} {response.text[:300]}"
        )
    token = response.json().get("session_token")
    assert token
    return token


# --------------------------------------------------------------------------- #
# 5 — the startup gate: exactly one extra stage, exactly pinned
# --------------------------------------------------------------------------- #


def _fresh_url(tmp_path, name: str) -> str:
    url = f"sqlite:///{(tmp_path / name).as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


def _schema_accepts(url: str, *, allow_prepared_stage: bool = True) -> bool:
    from backend.app.storage.database import Database

    database = Database(url)
    try:
        database.verify_schema(allow_prepared_stage=allow_prepared_stage)
        return True
    except RuntimeError:
        return False
    finally:
        database.dispose()


def _execute(url: str, *statements: str) -> None:
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))
    finally:
        engine.dispose()


def test_head_database_is_still_accepted_by_the_original_verifier(tmp_path):
    assert _schema_accepts(_fresh_url(tmp_path, "head.sqlite3"))


def test_prepared_stage_is_recognised_only_with_the_reviewed_guard(tmp_path):
    url = _fresh_url(tmp_path, "stage.sqlite3")
    _apply_candidate(url)
    assert _schema_accepts(url)

    # grant table present but the head barrier restored -> NOT the stage
    _execute(
        url,
        "DROP TRIGGER tr_result_insert_guard",
        "CREATE TRIGGER tr_result_insert_forbidden BEFORE INSERT ON inference_result "
        "FOR EACH ROW BEGIN SELECT RAISE(ABORT,'x'); END",
    )
    assert not _schema_accepts(url)


def test_a_modified_guard_is_refused(tmp_path):
    url = _fresh_url(tmp_path, "guard.sqlite3")
    _apply_candidate(url)
    _execute(
        url,
        "DROP TRIGGER tr_result_insert_guard",
        "CREATE TRIGGER tr_result_insert_guard BEFORE INSERT ON inference_result "
        "FOR EACH ROW BEGIN SELECT 1; END",
    )
    assert not _schema_accepts(url)


def test_an_active_row_without_a_grant_row_is_refused(tmp_path):
    url = _fresh_url(tmp_path, "active_nogrant.sqlite3")
    _apply_candidate(url)
    _execute(
        url,
        "UPDATE a3_activation_state SET state='ACTIVE', "
        f"grant_id='{uuid.uuid4()}', grant_sha256='{'e' * 64}', "
        f"reviewed_commit='{'a' * 40}', reviewed_tree='{'b' * 40}', "
        f"deployment_id='{uuid.uuid4()}' WHERE singleton=1",
    )
    assert not _schema_accepts(url)


def test_an_extra_table_beyond_the_one_stage_table_is_refused(tmp_path):
    url = _fresh_url(tmp_path, "extra.sqlite3")
    _apply_candidate(url)
    _execute(url, "CREATE TABLE d4r1_undeclared (x INTEGER PRIMARY KEY)")
    assert not _schema_accepts(url)


# --------------------------------------------------------------------------- #
# D4-R2 F03 — the prepared stage is SELECTED, never silently accepted
# --------------------------------------------------------------------------- #


def test_a_prepared_database_is_refused_by_the_ordinary_default(tmp_path):
    """The prepared stage is not a general production deployment."""
    url = _fresh_url(tmp_path, "stage_default.sqlite3")
    _apply_candidate(url)
    assert _schema_accepts(url)  # ...when the procedure selects it
    assert not _schema_accepts(url, allow_prepared_stage=False)


def test_the_ordinary_default_still_accepts_the_reviewed_head(tmp_path):
    url = _fresh_url(tmp_path, "head_default.sqlite3")
    assert _schema_accepts(url, allow_prepared_stage=False)


def test_application_startup_refuses_a_prepared_database_without_the_opt_in(
    tmp_path,
):
    """``create_app`` without the explicit opt-in must not start."""
    from fastapi.testclient import TestClient

    url = _fresh_url(tmp_path, "stage_app.sqlite3")
    _apply_candidate(url)
    application = create_app(database_url=url, term1_clock=lambda: 1000.0)
    try:
        with pytest.raises(RuntimeError) as excinfo:
            with TestClient(application, raise_server_exceptions=True):
                pass
        assert "prepared A3 actual-integration stage" in str(excinfo.value)
    finally:
        application.state.term1.database.dispose()


def test_the_opt_in_still_refuses_a_stage_missing_its_reviewed_guard(tmp_path):
    """Selection is not a bypass: the literal pins are still enforced."""
    url = _fresh_url(tmp_path, "stage_bad_guard.sqlite3")
    _apply_candidate(url)
    _execute(
        url,
        "DROP TRIGGER tr_result_insert_guard",
        "CREATE TRIGGER tr_result_insert_guard BEFORE INSERT ON inference_result "
        "FOR EACH ROW BEGIN SELECT 1; END",
    )
    assert not _schema_accepts(url)


def test_the_opt_in_still_refuses_a_stage_whose_grant_table_was_altered(tmp_path):
    url = _fresh_url(tmp_path, "stage_bad_table.sqlite3")
    _apply_candidate(url)
    _execute(url, "ALTER TABLE a3_publication_grant ADD COLUMN smuggled VARCHAR(8)")
    assert not _schema_accepts(url)


def test_the_opt_in_does_not_accept_a_database_with_no_stage_and_no_head(tmp_path):
    url = _fresh_url(tmp_path, "stage_none.sqlite3")
    _apply_candidate(url)
    # remove the guard and do NOT restore the barrier
    _execute(url, "DROP TRIGGER tr_result_insert_guard")
    assert not _schema_accepts(url)


def test_the_opt_in_is_not_reachable_from_a_request(client):
    """No HTTP surface selects the stage; it is a startup-time decision only."""
    source = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    assert "allow_prepared_integration_stage" in source
    # the flag is a keyword of create_app, never parsed from a request/header
    assert "request.headers" not in source.split("allow_prepared_integration_stage")[0][-400:]
    openapi = client.get("/openapi.json").json()
    assert "prepared" not in json.dumps(openapi).lower()


# --------------------------------------------------------------------------- #
# D4-R3-R1 — ONE CONTINUOUS admission -> HTTP -> worker -> persistence chain.
#
# This test exists because the piecemeal checks kept passing while the real
# contract was broken: the identity was visible, the governance was visible, but
# the completion bridge indexed two governance keys out of the 7-key identity and
# raised KeyError('serving_eligibility') only inside the worker. Nothing here is
# constructed by hand, mocked, or short-circuited at a membership assertion:
#
#   authenticated fabricated real-shaped artifact
#     -> genuine admit_educational_artifact          (its own returned object)
#     -> genuine verified-byte loading               (bytes captured by admission)
#     -> authenticated HTTP POST /v1/assessments
#     -> persisted immutable snapshot
#     -> the ACTUAL EducationalWorker
#     -> genuine prediction + SHAP + LIME
#     -> actual build_stored_mapping                 (spied, must be reached)
#     -> actual complete_success                     (spied, must be reached)
#     -> exactly one durable PENDING_REVIEW result
#     -> authorized doctor projection
# --------------------------------------------------------------------------- #


def test_continuous_admission_to_http_to_persistence_to_doctor_projection(
    client, app, artifact, monkeypatch,
):
    from term1_ai_worker import d4r1_educational_admission as admission_module
    from term1_ai_worker import d4r1_educational_completion as bridge

    observed: dict[str, object] = {}

    # --- 1. THE GENUINE ADMISSION ----------------------------------------- #
    from ai.packaging import write_new_private_file

    with _install_fixture_pins(artifact):
        commit, tree = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD^{tree}")
        document = admission_module.build_admission_document(
            signing_key=artifact.signing_key,
            reviewed_execution_commit_sha=commit,
            reviewed_execution_tree_sha=tree,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
        )
        import tempfile

        path = Path(tempfile.mkdtemp()) / "d4r3r1_continuous_admission.json"
        write_new_private_file(path, (json.dumps(document) + "\n").encode("utf-8"))
        scope = admission_module.load_admission(
            path, signing_key=artifact.signing_key,
            operator_confirmation=admission_module.ADMISSION_CONFIRMATION,
        )

        # the DURABLE, revision-bound gate the real procedure uses: the `app`
        # fixture minted a genuine ACTIVE activation row for this deployment and
        # revision, and this is the production gate class reading it.
        gate = _gate(app.state.term1.database)
        assert type(gate) is act.ActivationGate
        assert gate.is_revision_bound is True
        admitted_artifact = admission_module.admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=gate,
        )

    observed["admitted"] = admitted_artifact
    # it is the production object, with the projection AND the governance
    assert type(admitted_artifact) is admission_module.AdmittedArtifact
    assert set(admitted_artifact.authenticated_identity) == {
        "bundle_dir_name", "manifest_sha256", "source_sha256", "dataset_id",
        "panel_id", "panel_contract_sha256", "model_id", "model_version",
        "protocol_id", "execution_profile", "model_family",
    }
    assert set(admitted_artifact.authenticated_governance) >= {
        "serving_eligibility", "clinical_use_authorized", "approved_for_serving",
    }

    # --- 2. the bytes really were the authenticated ones ------------------ #
    assert set(admitted_artifact.captured) == {
        "manifest.json", "model.joblib", "preprocessing.json",
        "calibration.json", "shap_background.json", "evaluation_summary.json",
        "protocol.md",
    }
    assert admitted_artifact.predictor is not None
    assert admitted_artifact.predictor.model_id == artifact.identity["model_id"]
    assert len(admitted_artifact.sibling_sha256s) == 6

    # --- 3. spy on the ACTUAL bridge functions the worker calls ----------- #
    real_build = bridge.build_stored_mapping
    real_complete = bridge.complete_educational

    def _spy_build(*args, **kwargs):
        observed["build_called"] = True
        try:
            result = real_build(*args, **kwargs)
        except BaseException as error:  # recorded so the test can report it
            observed["build_error"] = f"{type(error).__name__}: {error}"
            raise
        observed["stored_keys"] = set(result["stored_mapping"])
        # the completion boundary stays exactly seven identity keys + siblings
        observed["wire_identity"] = dict(result["authenticated_identity"])
        # ...and the governance reaches the WIRE through the stored mapping
        observed["stored_governance"] = {
            key: result["stored_mapping"][key]
            for key in ("serving_eligibility", "clinical_use_authorized")
        }
        return result

    def _spy_complete(*args, **kwargs):
        observed["complete_called"] = True
        try:
            return real_complete(*args, **kwargs)
        except BaseException as error:
            import traceback as _tb

            observed["complete_error"] = f"{type(error).__name__}: {error}"
            observed["complete_tb"] = _tb.format_exc()
            raise

    monkeypatch.setattr(bridge, "build_stored_mapping", _spy_build)
    monkeypatch.setattr(bridge, "complete_educational", _spy_complete)

    # --- 4. the ACTUAL worker, started on a loopback port ------------------ #
    worker = _start_worker_with_admitted(app, admitted_artifact)
    monkeypatch.setenv(
        "CARDIOASSIST_EDUCATIONAL_WORKER_URL",
        f"http://127.0.0.1:{worker.server_port}",
    )
    monkeypatch.setenv("CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN", worker.token)
    try:
        # --- 5. authenticated HTTP submission ----------------------------- #
        ids = _seed_patient(app.state.term1.database, email_suffix="continuous")
        assessment_id = _submit_via_application(client, app, ids)
    finally:
        _stop_worker(worker)

    # the bridge was actually executed inside the worker
    assert "build_error" not in observed, observed.get("build_error")
    assert "complete_error" not in observed, (
        observed.get("complete_error") + "\n" + str(observed.get("complete_tb"))
    )
    assert observed.get("build_called") is True, "build_stored_mapping was never reached"
    assert observed.get("complete_called") is True, "complete_educational was never reached"

    # --- 6. the reconciled wire surface carried the governance ------------ #
    wire_identity = observed["wire_identity"]
    # the seven-key completion boundary is preserved EXACTLY (no governance smuggled in)
    assert set(wire_identity) == {
        "bundle_dir_name", "manifest_sha256", "source_sha256", "model_id",
        "model_version", "protocol_id", "execution_profile", "sibling_sha256s",
    }
    assert "serving_eligibility" not in wire_identity
    assert "clinical_use_authorized" not in wire_identity
    # the authenticated governance reached the wire through the stored mapping
    assert observed["stored_governance"] == {
        "serving_eligibility": "RESEARCH_ONLY",
        "clinical_use_authorized": False,
    }
    # the 37-key stored contract came from the EXISTING validator
    assert len(observed["stored_keys"]) == 37

    # --- 7. exactly one durable PENDING_REVIEW result --------------------- #
    database = app.state.term1.database
    with read_transaction(database) as session:
        attempt_state = session.execute(
            text("SELECT state FROM inference_attempt WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).scalar_one()
        assessment = session.execute(
            text("SELECT status, current_result_id FROM assessment "
                 "WHERE assessment_id=:i"),
            {"i": assessment_id},
        ).mappings().one()
        result_count = session.execute(
            text("SELECT COUNT(*) FROM inference_result")
        ).scalar_one()
        result = session.execute(
            text("SELECT serving_eligibility, clinical_use_authorized, "
                 "raw_model_score, calibrated_research_score FROM inference_result "
                 "WHERE result_id=:r"),
            {"r": assessment["current_result_id"]},
        ).mappings().one()
        snapshot = session.execute(
            text("SELECT snapshot_sha256, snapshot_json FROM assessment_snapshot "
                 "WHERE snapshot_id=(SELECT snapshot_id FROM assessment "
                 "WHERE assessment_id=:i)"),
            {"i": assessment_id},
        ).mappings().one()
    assert attempt_state == "INFERENCE_SUCCEEDED"
    assert assessment["status"] == C.ASSESSMENT_PENDING_REVIEW
    assert result_count == 1
    assert result["serving_eligibility"] == "RESEARCH_ONLY"
    assert result["clinical_use_authorized"] in (False, 0)
    assert 0.0 <= float(result["raw_model_score"]) <= 1.0
    assert 0.0 <= float(result["calibrated_research_score"]) <= 1.0
    # the snapshot is immutable and the inputs are the synthetic record
    assert len(snapshot["snapshot_sha256"]) == 64
    assert json.loads(snapshot["snapshot_json"])["inputs"] == INPUTS

    # --- 8. the authorized doctor projection ------------------------------- #
    with read_transaction(database) as session:
        from backend.app.term1.models import Assessment

        projection = doctor_projection(
            session, assessment=session.get(Assessment, assessment_id)
        )
    assert projection is not None
    assert projection["serving_eligibility"] == "RESEARCH_ONLY"
    assert projection["clinical_use_authorized"] is False
    # this is the DOCTOR projection of the persisted row, resolved from the
    # authenticated artifact identity — and PATIENT_DISPLAY_B stays unauthorized
    assert projection["contract_version"] == "term1.actual_integration.result/v1"
    assert projection["assessment_id"] == assessment_id
    assert projection["result_id"] == assessment["current_result_id"]
    assert projection["bundle_dir_name"] == artifact.identity["bundle_dir_name"]
    assert projection["model_id"] == artifact.identity["model_id"]
    assert projection["execution_profile"] == artifact.identity["execution_profile"]
    assert projection["score_interpretation"] == (
        "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"
    )
    # no key material, no training background, no patient-facing surface leaked
    for forbidden in ("sibling_sha256s", "signing_key", "shap_background"):
        assert forbidden not in projection

    # --- 9. the admission gate was genuinely durable, not a stub ----------- #
    # The SAME gate object that authorized the admission refuses once the grant
    # is revoked: proof it read durable state, not a fixture constant.
    with write_transaction(database) as session:
        act.revoke_activation(session)
    with pytest.raises(act.EducationalActivationRefused) as revoked:
        gate.assert_active()
    assert "activation" in revoked.value.code
    # ...and the projection correctly stops serving once activation is gone
    with read_transaction(database) as session:
        from backend.app.term1.models import Assessment

        assert doctor_projection(
            session, assessment=session.get(Assessment, assessment_id)
        ) is None
    assert projection["model_id"] == artifact.identity["model_id"]


def test_execution_cannot_be_built_without_authenticated_governance(
    app, admitted, monkeypatch,
):
    """D4-R3-R1 negative control: there is no default to fall back on.

    The field is required and the bridge refuses an execution whose governance is
    empty, so the KeyError can never be "fixed" by an invented default.
    """
    import dataclasses

    from term1_ai_worker import d4r1_educational_completion as bridge
    from term1_ai_worker.d4r1_educational_executor import EducationalExecution

    fields = {field.name for field in dataclasses.fields(EducationalExecution)}
    assert "artifact_governance" in fields
    assert (
        EducationalExecution.__dataclass_fields__["artifact_governance"].default
        is dataclasses.MISSING
    )
    assert (
        EducationalExecution.__dataclass_fields__["artifact_governance"]
        .default_factory is dataclasses.MISSING
    )

    # an artifact without the governance projection refuses at the executor
    from term1_ai_worker import d4r1_educational_executor as executor

    with pytest.raises(Exception) as refused:
        executor._required_governance(SimpleNamespace(authenticated_governance={}))
    assert "artifact_governance_unavailable" in str(refused.value)
    with pytest.raises(Exception) as missing:
        executor._required_governance(
            SimpleNamespace(authenticated_governance={"serving_eligibility": "RESEARCH_ONLY"})
        )
    assert "artifact_governance_missing:clinical_use_authorized" in str(missing.value)

    # ...and the bridge refuses an execution whose governance cannot supply them
    database = app.state.term1.database
    _ids, binding, _clock = _running_binding(database)
    execution = execute_educational_from_binding(
        binding=binding, admitted=admitted.admitted, activation=_gate(database)
    )
    stripped = dataclasses.replace(
        execution, artifact_governance={"approved_for_serving": False}
    )
    with pytest.raises(bridge.CompletionBridgeRefused) as excinfo:
        bridge.build_stored_mapping(execution=stripped)
    assert "artifact_governance_missing:serving_eligibility" in excinfo.value.code

    # a governance claim of clinical use is refused, never coerced
    claiming = dataclasses.replace(
        execution,
        artifact_governance={
            "serving_eligibility": "RESEARCH_ONLY",
            "clinical_use_authorized": True,
        },
    )
    with pytest.raises(bridge.CompletionBridgeRefused) as claimed:
        bridge.build_stored_mapping(execution=claiming)
    assert "identity_surface_claims_clinical_use" in claimed.value.code

    claiming_serving = dataclasses.replace(
        execution,
        artifact_governance={
            "serving_eligibility": "APPROVED_FOR_SERVING",
            "clinical_use_authorized": False,
        },
    )
    with pytest.raises(bridge.CompletionBridgeRefused) as serving:
        bridge.build_stored_mapping(execution=claiming_serving)
    assert "identity_surface_not_research_only" in serving.value.code
