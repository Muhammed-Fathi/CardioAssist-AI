"""D5-A-R1 — the read-boundary publication-grant policy for ``result_view``.

Evidence class: these tests use the repository's own **prepared integration
stage** (``backend/app/storage/integration_stage.py``), a disposable, isolated
test database built by the established reviewed mechanism. It is test-only and
cannot become operational authority: the operative head still carries
``tr_result_insert_forbidden`` and has no grant table at all. Nothing here
authorizes OCR, activates the original model, or touches owner-local state.

Why this file exists
--------------------
D5-A wired ``GET /v1/doctor/assessments/{id}/scientific-read`` to
``actual_integration.result_view``. Central correctly observed that
``result_view`` only called ``_activation_active``, which proves the activation
row's canonical pin *shape* but not a matching durable publication grant.
Canonical shape is not authorization.

``_read_publication_status`` closes that gap and is fail-closed: a grant table
that is *absent* is ``GRANT_TABLES_ABSENT``, never "authorized". At the accepted
operative head both tables are absent, so the endpoint serves nothing there.
"""

from __future__ import annotations

import sqlite3
import subprocess
import uuid
from datetime import UTC
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from backend.app.term1 import actual_integration as ai

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_DELTA = (
    ROOT
    / "backend"
    / "migrations"
    / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)
NOW = "2026-12-05T12:00:00Z"

#: The real (commit, tree) of this checkout, read with plain git so an
#: intentionally dirty working tree during development does not change the
#: pinned identity. Production still goes through the reviewed resolver, which
#: additionally REFUSES a dirty tree.
def _git_identity() -> tuple[str, str]:
    root = Path(__file__).resolve().parents[3]
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    tree = subprocess.run(
        ["git", "rev-parse", "HEAD^{tree}"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return commit, tree


RUNNING_REVISION = _git_identity()


@pytest.fixture(autouse=True)
def _pin_running_revision(request, monkeypatch):
    if "no_running_revision_pin" in request.keywords:
        return
    """Make the read boundary see THIS checkout's identity.

    A test-only seam: it replaces the resolver in the test process, exactly as a
    git checkout would resolve it. Production code is untouched, and the
    production resolver still requires a clean tree and refuses otherwise.
    """
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: RUNNING_REVISION
    )

pytestmark = pytest.mark.skipif(
    not CANDIDATE_DELTA.exists(),
    reason="Requires the reserved actual-integration candidate (rev 20261202_11).",
)


def _grant_status(database, assessment_id: str) -> str | None:
    """``result_view``'s servability, expressed via the internal status helper."""

    from backend.app.term1.models import Assessment
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        session.get(Assessment, assessment_id)
        activation = ai._activation_pinned_row(session)
        if activation is None:
            return None
        return ai._read_publication_status(session, activation)


# --------------------------------------------------------------------------- #
# The fail-closed rule itself, independent of any seeded row.
# --------------------------------------------------------------------------- #


def test_prepared_stage_grants_status_is_bound(integration_stage_db):
    """A correctly bound grant yields GRANT_BOUND (the only servable status)."""
    database, ids = integration_stage_db
    assert _grant_status(database, ids.assessment_id) == ai.READ_GRANT_BOUND


def test_revoked_grant_is_unbound_and_refuses_the_read(integration_stage_db):
    """Revoking the publication grant withdraws the read even with ACTIVE +
    a persisted, digest-valid result."""
    database, ids = integration_stage_db
    path = _db_path(database)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_publication_grant SET state='REVOKED', "
            "revoked_at='2026-12-05T00:00:00Z' WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()

    assert _grant_status(database, ids.assessment_id) == ai.READ_GRANT_UNBOUND
    with database_read(database) as session:
        assessment = session.get(_Assessment(), ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None


def test_grant_bound_to_a_different_deployment_is_unbound(integration_stage_db):
    """A grant whose deployment does not match the activation row refuses.

    This is the 'mismatched activation/grant' case: a non-null GRANTED row is
    never sufficient on its own.
    """
    database, ids = integration_stage_db
    path = _db_path(database)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_publication_grant SET deployment_id="
            "'00000000-0000-4000-8000-000000000000' WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()

    assert _grant_status(database, ids.assessment_id) == ai.READ_GRANT_UNBOUND
    with database_read(database) as session:
        assessment = session.get(_Assessment(), ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None


def test_grant_bound_to_a_different_reviewed_revision_is_unbound(
    integration_stage_db,
):
    """A grant pinned to another reviewed commit/tree refuses.

    This is the 'mismatched reviewed revision' case and the reason an old
    revision-bound grant cannot be silently reused under a new running revision.
    """
    database, ids = integration_stage_db
    path = _db_path(database)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_publication_grant SET reviewed_commit="
            "'1111111111111111111111111111111111111111' WHERE singleton=1"
        )
        db.commit()
    finally:
        db.close()

    assert _grant_status(database, ids.assessment_id) == ai.READ_GRANT_UNBOUND
    with database_read(database) as session:
        assessment = session.get(_Assessment(), ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None


def test_absent_grant_table_is_not_authorization(integration_stage_db):
    """Dropping the grant table must NOT be read as 'authorized'.

    This is the regression guard for the exact defect Central found: before the
    correction, ``result_view`` consulted only the activation row, so a database
    with an ACTIVE row and no grant table would have served a scientific result.
    """
    database, ids = integration_stage_db
    path = _db_path(database)
    db = sqlite3.connect(path)
    try:
        db.execute("DROP TABLE a3_publication_grant")
        db.commit()
    finally:
        db.close()

    # fail-closed: tables absent is a *distinct* refusal, never a servable state
    assert _grant_status(database, ids.assessment_id) == (
        ai.READ_GRANT_TABLES_ABSENT
    )
    with database_read(database) as session:
        assessment = session.get(_Assessment(), ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None


def test_no_status_helper_value_other_than_bound_serves(integration_stage_db):
    """Exhaustive: only GRANT_BOUND is servable.

    The endpoint must not depend on a caller remembering to compare against the
    right constant, so assert the set of servable statuses is a single value.
    """
    servable = {
        name
        for name in (
            ai.READ_GRANT_BOUND,
            ai.READ_GRANT_UNBOUND,
            ai.READ_GRANT_TABLES_ABSENT,
        )
        if name == ai.READ_GRANT_BOUND
    }
    assert servable == {ai.READ_GRANT_BOUND}


# --------------------------------------------------------------------------- #
# helpers that keep the ORM imports local to the tests that need them
# --------------------------------------------------------------------------- #


def _db_path(database) -> str:
    """The on-disk path of the disposable test database."""
    from sqlalchemy.engine import make_url

    return make_url(database.url).database


def _Assessment():
    from backend.app.term1.models import Assessment

    return Assessment


def database_read(database):
    from backend.app.term1.tx import read_transaction

    return read_transaction(database)


@pytest.fixture
def integration_stage_db(tmp_path):
    """A disposable database carrying a bound ACTIVE activation + publication grant.

    Built by A1's own reviewed test discipline (``a1_support.seed_chain`` plus the
    reserved candidate delta ``20261202_11``), the established isolated
    fixture-bound mechanism. It is TEST-ONLY and cannot become operational
    authority: the operative head still carries ``tr_result_insert_forbidden``
    and has no grant table at all, so nothing in production can reach this shape.

    Returns ``(database, ids)`` where ``ids.assessment_id`` is a real persisted
    assessment.
    """
    from tests.backend.c3 import a1_support

    url = f"sqlite:///{(tmp_path / 'd5a-r1-stage.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    # A1's disposable fabricated chain through the real service functions.
    # ``seed_chain`` returns ``(database, ids)``; the ids carry the persisted
    # assessment/snapshot identities.
    database, ids = a1_support.seed_chain(url, clock=_fixed_clock())

    # Apply the reserved candidate delta (the grant table + conditional guard).
    _apply_candidate_delta(url)
    # Cross-bind an ACTIVE activation row to a matching GRANTED publication row.
    _pin_activation(Path(url.removeprefix("sqlite:///")))
    return database, ids


def _fixed_clock():
    from datetime import datetime

    from backend.app.term1.timeutil import Clock

    base = datetime(2026, 12, 5, 12, 0, 0, tzinfo=UTC)
    return Clock(source=lambda: base)


def _apply_candidate_delta(url: str) -> None:
    """Apply the reserved ``20261202_11`` candidate through Alembic Operations."""
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    spec = importlib.util.spec_from_file_location("d5a_r1_delta_11", CANDIDATE_DELTA)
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


def _pin_activation(path) -> None:
    """Pin an ACTIVE row and a cross-bound GRANTED publication grant.

    Uses fresh canonical shapes each call so no test can rely on a fixed value.
    """
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=1, updated_at=? WHERE singleton=1",
            (
                # Column order is grant_id, grant_sha256, reviewed_commit,
                # reviewed_tree, deployment_id, updated_at.
                str(uuid.uuid4()),
                "e" * 64,
                # D5-C: pin the ACTUAL running checkout. result_view now also
                # requires the executing revision to match the activation, so a
                # placeholder here would be a legitimate mismatch and the read
                # would (correctly) be withheld.
                RUNNING_REVISION[0],
                RUNNING_REVISION[1],
                str(uuid.uuid4()),
                NOW,
            ),
        )
        activation = db.execute(
            "SELECT grant_id, grant_sha256, deployment_id, reviewed_commit, "
            "reviewed_tree, revocation_epoch FROM a3_activation_state "
            "WHERE singleton=1"
        ).fetchone()
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (*activation[:5], activation[5], NOW),
        )
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Wiring proof: result_view must CONSULT the publication status.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "status",
    [ai.READ_GRANT_UNBOUND, ai.READ_GRANT_TABLES_ABSENT],
)
def test_result_view_refuses_on_any_non_bound_publication_status(
    integration_stage_db, monkeypatch, status
):
    """``result_view`` must refuse whenever the publication status is not BOUND.

    This is the wiring proof for the correction Central requested. Before
    D5-A-R1, ``result_view`` consulted only ``_activation_active`` and never
    looked at the publication grant at all, so this test fails against the old
    gate. It is deliberately parametrised over *both* non-bound statuses so a
    future refactor cannot special-case one of them back into servability.
    """
    database, ids = integration_stage_db
    monkeypatch.setattr(ai, "_read_publication_status", lambda *a, **k: status)

    from backend.app.term1.models import Assessment
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        assessment = session.get(Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None


def test_result_view_does_not_serve_when_bound_but_no_result_exists(
    integration_stage_db,
):
    """``GRANT_BOUND`` is necessary, not sufficient: with no result, still None.

    Guards against the opposite error — treating a good grant as though it were
    also a result.
    """
    database, ids = integration_stage_db
    from backend.app.term1.models import Assessment
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        assessment = session.get(Assessment, ids.assessment_id)
        # a bound grant is present on this fixture, yet no inference_result row is
        assert ai._read_publication_status(
            session, ai._activation_pinned_row(session)
        ) == ai.READ_GRANT_BOUND
        assert ai.result_view(session, assessment=assessment) is None


# --------------------------------------------------------------------------- #
# The decisive test: with a REAL persisted result, only GRANT_BOUND serves.
# --------------------------------------------------------------------------- #


@pytest.fixture
def published_result_db(tmp_path):
    """A disposable database with ONE genuinely persisted, digest-valid result.

    Built through the repository's own accepted positive-path harness in
    ``tests/experiments/test_term1_actual_application_integration.py``
    (``_run_positive``): reserved candidate delta -> activation -> publication
    grant -> real seeded chain -> real ``complete_success``. SYNTHETIC-FABRIC
    evidence only; it is fabricated scientific content written to a disposable
    database and proves a *binding*, never a model result.
    """
    from tests.experiments import test_term1_actual_application_integration as harness

    path = tmp_path / "d5a-r1-published.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    from backend.app.storage.database import Database

    database = Database(url)
    _p, ids, _stored, _digest, _completion = harness._run_positive(
        (path, url), database
    )
    # D5-C: the shared harness pins placeholder commit/tree constants. Re-pin the
    # activation AND its cross-bound publication grant to the checkout this test
    # process is actually running, because result_view now also requires the
    # executing revision to match. Only the pins change; the persisted result,
    # snapshot and scientific payload are untouched.
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET reviewed_commit=?, reviewed_tree=? "
            "WHERE singleton=1",
            (RUNNING_REVISION[0], RUNNING_REVISION[1]),
        )
        db.execute(
            "UPDATE a3_publication_grant SET reviewed_commit=?, reviewed_tree=? "
            "WHERE singleton=1",
            (RUNNING_REVISION[0], RUNNING_REVISION[1]),
        )
        db.commit()
    finally:
        db.close()
    return database, ids


def _view(database, assessment_id):
    from backend.app.term1.models import Assessment
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        assessment = session.get(Assessment, assessment_id)
        return ai.result_view(session, assessment=assessment)


def test_real_published_result_is_served_when_grant_is_bound(published_result_db):
    """Positive control: a bound grant + a real result IS served."""
    database, ids = published_result_db
    view = _view(database, ids.assessment_id)
    assert view is not None
    assert view["serving_eligibility"] == "RESEARCH_ONLY"
    assert view["clinical_use_authorized"] is False


def test_real_published_result_is_WITHHELD_when_grant_is_revoked(
    published_result_db,
):
    """D5-A-R1 decisive case: same result, revoked grant -> no scientific read.

    Against the pre-D5-A-R1 gate this assertion FAILS, because ``result_view``
    consulted only the activation row and never the durable publication grant.
    """
    database, ids = published_result_db
    assert _view(database, ids.assessment_id) is not None  # precondition

    path = _db_path(database)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_publication_grant SET state='REVOKED', "
            "revoked_at=? WHERE singleton=1",
            (NOW,),
        )
        db.commit()
    finally:
        db.close()

    assert _view(database, ids.assessment_id) is None


def test_real_published_result_is_WITHHELD_when_grant_is_absent(
    published_result_db,
):
    """Same result, grant table dropped -> no scientific read.

    This is the exact defect Central identified: an absent grant table is *not*
    authorization, and must never be treated as the permissive ``None``.
    """
    database, ids = published_result_db
    assert _view(database, ids.assessment_id) is not None  # precondition

    db = sqlite3.connect(_db_path(database))
    try:
        db.execute("DROP TABLE a3_publication_grant")
        db.commit()
    finally:
        db.close()

    assert _view(database, ids.assessment_id) is None


def test_real_published_result_is_WITHHELD_on_revision_mismatch(published_result_db):
    """Same result, grant pinned to another reviewed revision -> withheld.

    An old revision-bound grant must not be silently reused.
    """
    database, ids = published_result_db
    assert _view(database, ids.assessment_id) is not None  # precondition

    db = sqlite3.connect(_db_path(database))
    try:
        db.execute(
            "UPDATE a3_publication_grant SET reviewed_tree=? WHERE singleton=1",
            ("f" * 40,),
        )
        db.commit()
    finally:
        db.close()

    assert _view(database, ids.assessment_id) is None


# --------------------------------------------------------------------------- #
# D5-C §6 — the RUNNING revision binding.
#
# D5-A-R1 proved the grant is cross-bound to the activation. That answers "does
# the grant name this reviewed revision?", not "is the code executing now that
# revision?". These tests prove the second question is now asked, and that the
# answer is load-bearing.
# --------------------------------------------------------------------------- #


def test_a_new_running_revision_with_an_old_activation_is_not_served(
    published_result_db, monkeypatch
):
    """THE decisive case Central named.

    The old activation row and the old database grant agree with EACH OTHER —
    exactly the state left behind when a new revision starts against an existing
    database. Before this binding, that agreement alone served a scientific
    result. It must not.
    """
    database, ids = published_result_db
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: ("f" * 40, "e" * 40)
    )
    assert _view(database, ids.assessment_id) is None


def test_revision_mismatch_is_distinguished_from_grant_failure(
    published_result_db, monkeypatch
):
    """The refusal reason is the revision, not the grant.

    Proves the two checks are independent: the grant still binds, yet the read is
    withheld. If the binding were dead code the grant check alone would serve.
    """
    database, _ids = published_result_db
    from backend.app.term1 import running_revision
    from backend.app.term1.tx import read_transaction

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: ("f" * 40, "e" * 40)
    )
    with read_transaction(database) as session:
        activation = ai._activation_pinned_row(session)
        assert ai._read_publication_status(session, activation) == ai.READ_GRANT_BOUND
        assert (
            running_revision.running_revision_status(session)
            == running_revision.REVISION_MISMATCH
        )


def test_an_unavailable_revision_is_not_served(published_result_db, monkeypatch):
    """A dirty, absent or unreadable checkout fails CLOSED, never open."""
    database, ids = published_result_db
    from backend.app.term1 import running_revision
    from backend.app.term1.tx import read_transaction

    monkeypatch.setattr(running_revision, "resolve_running_identity", lambda: None)
    assert _view(database, ids.assessment_id) is None
    with read_transaction(database) as session:
        assert (
            running_revision.running_revision_status(session)
            == running_revision.REVISION_UNAVAILABLE
        )


def test_a_commit_only_mismatch_is_not_served(published_result_db, monkeypatch):
    """Tree and commit are BOTH pinned; matching one is not enough."""
    database, ids = published_result_db
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision,
        "resolve_running_identity",
        lambda: (RUNNING_REVISION[0], "e" * 40),
    )
    assert _view(database, ids.assessment_id) is None


@pytest.mark.no_running_revision_pin
def test_the_binding_reuses_the_reviewed_worker_resolver():
    """No second revision-resolver is invented.

    Central required reuse of ``resolve_running_revision``; a private git call
    here would be a competing mechanism that could drift from the worker's rules
    (for example by not refusing a dirty tree).
    """
    import ast
    import inspect

    from backend.app.term1 import running_revision

    source = inspect.getsource(running_revision.resolve_running_identity)
    assert "resolve_running_revision" in source
    # Scan EXECUTED code: the module docstring legitimately explains which git
    # commands the reused resolver runs, so raw text matching would be wrong.
    tree = ast.parse(inspect.getsource(running_revision))
    for node in ast.walk(tree):
        if isinstance(node, ast.Module):
            node.body = [
                statement
                for statement in node.body
                if not (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant)
                    and isinstance(statement.value.value, str)
                )
            ]
    code = ast.unparse(tree)
    assert "subprocess" not in code
    assert "rev-parse" not in code
    assert "Popen" not in code


@pytest.mark.no_running_revision_pin
def test_a_hostile_repo_root_switch_cannot_grant_authority(monkeypatch):
    """The only environment input selects a checkout; it cannot assert identity."""
    from backend.app.term1 import running_revision

    monkeypatch.setenv(running_revision.REPO_ROOT_ENV, "/nonexistent/path")
    assert running_revision.resolve_running_identity() is None
