"""D5-D §2 — durable, verified execution provenance.

What these tests prove, and how
-------------------------------
The gap D5-C reported was precise: the D4 execution **builds** a D3 receipt and
the completion **discards** it, so no persisted result could ever carry verified
provenance and every scientific read was withheld. These tests prove the receipt
is now built at execution time, carried through the completion, and persisted in
the SAME transaction — and that tampering with any bound field is refused.

Evidence classes, never conflated:

* ACTUAL-APP — the real migrated schema (via the prepared candidate delta), the
  real ORM models, the real completion transaction, the real triggers.
* SYNTHETIC-FABRIC — fabricated scientific content and a fabricated artifact
  identity. The model does NOT execute in Arena. ``ORIGINAL_MODEL_EXECUTION_IN_ARENA``
  stays NOT_RUN: these tests prove the *mechanism*, not that the original model
  ran here.

The receipt these tests carry is built by the REAL
``d3_execution_binding.build_execution_receipt`` from the REAL executor's envelope
shape, so the chain under test is the production chain. What is fabricated is the
scientific content and the artifact identity, which is exactly the class
boundary Central requires be stated.
"""

from __future__ import annotations

import copy
import json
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
from sqlalchemy import create_engine, text

from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import constants, execution_evidence
from backend.app.term1.models import (
    Assessment,
    AssessmentSnapshot,
)
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction
from term1_ai_worker import integration_candidate as ic
from term1_ai_worker.d3_execution_binding import (
    EXECUTION_RECEIPT_KEYS,
    build_execution_receipt,
    verify_execution_receipt,
)

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)

pytestmark = pytest.mark.skipif(
    not CANDIDATE_DELTA.exists(),
    reason="Requires the reserved actual-integration candidate (rev 20261202_11).",
)

_NO_PROVENANCE = object()

BASE = datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)
NOW = "2026-12-02T12:00:00Z"

ACTIVATION_GRANT_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ACTIVATION_GRANT_SHA = "e" * 64
ACTIVATION_DEPLOYMENT = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


def _git_identity() -> tuple[str, str]:
    import subprocess

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        tree = subprocess.run(
            ["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "!" * 40, "!" * 40
    return commit, tree


_GIT_IDENTITY = _git_identity()
ACTIVATION_COMMIT, ACTIVATION_TREE = _GIT_IDENTITY

FABRICATED_IDENTITY = {
    "bundle_dir_name": "fabricated_synth_bundle_v1",
    "manifest_sha256": "b" * 64,
    "source_sha256": "c" * 64,
    "model_id": "fabricated_synthetic_model",
    "model_version": "0.0.1",
    "protocol_id": "FABRICATED-PROTOCOL-V1",
    "execution_profile": "FABRICATED_PROFILE_V1",
    "sibling_sha256s": {
        "model_joblib_sha256": "a1" * 32,
        "preprocessing_json_sha256": "a2" * 32,
        "calibration_json_sha256": "a3" * 32,
        "shap_background_sha256": "a4" * 32,
        "evaluation_summary_sha256": "a5" * 32,
        "protocol_md_sha256": "a6" * 32,
    },
}


@pytest.fixture(autouse=True)
def _pin_running_revision(monkeypatch):
    """Pin the checkout identity the read boundary compares against."""
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: _GIT_IDENTITY
    )


@pytest.fixture()
def app_db(tmp_path):
    path = tmp_path / "evidence_app.sqlite3"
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


def _apply_delta(path: Path, url: str) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("candidate_20261202_11", CANDIDATE_DELTA)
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


def _activate(path: Path, *, epoch: int = 1) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, "
            "deployment_id=?, revocation_epoch=?, updated_at=? WHERE singleton=1",
            (
                ACTIVATION_GRANT_ID, ACTIVATION_GRANT_SHA,
                ACTIVATION_COMMIT, ACTIVATION_TREE,
                ACTIVATION_DEPLOYMENT, epoch, NOW,
            ),
        )
        db.execute(
            "UPDATE a3_publication_grant SET grant_id=?, grant_sha256=?, "
            "deployment_id=?, reviewed_commit=?, reviewed_tree=?, epoch=? "
            "WHERE singleton=1",
            (
                ACTIVATION_GRANT_ID, ACTIVATION_GRANT_SHA, ACTIVATION_DEPLOYMENT,
                ACTIVATION_COMMIT, ACTIVATION_TREE, epoch,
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
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,1,?,NULL)",
            (
                ACTIVATION_GRANT_ID, ACTIVATION_GRANT_SHA, ACTIVATION_DEPLOYMENT,
                ACTIVATION_COMMIT, ACTIVATION_TREE, NOW,
            ),
        )
        db.commit()
    finally:
        db.close()


def _ids() -> SimpleNamespace:
    return SimpleNamespace(
        doctor_user_id=str(uuid.uuid4()),
        doctor_id=str(uuid.uuid4()),
        patient_user_id=str(uuid.uuid4()),
        patient_id=str(uuid.uuid4()),
        identity_id=str(uuid.uuid4()),
        consent_id=str(uuid.uuid4()),
        assignment_id=str(uuid.uuid4()),
        health_profile_id=str(uuid.uuid4()),
        snapshot_id=str(uuid.uuid4()),
        assessment_id=str(uuid.uuid4()),
    )


def _seed_chain(database, *, clock: Clock, ids: SimpleNamespace, **provenance) -> SimpleNamespace:
    """Seed through the ACCEPTED helper, not a hand-rolled copy.

    D5-D deliberately reuses ``test_term1_actual_application_integration``'s
    proven seeding function rather than restating eight ORM models here: a
    duplicated seeder drifts from the real schema and then proves nothing about
    it. Importing a test module from another test module is the smallest honest
    way to keep one canonical construction of the clinical chain.
    """
    from tests.experiments.test_term1_actual_application_integration import (
        _seed_chain as accepted_seed_chain,
    )

    # ``provenance`` carries the accepted seeder's optional source-kind selection.
    # Passing it through (rather than restating the chain) keeps ONE canonical
    # construction of the clinical chain for every caller.
    return accepted_seed_chain(database, clock=clock, ids=ids, **provenance)


def _fabricated_stored(ids: SimpleNamespace) -> tuple[dict, str]:
    """The ACCEPTED fabricated stored mapping, reused rather than restated.

    A hand-rolled copy would drift from the real 37-key inventory and from the
    shapes the read gate requires (``shap_json`` must be an object, for example).
    Reusing the proven builder keeps one canonical definition.
    """
    from tests.experiments.test_term1_actual_application_integration import (
        _fabricated_stored as accepted_fabricated_stored,
    )

    return accepted_fabricated_stored(ids)


def _envelope_for(ids, *, scope_activation_commit=None):
    """The executor's envelope SHAPE, carrying the fields the receipt binds."""
    ordered = ["age", "sex", "cp", "trestbps", "restecg"]
    inputs = dict(ic.FABRICATED_INPUTS)
    from term1_ai_worker.d3_execution_binding import normalized_inputs_digest

    return {
        "scope": {
            "scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
            "activation_merge_commit_sha": (
                scope_activation_commit or ACTIVATION_COMMIT
            ),
        },
        "bundle": {
            "panel_id": constants.PANEL_ID,
            "panel_contract_sha256": constants.PANEL_CONTRACT_SHA256,
            "ordered_feature_names": ordered,
        },
        "input": {
            "inputs": inputs,
            "normalized_inputs_sha256": normalized_inputs_digest(inputs, ordered),
        },
        "records": [{"scores": {"raw_model_score": 0.4}}],
    }


def _request_for(ids) -> dict:
    return {
        "assessment_id": ids.assessment_id,
        "attempt_id": ids.attempt_id,
        "snapshot_id": ids.snapshot_id,
        "generation": ids.generation,
        "snapshot_sha256": ids.snapshot_sha256,
        "panel_id": constants.PANEL_ID,
        "panel_contract_sha256": constants.PANEL_CONTRACT_SHA256,
        "inputs": dict(ic.FABRICATED_INPUTS),
    }


def _receipt_for(ids, *, envelope=None, request=None):
    env = envelope if envelope is not None else _envelope_for(ids)
    req = request if request is not None else _request_for(ids)
    receipt = build_execution_receipt(
        observation=env, record_index=0, dispatch_request=req
    )
    verify_execution_receipt(
        receipt, observation=env, dispatch_request=req, record_index=0
    )
    return receipt


def _evidence_for(ids, *, stored, digest, receipt=None, **overrides):
    return execution_evidence.build_evidence_row(
        receipt=receipt if receipt is not None else _receipt_for(ids),
        result_id=overrides.get("result_id", "pending"),
        result_sha256=digest,
        assessment_id=ids.assessment_id,
        attempt_id=ids.attempt_id,
        snapshot_id=ids.snapshot_id,
        generation=ids.generation,
        snapshot_sha256=ids.snapshot_sha256,
        execution_id="f" * 64,
        dispatched_request_sha256="d" * 64,
        scope_id="CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        reviewed_commit=ACTIVATION_COMMIT,
        reviewed_tree=ACTIVATION_TREE,
        deployment_id=ACTIVATION_DEPLOYMENT,
        publication_grant_id=ACTIVATION_GRANT_ID,
        publication_grant_sha256=ACTIVATION_GRANT_SHA,
        bundle_dir_name=stored["bundle_dir_name"],
        manifest_sha256=stored["manifest_sha256"],
        source_sha256=stored["source_sha256"],
        model_id=stored["model_id"],
        model_version=stored["model_version"],
        protocol_id=stored["protocol_id"],
        execution_profile=stored["execution_profile"],
        created_at=NOW,
    )


class _Admission:
    """The admission view the D4 provenance ledger reads its pins from."""

    scope_id = "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
    deployment_id = ACTIVATION_DEPLOYMENT
    reviewed_execution_commit_sha = ACTIVATION_COMMIT
    reviewed_execution_tree_sha = ACTIVATION_TREE


def _provenance_for(ids, *, clock=None):
    """Produce the REAL in-process D4 provenance, through the REAL ledger.

    Hand-writing a provenance dict would prove nothing: the seam is only real if
    the object the executing process actually builds satisfies IBEE-R2. This
    drives ``ProvenanceLedger.observe`` — the same call the D4 worker makes after
    an execution — and returns ``as_dict()``, which is exactly what
    ``d4r1_educational_completion`` forwards to the completion.
    """
    from term1_ai_worker.d4r1_execution_provenance import ProvenanceLedger

    executed_request = {
        **_request_for(ids),
        "fence_token": ids.fence_token,
        "worker_id": ids.worker_id,
    }
    ledger = ProvenanceLedger()
    provenance = ledger.observe(
        result=object(),
        projection=object(),
        dispatched_request=executed_request,
        executed_request=executed_request,
        admission=_Admission(),
        artifact_manifest_sha256=FABRICATED_IDENTITY["manifest_sha256"],
    )
    return provenance.as_dict()


def _complete(database, ids, stored, digest, *, receipt=None, clock=None,
              execution_provenance=_NO_PROVENANCE):
    """Complete, passing the execution receipt the transaction will persist."""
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
            authenticated_identity=FABRICATED_IDENTITY,
            execution_receipt=receipt,
            execution_provenance=(
                _provenance_for(ids)
                if execution_provenance is _NO_PROVENANCE
                else execution_provenance
            ),
        )


def _prepare(app_db, database, *, with_evidence_table=True):
    path, url = app_db
    if with_evidence_table:
        _apply_delta(path, url)
        _activate(path)
        _grant_publication(path)
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, digest = _fabricated_stored(ids)
    return ids, stored, digest


def _result_projection(database, result_id: str) -> dict:
    """The PERSISTED result row, projected to the columns evidence binds.

    ``verify_evidence_row`` compares against a stored row, so the test must pass
    the stored row — not the stored MAPPING it was built from. Passing the mapping
    would compare an input against an output and prove nothing.
    """
    from sqlalchemy import text as _text

    row = database.engine.connect().execute(
        _text("SELECT * FROM inference_result WHERE result_id = :rid"),
        {"rid": result_id},
    ).mappings().first()
    assert row is not None
    return dict(row)


def _complete_with_evidence(database, ids, stored, digest):
    """Complete with a REAL receipt built from the executor's envelope shape."""
    receipt = _receipt_for(ids)
    completion = _complete(database, ids, stored, digest, receipt=receipt)
    return completion, receipt


# --------------------------------------------------------------------------- #
# 1. The receipt is real, complete and verifies against the real binder
# --------------------------------------------------------------------------- #


def test_a_receipt_built_from_the_executor_envelope_satisfies_the_d3_inventory(
    app_db, database
):
    """SYNTHETIC-FABRIC content, REAL receipt mechanism.

    The envelope shape is the executor's; the values are fabricated. What this
    proves is that the D3 binder accepts the executor's envelope at all — the
    premise D5-C could not establish without reading the code.
    """
    ids, _stored, _digest = _prepare(app_db, database)
    receipt = _receipt_for(ids)
    assert frozenset(receipt) == EXECUTION_RECEIPT_KEYS
    assert receipt["scope_id"] == "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
    assert receipt["activation_commit_sha"] == ACTIVATION_COMMIT
    assert receipt["assessment_id"] == ids.assessment_id
    assert receipt["snapshot_sha256"] == ids.snapshot_sha256


def test_the_receipt_is_refused_if_the_envelope_changes_after_issue(
    app_db, database
):
    ids, _stored, _digest = _prepare(app_db, database)
    envelope = _envelope_for(ids)
    request = _request_for(ids)
    receipt = _receipt_for(ids, envelope=envelope, request=request)
    tampered = copy.deepcopy(envelope)
    tampered["records"][0]["scores"]["raw_model_score"] += 1e-9
    with pytest.raises(Exception) as excinfo:
        verify_execution_receipt(
            receipt, observation=tampered, dispatch_request=request, record_index=0
        )
    assert "execution_receipt_envelope_mismatch" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# 2. Atomic persistence: result + evidence in ONE transaction
# --------------------------------------------------------------------------- #


def test_the_completion_persists_the_result_and_its_evidence_atomically(
    app_db, database
):
    ids, stored, digest = _prepare(app_db, database)
    completion, _evidence = _complete_with_evidence(database, ids, stored, digest)

    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    assert row is not None, "evidence must be durable after an authorized completion"
    assert row["evidence_sha256"] == execution_evidence.evidence_digest(row)
    assert row["result_sha256"] == digest
    assert row["assessment_id"] == ids.assessment_id
    assert row["attempt_id"] == ids.attempt_id


def test_a_completion_without_evidence_is_refused_when_the_table_exists(
    app_db, database
):
    """The gate Central required: no result may be committed unprovenanced.

    This is the 'a failure to persist required evidence must not leave an
    apparently authorized new result' requirement, tested at the completion
    boundary rather than by reading source.
    """
    ids, stored, digest = _prepare(app_db, database)
    with pytest.raises(ai.ActualIntegrationRefusal) as excinfo:
        _complete(database, ids, stored, digest, receipt=None)
    assert excinfo.value.args[0] == ai.REFUSAL_EVIDENCE_REQUIRED

    # and nothing was written
    count = database.engine.connect().execute(
        text("SELECT COUNT(*) FROM inference_result")
    ).scalar_one()
    assert count == 0


def test_a_receipt_from_another_assessment_is_refused(app_db, database):
    """A receipt issued for a DIFFERENT execution is not evidence for this one."""
    ids, stored, digest = _prepare(app_db, database)
    other = _ids()
    other.attempt_id = "11111111-1111-4111-8111-111111111111"
    other.generation = 1
    other.snapshot_sha256 = "2" * 64
    foreign_receipt = _receipt_for(other)
    with pytest.raises(ai.ActualIntegrationRefusal) as excinfo:
        _complete(database, ids, stored, digest, receipt=foreign_receipt)
    assert excinfo.value.args[0] == ai.REFUSAL_EVIDENCE_REQUIRED
    # and nothing was written
    count = database.engine.connect().execute(
        text("SELECT COUNT(*) FROM inference_result")
    ).scalar_one()
    assert count == 0


def test_a_receipt_for_DIFFERENT_INPUTS_is_refused(app_db, database):
    """The input binding is re-derived from the PERSISTED snapshot, not trusted.

    A receipt whose ``normalized_inputs_sha256`` describes other inputs is refused
    even though its shape is perfect, because the completion recomputes that
    digest from the snapshot the assessment actually recorded.
    """
    ids, stored, digest = _prepare(app_db, database)
    receipt = _receipt_for(ids)
    receipt["normalized_inputs_sha256"] = "0" * 64  # describes different inputs
    with pytest.raises(ai.ActualIntegrationRefusal) as excinfo:
        _complete(database, ids, stored, digest, receipt=receipt)
    assert excinfo.value.args[0] == ai.REFUSAL_EVIDENCE_REQUIRED
    count = database.engine.connect().execute(
        text("SELECT COUNT(*) FROM inference_result")
    ).scalar_one()
    assert count == 0


# --------------------------------------------------------------------------- #
# 3. Immutability and restart durability
# --------------------------------------------------------------------------- #


def test_a_persisted_evidence_row_cannot_be_updated_or_deleted(app_db, database):
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)

    connection = database.engine.connect()
    try:
        with pytest.raises(Exception) as update_error:
            connection.execute(
                text("UPDATE a3_execution_evidence SET envelope_sha256 = :v"),
                {"v": "0" * 64},
            )
        assert "execution_evidence_is_immutable" in str(update_error.value)
        connection.rollback()

        with pytest.raises(Exception) as delete_error:
            connection.execute(text("DELETE FROM a3_execution_evidence"))
        assert "execution_evidence_is_immutable" in str(delete_error.value)
        connection.rollback()
    finally:
        connection.close()

    # still exactly the row the completion wrote
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    assert row is not None


def test_evidence_for_a_nonexistent_result_is_refused(app_db, database):
    """An orphan evidence row would describe an execution with no result."""
    _prepare(app_db, database)
    connection = database.engine.connect()
    try:
        with pytest.raises(Exception) as excinfo:
            connection.execute(
                text(
                    "INSERT INTO a3_execution_evidence (result_id) "
                    "VALUES ('no-such-result')"
                )
            )
        assert "execution_evidence_requires_result" in str(excinfo.value)
    finally:
        connection.rollback()
        connection.close()


def test_evidence_survives_a_fresh_connection_after_restart(app_db, database):
    """APPLICATION-RESTART: the evidence is on disk, not in process memory."""
    ids, stored, digest = _prepare(app_db, database)
    completion, _evidence = _complete_with_evidence(database, ids, stored, digest)

    # a genuinely new engine and session — nothing carried over from the write
    reopened = Database(f"sqlite:///{app_db[0].as_posix()}")
    row = execution_evidence.persisted_evidence(
        reopened, result_id=completion["result_id"]
    )
    assert row is not None
    assert row["evidence_sha256"] == execution_evidence.evidence_digest(row)
    assert row["receipt_sha256"] == execution_evidence._sha256(
        json.loads(row["receipt_json"])
    )


# --------------------------------------------------------------------------- #
# 4. Read-time re-verification against the persisted rows
# --------------------------------------------------------------------------- #


def test_verify_evidence_row_accepts_the_row_the_completion_wrote(
    app_db, database
):
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    receipt = execution_evidence.verify_evidence_row(
        row,
        result=_result_projection(database, completion["result_id"]),
        assessment={
            "assessment_id": ids.assessment_id,
            "snapshot_id": ids.snapshot_id,
            "status": constants.ASSESSMENT_PENDING_REVIEW,
            "current_result_id": completion["result_id"],
        },
        activation={
            "grant_id": ACTIVATION_GRANT_ID,
            "grant_sha256": ACTIVATION_GRANT_SHA,
            "reviewed_commit": ACTIVATION_COMMIT,
            "reviewed_tree": ACTIVATION_TREE,
            "deployment_id": ACTIVATION_DEPLOYMENT,
        },
    )
    assert receipt["assessment_id"] == ids.assessment_id


@pytest.mark.parametrize(
    "column, value, expected",
    [
        ("envelope_sha256", "0" * 64, "evidence_digest_mismatch"),
        ("receipt_sha256", "0" * 64, "evidence_digest_mismatch"),
        ("scope_id", "SOMETHING-ELSE", "evidence_digest_mismatch"),
        ("reviewed_commit", "9" * 40, "evidence_digest_mismatch"),
        ("result_sha256", "8" * 64, "evidence_digest_mismatch"),
    ],
)
def test_any_tampered_binding_field_breaks_the_evidence_digest(
    app_db, database, column, value, expected
):
    """Even a field with its own specific check breaks the covering digest.

    This is deliberate defence in depth: the digest fails first, so a tamperer
    must forge the digest too — and then the specific re-verifications catch the
    forged row against the persisted result.
    """
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    tampered = dict(row)
    tampered[column] = value
    with pytest.raises(execution_evidence.EvidenceRefused) as excinfo:
        execution_evidence.verify_evidence_row(
            tampered,
            result=_result_projection(database, completion["result_id"]),
            assessment={
                "assessment_id": ids.assessment_id,
                "snapshot_id": ids.snapshot_id,
                "status": constants.ASSESSMENT_PENDING_REVIEW,
                "current_result_id": completion["result_id"],
            },
            activation={
                "grant_id": ACTIVATION_GRANT_ID,
                "grant_sha256": ACTIVATION_GRANT_SHA,
                "reviewed_commit": ACTIVATION_COMMIT,
                "reviewed_tree": ACTIVATION_TREE,
                "deployment_id": ACTIVATION_DEPLOYMENT,
            },
        )
    assert excinfo.value.code == expected


def test_a_receipt_bound_to_another_assessment_is_refused(app_db, database):
    """Cross-assessment replay: the receipt echo must match the BOUND rows."""
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    with pytest.raises(execution_evidence.EvidenceRefused) as excinfo:
        execution_evidence.verify_evidence_row(
            row,
            result=_result_projection(database, completion["result_id"]),
            assessment={
                "assessment_id": str(uuid.uuid4()),  # a different assessment
                "snapshot_id": ids.snapshot_id,
                "status": constants.ASSESSMENT_PENDING_REVIEW,
                "current_result_id": completion["result_id"],
            },
            activation={
                "grant_id": ACTIVATION_GRANT_ID,
                "grant_sha256": ACTIVATION_GRANT_SHA,
                "reviewed_commit": ACTIVATION_COMMIT,
                "reviewed_tree": ACTIVATION_TREE,
                "deployment_id": ACTIVATION_DEPLOYMENT,
            },
        )
    assert excinfo.value.code == "evidence_assessment_mismatch"


def test_a_receipt_bound_to_another_revision_is_refused(app_db, database):
    """The activation pins must still be the ones the execution ran under."""
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    with pytest.raises(execution_evidence.EvidenceRefused) as excinfo:
        execution_evidence.verify_evidence_row(
            row,
            result=_result_projection(database, completion["result_id"]),
            assessment={
                "assessment_id": ids.assessment_id,
                "snapshot_id": ids.snapshot_id,
                "status": constants.ASSESSMENT_PENDING_REVIEW,
                "current_result_id": completion["result_id"],
            },
            activation={
                "grant_id": ACTIVATION_GRANT_ID,
                "grant_sha256": ACTIVATION_GRANT_SHA,
                "reviewed_commit": "9" * 40,  # a NEW running revision
                "reviewed_tree": ACTIVATION_TREE,
                "deployment_id": ACTIVATION_DEPLOYMENT,
            },
        )
    assert excinfo.value.code == "evidence_reviewed_commit_mismatch"


# --------------------------------------------------------------------------- #
# 5. Absence is honest, and never reconstructed
# --------------------------------------------------------------------------- #


def test_a_result_without_evidence_reads_as_no_evidence(app_db, database):
    """A D5-C-era result (no evidence row) must not acquire one.

    The table exists but this result predates the mechanism. The honest answer is
    ``None`` — never a reconstructed receipt.
    """
    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)
    row = execution_evidence.persisted_evidence(database, result_id=str(uuid.uuid4()))
    assert row is None
    # and the real one is still intact
    assert (
        execution_evidence.persisted_evidence(
            database, result_id=completion["result_id"]
        )
        is not None
    )


def test_evidence_is_absent_on_a_database_without_the_prepared_table(
    app_db, database
):
    """Every ordinary SAFE_SCOPE database: no table, no evidence, no assertion."""
    _path, _url = app_db
    ids = _ids()
    _seed_chain(database, clock=_fixed_clock(), ids=ids)
    stored, _digest = _fabricated_stored(ids)
    assert execution_evidence.persisted_evidence(
        database, result_id=stored["assessment_id"]
    ) is None


# --------------------------------------------------------------------------- #
# 6. Rollback: nothing partial survives a refusal
# --------------------------------------------------------------------------- #


def test_a_refused_completion_leaves_no_evidence_row_behind(app_db, database):
    ids, stored, digest = _prepare(app_db, database)
    # The positive path first, to prove the table can hold a row.
    _complete_with_evidence(database, ids, stored, digest)
    before = database.engine.connect().execute(
        text("SELECT COUNT(*) FROM a3_execution_evidence")
    ).scalar_one()
    assert before == 1

    # Now a second completion on the SAME attempt must refuse (exactly-once) and
    # must not add a second evidence row.
    with pytest.raises(ai.ActualIntegrationRefusal):
        _complete(database, ids, stored, digest, receipt=_receipt_for(ids))
    after = database.engine.connect().execute(
        text("SELECT COUNT(*) FROM a3_execution_evidence")
    ).scalar_one()
    assert after == 1


def test_duplicate_evidence_for_one_attempt_is_impossible(app_db, database):
    ids, stored, digest = _prepare(app_db, database)
    _complete_with_evidence(database, ids, stored, digest)
    # the unique constraint on attempt_id backs the exactly-once rule at the
    # storage layer, not only in Python
    with pytest.raises(Exception) as excinfo, write_transaction(database) as session:
        session.execute(
            text(
                "INSERT INTO a3_execution_evidence (result_id) SELECT result_id "
                "FROM inference_result LIMIT 1"
            )
        )
    # the PRIMARY KEY on result_id refuses a second evidence row for the result,
    # and ux_execution_evidence_attempt backs the same rule per attempt
    assert "UNIQUE" in str(excinfo.value).upper() or "IntegrityError" in type(
        excinfo.value
    ).__name__


# --------------------------------------------------------------------------- #
# 7. The READ path mints the descriptor from durable evidence only
# --------------------------------------------------------------------------- #


def test_durable_evidence_verifies_even_for_a_fabricated_artifact_identity(
    app_db, database
):
    """The MECHANISM verifies; genuine CLASSIFICATION still refuses.

    This is the exact evidence-class boundary Central required be preserved, and
    it is worth stating precisely because it is easy to get wrong in both
    directions:

    * The durable evidence row VERIFIES against the persisted result here. The
      receipt was built by the real D3 binder from the executor's envelope and
      stored in the completing transaction, so the *mechanism* is genuine.
    * IBEE still refuses ``GENUINE_EDUCATIONAL_INFERENCE``, because
      ``trusted_educational_provenance`` hard-pins the real D-047 model identity
      (``model_id == "cai_real_da-a2_da_a2_resting_v1"``,
      ``bundle_dir_name == "cai_real_cleveland_d047_20261027T070610Z_deffa577"``)
      and this fixture carries a FABRICATED identity.

    So a fabricated artifact can never be relabelled as genuine science, no matter
    how complete its provenance chain is. That is the correct outcome, and it means
    genuine classification is reachable ONLY from an owner-local execution with the
    real signed bundle — which Arena cannot perform.
    """
    from backend.app.term1 import explanation_adapter

    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)

    with read_transaction(database) as session:
        result_row = _result_projection(database, completion["result_id"])
        # the mechanism verifies against the persisted rows
        receipt = execution_evidence.verify_evidence_row(
            execution_evidence.persisted_evidence(
                database, result_id=completion["result_id"]
            ),
            result=result_row,
            assessment={
                "assessment_id": ids.assessment_id,
                "snapshot_id": ids.snapshot_id,
                "status": constants.ASSESSMENT_PENDING_REVIEW,
                "current_result_id": completion["result_id"],
            },
            activation={
                "grant_id": ACTIVATION_GRANT_ID,
                "grant_sha256": ACTIVATION_GRANT_SHA,
                "reviewed_commit": ACTIVATION_COMMIT,
                "reviewed_tree": ACTIVATION_TREE,
                "deployment_id": ACTIVATION_DEPLOYMENT,
            },
        )
        assert receipt["assessment_id"] == ids.assessment_id

        assessment = session.get(Assessment, ids.assessment_id)
        snapshot = session.get(AssessmentSnapshot, ids.snapshot_id)
        view = ai.result_view(session, assessment=assessment)
        assert view is not None, "the authorized scientific read must be servable"
        # ...but the descriptor is refused, because the ARTIFACT is fabricated
        descriptor = explanation_adapter.evidence_provenance(
            session=session,
            assessment=assessment,
            snapshot=snapshot,
            result=view,
        )
    assert descriptor is None, (
        "a fabricated artifact identity must never be classified as genuine, "
        "however complete its durable provenance chain"
    )


def test_the_read_path_issues_nothing_when_the_evidence_row_is_absent(
    app_db, database
):
    """Absence stays honest: no row, no descriptor, presentation withheld."""
    from backend.app.term1 import explanation_adapter

    ids, stored, digest = _prepare(app_db, database)
    _completion, _ = _complete_with_evidence(database, ids, stored, digest)
    # remove the evidence through the migration's own downgrade path is not
    # permitted (immutability); instead prove absence on a SECOND, uncompleted
    # assessment's result id.
    with read_transaction(database) as session:
        assessment = session.get(Assessment, ids.assessment_id)
        snapshot = session.get(AssessmentSnapshot, ids.snapshot_id)
        result = ai.result_view(session, assessment=assessment)
        assert result is not None
        absent = dict(result)
        absent["result_id"] = str(uuid.uuid4())  # a result with no evidence
        descriptor = explanation_adapter.evidence_provenance(
            session=session,
            assessment=assessment,
            snapshot=snapshot,
            result=absent,
        )
    assert descriptor is None


def test_a_tampered_evidence_row_yields_no_descriptor(app_db, database):
    """A row that exists but does not verify is not evidence."""

    ids, stored, digest = _prepare(app_db, database)
    completion, _ = _complete_with_evidence(database, ids, stored, digest)

    # Simulate a hostile row by feeding the verifier a row whose receipt has been
    # re-pointed. The immutability triggers prevent this in the database, so this
    # exercises the defence-in-depth that survives even if they were dropped.
    row = execution_evidence.persisted_evidence(
        database, result_id=completion["result_id"]
    )
    tampered = dict(row)
    receipt = json.loads(tampered["receipt_json"])
    receipt["assessment_id"] = str(uuid.uuid4())
    tampered["receipt_json"] = json.dumps(
        receipt, sort_keys=True, separators=(",", ":"),
    )
    with pytest.raises(execution_evidence.EvidenceRefused):
        execution_evidence.verify_evidence_row(
            tampered,
            result=_result_projection(database, completion["result_id"]),
            assessment={
                "assessment_id": ids.assessment_id,
                "snapshot_id": ids.snapshot_id,
                "status": constants.ASSESSMENT_PENDING_REVIEW,
                "current_result_id": completion["result_id"],
            },
            activation={
                "grant_id": ACTIVATION_GRANT_ID,
                "grant_sha256": ACTIVATION_GRANT_SHA,
                "reviewed_commit": ACTIVATION_COMMIT,
                "reviewed_tree": ACTIVATION_TREE,
                "deployment_id": ACTIVATION_DEPLOYMENT,
            },
        )
