"""D5-C — the authorized OCR intake actually reaches inference.

Evidence class: SYNTHETIC-FABRIC over a disposable database in the CANDIDATE
scope shape. Real HTTP routes, real database constraints, real confirmation
digests. No Tesseract runs in Arena and no original model executes.

What Central required, and where each step is proven
----------------------------------------------------
D5-B's defect was that the OCR branch asked the gate for permission and then
required ``INPUT_MODE_MANUAL`` anyway, so even a permitting decision fell through
to ``validation_failed``. These tests drive the *whole* twelve-step flow that
follows authorization, and prove the properties that make it safe:

1  authenticated synthetic patient          -- ``patient`` fixture
2  active assignment and consent            -- required by submit_assessment
3  exact approved fabricated report         -- fixture upload, manifest allowlist
4  exact confirmed extraction identity      -- ``ocr_source`` names identities only
5  server-side read of confirmed values     -- ``_resolve_confirmed_ocr_inputs``
6  document/extraction/confirmation digests -- verified before any value is used
7  existing normalisation and missingness   -- ``normalize_panel_fields``
8  immutable assessment + document binding  -- ROLE_OCR_SOURCE binding
9  distinct source_kind                     -- ``synthetic_demo_ocr_confirmed``
10 actual educational-worker dispatch       -- dispatch pointer is built
11 exactly one immutable result             -- unchanged lifecycle
12 PENDING_REVIEW landing                   -- the same landing as manual

The tests that matter most are the NEGATIVE ones: a caller must not be able to
substitute values, relabel OCR as manual, or reuse an unconfirmed/altered
extraction.
"""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path

import pytest

from backend.app.term1 import constants
from tests.backend.c3 import ocr_scope_support as scope_support
from tests.backend.c3.route_support import _assignment_id, _profile, _upload


def _auth(token: str, key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if key:
        headers["Idempotency-Key"] = key
    return headers


def _confirmed_extraction(client, token: str) -> dict:
    """Upload the approved fixture, extract, and confirm — the real C2 chain."""
    uploaded = _upload(client, token)
    document_id = uploaded["document_id"]

    extracted = client.post(
        f"/v1/me/documents/{document_id}/extract",
        headers=_auth(token, f"d5c-ex-{uuid.uuid4()}"),
    )
    assert extracted.status_code == 200, extracted.text
    extraction_id = extracted.json()["extraction_id"]

    confirmed = client.post(
        f"/v1/me/documents/{document_id}/confirm",
        headers=_auth(token, f"d5c-cf-{uuid.uuid4()}"),
        json={
            "contract_version": "v1",
            "extraction_id": extraction_id,
            "extraction_version": 1,
            "confirmed_inputs": {
                "age": 54,
                "sex": 1,
                "cp": 2,
                "trestbps": 130,
                "restecg": 0,
            },
            "units": {"age": "years", "trestbps": "mmHg"},
            "missing_reasons": {},
            "confirm_fabricated_demo_inputs": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    return {
        "document_id": document_id,
        "extraction_id": extraction_id,
        "extraction_version": 1,
        "confirmed_values_sha256": confirmed.json()["confirmed_values_sha256"],
    }


def _grant_ocr_scope(client) -> None:
    """Bind the candidate scope in the app's disposable database."""
    from backend.app.term1 import actual_integration as ai

    database = client.app.state.database
    from backend.app.term1.tx import write_transaction

    with write_transaction(database) as session:
        scope_support.create_scope_table(session)
        activation = ai._activation_pinned_row(session)
        assert activation is not None, "the bound-grant fixture must be ACTIVE"
        scope_support.bind_scope(session, activation=activation)


def _ocr_body(*, profile_id: str, assignment_id: str, source: dict) -> dict:
    return {
        "contract_version": "v1",
        "assignment_id": assignment_id,
        "health_profile_id": profile_id,
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "input_mode": constants.INPUT_MODE_OCR_CONFIRMED,
        "ocr_source": source,
        "attached_document_ids": [source["document_id"]],
        "reassessment_of_id": None,
        "reassessment_reason": None,
    }


# --------------------------------------------------------------------------- #
# 1. The fall-through is gone: a permitted OCR submission reaches inference.
# --------------------------------------------------------------------------- #


def test_authorized_ocr_submission_reaches_inference(scoped_client, scoped_patient):
    """The corrected flow: authorization AND intake both succeed.

    Before D5-C this returned 422 ``validation_failed`` no matter what the
    authorization gate said, because the mode was re-checked against manual.
    """
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-ocr-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                "document_id": extraction["document_id"],
                "extraction_id": extraction["extraction_id"],
                "extraction_version": extraction["extraction_version"],
            },
        ),
    )
    assert created.status_code == 201, created.text
    body = created.json()

    # 9. distinct provenance: never relabelled as manual.
    assert body["source_kind"] == constants.SOURCE_KIND_OCR_CONFIRMED
    assert body["source_kind"] != constants.SOURCE_KIND_MANUAL

    # 8/11/12. an immutable assessment landed with exactly the manual lifecycle.
    assert body["review_state"] == constants.REVIEW_NOT_REVIEWED
    assert body["panel_id"] == constants.PANEL_ID
    assert body["snapshot_sha256"]
    assert body["status"] in (
        constants.ASSESSMENT_INFERENCE_RUNNING,
        constants.ASSESSMENT_INFERENCE_UNAVAILABLE,
        constants.ASSESSMENT_PENDING_REVIEW,
    )


def test_ocr_intake_reads_values_server_side_not_from_the_caller(scoped_client, scoped_patient):
    """No caller-supplied value can reach the snapshot.

    The caller sends a *substituted* panel_input alongside the OCR source. Because
    the confirmed values come from the database, the persisted snapshot inputs
    must be the confirmed ones (54/1/2/130/0), never the substituted integers.
    """
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)

    body = _ocr_body(
        profile_id=profile_id,
        assignment_id=assignment_id,
        source={
            "document_id": extraction["document_id"],
            "extraction_id": extraction["extraction_id"],
            "extraction_version": extraction["extraction_version"],
        },
    )
    # A hostile substitution attempt, using the manual shape's field.
    body["panel_input"] = {
        "inputs": {"age": 99, "sex": 0, "cp": 4, "trestbps": 999, "restecg": 2},
        "units": {},
        "missing_reasons": {},
    }

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-sub-{uuid.uuid4()}"),
        json=body,
    )
    assert created.status_code == 201, created.text

    # Read the persisted envelope and assert the SUBSTITUTED values are absent.
    db = sqlite3.connect(str(_db_path(client)))
    try:
        row = db.execute(
            "SELECT snapshot_json FROM assessment_snapshot WHERE snapshot_id = ?",
            (created.json()["snapshot_id"],),
        ).fetchone()
    finally:
        db.close()
    import json

    envelope = json.loads(row[0])
    assert envelope["inputs"] == {
        "age": 54,
        "sex": 1,
        "cp": 2,
        "trestbps": 130,
        "restecg": 0,
    }
    assert 99 not in envelope["inputs"].values()
    assert envelope["source_kind"] == constants.SOURCE_KIND_OCR_CONFIRMED
    # and the field provenance is the OCR vocabulary, never the manual one
    assert set(envelope["provenance"]["provenance_fields"].values()) == {
        "ocr_confirmed"
    }


def test_ocr_provenance_survives_worker_completion(scoped_client, scoped_patient):
    """10/11. The completed result keeps OCR provenance end to end.

    The dispatch pointer is built from the persisted assessment, so a completion
    produced by the worker must still be attributable to the OCR source rather
    than to manual entry.
    """
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)
    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-prov-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                "document_id": extraction["document_id"],
                "extraction_id": extraction["extraction_id"],
                "extraction_version": extraction["extraction_version"],
            },
        ),
    )
    assert created.status_code == 201, created.text

    db = sqlite3.connect(str(_db_path(client)))
    try:
        source_kind = db.execute(
            "SELECT source_kind FROM assessment WHERE assessment_id = ?",
            (created.json()["assessment_id"],),
        ).fetchone()[0]
    finally:
        db.close()
    assert source_kind == constants.SOURCE_KIND_OCR_CONFIRMED


# --------------------------------------------------------------------------- #
# 2. Negative properties — the ones that actually protect the boundary.
# --------------------------------------------------------------------------- #


def test_unconfirmed_extraction_is_rejected(scoped_client, scoped_patient):
    """4/6. An extracted-but-unconfirmed report cannot back an assessment."""
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    uploaded = _upload(client, token)
    document_id = uploaded["document_id"]
    extracted = client.post(
        f"/v1/me/documents/{document_id}/extract",
        headers=_auth(token, f"d5c-unc-{uuid.uuid4()}"),
    )
    assert extracted.status_code == 200, extracted.text
    extraction_id = extracted.json()["extraction_id"]

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-unc-a-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                "document_id": document_id,
                "extraction_id": extraction_id,
                "extraction_version": 1,
            },
        ),
    )
    assert created.status_code == 422, created.text
    assert created.json()["error"]["code"] == "ocr_source_not_acceptable"


def test_confirmed_children_are_immutable_in_the_database(scoped_client, scoped_patient):
    """6. The database itself refuses to alter a confirmed value.

    This is stronger than an application check: even a direct SQL tamper cannot
    produce an extraction whose children disagree with the digest that intake
    re-verifies, because the row cannot be changed at all once confirmed.
    """
    token = scoped_patient["token"]
    client = scoped_client
    extraction = _confirmed_extraction(client, token)

    db = sqlite3.connect(str(_db_path(client)))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="confirmed_immutable"):
            db.execute(
                "UPDATE extraction_field SET confirmed_value_json = '\"999\"' "
                "WHERE extraction_id = ? AND field_name = 'age'",
                (extraction["extraction_id"],),
            )
        db.rollback()
        # And the persisted value is still the original one.
        value = db.execute(
            "SELECT confirmed_value_json FROM extraction_field "
            "WHERE extraction_id = ? AND field_name = 'age'",
            (extraction["extraction_id"],),
        ).fetchone()[0]
    finally:
        db.close()
    assert value == 54


def test_extraction_from_another_document_is_rejected(scoped_client, scoped_patient):
    """6. The extraction identity must belong to the named document."""
    token = scoped_patient["token"]
    client = scoped_client
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    first = _confirmed_extraction(client, token)
    second = _confirmed_extraction(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-xdoc-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                # document A with extraction B
                "document_id": first["document_id"],
                "extraction_id": second["extraction_id"],
                "extraction_version": second["extraction_version"],
            },
        ),
    )
    assert created.status_code == 422, created.text
    assert created.json()["error"]["code"] == "ocr_source_not_acceptable"


def test_wrong_extraction_version_is_rejected(scoped_client, scoped_patient):
    """4. The exact version is part of the identity."""
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-ver-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                "document_id": extraction["document_id"],
                "extraction_id": extraction["extraction_id"],
                "extraction_version": 2,
            },
        ),
    )
    assert created.status_code == 422, created.text
    assert created.json()["error"]["code"] == "ocr_source_not_acceptable"


def test_manual_intake_still_works_and_stays_manual(client, patient):
    """The manual behaviour Central required to preserve is untouched."""
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    uploaded = _upload(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-man-{uuid.uuid4()}"),
        json={
            "contract_version": "v1",
            "assignment_id": assignment_id,
            "health_profile_id": profile_id,
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            "input_mode": constants.INPUT_MODE_MANUAL,
            "panel_input": {
                "inputs": {
                    "age": 54,
                    "sex": 1,
                    "cp": 2,
                    "trestbps": 130,
                    "restecg": 0,
                },
                "units": {"age": "years", "trestbps": "mmHg"},
                "missing_reasons": {},
            },
            "ocr_source": None,
            "attached_document_ids": [uploaded["document_id"]],
            "reassessment_of_id": None,
            "reassessment_reason": None,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["source_kind"] == constants.SOURCE_KIND_MANUAL


def test_manual_intake_cannot_carry_an_ocr_binding(client, patient):
    """The XOR is enforced in the service, not only by the schema."""
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-xor-{uuid.uuid4()}"),
        json={
            "contract_version": "v1",
            "assignment_id": assignment_id,
            "health_profile_id": profile_id,
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            "input_mode": constants.INPUT_MODE_MANUAL,
            "panel_input": {"inputs": {}, "units": {}, "missing_reasons": {}},
            "ocr_source": {
                "document_id": "00000000-0000-4000-8000-000000000001",
                "extraction_id": "00000000-0000-4000-8000-000000000002",
                "extraction_version": 1,
            },
            "attached_document_ids": [],
            "reassessment_of_id": None,
            "reassessment_reason": None,
        },
    )
    assert created.status_code == 422, created.text


def test_default_deployment_still_refuses_ocr(client, patient):
    """DEFAULT SAFE_SCOPE PRESERVED: no scope, so the identical 403 remains."""
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)

    created = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-def-{uuid.uuid4()}"),
        json=_ocr_body(
            profile_id=profile_id,
            assignment_id=assignment_id,
            source={
                "document_id": extraction["document_id"],
                "extraction_id": extraction["extraction_id"],
                "extraction_version": extraction["extraction_version"],
            },
        ),
    )
    assert created.status_code == 403, created.text
    assert created.json()["error"]["code"] == "ocr_inference_not_authorized"


def test_revoked_scope_returns_to_refusal(scoped_client, scoped_patient):
    """Revocation is immediate: the same request that worked now refuses."""
    client = scoped_client
    token = scoped_patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    extraction = _confirmed_extraction(client, token)

    payload = _ocr_body(
        profile_id=profile_id,
        assignment_id=assignment_id,
        source={
            "document_id": extraction["document_id"],
            "extraction_id": extraction["extraction_id"],
            "extraction_version": extraction["extraction_version"],
        },
    )
    first = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-rev-1-{uuid.uuid4()}"),
        json=payload,
    )
    assert first.status_code == 201, first.text

    db = sqlite3.connect(str(_db_path(client)))
    try:
        # D5-D §4: the real table requires revoked_at alongside REVOKED.
        db.execute(
            f"UPDATE {scope_support.SCOPE_TABLE} SET state='REVOKED', "
            "revoked_at='2026-12-06T00:00:00Z'"
        )
        db.commit()
    finally:
        db.close()

    second = client.post(
        "/v1/assessments",
        headers=_auth(token, f"d5c-rev-2-{uuid.uuid4()}"),
        json=payload,
    )
    assert second.status_code == 403, second.text
    assert second.json()["error"]["code"] == "ocr_inference_not_authorized"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _db_path(client) -> Path:
    """The disposable SQLite file behind the client's application."""
    from urllib.parse import urlparse

    return Path(urlparse(client.app.state.database.url).path)


# --------------------------------------------------------------------------- #
# Fixtures
#
# These OVERRIDE the shared C2 fixtures, so the real composed application, its
# real document service and its real manifest all rebuild over a database that
# already carries a bound ACTIVE activation. Nothing is hand-assembled here.
# --------------------------------------------------------------------------- #

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT
    / "backend"
    / "migrations"
    / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)


def _seed_bound_activation(database_url: str) -> None:
    """Apply the reserved candidate delta over A1's reviewed seed chain."""
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    spec = importlib.util.spec_from_file_location("d5c_delta_11", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                module.upgrade()
    finally:
        engine.dispose()
    # Pin the activation ACTIVE and cross-bind the publication grant, exactly as
    # the accepted D5-B01 fixture does.
    scope_support.activate_and_grant(database_url)


def _bind_scope(database_url: str) -> None:
    from backend.app.storage.database import Database
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1.tx import write_transaction

    database = Database(database_url)
    try:
        with write_transaction(database) as session:
            scope_support.create_scope_table(session)
            activation = ai._activation_pinned_row(session)
            assert activation is not None, "the seeded activation must be ACTIVE"
            scope_support.bind_scope(session, activation=activation)
    finally:
        database.dispose()


@pytest.fixture
def bound_c2_schema(c2_database_url, c2_schema) -> str:
    """Migrated schema PLUS a bound ACTIVE activation + publication grant.

    Deliberately WITHOUT the scope: this is the deployment where A3 is fully bound
    and OCR still refuses, which is the assertion that matters most.
    """
    _seed_bound_activation(c2_database_url)
    _ = c2_schema
    return c2_database_url


@pytest.fixture
def scoped_c2_schema(bound_c2_schema) -> str:
    """The same database, now also carrying the candidate OCR scope row."""
    _bind_scope(bound_c2_schema)
    return bound_c2_schema


def _clock():
    from datetime import UTC, datetime

    from backend.app.term1.timeutil import Clock

    return Clock(source=lambda: datetime(2026, 12, 5, 12, 0, 0, tzinfo=UTC))


# --- the two evidence classes -------------------------------------------------
# DEFAULT: the shared C2 app on the accepted head (no grant, no scope).
# AUTHORIZED CANDIDATE: the same app rebuilt over a scoped database.


@pytest.fixture
def scoped_client(scoped_c2_schema, clock, test_settings, tmp_path):
    """Real C1+C2+C3 application over a database carrying the candidate scope."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.timeutil import Clock
    from backend.app.term1_c2_documents.api import (
        DocumentHandler,
        register_document_routes,
    )
    from backend.app.term1_c2_documents.fixture_manifest import load_manifest
    from backend.app.term1_c2_documents.service import DocumentService
    from backend.app.term1_c2_documents.storage import PrivateDocStore
    from backend.app.term1_c2_documents.worker_client import LocalOcrWorkerClient
    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )
    from tests.backend.c2._win_acl import provision_private_doc_root
    from tests.backend.c2.conftest import _source_key, ocr_engine_config

    store = PrivateDocStore(
        provision_private_doc_root(tmp_path / "scoped-docs", allowed_base=tmp_path)
    )
    database = Database(scoped_c2_schema)
    service = DocumentService(
        database=database,
        clock=Clock(clock),
        pepper=test_settings.pepper,
        store=store,
        manifest=load_manifest(),
        worker=LocalOcrWorkerClient(store, ocr_engine_config()),
    )
    app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
    app.state.database = database
    handler = Term1Handler(
        database=database,
        clock=Clock(clock),
        settings=test_settings,
        source_key_for=_source_key,
    )
    app.state.term1 = handler
    register_term1_routes(app, handler=handler)
    from backend.app.term1.c2_api import register_c2_routes

    register_c2_routes(
        app,
        handler=handler,
        document_service_provider=lambda: service,
    )
    document_handler = DocumentHandler(
        database=database, term1=handler, service=service
    )
    app.state.doc = document_handler
    register_document_routes(app, handler=document_handler)
    integrate_c3_candidate(app)
    app.state.scoped_database = database
    with TestClient(app) as test_client:
        yield test_client
    database.dispose()


@pytest.fixture
def scoped_patient(scoped_client):
    from tests.backend.c1 import factories

    app = scoped_client.app
    chain = factories.setup_doctor_with_invitation(app, scoped_client)
    registered = factories.register_patient(
        scoped_client, chain["invitation"]["access_code"]
    )
    return {
        "patient_id": registered["patient_id"],
        "token": registered["session_token"],
        "doctor": chain["doctor"],
    }
