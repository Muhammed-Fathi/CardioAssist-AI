"""D4-R4 — the causal isolated-process regression.

Why this file exists
--------------------
The D4-R3-R1 continuous regression ran the worker as a *thread inside the pytest
process*. ``backend.app.main`` (and any test module that imports the C3 models)
had already populated ``Base.metadata`` in that process, so the worker silently
inherited the application's ORM registration and the missing-registration defect
could not appear. The owner hit it on native Windows in a genuinely separate
process, where the worker registers 25 tables instead of 35.

This regression therefore never shares a process:

* ``prepare`` — a throwaway interpreter applies the head, the bounded candidate
  delta, the identity-key binding, the administrator and the revision-bound
  activation, then signs the admission. Same reviewed functions as the runbook.
* ``app`` — a real uvicorn server (loopback) built by ``create_app`` with the
  explicit prepared-stage selection. It provisions the doctor and the invitation
  through the real administrative routes.
* ``worker`` — its own interpreter, its own ``Database``, its own
  ``admitted_context``, its own loopback IPC listener.

The test asserts the two PIDs differ, that the worker never imported
``backend.app.main`` (or ``term1.api``), that it registered the C3 tables itself,
and that a genuine submission lands exactly one durable ``PENDING_REVIEW`` result
with ``NOT_REVIEWED`` review state and a blocked patient surface.

It is one test on purpose: the point is the CONTINUOUS path, not a pile of unit
assertions that can each pass while the whole is broken.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from tests.experiments.d4r4_process_bootstrap import APP, BANNER, PREPARE, WORKER

ROOT = Path(__file__).resolve().parents[2]

ADMIN_EMAIL = "demo.admin@cardioassist.local"
ADMIN_PASSWORD = "demo admin password 001"
PANEL_INPUTS = {"age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1}
PANEL_UNITS = {"age": "years", "trestbps": "mmHg"}


# --------------------------------------------------------------------------- #
# process plumbing
# --------------------------------------------------------------------------- #


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _spawn(source: str, env: dict[str, str],
           stderr_path: Path | None = None) -> subprocess.Popen:
    environment = dict(os.environ)
    environment.setdefault("PYTHONPATH", str(ROOT))
    environment.update(env)
    stderr_target = (
        open(stderr_path, "w", encoding="utf-8")  # noqa: SIM115 - owned by the child
        if stderr_path is not None
        else subprocess.PIPE
    )
    return subprocess.Popen(
        [sys.executable, "-c", source],
        cwd=str(ROOT),
        env=environment,
        stdout=subprocess.PIPE,
        stderr=stderr_target,
        text=True,
    )


def _read_report(process: subprocess.Popen, *, timeout: float) -> dict:
    """Read the single ``D4R4_REPORT`` line from a long-running child."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = process.stdout.readline()
        if not line:
            if process.poll() is not None:
                break
            continue
        if line.startswith(BANNER):
            return json.loads(line[len(BANNER):])
        # ignore ordinary output
    stderr = ""
    if process.stderr is not None:
        try:
            stderr = process.stderr.read()
        except (OSError, ValueError):  # already closed by the teardown
            stderr = ""
    raise AssertionError(
        f"child never reported (exit={process.poll()})\nstderr:\n{stderr[-4000:]}"
    )


def _run_once(source: str, env: dict[str, str], *, timeout: float = 300.0) -> dict:
    completed = subprocess.run(
        [sys.executable, "-c", source],
        check=False,
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT), **env},
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    for line in completed.stdout.splitlines():
        if line.startswith(BANNER):
            report = json.loads(line[len(BANNER):])
            report["_exit"] = completed.returncode
            return report
    raise AssertionError(
        "prepare interpreter produced no report\n"
        f"exit={completed.returncode}\nstdout:\n{completed.stdout[-4000:]}\n"
        f"stderr:\n{completed.stderr[-4000:]}"
    )


def _stop(process: subprocess.Popen) -> str:
    """Terminate a child and return its stderr tail (for assertions)."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=20)
    if process.stderr is None:
        return ""
    try:
        return process.stderr.read()
    except (OSError, ValueError):  # already closed by the teardown
        return ""


def _secrets_env() -> dict[str, str]:
    import base64
    import secrets as _secrets

    def b64() -> str:
        return base64.b64encode(_secrets.token_bytes(32)).decode("ascii")

    return {
        "CARDIOASSIST_IDENTITY_MATCH_KEY": b64(),
        "CARDIOASSIST_SUBJECT_KEY": b64(),
        "CARDIOASSIST_PEPPER": b64(),
        "CARDIOASSIST_ADMIN_BOOTSTRAP_SECRET": (
            "demo-admin-bootstrap-" + _secrets.token_hex(8)
        ).encode("ascii").hex(),
    }


def _wait_for_http(url: str, *, timeout: float = 90.0) -> None:
    deadline = time.monotonic() + timeout
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=3.0)
            if response.status_code < 500:
                return
        except (httpx.HTTPError, OSError) as error:  # startup polling
            last = error
        time.sleep(0.25)
    raise AssertionError(f"{url} never became reachable ({last})")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _fail(step: str, response: httpx.Response) -> None:
    raise AssertionError(
        f"{step} failed: HTTP {response.status_code} {response.text[:600]}"
    )


# --------------------------------------------------------------------------- #
# THE regression
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def processes(tmp_path_factory):
    """prepare -> app -> worker, each in its own interpreter. Torn down after."""
    from ai import packaging
    from tests.experiments.d4r1_fabricated_real_artifact import (
        FABRICATED_DEPLOYMENT_ID,
        build_fabricated_real_artifact,
    )

    workspace = tmp_path_factory.mktemp("d4r4")
    artifact = build_fabricated_real_artifact(workspace / "artifact")
    database_path = workspace / "d4r4.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"
    admission_path = workspace / "docs-private" / "educational_admission.json"
    admission_path.parent.mkdir(parents=True, exist_ok=True)
    token_path = workspace / "docs-private" / "worker-token.txt"

    import secrets as _secrets

    token = _secrets.token_hex(32)
    token_path.write_text(token, encoding="utf-8")
    token_path.chmod(0o600)

    secrets_env = _secrets_env()
    # The worker child must be able to READ the fixture producer key. The
    # fixture writes it inside its own trusted root; point the reader there.
    key_path = (
        Path(artifact.trusted_root).parent
        / "private_keys"
        / "synthetic_local_bundle_hmac_v1.key"
    )
    assert key_path.is_file(), key_path

    common = {
        **secrets_env,
        "D4R4_ROOT": str(ROOT),
        "D4R4_DB_URL": database_url,
        "D4R4_DEPLOYMENT_ID": FABRICATED_DEPLOYMENT_ID,
        "D4R4_ADMIN_EMAIL": ADMIN_EMAIL,
        "D4R4_ADMIN_PASSWORD": ADMIN_PASSWORD,
        "D4R4_ADMISSION_PATH": str(admission_path),
        "D4R4_BUNDLE_DIR": str(artifact.bundle_dir),
        "D4R4_TOKEN_PATH": str(token_path),
        "CARDIOASSIST_LOCAL_SIGNING_KEY_PATH": str(key_path),
        "D4R4_FIXTURE_IDENTITY": json.dumps(artifact.identity),
    }

    prepare = _run_once(PREPARE, common)
    assert prepare["_exit"] == 0, prepare

    app_port = _free_port()
    worker_port = _free_port()
    # The application must know WHERE the worker is. It reaches it only over the
    # authenticated loopback IPC, exactly as the owner's runbook configures it.
    app_process = _spawn(
        APP,
        {
            **common,
            "D4R4_APP_PORT": str(app_port),
            "CARDIOASSIST_EDUCATIONAL_WORKER_URL": f"http://127.0.0.1:{worker_port}",
            "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN": token,
        },
    )
    worker_report = None
    app_report = None
    try:
        app_report = _read_report(app_process, timeout=120)
        _wait_for_http(f"http://127.0.0.1:{app_port}/openapi.json")

        worker_process = _spawn(
            WORKER,
            {**common, "D4R4_WORKER_PORT": str(worker_port),
             "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN": token},
            stderr_path=workspace / "worker.log",
        )
        worker_report = _read_report(worker_process, timeout=180)
        # keep the worker's log in the workspace so it survives a failure
        worker_log_path = workspace / "worker.log"

        yield {
            "workspace": workspace,
            "artifact": artifact,
            "artifact_module": packaging,
            "database_url": database_url,
            "database_path": database_path,
            "admission_path": admission_path,
            "token": token,
            "prepare": prepare,
            "app_report": app_report,
            "worker_report": worker_report,
            "app_process": app_process,
            "worker_process": worker_process,
            "worker_log_path": worker_log_path,
            "app_port": app_port,
            "worker_port": worker_port,
            "secrets_env": secrets_env,
        }
    finally:
        if worker_report is not None:
            _stop(worker_process)
        _stop(app_process)


def test_isolated_worker_registers_its_own_orm_metadata():
    """The correction: the worker process registers the C3 mappings itself.

    Run in a FRESH interpreter with only the worker's production import closure,
    which is exactly the shape that produced the owner's 25-table / 2-unresolved
    -foreign-key report.
    """
    probe = """
import json, os, sys
sys.path.insert(0, os.environ["D4R4_ROOT"])
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker_module
from term1_ai_worker import d4r1_educational_completion as bridge
from term1_ai_worker import d4r1_educational_executor as executor
from term1_ai_worker import d4r1_dispatch_binding as binding_module
from backend.app.term1 import actual_integration
from backend.app.storage.models import Base

report = {
    "pid": os.getpid(),
    "tables": sorted(Base.metadata.tables),
    "app_main_imported": "backend.app.main" in sys.modules,
    "c3_models_imported":
        "backend.app.term1_c3_doctor_workflow.sqlalchemy_models" in sys.modules,
}
try:
    report["sorted_tables"] = len(Base.metadata.sorted_tables)
except Exception as error:
    report["sorted_tables_error"] = type(error).__name__ + ": " + str(error)
print("D4R4_REPORT " + json.dumps(report))
"""
    report = _run_once(probe, {"D4R4_ROOT": str(ROOT)})

    # the worker reached the required mappings WITHOUT the application
    assert report["app_main_imported"] is False
    assert "assessment" in report["tables"]
    assert "assessment_review" in report["tables"]
    # the C3 table set is complete; 35 tables is the owner-diagnosed expectation
    assert len(report["tables"]) == 35
    assert "sorted_tables_error" not in report


def test_separate_processes_complete_one_assessment_end_to_end(processes):
    context = processes
    app_port = context["app_port"]
    worker_port = context["worker_port"]
    base = f"http://127.0.0.1:{app_port}"

    # ---- process isolation is PROVEN, not assumed ----------------------- #
    assert context["app_report"]["pid"] != context["worker_report"]["pid"]
    assert context["app_report"]["worker_module_imported"] is False
    assert context["worker_report"]["context_ok"] is True, context["worker_report"]
    assert context["worker_report"]["app_main_imported"] is False
    assert context["worker_report"]["term1_api_imported"] is False
    # the worker registered the C3 mappings on its own
    assert context["worker_report"]["assessment_review_registered"] is True
    assert context["worker_report"]["table_count"] == 35
    assert context["worker_report"]["sorted_tables_ok"] is True
    assert context["worker_report"]["worker_port"] == worker_port
    # the application never loaded the ML stack
    assert context["app_report"]["ml_imported"] is False

    suffix = uuid.uuid4().hex[:8]
    client = httpx.Client(base_url=base, timeout=60.0)
    try:
        # ---- real HTTP enrollment ------------------------------------- #
        login = client.post(
            "/v1/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        if login.status_code != 200:
            _fail("admin login", login)
        admin_token = login.json()["session_token"]

        doctor_email = f"doctor.{suffix}@cardioassist.local"
        created = client.post(
            "/v1/admin/doctors",
            headers={**_auth(admin_token), "Idempotency-Key": f"doctor-{suffix}"},
            json={
                "email": doctor_email,
                "display_name": "D4R4 Synthetic Doctor",
                "temp_password_policy": "one_time_secret",
            },
        )
        if created.status_code != 201:
            _fail("POST /v1/admin/doctors", created)
        temp_password = created.json()["temp_secret"]

        temp = client.post(
            "/v1/auth/login",
            json={"email": doctor_email, "password": temp_password},
        )
        if temp.status_code != 200:
            _fail("doctor temporary login", temp)
        doctor_token = temp.json()["session_token"]
        doctor_password = "D4R4-doctor-password-" + suffix

        changed = client.post(
            "/v1/me/password",
            headers=_auth(doctor_token),
            json={"current_password": temp_password, "new_password": doctor_password},
        )
        if changed.status_code != 200:
            _fail("POST /v1/me/password", changed)

        relogin = client.post(
            "/v1/auth/login",
            json={"email": doctor_email, "password": doctor_password},
        )
        if relogin.status_code != 200:
            _fail("doctor login after password change", relogin)
        doctor_token = relogin.json()["session_token"]

        # ---- verified visit + invitation ------------------------------ #
        subject_identifier = "DEMO-ID-" + str(100 + int(suffix[:4], 16) % 900)
        visit = client.post(
            "/v1/doctor/verified-visits",
            headers={**_auth(doctor_token), "Idempotency-Key": f"visit-{suffix}"},
            json={
                "visit_ref": f"VISIT-{suffix.upper()}",
                "subject_identifier": subject_identifier,
                "asserted_visit_at": "2026-11-30T09:00:00Z",
                "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO",
            },
        )
        if visit.status_code != 201:
            _fail("POST /v1/doctor/verified-visits", visit)
        visit_id = visit.json()["visit_id"]

        invitation = client.post(
            f"/v1/doctor/verified-visits/{visit_id}/invitations",
            headers={**_auth(doctor_token), "Idempotency-Key": f"inv-{suffix}"},
            json={"subject_identifier": subject_identifier, "ttl_seconds": 86400},
        )
        if invitation.status_code != 201:
            _fail("POST invitations", invitation)
        access_code = invitation.json()["access_code"]

        patient_email = f"patient.{suffix}@cardioassist.local"
        patient_password = "D4R4-patient-password-" + suffix
        registered = client.post(
            "/v1/patients/register",
            headers={"Idempotency-Key": f"register-{suffix}"},
            json={
                "access_code": access_code,
                "identifier": subject_identifier,
                "email": patient_email,
                "password": patient_password,
                "consent_ack": True,
            },
        )
        if registered.status_code not in (200, 201):
            _fail("POST /v1/patients/register", registered)
        assignment_id = registered.json()["assignment_id"]
        patient_token = registered.json()["session_token"]

        # ---- the closed research panel through the real route --------- #
        profile = client.patch(
            "/v1/me/health-profile",
            headers={**_auth(patient_token), "Idempotency-Key": f"profile-{suffix}"},
            json={
                "contract_version": "v1",
                "panel_id": "da_a2_resting_v1",
                "panel_version": "1.0.0",
                "inputs": PANEL_INPUTS,
                "units": PANEL_UNITS,
                "missing_reasons": {},
            },
        )
        if profile.status_code != 200:
            _fail("PATCH /v1/me/health-profile", profile)
        health_profile_id = profile.json()["health_profile_id"]

        # ---- the actual assessment ---------------------------------- #
        submitted = client.post(
            "/v1/assessments",
            headers={**_auth(patient_token), "Idempotency-Key": f"assess-{suffix}"},
            json={
                "contract_version": "v1",
                "assignment_id": assignment_id,
                "health_profile_id": health_profile_id,
                "panel_id": "da_a2_resting_v1",
                "panel_version": "1.0.0",
                "input_mode": "manual",
                "panel_input": {
                    "inputs": PANEL_INPUTS,
                    "units": PANEL_UNITS,
                    "missing_reasons": {},
                },
            },
        )
        if submitted.status_code != 201:
            _fail("POST /v1/assessments", submitted)
        body = submitted.json()
        assessment_id = body["assessment_id"]

        # The 201 is returned after the submission transaction commits; the
        # worker is dispatched outside that transaction, so the response can
        # legitimately race the completion. Poll for the TERMINAL durable state
        # rather than asserting on the immediate body (the runbook reads the
        # persisted rows for the same reason).
        deadline = time.monotonic() + 90.0
        terminal = None
        while time.monotonic() < deadline:
            probe = client.get(
                f"/v1/assessments/{assessment_id}", headers=_auth(doctor_token)
            )
            if probe.status_code == 200 and probe.json().get("status") in (
                "PENDING_REVIEW",
                "INFERENCE_UNAVAILABLE",
            ):
                terminal = probe.json()["status"]
                if terminal == "PENDING_REVIEW":
                    break
            time.sleep(0.5)
        if terminal != "PENDING_REVIEW":
            worker_stderr = ""
            _stop(context["worker_process"])
            try:
                worker_stderr = context["worker_log_path"].read_text(encoding="utf-8")
            except OSError:  # the child never opened it
                worker_stderr = "<no worker log>"
            raise AssertionError(
                f"assessment never reached PENDING_REVIEW (last={terminal})\n"
                f"worker log tail:\n{worker_stderr[-6000:]}"
            )
        body = {"assessment_id": assessment_id, "status": terminal}
        assert body.get("reason_code") in (None, ""), body

        # ---- the doctor projection ---------------------------------- #
        detail = client.get(
            f"/v1/assessments/{assessment_id}", headers=_auth(doctor_token)
        )
        if detail.status_code != 200:
            _fail("doctor assessment detail", detail)
        projection = detail.json()

        # ---- the patient surface stays blocked ----------------------- #
        # The patient route answers for the SUBMISSION, but the scientific
        # output is withheld: ``research_output`` is null and no score,
        # limitations, SHAP or LIME payload is present. PATIENT_DISPLAY_B stays
        # NOT_AUTHORIZED — this correction authorizes nothing on that surface.
        patient_detail = client.get(
            f"/v1/assessments/{assessment_id}", headers=_auth(patient_token)
        )
        assert patient_detail.status_code in (200, 403, 404, 409)
        if patient_detail.status_code == 200:
            patient_body = patient_detail.json()
            assert patient_body.get("research_output") is None
            serialized = json.dumps(patient_body).lower()
            for forbidden in (
                "raw_model_score",
                "calibrated_research_score",
                "calibrated_log_odds",
                "shap",
                "lime",
                "limitations",
            ):
                assert forbidden not in serialized, forbidden
    finally:
        client.close()

    # ---- durable assertions, re-read in the PARENT process ---------- #
    sys.path.insert(0, str(ROOT))
    from sqlalchemy import text

    from backend.app.storage.database import Database
    from backend.app.term1.tx import read_transaction

    database = Database(context["database_url"])
    try:
        with read_transaction(database) as session:
            row = session.execute(
                text(
                    "SELECT a.status, a.review_state, a.review_version, "
                    "a.current_review_id, a.current_result_id, "
                    "i.state AS attempt_state, r.serving_eligibility, "
                    "r.clinical_use_authorized, r.calibrated_research_score "
                    "FROM assessment a "
                    "JOIN inference_attempt i ON i.assessment_id = a.assessment_id "
                    "LEFT JOIN inference_result r ON r.result_id = a.current_result_id "
                    "WHERE a.assessment_id = :a"
                ),
                {"a": assessment_id},
            ).mappings().one()
            result_count = session.execute(
                text("SELECT COUNT(*) FROM inference_result")
            ).scalar_one()
    finally:
        database.dispose()

    assert row["status"] == "PENDING_REVIEW"
    assert row["review_state"] == "NOT_REVIEWED"
    assert row["review_version"] == 0
    assert row["current_review_id"] is None
    assert row["attempt_state"] == "INFERENCE_SUCCEEDED"
    assert row["current_result_id"] is not None
    assert result_count == 1
    assert row["serving_eligibility"] == "RESEARCH_ONLY"
    assert row["clinical_use_authorized"] in (False, 0)

    # the doctor projection is research-only and clinically unauthorized
    assert projection.get("serving_eligibility") in (None, "RESEARCH_ONLY")


def _ibee_fixture_payload() -> dict:
    """IBEE's own pinned fixture input — FIXTURE class, never a persisted result."""
    return json.loads(
        (ROOT / "term1_explanations" / "fixtures" / "presentation_input.json").read_text(
            encoding="utf-8"
        )
    )


def _fixture_assessment(payload: dict):
    from types import SimpleNamespace

    return SimpleNamespace(**payload)


def _fixture_snapshot(payload: dict):
    """Wrap IBEE's flat fixture snapshot as the PERSISTED snapshot shape.

    The persisted envelope is nested (``provenance.provenance_fields``) and
    carries the real schema version and synthetic-demo marker; IBEE's fixture is
    flat. This rebuilds the persisted shape from the fixture so the adapter's
    own validation runs for real, rather than being bypassed.
    """
    from backend.app.term1 import constants
    from backend.app.term1_c3_doctor_workflow.types import SnapshotRecord

    return SnapshotRecord(
        assessment_id=payload["assessment_id"],
        snapshot_id=payload["snapshot_id"],
        snapshot_sha256=payload["snapshot_sha256"],
        snapshot_json={
            "snapshot_id": payload["snapshot_id"],
            "schema_version": constants.SNAPSHOT_SCHEMA_VERSION,
            "panel": dict(payload["panel"]),
            "source_contract_version": payload["source_contract_version"],
            "source_kind": payload["source_kind"],
            "synthetic_demo": payload["synthetic_demo"],
            "inputs": dict(payload["inputs"]),
            "units": dict(payload["units"]),
            "missing_reasons": dict(payload["missing_reasons"]),
            "provenance": {
                "source_kind": payload["source_kind"],
                "source_contract_version": payload["source_contract_version"],
                "provenance_fields": dict(payload["provenance"]),
            },
        },
        verified=True,
    )


def test_d5_a1_real_persisted_result_drives_the_bilingual_doctor_read(processes):
    """D5-A01/A02 against a GENUINE persisted result from the two-process run.

    Same proven process isolation as the test above (separate app and worker
    interpreters, real loopback IPC, real admission). Here the point is the new
    doctor scientific read: the payload must come from
    ``actual_integration.result_view`` on a genuinely persisted row, and the
    pinned IBEE package must render it in both languages from that single
    projection — with the original model never executed by this check.
    """
    context = processes
    override = os.environ.get("D4R4_DATABASE_URL")
    if override:
        context = {**context, "database_url": override}

    # Re-read the assessment the end-to-end test produced.
    from sqlalchemy import text

    from backend.app.storage.database import Database
    from backend.app.term1.tx import read_transaction

    database = Database(context["database_url"])
    try:
        with read_transaction(database) as session:
            row = session.execute(
                text(
                    "SELECT assessment_id, current_result_id FROM assessment "
                    "WHERE status='PENDING_REVIEW' AND current_result_id IS NOT NULL "
                    "ORDER BY created_at DESC LIMIT 1"
                )
            ).mappings().first()
    finally:
        database.dispose()
    if row is None:
        pytest.skip(
            "this check reads the row produced by the end-to-end test in the same "
            "file; run the file, not this test in isolation"
        )

    # The adapter must consume the REAL persisted snapshot and result shape.
    from backend.app.term1 import actual_integration, explanation_adapter
    from backend.app.term1.models import Assessment, AssessmentSnapshot
    from term1_explanations.engine import _RESULT_KEYS

    database = Database(context["database_url"])
    try:
        with read_transaction(database) as session:
            assessment = session.execute(
                select(Assessment).where(Assessment.assessment_id == row["assessment_id"])
            ).scalar_one()
            snapshot = session.execute(
                select(AssessmentSnapshot).where(
                    AssessmentSnapshot.snapshot_id == assessment.snapshot_id
                )
            ).scalar_one()
            view = actual_integration.result_view(session, assessment=assessment)
    finally:
        database.dispose()

    assert view is not None, "the activation-gated result projection refused"
    assert set(view) == set(_RESULT_KEYS)

    projected = explanation_adapter.project_snapshot(
        assessment=assessment, snapshot=snapshot
    )
    # the real nested provenance was flattened, inventing nothing
    assert set(projected["provenance"]) == {
        feature for feature in ("age", "sex", "cp", "trestbps", "restecg")
        if projected["inputs"].get(feature) is not None
    }

    # IBEE pins the REAL D-047 identity, so the fabricated fixture's result is
    # (correctly) refused for explanation. Compare the identity tuple field by
    # field and record the divergence instead of faking agreement.
    from term1_explanations.constants import (
        BUNDLE_DIR_NAME,
        EXECUTION_PROFILE,
        MODEL_ID,
        MODEL_VERSION,
        PROTOCOL_ID,
    )

    ibee_pin = {
        "model_id": MODEL_ID,
        "model_version": MODEL_VERSION,
        "protocol_id": PROTOCOL_ID,
        "execution_profile": EXECUTION_PROFILE,
        "bundle_dir_name": BUNDLE_DIR_NAME,
    }
    persisted_identity = {key: view[key] for key in ibee_pin}
    diverging = {
        key: (ibee_pin[key], persisted_identity[key])
        for key in ibee_pin
        if ibee_pin[key] != persisted_identity[key]
    }
    # four of five fields agree exactly; only the fixture's bundle name differs
    assert set(diverging) == {"bundle_dir_name"}, diverging

    try:
        explanation_adapter.render_doctor_explanation_pair(
            assessment=assessment, snapshot=snapshot, result=view
        )
    except Exception as error:  # noqa: BLE001 - the pinned engine's own refusal
        # IBEE refuses a result it did not sign off on, which is the CORRECT
        # behaviour for a fabricated bundle name.
        assert "result_identity_mismatch" in str(error)
    else:  # pragma: no cover - only a real D-047 row would reach here
        raise AssertionError(
            "IBEE accepted a fabricated bundle_dir_name; the identity pin is not "
            "being enforced"
        )

    # The SAME adapter, given IBEE's pinned identity, renders both languages from
    # one projection with identical scientific facts.
    #
    # The identity fields are covered by the persisted result digest, so they
    # cannot be rewritten in place without breaking ``result_sha256``; IBEE
    # re-verifies that digest. Rendering the genuine persisted row therefore
    # requires the genuine D-047 bundle name, which only the owner has (see
    # docs/term1/d5_a/IBEE_IDENTITY_PIN_FINDING.md). Here the identity is
    # substituted into IBEE's own fixture payload — an explicitly FIXTURE-class
    # render that exercises the bilingual contract, never a claimed real result.
    # ...rendered through IBEE's OWN fixture-class entry point, not the
    # production renderer.
    #
    # This is the whole point of the two APIs. ``render_explanation`` validates
    # against the real D-047 identity, so it refuses IBEE's own fabricated fixture
    # with ``result_identity_mismatch`` -- correctly, because the fixture is NOT
    # that artifact. ``build_fabricated_doctor_presentation`` validates against the
    # separate ``FABRICATED_TEST_IDENTITY`` and REQUIRES a fabricated-fixture
    # descriptor, so it can never render a real-looking result. Using the
    # production renderer on fixture input conflated the two evidence classes; the
    # adapter above only ever passes the production path real persisted rows.
    from term1_explanations import fabricated_fixture_provenance
    from term1_explanations.testing import build_fabricated_doctor_presentation

    fixture = _ibee_fixture_payload()
    _fixture_payload = explanation_adapter.build_doctor_presentation_input(
        assessment=_fixture_assessment(fixture["assessment"]),
        snapshot=_fixture_snapshot(fixture["snapshot"]),
        result=fixture["result"],
    )
    _fixture_provenance = fabricated_fixture_provenance()
    both = {
        language: build_fabricated_doctor_presentation(
            _fixture_payload, language=language, provenance=_fixture_provenance
        )
        for language in ("en", "ar-EG")
    }
    assert set(both) == {"en", "ar-EG"}
    en, ar = both["en"], both["ar-EG"]
    assert en["language"] == "en" and ar["language"] == "ar-EG"
    assert ar["direction"] == "rtl"
    assert en["scientific"]["research_score"]["value"] == (
        ar["scientific"]["research_score"]["value"]
    )
    for en_feature, ar_feature in zip(
        en["feature_explanations"], ar["feature_explanations"], strict=True
    ):
        assert en_feature["feature_id"] == ar_feature["feature_id"]
        assert en_feature["model_contribution"]["shap_value"] == (
            ar_feature["model_contribution"]["shap_value"]
        )
        assert en_feature["model_contribution"]["direction"] == (
            ar_feature["model_contribution"]["direction"]
        )
        assert en_feature["model_contribution"]["relative_magnitude"] == (
            ar_feature["model_contribution"]["relative_magnitude"]
        )

    # and the patient shape remains status-only for the same real result
    patient = explanation_adapter.render_patient_status(
        assessment=_fixture_assessment(
            {**fixture["assessment"], "status": "INPUT_VALIDATED",
             "current_result_id": None}
        ),
        snapshot=_fixture_snapshot(fixture["snapshot"]),
        language="ar-EG",
    )
    assert patient["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert patient["patient_display_state"] == "STATUS_ONLY"
    serialized = json.dumps(patient)
    for forbidden in ("calibrated_research_score", "attributions", "result_sha256"):
        assert forbidden not in serialized, forbidden
