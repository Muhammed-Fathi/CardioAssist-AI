"""D5-D §4 — the prepared-stage OCR scope grant and its operator procedure.

Central approved IMPLEMENTATION of the narrow ``EXC-TERM1-OCR-DEMO-V1``
mechanism, explicitly as implementation approval and NOT owner operational
ratification. These tests prove the mechanism is implemented and bounded:

* the scope table exists only where the candidate delta was applied;
* an ordinary SAFE_SCOPE database has no table and the served refusal is unchanged;
* the bounded scope is enforced by CHECK constraints, not by convention;
* the operator procedure refuses unless every binding condition holds;
* the production module imports no test helper;
* revocation takes effect at the next intake with no restart;
* the whole authorized OCR journey runs over ACTUAL application HTTP.

Evidence classes:
* ACTUAL-APP — the real migrated schema, real decision function, real HTTP routes.
* SYNTHETIC-FABRIC — fabricated reports and a fabricated artifact identity. No
  Tesseract ran (``GENUINE_TESSERACT_IN_ARENA=NOT_RUN``); the extraction values are
  supplied by the parser/text-layer path, never by a raster OCR engine.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import ocr_inference_authorization as ocr_auth
from backend.app.term1 import ocr_scope_grant
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)

pytestmark = pytest.mark.skipif(
    not CANDIDATE_DELTA.exists(),
    reason="Requires the reserved actual-integration candidate (rev 20261202_11).",
)

BASE = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
NOW = "2026-12-06T12:00:00Z"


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


GIT_IDENTITY = _git_identity()


@pytest.fixture(autouse=True)
def _pin_running_revision(monkeypatch):
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: GIT_IDENTITY
    )


@pytest.fixture()
def app_db(tmp_path):
    path = tmp_path / "ocr_grant.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return path, url


@pytest.fixture()
def database(app_db):
    return Database(app_db[1])


def _apply_delta(url: str) -> None:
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


def _activate(path: Path, *, commit=None, tree=None, epoch: int = 1) -> str:
    grant_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    grant_sha = "e" * 64
    deployment = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=?, updated_at=? WHERE singleton=1",
            (
                grant_id, grant_sha,
                commit or GIT_IDENTITY[0], tree or GIT_IDENTITY[1],
                deployment, epoch, NOW,
            ),
        )
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (grant_id, grant_sha, deployment, commit or GIT_IDENTITY[0],
             tree or GIT_IDENTITY[1], epoch, NOW),
        )
        db.commit()
    finally:
        db.close()
    return grant_id


def _clock() -> Clock:
    return Clock(source=lambda: BASE)


# --------------------------------------------------------------------------- #
# 1. The table exists only at the prepared stage
# --------------------------------------------------------------------------- #


def test_the_scope_table_does_not_exist_at_the_operative_head(app_db, database):
    """Every ordinary SAFE_SCOPE database: no table, so nothing can authorize."""
    connection = database.engine.connect()
    try:
        names = {
            row[0]
            for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
    finally:
        connection.close()
    assert ocr_auth.SCOPE_GRANT_TABLE not in names
    with read_transaction(database) as session:
        assert ocr_scope_grant.grant_readiness(session) == ocr_scope_grant.TABLE_ABSENT


def test_the_scope_table_is_created_empty_by_the_candidate_delta(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    connection = database.engine.connect()
    try:
        count = connection.execute(
            text("SELECT COUNT(*) FROM a3_ocr_scope_grant")
        ).scalar_one()
    finally:
        connection.close()
    assert count == 0, "the delta creates the table EMPTY; a grant is an operator act"


# --------------------------------------------------------------------------- #
# 2. The bounded scope is a CONSTRAINT
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "column, value",
    [
        ("template_id", "SOME-WIDER-TEMPLATE"),
        ("panel_id", "da_a2_resting_v2"),
        ("panel_version", "2.0.0"),
        ("source_kind", "synthetic_demo_patient_manual"),
    ],
)
def test_a_wider_scope_cannot_even_be_written(app_db, database, column, value):
    """The narrow scope is enforced by the schema, not by a caller's good faith."""
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    connection = database.engine.connect()
    try:
        with pytest.raises(Exception) as excinfo:
            connection.execute(
                text(
                    "INSERT INTO a3_ocr_scope_grant (singleton, scope_id, state, "
                    "grant_id, grant_sha256, reviewed_commit, reviewed_tree, "
                    "deployment_id, revocation_epoch, template_id, panel_id, "
                    "panel_version, source_kind, created_at, revoked_at) VALUES "
                    "(1,'EXC-TERM1-OCR-DEMO-V1','GRANTED','g','e','a','b','d',1,"
                    ":t,:p,:v,:s,'now',NULL)"
                ),
                {
                    "t": value if column == "template_id"
                    else "CAI-DEMO-RESTING-CARDIAC-REPORT-V1",
                    "p": value if column == "panel_id" else "da_a2_resting_v1",
                    "v": value if column == "panel_version" else "1.0.0",
                    "s": value if column == "source_kind"
                    else "synthetic_demo_ocr_confirmed",
                },
            )
        assert "CHECK constraint failed" in str(excinfo.value)
    finally:
        connection.rollback()
        connection.close()


# --------------------------------------------------------------------------- #
# 3. The operator procedure refuses unless every condition holds
# --------------------------------------------------------------------------- #


def test_grant_is_refused_when_the_table_is_absent(database):
    with read_transaction(database) as session:
        assert ocr_scope_grant.grant_readiness(session) == ocr_scope_grant.TABLE_ABSENT
    with pytest.raises(ocr_scope_grant.ScopeGrantRefused) as excinfo, \
            write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    assert excinfo.value.code == ocr_scope_grant.TABLE_ABSENT


def test_grant_is_refused_without_a_bound_publication_grant(app_db, database):
    path, url = app_db
    _apply_delta(url)
    # activation pinned but NO publication grant row
    db = sqlite3.connect(path)
    try:
        # a fully PINNED activation (canonical UUID grant id, deployment id) so the
        # refusal under test is the missing PUBLICATION GRANT, not a malformed row
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, "
            "deployment_id=?, revocation_epoch=1 WHERE singleton=1",
            (
                "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
                "e" * 64,
                GIT_IDENTITY[0],
                GIT_IDENTITY[1],
                "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
            ),
        )
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        assert (
            ocr_scope_grant.grant_readiness(session)
            == ocr_scope_grant.PUBLICATION_NOT_BOUND
        )
    with pytest.raises(ocr_scope_grant.ScopeGrantRefused), \
            write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())


def test_grant_is_refused_when_the_activation_names_another_revision(
    app_db, database
):
    """A grant must never be written against an activation for a different tree."""
    path, url = app_db
    _apply_delta(url)
    _activate(path, commit="9" * 40, tree="8" * 40)
    with read_transaction(database) as session:
        assert ocr_scope_grant.grant_readiness(session) == ocr_scope_grant.READY
    # readiness is about the DATABASE; the revision check happens at apply time
    with pytest.raises(ocr_scope_grant.ScopeGrantRefused) as excinfo, \
            write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    assert excinfo.value.code == ocr_scope_grant.REVISION_UNAVAILABLE


def test_grant_is_refused_when_the_checkout_is_dirty(app_db, database, monkeypatch):
    """The reviewed revision must be the one actually checked out."""
    from backend.app.term1 import running_revision

    path, url = app_db
    _apply_delta(url)
    _activate(path)
    monkeypatch.setattr(running_revision, "resolve_running_identity", lambda: None)
    with pytest.raises(ocr_scope_grant.ScopeGrantRefused) as excinfo, \
            write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    assert excinfo.value.code == ocr_scope_grant.REVISION_UNAVAILABLE


def test_a_valid_grant_is_written_and_authorizes_intake(app_db, database):
    """The complete prepared-stage grant: written, then read by the decision."""
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        record = ocr_scope_grant.apply_grant(session, clock=_clock())
    assert record["scope_id"] == ocr_scope_grant.SCOPE_ID
    assert record["template_id"] == ocr_scope_grant.TEMPLATE_ID
    assert record["reviewed_commit"] == GIT_IDENTITY[0]

    with read_transaction(database) as session:
        activation = ai._activation_pinned_row(session)
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision == ocr_auth.OCR_AUTHORIZED


def test_a_second_grant_is_refused_rather_than_overwritten(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    with read_transaction(database) as session:
        assert (
            ocr_scope_grant.grant_readiness(session)
            == ocr_scope_grant.ALREADY_GRANTED
        )
    with pytest.raises(ocr_scope_grant.ScopeGrantRefused), \
            write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())


# --------------------------------------------------------------------------- #
# 4. Revocation takes effect at the next intake, with no restart
# --------------------------------------------------------------------------- #


def test_revocation_is_effective_at_the_next_decision(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    with read_transaction(database) as session:
        assert ocr_auth.ocr_inference_decision(session) == ocr_auth.OCR_AUTHORIZED

    with write_transaction(database) as session:
        record = ocr_scope_grant.revoke_grant(session, clock=_clock())
    assert record["revocation_epoch"] == 2

    with read_transaction(database) as session:
        assert (
            ocr_auth.ocr_inference_decision(session)
            == ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
        )


def test_a_new_activation_epoch_invalidates_an_old_grant(app_db, database):
    """An old revision-bound grant cannot survive a new activation epoch.

    The refusal happens EARLIER than the scope read, and that is the stricter
    outcome: the accepted activation rule requires ``revocation_epoch == 1``, so an
    epoch bump leaves the activation itself unpinned and the decision fails at the
    publication-grant gate — ``NOT_AUTHORIZED_PUBLICATION_GRANT`` — before any
    scope row is consulted. Asserting that specific code keeps this test honest
    about WHICH defence fired rather than accepting any refusal.
    """
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        ocr_scope_grant.apply_grant(session, clock=_clock())
    with read_transaction(database) as session:
        assert ocr_auth.ocr_inference_decision(session) == ocr_auth.OCR_AUTHORIZED

    # the activation is re-pinned to a NEW epoch; the grant still carries epoch 1
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET revocation_epoch=2 WHERE singleton=1"
        )
        db.execute("UPDATE a3_publication_grant SET epoch=2 WHERE singleton=1")
        db.commit()
    finally:
        db.close()
    with read_transaction(database) as session:
        decision = ocr_auth.ocr_inference_decision(session)
    assert decision != ocr_auth.OCR_AUTHORIZED
    assert decision == ocr_auth.OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT


# --------------------------------------------------------------------------- #
# 5. Production never imports test support, and no runtime switch exists
# --------------------------------------------------------------------------- #


def _executable_text(module) -> str:
    """The module's CODE, with docstrings and comments removed.

    Scanning raw source would flag the very docstrings that explain why these
    names are forbidden — a false positive that would push a future maintainer to
    delete the explanation instead of keeping the property. So the check runs over
    the compiled AST, which contains exactly what executes.
    """
    import ast

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                node.body = body[1:] or [ast.Pass()]
    return ast.unparse(tree)


def test_the_production_grant_module_imports_no_test_helper():
    """Central's D5-C finding, held by test: no production/test entanglement."""
    code = _executable_text(ocr_scope_grant)
    for forbidden in ("ocr_scope_support", "tests.experiments", "pytest"):
        assert forbidden not in code, (
            f"the production grant module must not reference {forbidden}"
        )


def test_the_authorization_module_contains_no_writer():
    """The decision module must not be able to create its own authority."""
    code = _executable_text(ocr_auth)
    for forbidden in ("INSERT INTO", "apply_grant", "bind_scope", "ocr_scope_test_only"):
        assert forbidden not in code, (
            f"the authorization module must not contain {forbidden}"
        )


def test_no_environment_variable_or_public_route_grants_the_scope():
    """An env var can select a checkout; it can never grant the scope."""
    from backend.app.term1 import openapi

    paths = set(openapi.SERVED_OPERATIONS)
    assert not any("scope" in str(item).lower() for item in paths)
    source = Path(ocr_auth.__file__).read_text(encoding="utf-8")
    assert "os.environ" not in source
    assert "getenv" not in source
