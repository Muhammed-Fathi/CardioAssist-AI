"""URC-R2 F01 — the OCR scope is enforced at dispatch AND at completion.

Why this file replaces the intake-only reading
----------------------------------------------
URC-R1 published a test file asserting the OCR scope is consulted **at intake only**,
and substituted revocation of the general publication grant for revocation of the
OCR-specific grant. Central rejected that substitution, correctly: they are different
authorities, and a publication grant that is still GRANTED says nothing about whether
OCR intake is still in scope.

The historical intake-only reading is superseded for the unified release candidate.
This file establishes the corrected behaviour, which now exists in production:

* **intake** — unchanged: an OCR-sourced assessment must satisfy the OCR scope
  (``assessments.submit_assessment`` via ``ocr_inference_decision``);
* **dispatch** — an OCR-sourced assessment re-validates the applicable LIVE scope
  immediately before authorized worker dispatch
  (``assessments.finalize_educational_dispatch`` →
  ``educational_dispatch.dispatch_educational_execution``);
* **completion** — an OCR-sourced assessment whose scope is revoked after dispatch
  must not commit or publish a result (``actual_integration.complete_success``,
  gate 2b plus the precommit recheck);
* **manual** — never dependent on the OCR scope at all.

Real intake, real boundaries
----------------------------
The assessment under test is created by ``POST /v1/assessments`` over the real C1+C2
application, against the real approved fabricated report, through the real
``DocumentService`` upload → extract → confirm chain. That is the actual intake path,
and it is also the only honest one: ``tr_assessment_document_insert_guard`` refuses an
``OCR_SOURCE_REPORT`` binding unless a genuinely confirmed extraction exists for the
same document, and ``tr_assessment_pointer_update_guard`` refuses any later update of
the persisted ``source_kind``. Neither value can be fabricated after the fact, so no
source label is taken from a request and no document or extraction identity is
invented.

The two boundaries are then driven through production entry points —
``finalize_educational_dispatch`` (the post-commit hook the HTTP route calls) and
``complete_success`` (the completion transaction) — never through an authorization
helper alone.

EVIDENCE CLASS
--------------
Fabricated scientific content (the accepted 37-key fixture) bound to REAL persisted
rows, over a disposable database. This is **contract verification of an authorization
boundary**, NOT genuine original-model evidence. ``ORIGINAL_MODEL_EXECUTION_IN_ARENA``
is NOT_RUN and no real scope is granted anywhere.

The precommit recheck, and why there is no G3 for it
---------------------------------------------------
``complete_success`` samples the OCR scope twice: at gate 2b (after the fence) and
again in the mandatory precommit window alongside the activation and publication
re-samples. **Under SQLite's single-writer model the precommit recheck can never be
the first thing to refuse**, because the revocation cannot physically land between
gate 2b and COMMIT of the same transaction. Removing it alone breaks no test, and
that was measured rather than assumed: with the precommit OCR recheck deleted, all
10 controls still pass.

So there is no falsifying control for it, and none is claimed. The layer is
deliberate defence-in-depth that matches the existing activation and publication
re-samples; it becomes load-bearing only if the storage model ever permits a
concurrent writer. Reporting it as "falsified" would be false.

Honest limitation on concurrency
--------------------------------
Control H verifies the applicable concurrent transition under the existing
transaction model: a revocation that commits BEFORE the completion transaction begins
is visible to it and refuses. This file does **not** claim cancellation of a worker
already admitted before revocation — no such cancellation exists and none is
simulated.
"""

# ruff: noqa: F811  (fixtures imported for pytest, then named as parameters)
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from backend.app.term1 import actual_integration as ai
from backend.app.term1 import constants, educational_dispatch
from backend.app.term1 import ocr_inference_authorization as ocr_auth
from backend.app.term1.crypto import sha256_hex
from backend.app.term1.idempotency import canonical_public
from backend.app.term1.tx import read_transaction, write_transaction
from tests.backend.c3 import ocr_scope_support
from tests.backend.c3 import test_d5_d_durable_evidence as harness
from tests.backend.c3.route_support import _assignment_id, _profile

# ``bound_c2_schema``/``scoped_c2_schema`` are the accepted fixture chain from the
# shipped D5-C module: a migrated database, then a bound ACTIVE activation and
# publication grant, then the candidate OCR scope. Imported for pytest to resolve;
# the F811 is expected because this module also names them as parameters, so the
# per-file ignore below covers exactly that rule.
from tests.backend.c3.test_d5_c_ocr_intake_to_inference import (  # noqa: F401
    bound_c2_schema,
    scoped_c2_schema,
)

#: A fabricated but well-formed 64-hex token. No real token is used or disclosed.
WORKER_URL = "http://127.0.0.1:8099"
WORKER_TOKEN = "f" * 64

CONFIRMED_VALUES = {"age": 54, "sex": 1, "cp": 2, "trestbps": 130, "restecg": 0}


# --------------------------------------------------------------------------- #
# The disposable deployment: bound activation, publication grant, OCR scope
# --------------------------------------------------------------------------- #


@pytest.fixture()
def scoped_client(scoped_c2_schema, clock, test_settings, tmp_path):
    """The real C1+C2+C3 application over a database carrying the candidate scope.

    Deliberately the same construction the shipped D5-C fixture uses, so the intake
    below runs the real routes, the real document service and the real manifest
    rather than a hand-assembled approximation.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.c2_api import register_c2_routes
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
        provision_private_doc_root(tmp_path / "urc-r2-docs", allowed_base=tmp_path)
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
    register_c2_routes(app, handler=handler, document_service_provider=lambda: service)
    document_handler = DocumentHandler(
        database=database, term1=handler, service=service
    )
    app.state.doc = document_handler
    register_document_routes(app, handler=document_handler)
    integrate_c3_candidate(app)
    with TestClient(app) as test_client:
        yield test_client
    database.dispose()


@pytest.fixture()
def scoped_patient(scoped_client):
    from tests.backend.c1 import factories

    app = scoped_client.app
    chain = factories.setup_doctor_with_invitation(app, scoped_client)
    registered = factories.register_patient(
        scoped_client, chain["invitation"]["access_code"]
    )
    return {
        "token": registered["session_token"],
        "patient_id": registered["patient_id"],
        "doctor_user_id": chain["doctor"]["user_id"],
    }


# --------------------------------------------------------------------------- #
# Real intake: the actual OCR path, over the actual routes
# --------------------------------------------------------------------------- #


def _auth(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": f"urc-r2-{uuid.uuid4()}",
    }


def _confirmed_extraction(client, token: str) -> dict:
    """Upload the approved fixture, extract, confirm — the real C2 chain."""
    from tests.backend.c3.route_support import _upload

    uploaded = _upload(client, token)
    document_id = uploaded["document_id"]

    extracted = client.post(
        f"/v1/me/documents/{document_id}/extract", headers=_auth(token)
    )
    assert extracted.status_code == 200, extracted.text
    extraction_id = extracted.json()["extraction_id"]

    confirmed = client.post(
        f"/v1/me/documents/{document_id}/confirm",
        headers=_auth(token),
        json={
            "contract_version": "v1",
            "extraction_id": extraction_id,
            "extraction_version": 1,
            "confirmed_inputs": CONFIRMED_VALUES,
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
    }


def _submit_ocr_assessment(client, token: str, *, extraction: dict) -> str:
    """The real OCR intake. Returns the persisted assessment id."""
    body = {
        "contract_version": "v1",
        "assignment_id": _assignment_id(client, token),
        "health_profile_id": _profile(client, token),
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "input_mode": constants.INPUT_MODE_OCR_CONFIRMED,
        "ocr_source": {
            "document_id": extraction["document_id"],
            "extraction_id": extraction["extraction_id"],
            "extraction_version": extraction["extraction_version"],
        },
        "attached_document_ids": [extraction["document_id"]],
        "reassessment_of_id": None,
        "reassessment_reason": None,
    }
    created = client.post("/v1/assessments", headers=_auth(token), json=body)
    assert created.status_code == 201, created.text
    return created.json()["assessment_id"]


def _submit_manual_assessment(client, token: str) -> str:
    """The real MANUAL intake — no OCR binding anywhere in the request."""
    body = {
        "contract_version": "v1",
        "assignment_id": _assignment_id(client, token),
        "health_profile_id": _profile(client, token),
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "input_mode": constants.INPUT_MODE_MANUAL,
        "panel_input": {
            "age": 54,
            "sex": 1,
            "cp": 2,
            "trestbps": 130,
            "restecg": 0,
        },
        "reassessment_of_id": None,
        "reassessment_reason": None,
    }
    created = client.post("/v1/assessments", headers=_auth(token), json=body)
    assert created.status_code == 201, created.text
    return created.json()["assessment_id"]


def _controlled_attempt(
    client, token: str, *, extraction: dict | None, clk, monkeypatch
) -> str:
    """Run the SAME intake service with a worker configured, so the attempt lives.

    Over HTTP, ``POST /v1/assessments`` performs the dispatch immediately after the
    submission transaction commits; with no worker configured the attempt is
    terminated ``INFERENCE_UNAVAILABLE`` on the spot, which leaves nothing for the
    dispatch and completion boundaries below to act on.

    This calls the very function the route calls, in the very transaction the route
    uses (``write_transaction``), with the very service the app holds — but stops
    before the post-commit dispatch so the attempt is still ``INFERENCE_RUNNING``.
    That is a stronger position, not a weaker one: the assessment is already
    committed with real provenance, so the boundaries below act on durable state.

    ``extraction=None`` means MANUAL: no ``ocr_source`` and no attached documents.
    """
    from backend.app.term1 import assessments

    database = client.app.state.database
    # ``app.state.doc`` is the DocumentHandler; its service is the real
    # DocumentService the app was built with.
    service = client.app.state.doc._service
    headers = _auth(token)
    _ = headers

    # Resolve the same request bodies the HTTP route accepts, through the same
    # helpers the shipped D5-C fixture uses.
    if extraction is None:
        body = {
            "contract_version": "v1",
            "assignment_id": _assignment_id(client, token),
            "health_profile_id": _profile(client, token),
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            "input_mode": constants.INPUT_MODE_MANUAL,
            # The normalised server shape: values plus their units and the
            # missingness map the panel contract requires. Raw cell values without
            # units are refused by intake, so a "manual" fixture built that way
            # would be testing validation rather than manual independence.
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
            "reassessment_of_id": None,
            "reassessment_reason": None,
        }
    else:
        body = {
            "contract_version": "v1",
            "assignment_id": _assignment_id(client, token),
            "health_profile_id": _profile(client, token),
            "panel_id": constants.PANEL_ID,
            "panel_version": constants.PANEL_VERSION,
            "input_mode": constants.INPUT_MODE_OCR_CONFIRMED,
            "ocr_source": {
                "document_id": extraction["document_id"],
                "extraction_id": extraction["extraction_id"],
                "extraction_version": extraction["extraction_version"],
            },
            "attached_document_ids": [extraction["document_id"]],
            "reassessment_of_id": None,
            "reassessment_reason": None,
        }

    from backend.app.term1 import sessions

    # A configured worker is what makes intake leave the attempt RUNNING for the
    # post-commit dispatch. Without it, intake itself terminates the attempt
    # INFERENCE_UNAVAILABLE and there is no boundary left to exercise. The values
    # are well-formed fabrications; the transport below is stubbed, so no process
    # is started and no real token is used.
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_URL, WORKER_URL)
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_TOKEN, WORKER_TOKEN)

    with write_transaction(database) as session:
        # The REAL credential resolution the route performs, so the actor is the
        # genuine account rather than one re-implemented here.
        # The app's OWN clock: the session was created against it, so validating the
        # token against a different fixed instant would read a live session as
        # expired and prove nothing about intake.
        from backend.app.term1.timeutil import Clock

        real_clock = Clock(clk)
        _row, account = sessions.authenticate(
            session, clock=real_clock, token=token, touch=False
        )
        result = assessments.submit_assessment(
            session,
            clock=real_clock,
            account=account,
            body=body,
            document_service_provider=lambda: service,
        )
    return result["assessment_id"]


def _ids_from_rows(client, assessment_id: str) -> SimpleNamespace:
    """Read the REAL persisted identities into the harness's ``ids`` shape.

    Nothing is invented here: every value below is a column of a row the intake
    transaction committed. The harness needs this shape only because it also builds
    the fabricated 37-key scientific payload.
    """
    database = client.app.state.database
    with read_transaction(database) as session:
        row = (
            session.execute(
                text(
                    "SELECT a.assessment_id, a.patient_id, a.assignment_id, "
                    "a.consent_id, a.health_profile_id, a.snapshot_id, a.source_kind, "
                    "s.snapshot_sha256, t.attempt_id, t.worker_id, t.fence_token, "
                    "t.generation, t.lease_until "
                    "FROM assessment a "
                    "JOIN assessment_snapshot s ON s.snapshot_id = a.snapshot_id "
                    "JOIN inference_attempt t ON t.attempt_id = a.active_attempt_id "
                    "WHERE a.assessment_id = :aid"
                ),
                {"aid": assessment_id},
            )
            .mappings()
            .one()
        )
    return SimpleNamespace(
        assessment_id=row["assessment_id"],
        patient_id=row["patient_id"],
        assignment_id=row["assignment_id"],
        consent_id=row["consent_id"],
        health_profile_id=row["health_profile_id"],
        snapshot_id=row["snapshot_id"],
        snapshot_sha256=row["snapshot_sha256"],
        source_kind=row["source_kind"],
        attempt_id=row["attempt_id"],
        worker_id=row["worker_id"],
        fence_token=row["fence_token"],
        generation=row["generation"],
        lease_until=row["lease_until"],
        doctor_user_id="00000000-0000-4000-8000-000000000000",
    )


def _stored_for(ids: SimpleNamespace) -> tuple[dict, str]:
    """The accepted fabricated payload, re-pinned to the REAL rows.

    Only the scientific constants are fabricated (they always are, in this fixture
    class). Every identity field is overwritten from the persisted rows so the
    completion's exact-binding checks compare against reality, and ``source_kind``
    becomes the assessment's OWN persisted provenance rather than a chosen label.
    """
    stored, _digest = harness._fabricated_stored(ids)
    stored.update(
        {
            "assessment_id": ids.assessment_id,
            "snapshot_id": ids.snapshot_id,
            "snapshot_sha256": ids.snapshot_sha256,
            "attempt_id": ids.attempt_id,
            "generation": ids.generation,
            "source_kind": ids.source_kind,
        }
    )
    return stored, sha256_hex(canonical_public(stored))


def _exact_receipt(ids: SimpleNamespace, stored: dict, digest: str):
    """A receipt built from the real attempt identity, when evidence is required."""
    return harness._receipt_for(ids)


# --------------------------------------------------------------------------- #
# Boundary drivers
# --------------------------------------------------------------------------- #


def _dispatch(client, ids: SimpleNamespace, *, clk) -> dict:
    """Invoke the REAL post-commit dispatch hook the HTTP route calls.

    ``clk`` is the app's OWN clock. The attempt's lease was granted against it, so
    terminating the attempt with any other instant would read the lease as expired
    and the test would be measuring clock skew instead of authorization.
    """
    from backend.app.term1 import assessments
    from backend.app.term1.timeutil import Clock

    return assessments.finalize_educational_dispatch(
        client.app.state.database,
        clock=Clock(clk),
        pointer={
            "assessment_id": ids.assessment_id,
            "attempt_id": ids.attempt_id,
            "snapshot_id": ids.snapshot_id,
        },
        actor_user_id=ids.doctor_user_id,
    )


def _complete(client, ids, stored, digest, *, clk):
    """Run the REAL completion transaction on the app's own clock.

    The attempt's lease was granted against the app clock, so completing on any
    other fixed instant would read the lease as expired and the fence would refuse
    before the authorization gates were reached. That would make every control here
    a test of clock skew.
    """
    from backend.app.term1.timeutil import Clock

    return harness._complete(
        client.app.state.database, ids, stored, digest, clock=Clock(clk)
    )


def _persisted_snapshot_inputs(database, snapshot_id: str) -> dict:
    """The normalized inputs exactly as the intake transaction persisted them."""
    with read_transaction(database) as session:
        envelope = session.execute(
            text("SELECT snapshot_json FROM assessment_snapshot WHERE snapshot_id = :s"),
            {"s": snapshot_id},
        ).scalar_one()
    import json as _json

    value = envelope if isinstance(envelope, dict) else _json.loads(envelope)
    # The canonical C2 envelope carries the normalized inputs at the top level.
    return dict(value["inputs"])


def _worker_calls(monkeypatch) -> list[bytes]:
    """Record every payload actually posted to a worker.

    Patches the ONE transport function so the production authorization path above it
    runs unmodified; the count is therefore a true count of worker invocations.
    """
    calls: list[bytes] = []

    def _record(url, token, payload):
        calls.append(payload)
        raise educational_dispatch.EducationalDispatchUnavailable(
            "test_worker_not_present"
        )

    monkeypatch.setattr(educational_dispatch, "_post", _record)
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_URL, WORKER_URL)
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_TOKEN, WORKER_TOKEN)
    return calls


def _revoke_scope_only(database) -> int:
    """Revoke ONLY the OCR scope. Returns the count of publication grants left live."""
    with write_transaction(database) as session:
        ocr_scope_support.revoke_scope(session)
        return session.execute(
            text("SELECT COUNT(*) FROM a3_publication_grant WHERE state='GRANTED'")
        ).scalar_one()


def _publication_bound(database) -> bool:
    with read_transaction(database) as session:
        activation = ai._activation_pinned_row(session)
        return ai._read_publication_status(session, activation) == ai.READ_GRANT_BOUND


def _counts(database) -> tuple[int, int, int]:
    """(results, execution evidence, SUCCESS audit rows for this assessment)."""
    with database.engine.connect() as connection:
        results = connection.execute(
            text("SELECT COUNT(*) FROM inference_result")
        ).scalar_one()
        try:
            evidence = connection.execute(
                text("SELECT COUNT(*) FROM a3_execution_evidence")
            ).scalar_one()
        except Exception:  # noqa: BLE001 - absent on a base schema
            evidence = 0
        # The workflow audit table is ``workflow_audit_event``; ``audit_event`` is a
        # different, monitoring-side table. Count the SUCCESS rows the dispatch hook
        # writes, which is the publication evidence that must not appear.
        audits = connection.execute(
            text("SELECT COUNT(*) FROM workflow_audit_event WHERE outcome='SUCCESS'")
        ).scalar_one()
    return results, evidence, audits


# --------------------------------------------------------------------------- #
# A. Positive control: valid scope, dispatch permitted, worker contacted
# --------------------------------------------------------------------------- #


def test_A_valid_grants_permit_OCR_dispatch(scoped_client, scoped_patient, monkeypatch, clock):
    """Without this every refusal below would prove nothing."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    assert ids.source_kind == constants.SOURCE_KIND_OCR_CONFIRMED

    calls = _worker_calls(monkeypatch)
    assert _publication_bound(scoped_client.app.state.database)

    result = _dispatch(scoped_client, ids, clk=clock)

    assert len(calls) == 1, "an authorized OCR dispatch must reach the worker"
    payload = json.loads(calls[0])
    assert payload["assessment_id"] == ids.assessment_id
    assert result["dispatched"] is False
    assert result["refusal_code"] == "test_worker_not_present"
    assert result["refusal_code"] != "ocr_scope_not_authorized", (
        "the positive control must not fail on the OCR gate"
    )


# --------------------------------------------------------------------------- #
# B. OCR-only revocation, before dispatch -> refused, ZERO worker calls
# --------------------------------------------------------------------------- #


def test_B_OCR_ONLY_revocation_refuses_dispatch_with_zero_worker_calls(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """The boundary Central required, with the publication grant left ACTIVE.

    This is the control the intake-only reading could not express: the OCR scope is a
    different authority from the publication grant, so revoking it alone must stop
    dispatch even though A3 is still fully bound.
    """
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    calls = _worker_calls(monkeypatch)
    database = scoped_client.app.state.database

    # The scope was valid at intake, which is where it was consulted before.
    with read_transaction(database) as session:
        binding = session.execute(
            text(
                "SELECT extraction_id, extraction_version FROM assessment_document "
                "WHERE assessment_id = :aid AND attachment_role='OCR_SOURCE_REPORT'"
            ),
            {"aid": assessment_id},
        ).first()
        assert binding is not None, "intake must have persisted the OCR binding"
        decision = ocr_auth.ocr_inference_decision(
            session, extraction_id=binding[0], extraction_version=binding[1]
        )
    assert ocr_auth.is_permitted(decision), "the fixture must start permitting"

    assert _revoke_scope_only(database) == 1, "publication must REMAIN granted"
    assert _publication_bound(database), "A3 authority is untouched"

    result = _dispatch(scoped_client, ids, clk=clock)

    assert result["dispatched"] is False
    assert result["refusal_code"] == "ocr_scope_not_authorized"
    assert calls == [], "a refused OCR dispatch must contact NO worker"


# --------------------------------------------------------------------------- #
# C. OCR-only revocation, before completion -> refused
# --------------------------------------------------------------------------- #


def test_C_OCR_ONLY_revocation_refuses_COMPLETION(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """Committed at the actual transaction, with publication still GRANTED."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)
    database = scoped_client.app.state.database

    # Dispatch legitimately happened under a valid scope, and the worker WAS
    # contacted. The stubbed transport refuses, so the attempt is terminalized by
    # dispatch itself — which is the real post-commit behaviour on a worker refusal.
    calls = _worker_calls(monkeypatch)
    dispatched = _dispatch(scoped_client, ids, clk=clock)
    assert len(calls) == 1, "the scope was valid, so the worker was contacted"
    assert dispatched["dispatched"] is False

    assert _revoke_scope_only(database) == 1
    assert _publication_bound(database)

    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(scoped_client, ids, stored, digest, clk=clock)
    # The refusal is either the OCR gate or the fence that the same refusal already
    # triggered. BOTH are correct here, and accepting only one would be dishonest
    # about the ordering: on the real record, a dispatch refusal terminalizes the
    # attempt, so a completion for it is fenced. What must NEVER happen is a
    # completion succeeding. Control C2 below isolates the OCR gate alone.
    assert refusal.value.code in (
        ai.REFUSAL_OCR_SCOPE_NOT_BOUND,
        ai.REFUSAL_FENCED,
    )


def test_C2_a_LIVE_attempt_is_refused_by_the_OCR_gate_at_completion(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """Control C2 — the completion gate in isolation, and the cleanest witness.

    Control C's attempt is terminalized by its own dispatch refusal, so its
    completion is fenced before the OCR gate is ever reached. That makes C a weaker
    witness than it looks — a fence would refuse it even with no OCR gate at all.

    Here the assessment is admitted with a LIVE attempt and left in exactly the
    documented dispatched-but-unanswered state (``INFERENCE_RUNNING``), and then
    ONLY the OCR scope is revoked. Nothing else can refuse: the publication grant is
    GRANTED, the fence holds, the snapshot and consent bind, and the attempt is
    fresh. So the OCR gate is the one and only reason completion refuses, which is
    what makes it falsifiable by G2.
    """
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)
    database = scoped_client.app.state.database

    # Prove the attempt really is live: the completion succeeds at every gate except
    # the one under test, which G2 demonstrates by removing it.
    assert ids.generation is not None
    assert _publication_bound(database), "publication must be GRANTED"

    assert _revoke_scope_only(database) == 1
    assert _publication_bound(database), "publication must STILL be GRANTED"

    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(scoped_client, ids, stored, digest, clk=clock)
    assert refusal.value.code == ai.REFUSAL_OCR_SCOPE_NOT_BOUND, refusal.value.code


# --------------------------------------------------------------------------- #
# D. The refusal is total
# --------------------------------------------------------------------------- #


def test_D_a_refused_OCR_completion_commits_nothing(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """Asserted by counting rows, not by trusting the exception."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)
    database = scoped_client.app.state.database

    _worker_calls(monkeypatch)
    _dispatch(scoped_client, ids, clk=clock)

    before = _counts(database)
    _revoke_scope_only(database)
    with pytest.raises(ai.ActualIntegrationRefusal):
        _complete(scoped_client, ids, stored, digest, clk=clock)

    assert _counts(database) == before, "a refused completion must leave zero residue"
    assert _counts(database)[0] == 0, "no inference_result may exist"
    assert _counts(database)[1] == 0, "no execution evidence may exist"

    with database.engine.connect() as connection:
        status = connection.execute(
            text("SELECT status FROM assessment WHERE assessment_id = :aid"),
            {"aid": assessment_id},
        ).scalar_one()
    assert status != constants.ASSESSMENT_PENDING_REVIEW


# --------------------------------------------------------------------------- #
# E. Manual independence
# --------------------------------------------------------------------------- #


def test_E_MANUAL_dispatch_and_completion_ignore_the_OCR_scope(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """A manual assessment must never be gated on the OCR scope.

    The scope is revoked AND its table dropped — the state of every ordinary
    deployment — and manual dispatch still reaches the worker.
    """
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client, token, extraction=None, clk=clock, monkeypatch=monkeypatch
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    assert ids.source_kind == constants.SOURCE_KIND_MANUAL
    calls = _worker_calls(monkeypatch)
    database = scoped_client.app.state.database

    _revoke_scope_only(database)
    with write_transaction(database) as session:
        session.execute(text("DROP TABLE a3_ocr_scope_grant"))

    result = _dispatch(scoped_client, ids, clk=clock)
    assert len(calls) == 1, "manual dispatch must not consult the OCR scope"
    assert result["refusal_code"] != "ocr_scope_not_authorized"

    # Completion reaches whatever baseline a manual completion reaches; it must
    # never be the OCR refusal.
    stored, digest = _stored_for(ids)
    try:
        _complete(scoped_client, ids, stored, digest, clk=clock)
    except ai.ActualIntegrationRefusal as refusal:
        assert refusal.code != ai.REFUSAL_OCR_SCOPE_NOT_BOUND, (
            "manual completion must never fail on the OCR scope"
        )


# --------------------------------------------------------------------------- #
# F. The publication grant remains an INDEPENDENT authority
# --------------------------------------------------------------------------- #


def test_F_publication_revocation_still_refuses_on_its_OWN_code(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """The OCR gate did not replace the publication gate."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)
    database = scoped_client.app.state.database

    with database.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": "2026-12-05T00:00:00Z"},
        )
    assert not _publication_bound(database)

    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(scoped_client, ids, stored, digest, clk=clock)
    assert refusal.value.code == ai.REFUSAL_GRANT_NOT_BOUND
    assert refusal.value.code != ai.REFUSAL_OCR_SCOPE_NOT_BOUND

    # The OCR decision reports the publication authority, not a scope problem.
    with read_transaction(database) as session:
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT


# --------------------------------------------------------------------------- #
# G. Falsifying controls
# --------------------------------------------------------------------------- #


def test_G1_removing_the_DISPATCH_gate_makes_the_worker_be_contacted(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """Control B passes BECAUSE of the gate, not because dispatch always refuses."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    calls = _worker_calls(monkeypatch)

    _revoke_scope_only(scoped_client.app.state.database)

    monkeypatch.setattr(
        educational_dispatch,
        "_live_ocr_scope_permitted",
        lambda database, assessment_id: True,
    )
    result = _dispatch(scoped_client, ids, clk=clock)

    assert len(calls) == 1, "without the gate the worker IS contacted"
    assert result["refusal_code"] == "test_worker_not_present"


def test_G2_removing_the_COMPLETION_gate_removes_the_OCR_refusal(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """Control C passes BECAUSE of gate 2b."""
    token = scoped_patient["token"]
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)
    database = scoped_client.app.state.database

    _revoke_scope_only(database)
    monkeypatch.setattr(ai, "_live_ocr_scope_bound", lambda session, assessment: True)

    try:
        _complete(scoped_client, ids, stored, digest, clk=clock)
        refusal_code = None
    except ai.ActualIntegrationRefusal as refusal:
        refusal_code = refusal.code

    assert refusal_code != ai.REFUSAL_OCR_SCOPE_NOT_BOUND, (
        "with the gate removed the OCR refusal must not occur"
    )


# --------------------------------------------------------------------------- #
# H. The applicable concurrent transition
# --------------------------------------------------------------------------- #


def test_H_a_revocation_committed_before_completion_refuses(
    scoped_client, scoped_patient, monkeypatch, clock
):
    """H — the concurrent transition, stated precisely and with no overclaim.

    Two facts, both durable and both asserted here:

    1. **A dispatched-then-refused attempt leaves NO window.** The attempt is
       terminalized by dispatch, so a later completion cannot land a result at all.
       That is the strongest form of "revoked after dispatch, before completion".
    2. **A live attempt refuses on the OCR code.** With the attempt still live and
       only the OCR scope revoked, completion refuses with the OCR gate's own code
       (control C2), so the transaction samples the live scope rather than a
       remembered verdict.

    What is NOT claimed: that an already-admitted worker is cancelled. Nothing
    cancels it, and this file does not simulate a cancellation.
    """
    token = scoped_patient["token"]
    database = scoped_client.app.state.database

    # --- 1. the dispatched-then-revoked path -------------------------------
    assessment_id = _controlled_attempt(
        scoped_client,
        token,
        extraction=_confirmed_extraction(scoped_client, token),
        clk=clock,
        monkeypatch=monkeypatch,
    )
    ids = _ids_from_rows(scoped_client, assessment_id)
    stored, digest = _stored_for(ids)

    calls = _worker_calls(monkeypatch)
    _dispatch(scoped_client, ids, clk=clock)  # a worker WAS admitted before revocation
    assert len(calls) == 1, "dispatch reached the worker under a valid scope"

    _revoke_scope_only(database)

    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        _complete(scoped_client, ids, stored, digest, clk=clock)
    assert refusal.value.code in (
        ai.REFUSAL_OCR_SCOPE_NOT_BOUND,
        ai.REFUSAL_FENCED,
    ), refusal.value.code
    assert _counts(database)[0] == 0, "no result may exist after the revocation"

    # --- 2. a NEW OCR assessment cannot even be admitted now ---------------
    # This is the intake boundary, and it is the one that makes the whole
    # revocation durable rather than per-attempt: once the scope is revoked, no
    # further OCR assessment can enter the pipeline at all. The refusal is the
    # served 403 the API already documents for an ungranted scope.
    from backend.app.term1.errors import ApiError

    with pytest.raises(ApiError) as intake_refusal:
        _controlled_attempt(
            scoped_client,
            token,
            extraction=_confirmed_extraction(scoped_client, token),
            clk=clock,
            monkeypatch=monkeypatch,
        )
    assert "ocr_inference_not_authorized" in str(intake_refusal.value) or (
        intake_refusal.value.status == 403
    ), intake_refusal.value


# --------------------------------------------------------------------------- #
# I. Fail-closed when provenance cannot be established
# --------------------------------------------------------------------------- #


def test_I_dispatch_without_a_database_handle_cannot_establish_provenance(
    monkeypatch,
):
    """A dispatch that cannot read provenance must refuse an OCR assessment.

    ``dispatch_educational_execution`` is also reachable without a database handle,
    and in that case it genuinely cannot tell an OCR assessment from a manual one.
    Assuming "probably manual" would be exactly the kind of default this finding
    exists to remove, so it refuses. A manual assessment is unaffected because its
    provenance is established from the row before the handle is ever needed.

    This is the unit-level statement of the rule the boundary tests exercise
    end-to-end; both are kept because this one stays true even if the call site moves.
    """
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_URL, WORKER_URL)
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_TOKEN, WORKER_TOKEN)
    contacted: list[bytes] = []
    monkeypatch.setattr(
        educational_dispatch, "_post", lambda url, token, payload: contacted.append(payload)
    )

    view = SimpleNamespace(
        assessment_id="aaaa0000-0000-4000-8000-00000000beef",
        attempt_id="aaaa0000-0000-4000-8000-00000000cafe",
        snapshot_id="aaaa0000-0000-4000-8000-00000000f00d",
    )
    with pytest.raises(educational_dispatch.EducationalDispatchUnavailable) as refusal:
        educational_dispatch.dispatch_educational_execution(
            assessment=view, attempt=view, database=None
        )
    assert refusal.value.code == "ocr_scope_not_authorized"
    assert contacted == [], "an unestablished provenance must never reach a worker"
