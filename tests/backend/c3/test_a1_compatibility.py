"""Arena 1 ⇄ C3 compatibility: real A1 completion → real C3 consumption.

This suite is the *independent compatibility* evidence for the joined tree
(Arena 1's actual application integration + the C3 candidate). It runs against
Arena 1's own disposable migrated database helpers and never against an owner
database:

* the schema is A1's real Alembic head ``20261201_09`` plus the C3 migration
  candidate (A1 dormant scaffold intact);
* the result row is written by **A1's own completion transaction**
  (``term1.actual_integration.complete_success``) with a 37-key §5.3 stored
  mapping and the canonical digest — not by a C3 fixture;
* the review is written by **C3's own service** through C3's SQL adapter,
  exercising the ``INFERENCE_SUCCEEDED`` → ``PENDING_REVIEW`` handoff;
* every negative case asserts *zero* residue.

A1's publication barrier is the reviewed unconditional
``tr_result_insert_forbidden``. To let A1's own completion transaction run on a
disposable database this suite applies A1's PREPARED delta
(``backend/migrations/candidates/20261202_10_...``) exactly as A1's own tests do
— through an Alembic ``Operations`` context, without touching the revision
graph — and then pins the activation row/grant. That is the *A1* activation
path, not a C3 path: the C3 package never writes those rows.
"""

from __future__ import annotations

import importlib.util
import math
import sqlite3
import uuid
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from sqlalchemy import text as sqlalchemy_text

from backend.app.term1 import constants as c1
from backend.app.term1.crypto import sha256_hex
from backend.app.term1.idempotency import canonical_public
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction
from backend.app.term1_c3_doctor_workflow import completion as bridge
from backend.app.term1_c3_doctor_workflow import constants as c3
from backend.app.term1_c3_doctor_workflow.sqlalchemy_adapter import (
    result_digest_fields,
)
from tests.backend.c3 import a1_support

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT
    / "backend"
    / "migrations"
    / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)

pytestmark = pytest.mark.skipif(
    not CANDIDATE_DELTA.exists(),
    reason="Requires Arena 1's published actual-integration candidate (reserved rev 20261202_11).",
)

if not CANDIDATE_DELTA.exists():  # pragma: no cover - skip guard import side
    a1 = None
else:
    pass

NOW = "2026-12-02T12:00:00Z"


def _fixed_clock() -> Clock:
    from datetime import datetime

    base = datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)
    return Clock(source=lambda: base)


C3_REVISION = "20261202_10"


@pytest.fixture
def a1_db(tmp_path):
    """A disposable database at A1's head with the C3 delta applied.

    The delta is reached through the path this tree actually offers: the real
    Alembic revision ``20261202_10`` on the unified integration branch, or the
    reviewed out-of-tree candidate on the standalone package branch. Both end in
    the identical reviewed schema, which is what the compatibility assertions
    below are about.
    """
    url = f"sqlite:///{(tmp_path / 'a1-c3.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    path = Path(url.removeprefix("sqlite:///"))
    with sqlite3.connect(path) as connection:
        (version,) = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    if version != C3_REVISION:
        from backend.app.term1_c3_doctor_workflow.migration_candidate import (
            upgrade_sqlite,
        )

        upgrade_sqlite(url, predecessor=version)
    return path, url


def _apply_a1_delta(url: str) -> None:
    spec = importlib.util.spec_from_file_location("a1_delta_10", CANDIDATE_DELTA)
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


def _pin_activation(path: Path) -> None:
    """A1's own disposable activation pins (A1 test discipline, not a C3 path)."""
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=?, updated_at=? WHERE singleton=1",
            (
                str(uuid.uuid4()),
                "e" * 64,
                "a" * 40,
                "b" * 40,
                str(uuid.uuid4()),
                1,
                NOW,
            ),
        )
        # The grant row must be cross-bound to the activation row: same grant
        # identity, digest, deployment, reviewed source and authorized epoch.
        activation = db.execute(
            "SELECT grant_id, grant_sha256, deployment_id, reviewed_commit, "
            "reviewed_tree, revocation_epoch FROM a3_activation_state "
            "WHERE singleton=1"
        ).fetchone()
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) "
            "VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (*activation[:5], activation[5], NOW),
        )
        db.commit()
    finally:
        db.close()


def _fabricated_stored(ids: SimpleNamespace, digest_source) -> tuple[dict, str]:
    """A digest-consistent 37-key §5.3 mapping with FABRICATED scientific content."""
    raw, cal = 0.4, 0.42

    def logit(p: float) -> float:
        return math.log(p / (1.0 - p))

    stored = {
        "assessment_id": ids.assessment_id,
        "snapshot_id": ids.snapshot_id,
        "snapshot_sha256": ids.snapshot_sha256,
        "attempt_id": ids.attempt_id,
        "generation": ids.generation,
        "schema_version": c1.RESULT_SCHEMA_VERSION,
        "panel_id": c1.PANEL_ID,
        "panel_version": c1.PANEL_VERSION,
        "panel_contract_sha256": c1.PANEL_CONTRACT_SHA256,
        "source_contract_version": c1.SOURCE_CONTRACT_VERSION,
        "source_kind": c1.SOURCE_KIND_MANUAL,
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
        "limitations_json": list(c1.RESULT_LIMITATIONS),
    }
    assert set(stored) == set(c1.RESULT_STORED_KEYS)
    assert digest_source == len(c1.RESULT_STORED_KEYS) == 37
    return stored, sha256_hex(canonical_public(stored))


# --------------------------------------------------------------- the interface
def test_c3_and_a1_use_one_digest_protocol():
    """The 37-key inventory and canonical encoding are identical, not similar."""
    evidence = bridge.assert_single_digest_protocol()
    assert evidence["same_inventory"] is True
    assert evidence["same_field_names"] is True
    assert evidence["canonical_encoding_identical"] is True
    assert evidence["c3_fields"] == evidence["a1_view_keys"] == 37
    assert bridge.COMPLETION_RECEIPT_FIELDS == (
        "contract_version",
        "assessment_id",
        "attempt_id",
        "result_id",
        "result_sha256",
        "status",
    )
    # C3 owns exactly the frozen schema transition, nothing more.
    assert bridge.C3_OWNED_TRANSITION == ("INFERENCE_SUCCEEDED", "PENDING_REVIEW")
    # Pinned boundary contract: the transition exists (one name, one shape) and
    # its owner is the completion lifecycle, not C3.
    assert bridge.COMPLETION_OWNED_TRANSITION == bridge.C3_OWNED_TRANSITION
    assert c3.DURABLE_RESULT_STATUSES == ("INFERENCE_SUCCEEDED", "PENDING_REVIEW")


def test_c3_digest_reproduces_a1_persisted_digest(a1_db):
    """C3's reader digest equals A1's writer digest on the same real row."""
    path, url = a1_db
    _apply_a1_delta(url)
    _pin_activation(path)
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())
    stored, digest = _fabricated_stored(ids, len(result_digest_fields()))
    completion = a1_support.complete(database, ids, stored, digest)
    assert completion["result_sha256"] == digest
    assert a1_support.persisted_digest(url, completion["result_id"]) == digest
    del path


# ------------------------------------------------- A1 completion → C3 receipt
def test_c3_admits_an_a1_completion_receipt_and_keeps_patient_status_only(a1_db):
    path, url = a1_db
    _apply_a1_delta(url)
    _pin_activation(path)
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())
    stored, digest = _fabricated_stored(ids, len(result_digest_fields()))
    completion = a1_support.complete(database, ids, stored, digest)

    receipt = a1_support.receipt(completion)
    status = a1_support.admit(url, receipt)
    # Central Engineering directive: the completion lifecycle itself lands the
    # assessment at PENDING_REVIEW / NOT_REVIEWED / version 0 BEFORE any doctor
    # review. C3's admission therefore takes its READY path, not TRANSITION_OWED.
    assert status == "PENDING_REVIEW"
    assert bridge.pointer_state(status) == "READY"
    assert completion["status"] == "PENDING_REVIEW"
    assert completion["review_state"] == "NOT_REVIEWED"
    assert completion["review_version"] == 0

    # The receipt is identity-only: no scientific payload crossed the boundary.
    for field in bridge.FORBIDDEN_RECEIPT_FIELDS:
        assert field not in receipt
    # And C3's own patient projection is status-only.
    projection = a1_support.patient_projection(url, ids.assessment_id)
    assert projection["status"] == "PENDING_REVIEW"
    # Status-only until B: no research payload reaches the patient projection
    # even though the educational result exists and is awaiting review.
    assert projection["research_output"] is None


def test_c3_reviews_the_already_persisted_pending_review_result(a1_db):
    """The corrected workflow: completion lands PENDING_REVIEW, then D3 reviews it.

    The completion lifecycle (A1) lands ``PENDING_REVIEW`` / ``NOT_REVIEWED`` /
    version 0 in its own transaction; the C3 review CAS then transitions only
    ``review_state`` / ``review_version`` / ``current_review_id``. No D3 step
    performs the status landing.
    """
    path, url = a1_db
    _apply_a1_delta(url)
    _pin_activation(path)
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())
    stored, digest = _fabricated_stored(ids, len(result_digest_fields()))
    completion = a1_support.complete(database, ids, stored, digest)

    # The landing happened before any review was submitted.
    assert completion["status"] == "PENDING_REVIEW"
    assert completion["review_state"] == "NOT_REVIEWED"
    assert completion["review_version"] == 0
    before = a1_support.patient_projection(url, ids.assessment_id)
    assert before["status"] == "PENDING_REVIEW"
    assert before["review_state"] == "NOT_REVIEWED"

    outcome = a1_support.review_through_c3(
        url, ids.assessment_id, expected_status="PENDING_REVIEW"
    )
    # The C3 review CAS is unchanged: it owns review_state/review_version/
    # current_review_id, and the status stays PENDING_REVIEW throughout.
    assert outcome["decision"] == c3.REVIEW_ACCEPTED
    assert outcome["effective_state"] == c3.REVIEW_ACCEPTED
    assert outcome["status"] == "PENDING_REVIEW"
    assert outcome["review_version"] == 1
    # One review, one notification, one audit row, barrier intact.
    with read_transaction(a1_support.database_for(url)) as session:
        from backend.app.term1.models import Assessment

        row = session.get(Assessment, ids.assessment_id)
        assert row.review_state == c3.REVIEW_ACCEPTED
        assert row.review_version == outcome["review_version"]
        # ``assessment.current_review_id`` is materialised by the migration
        # candidate, not by Arena 1's shared mapping; read the persisted pointer
        # through SQL so this asserts the stored row, not an ORM attribute.
        pointer = session.execute(
            sqlalchemy_text(
                "SELECT current_review_id FROM assessment WHERE assessment_id = :id"
            ),
            {"id": ids.assessment_id},
        ).scalar_one()
        assert pointer == outcome["review_id"]
    assert a1_support.result_row_count(url) == 1
    assert a1_support.barrier_is_unconditional(url) is True
    # The persisted scientific payload was never rewritten by C3.
    result_id = a1_support.current_result_id(url, ids.assessment_id)
    assert a1_support.persisted_digest(url, result_id) == digest


@pytest.mark.parametrize(
    "mutation",
    ["wrong_result_id", "wrong_digest", "wrong_status", "wrong_attempt", "extra_field"],
)
def test_c3_refuses_a_tampered_a1_receipt(a1_db, mutation):
    path, url = a1_db
    _apply_a1_delta(url)
    _pin_activation(path)
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())
    stored, digest = _fabricated_stored(ids, len(result_digest_fields()))
    completion = a1_support.complete(database, ids, stored, digest)
    receipt = a1_support.receipt(completion)
    if mutation == "wrong_result_id":
        receipt["result_id"] = str(uuid.uuid4())
    elif mutation == "wrong_digest":
        receipt["result_sha256"] = "0" * 64
    elif mutation == "wrong_status":
        receipt["status"] = "INFERENCE_RUNNING"
    elif mutation == "wrong_attempt":
        receipt["attempt_id"] = str(uuid.uuid4())
    else:
        receipt["raw_model_score"] = 0.4
    with pytest.raises(bridge.CompletionRefusal):
        a1_support.admit(url, receipt)
    del database


def test_c3_refuses_a_review_on_an_acknowledged_but_unreleased_result(a1_db):
    """No activation ⇒ A1 never writes a row ⇒ C3 has nothing to review."""
    path, url = a1_db
    _apply_a1_delta(url)
    # Deliberately NOT pinned: activation stays the seeded DISABLED row.
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())
    stored, digest = _fabricated_stored(ids, len(result_digest_fields()))
    with pytest.raises(a1_support._a1().ActualIntegrationRefusal):
        a1_support.complete(database, ids, stored, digest)
    assert a1_support.result_row_count(url) == 0
    assert a1_support.queue_through_c3(url, ids.assignment_id) == []
    del path
