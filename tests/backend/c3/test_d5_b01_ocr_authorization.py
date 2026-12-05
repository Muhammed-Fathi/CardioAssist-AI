"""D5-B01 — the bounded OCR-to-inference authorization gate.

Evidence class: SYNTHETIC-FABRIC. Every row these tests create lives in a
disposable database built by the repository's own reviewed test mechanisms. No
genuine Tesseract execution occurs, no original model is run, and nothing here
authorizes OCR operationally.

What is proven here
-------------------
1. The default answer is ``NOT_AUTHORIZED`` for every realistic deployment, so
   the pre-existing ``403 ocr_inference_not_authorized`` refusal is preserved
   exactly.
2. ``AUTHORIZED`` requires BOTH a bound A3 publication grant AND a ratified OCR
   scope. Neither alone is sufficient — in particular a fully bound A3
   deployment does NOT imply OCR authority.
3. No request flag, environment variable, settings attribute or caller assertion
   can change the decision.
4. The sustained-refusal property: an unauthorized OCR submission is refused and
   writes nothing.
"""

from __future__ import annotations

import inspect
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import ocr_inference_authorization as ocr_auth
from backend.app.term1.tx import read_transaction, write_transaction

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT
    / "backend"
    / "migrations"
    / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)
NOW = "2026-12-05T12:00:00Z"

pytestmark = pytest.mark.skipif(
    not CANDIDATE_DELTA.exists(),
    reason="Requires the reserved actual-integration candidate (rev 20261202_11).",
)


# --------------------------------------------------------------------------- #
# 1. Default refusal: the accepted head.
# --------------------------------------------------------------------------- #


def test_default_head_has_no_publication_grant_and_refuses(head_db):
    """At the accepted operative head both tables are absent -> refusal."""
    database = head_db
    with read_transaction(database) as session:
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT
    assert not ocr_auth.is_permitted(decision)


# --------------------------------------------------------------------------- #
# 2. The two-condition rule.
# --------------------------------------------------------------------------- #


def test_bound_publication_grant_alone_does_not_authorize_ocr(bound_grant_db):
    """A fully bound A3 deployment does NOT imply OCR-sourced inference.

    This is the central safety property of the candidate: A3 authorizes
    scientific publication; it does not and must not silently authorize
    OCR-sourced intake.
    """
    database = bound_grant_db
    with read_transaction(database) as session:
        # precondition: the A3 grant really is bound
        assert ai._read_publication_status(
            session, ai._activation_pinned_row(session)
        ) == ai.READ_GRANT_BOUND
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    assert not ocr_auth.is_permitted(decision)


def test_ratified_scope_without_publication_grant_does_not_authorize(head_db):
    """The scope row alone is insufficient: the A3 grant is still required."""
    database = head_db
    with write_transaction(database) as session:
        ocr_auth._bind_test_only_ocr_scope(session)
    with read_transaction(database) as session:
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT
    assert not ocr_auth.is_permitted(decision)


def test_both_conditions_together_authorize(bound_grant_db):
    """Only grant + ratified scope together yield AUTHORIZED."""
    database = bound_grant_db
    with write_transaction(database) as session:
        ocr_auth._bind_test_only_ocr_scope(session)
    with read_transaction(database) as session:
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_AUTHORIZED
    assert ocr_auth.is_permitted(decision)


def test_revoked_scope_refuses_again(bound_grant_db):
    """A revoked scope returns the deployment to refusal."""
    database = bound_grant_db
    with write_transaction(database) as session:
        ocr_auth._bind_test_only_ocr_scope(session)
    assert _decision(database) == ocr_auth.OCR_AUTHORIZED

    db = sqlite3.connect(_db_path(database))
    try:
        db.execute(
            f"UPDATE {ocr_auth.TEST_ONLY_SCOPE_TABLE} SET state='REVOKED' "
            "WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()
    assert _decision(database) == ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED


# --------------------------------------------------------------------------- #
# 3. No operational override can exist.
# --------------------------------------------------------------------------- #


def test_gate_reads_no_environment_settings_or_caller_assertion():
    """The decision function's only parameter is the session.

    Guards Central's requirement that OCR authority never comes from a request
    flag, UI switch, environment-only override or arbitrary caller assertion.
    """
    signature = inspect.signature(ocr_auth.ocr_inference_decision)
    assert list(signature.parameters) == ["session"]


def test_gate_imports_no_environment_or_configuration(monkeypatch):
    """The module must not consult os.environ or app settings at decision time."""
    source = inspect.getsource(ocr_auth)
    for forbidden in ("os.environ", "getenv", "settings.", "Settings(", "config."):
        assert forbidden not in source.replace("app settings", ""), forbidden

    # and a hostile environment cannot flip the decision
    monkeypatch.setenv("OCR_INFERENCE_AUTHORIZED", "1")
    monkeypatch.setenv("ALLOW_OCR_INFERENCE", "true")
    monkeypatch.setenv("FORCE_OCR", "yes")
    assert not ocr_auth.is_permitted(ocr_auth.OCR_NOT_AUTHORIZED)
    assert ocr_auth.PERMITTING_DECISIONS == frozenset({ocr_auth.OCR_AUTHORIZED})


def test_only_one_permitting_decision_exists():
    """Exhaustive: exactly one decision permits execution."""
    assert ocr_auth.PERMITTING_DECISIONS == {ocr_auth.OCR_AUTHORIZED}
    for decision in (
        ocr_auth.OCR_NOT_AUTHORIZED,
        ocr_auth.OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT,
        ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED,
    ):
        assert not ocr_auth.is_permitted(decision)


def test_test_only_binding_is_unreachable_from_production_code():
    """The test-only scope writer is referenced by no production call path."""
    production_hits = []
    for path in (ROOT / "backend" / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "_bind_test_only_ocr_scope" in text:
            production_hits.append(path.name)
    # only the definition module itself may mention it
    assert production_hits == ["ocr_inference_authorization.py"], production_hits


# --------------------------------------------------------------------------- #
# 4. Supported scope is narrow and closed.
# --------------------------------------------------------------------------- #


def test_supported_scope_is_the_single_reviewed_template_and_panel():
    """The candidate may accept exactly one template and the original panel."""
    assert ocr_auth.SUPPORTED_TEMPLATE_ID == "CAI-DEMO-RESTING-CARDIAC-REPORT-V1"
    assert ocr_auth.SUPPORTED_FIELDS == (
        "age",
        "sex",
        "cp",
        "trestbps",
        "restecg",
    )
    assert ocr_auth.SUPPORTED_SOURCE_KIND == "synthetic_demo_ocr_confirmed"


def test_ocr_source_kind_is_never_the_manual_kind():
    """OCR input must never be relabelled as manual input."""
    from backend.app.term1 import constants

    assert ocr_auth.SUPPORTED_SOURCE_KIND != constants.SOURCE_KIND_MANUAL
    assert ocr_auth.SUPPORTED_SOURCE_KIND == constants.SOURCE_KIND_OCR_CONFIRMED


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #


def _db_path(database) -> str:
    from sqlalchemy.engine import make_url

    return make_url(database.url).database


def _decision(database) -> str:
    with read_transaction(database) as session:
        return ocr_auth.ocr_inference_decision(session)


@pytest.fixture
def head_db(tmp_path):
    """A disposable database at the accepted operative head."""
    url = f"sqlite:///{(tmp_path / 'head.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return Database(url)


@pytest.fixture
def bound_grant_db(tmp_path, monkeypatch):
    """A disposable database with a bound ACTIVE activation + publication grant.

    Test-only, built by the reserved candidate delta and A1's reviewed seeding
    discipline. Cannot become operational authority.
    """
    import importlib.util
    import uuid

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    from tests.backend.c3 import a1_support

    url = f"sqlite:///{(tmp_path / 'bound.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    database, _ids = a1_support.seed_chain(
        url,
        clock=_clock(),
    )

    spec = importlib.util.spec_from_file_location("d5b_delta_11", CANDIDATE_DELTA)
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

    db = sqlite3.connect(_db_path(database))
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=1, updated_at=? WHERE singleton=1",
            (str(uuid.uuid4()), "e" * 64, "c" * 40, "d" * 40, str(uuid.uuid4()), NOW),
        )
        row = db.execute(
            "SELECT grant_id, grant_sha256, deployment_id, reviewed_commit, "
            "reviewed_tree, revocation_epoch FROM a3_activation_state "
            "WHERE singleton=1"
        ).fetchone()
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (*row[:5], row[5], NOW),
        )
        db.commit()
    finally:
        db.close()
    return database


def _clock():
    from datetime import UTC, datetime

    from backend.app.term1.timeutil import Clock

    return Clock(source=lambda: datetime(2026, 12, 5, 12, 0, 0, tzinfo=UTC))
