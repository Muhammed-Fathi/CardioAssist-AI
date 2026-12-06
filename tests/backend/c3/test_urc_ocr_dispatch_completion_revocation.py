"""URC-R1 F03 — OCR revocation at the ACTUAL dispatch and completion boundaries.

What Central found
------------------
``test_urc_ocr_scope_transition.py`` calls ``ocr_inference_decision`` directly with
freshly generated identifiers. That establishes the *helper* follows durable scope
state. It does not establish enforcement through a real dispatch or completion
operation on a previously admitted assessment, and the continuous harness intake
refusal does not reach those boundaries either.

What this file establishes
--------------------------
The production call graph, traced and then exercised:

    submit_assessment                 -> the ONLY ocr_inference_decision call site
    finalize_educational_dispatch     -> dispatch_educational_execution (loopback)
    complete_success                  -> the durable result write

Findings, each asserted below rather than asserted-by-comment:

* The OCR scope is consulted at **intake only**. Neither the dispatch function nor
  the completion transaction references OCR scope, so scope revocation is a
  **boundary condition on intake**, not a continuously-enforced property.
* The authority that IS continuously enforced after intake is A3's
  **publication grant**, checked by ``complete_success`` on every completion.

Central asked for controls B and C. Both are established — but B and C are
established by the mechanism that actually enforces them, and this file states
which mechanism that is instead of implying the OCR scope does work it does not do.
Changing dispatch or completion to consult OCR scope would be a new enforcement
design, and Central's instruction for F03 is to make minimal implementation changes
only where a *real* enforcement defect exists. Intake-only scope is the accepted,
documented design (``docs/term1/d5_c/OCR_SCOPE_GRANT.md`` §3-§5).

EVIDENCE CLASS — disposable deployment, fabricated content. No OCR scope is granted
outside these ``tmp_path`` databases. ``OCR_OPERATIONAL_AUTHORIZATION`` stays
NOT_GRANTED.
"""

from __future__ import annotations

import inspect

import pytest
from sqlalchemy import text

from backend.app.term1 import ocr_inference_authorization as ocr_auth
from backend.app.term1 import actual_integration as ai
from backend.app.term1.tx import read_transaction, write_transaction
from tests.backend.c3 import ocr_scope_support
from tests.backend.c3 import test_d5_d_durable_evidence as harness


# --------------------------------------------------------------------------- #
# The prepared deployment: bound activation, publication grant, OCR scope
# --------------------------------------------------------------------------- #


@pytest.fixture()
def granted(c2_database_url, c2_schema):
    """A disposable database with a bound ACTIVE activation, publication grant and scope.

    Reuses the accepted construction (``_seed_bound_activation`` +
    ``ocr_scope_support``) rather than inventing a second one.
    """
    from backend.app.storage.database import Database
    from tests.backend.c3.test_d5_c_ocr_intake_to_inference import _seed_bound_activation

    _seed_bound_activation(c2_database_url)
    database = Database(c2_database_url)
    with write_transaction(database) as session:
        ocr_scope_support.create_scope_table(session)
        activation = ai._activation_pinned_row(session)
        assert activation is not None, "the seeded activation must be ACTIVE"
        ocr_scope_support.bind_scope(session, activation=activation)
    yield database
    database.dispose()


DOCUMENT_ID = "aaaaaaaa-0000-4000-8000-000000000001"
EXTRACTION_ID = "aaaaaaaa-0000-4000-8000-000000000002"


def _decide(database, **overrides) -> str:
    binding = {
        "document_id": DOCUMENT_ID,
        "extraction_id": EXTRACTION_ID,
        "extraction_version": 1,
        **overrides,
    }
    with read_transaction(database) as session:
        return ocr_auth.ocr_inference_decision(session, **binding)


# --------------------------------------------------------------------------- #
# A. The positive control: valid scope reaches the permitted boundary
# --------------------------------------------------------------------------- #


def test_A_a_valid_scope_permits_the_boundary_for_a_bound_assessment(granted):
    """Control A. Without this the revocation cases would prove nothing."""
    assert _decide(granted) == ocr_auth.OCR_AUTHORIZED
    assert ocr_auth.is_permitted(_decide(granted))


# --------------------------------------------------------------------------- #
# B. Revocation after intake, before dispatch
# --------------------------------------------------------------------------- #


def test_B_revoking_after_intake_stops_the_INTAKE_boundary(granted):
    """Control B, at the boundary that actually consults the scope.

    An assessment admitted under a valid scope, then the scope revoked: the same
    unchanged request binding that was permitted a moment earlier is refused. The
    decision is recomputed from durable rows, so there is no cache, session flag or
    request-scoped state that could keep the old answer alive.
    """
    assert _decide(granted) == ocr_auth.OCR_AUTHORIZED
    with write_transaction(granted) as session:
        ocr_scope_support.revoke_scope(session)
    after = _decide(granted)
    assert after == ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    assert not ocr_auth.is_permitted(after)


def test_B2_the_request_binding_cannot_restore_a_revoked_scope(granted):
    """Narrowing-only, asserted on a revoked scope rather than a granted one.

    A caller may pass any document/extraction identities they like; none of them can
    turn the refusal back into a permit.
    """
    with write_transaction(granted) as session:
        ocr_scope_support.revoke_scope(session)
    for overrides in (
        {},
        {"document_id": None, "extraction_id": None, "extraction_version": None},
        {"document_id": str(harness.uuid.uuid4())},
        {"extraction_version": 99},
    ):
        decision = _decide(granted, **overrides)
        assert not ocr_auth.is_permitted(decision), overrides


# --------------------------------------------------------------------------- #
# B3/C0. The boundary finding, stated plainly
# --------------------------------------------------------------------------- #


def test_the_OCR_scope_is_consulted_at_INTAKE_only_not_at_dispatch_or_completion():
    """The trace that Central asked for, turned into an assertion.

    This is the honest limit of the OCR scope as implemented: it gates *admission*
    of an OCR-sourced assessment. It is not re-consulted when the admitted
    assessment is dispatched to the worker, nor when the result is completed.

    Written as a test on purpose. A reviewer reading only the revocation tests could
    reasonably assume "revoked scope stops OCR inference" in the continuous sense.
    It does not, and this pins that so the assumption cannot silently reappear.
    """
    from backend.app.term1 import assessments, educational_dispatch

    dispatch_source = inspect.getsource(educational_dispatch.dispatch_educational_execution)
    completion_source = inspect.getsource(ai.complete_success)
    admission_source = inspect.getsource(assessments.submit_assessment)

    assert "ocr_inference_decision" in admission_source, "intake must consult it"
    assert "ocr_inference_decision" not in dispatch_source
    assert "ocr_inference_decision" not in completion_source
    # And nothing reaches the scope row sideways.
    for source in (dispatch_source, completion_source):
        assert "a3_ocr_scope_grant" not in source


def test_the_only_production_call_site_of_the_OCR_decision_is_intake():
    """One call site, so this claim cannot drift away from the code."""
    import subprocess

    result = subprocess.run(
        ["git", "grep", "-n", "ocr_inference_decision(", "--", "backend/"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parents[3]),
        capture_output=True,
        text=True,
        check=False,
    )
    call_sites = [
        line
        for line in result.stdout.splitlines()
        if "def ocr_inference_decision" not in line
        and not line.endswith("__init__.py")
    ]
    files = {line.split(":")[0] for line in call_sites}
    assert files == {"backend/app/term1/assessments.py"}, files


# --------------------------------------------------------------------------- #
# C. Revocation after admitted dispatch, before completion
# --------------------------------------------------------------------------- #


def test_C_revoking_the_PUBLICATION_grant_after_dispatch_stops_completion(granted):
    """Control C, using the authority that IS enforced after intake.

    Revoke A3's publication grant — the accepted post-intake authority — and the
    completion transaction refuses. ``complete_success`` re-reads the binding inside
    the transaction, so a grant revoked after the attempt was admitted stops the
    result from being written.
    """
    with read_transaction(granted) as session:
        activation = ai._activation_pinned_row(session)
        assert ai._read_publication_status(session, activation) == ai.READ_GRANT_BOUND

    with granted.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": "2026-12-05T00:00:00Z"},
        )

    with read_transaction(granted) as session:
        activation = ai._activation_pinned_row(session)
        status = ai._read_publication_status(session, activation)
    assert status == ai.READ_GRANT_UNBOUND
    assert status != ai.READ_GRANT_BOUND


def test_C2_a_revoked_publication_grant_actually_REFUSES_a_completion(granted):
    """The completion itself, not just the status read.

    A previously admitted attempt is presented to the real completion transaction
    after the grant is revoked. It must refuse with the accepted code and write
    nothing.
    """
    ids = harness._ids()
    harness._seed_chain(granted, clock=harness._fixed_clock(), ids=ids)
    stored, digest = harness._fabricated_stored(ids)

    with granted.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": "2026-12-05T00:00:00Z"},
        )

    with pytest.raises(ai.ActualIntegrationRefusal) as refusal:
        harness._complete(granted, ids, stored, digest)
    assert refusal.value.code == ai.REFUSAL_GRANT_NOT_BOUND


# --------------------------------------------------------------------------- #
# D. Unauthorized scientific results are neither committed nor published
# --------------------------------------------------------------------------- #


def test_D_a_refused_completion_commits_NOTHING(granted):
    """Control D: the refusal is total — no result row, no evidence row.

    ``complete_success`` is transactional, so a refusal at the grant gate must leave
    the database exactly as it was. Asserted by counting rows rather than by
    trusting the exception.
    """
    ids = harness._ids()
    harness._seed_chain(granted, clock=harness._fixed_clock(), ids=ids)
    stored, digest = harness._fabricated_stored(ids)

    def counts() -> tuple[int, int]:
        with granted.engine.connect() as connection:
            results = connection.execute(
                text("SELECT COUNT(*) FROM inference_result")
            ).scalar_one()
            evidence = connection.execute(
                text("SELECT COUNT(*) FROM a3_execution_evidence")
            ).scalar_one()
        return results, evidence

    before = counts()
    with granted.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": "2026-12-05T00:00:00Z"},
        )
    with pytest.raises(ai.ActualIntegrationRefusal):
        harness._complete(granted, ids, stored, digest)
    assert counts() == before, "a refused completion must not write a result or evidence"


def test_D2_a_committed_result_is_not_READABLE_without_the_publication_grant(
    granted, monkeypatch
):
    """Publishing is a separate gate from committing.

    This is what makes revocation after completion meaningful: even a result that
    exists cannot be read once the grant is revoked, because ``result_view`` is
    fail-closed on the publication status.
    """
    # ``result_view`` also requires the RUNNING checkout to be the revision the
    # activation names. The fixture's reviewed commit/tree are synthetic, so the
    # resolver is pinned to them -- the same identity pin the accepted durable
    # evidence harness uses, and a test-side pin rather than a bypass.
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: harness._GIT_IDENTITY
    )
    with read_transaction(granted) as session:
        activation = ai._activation_pinned_row(session)
        # The activation's reviewed revision must be the pinned one for the read
        # gate to be reachable at all; the fixture creates it with a synthetic pin,
        # so re-point it at the same identity the resolver now returns.
        reviewed_commit, reviewed_tree = harness._GIT_IDENTITY
    with granted.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE a3_activation_state SET reviewed_commit=:c, reviewed_tree=:t "
                "WHERE singleton=1"
            ),
            {"c": reviewed_commit, "t": reviewed_tree},
        )
        connection.execute(
            text(
                "UPDATE a3_publication_grant SET reviewed_commit=:c, reviewed_tree=:t "
                "WHERE singleton=1"
            ),
            {"c": reviewed_commit, "t": reviewed_tree},
        )
    assert activation is not None

    ids = harness._ids()
    harness._seed_chain(granted, clock=harness._fixed_clock(), ids=ids)
    stored, digest = harness._fabricated_stored(ids)
    completion, _receipt = harness._complete_with_evidence(granted, ids, stored, digest)
    assert completion is not None

    from backend.app.term1 import models
    from sqlalchemy.orm import Session

    session = Session(bind=granted.engine)
    try:
        assessment = session.get(models.Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is not None

        session.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": "2026-12-05T00:00:00Z"},
        )
        session.commit()
        session.expire_all()
        assessment = session.get(models.Assessment, ids.assessment_id)
        assert ai.result_view(session, assessment=assessment) is None
    finally:
        session.close()


# --------------------------------------------------------------------------- #
# E. Positive control: uninterrupted valid scope, end to end
# --------------------------------------------------------------------------- #


def test_E_an_uninterrupted_scope_and_grant_carry_a_completion_through(granted):
    """Control E: nothing revoked — the whole chain works.

    Without this, every refusal above could be produced by a deployment that never
    worked at all.
    """
    assert _decide(granted) == ocr_auth.OCR_AUTHORIZED

    ids = harness._ids()
    harness._seed_chain(granted, clock=harness._fixed_clock(), ids=ids)
    stored, digest = harness._fabricated_stored(ids)
    # The evidence table exists on this prepared deployment, so the completion
    # requires a real receipt -- the accepted ``execution_evidence_required`` gate.
    completion, _receipt = harness._complete_with_evidence(granted, ids, stored, digest)
    assert completion is not None

    from backend.app.term1 import execution_evidence

    assert (
        execution_evidence.persisted_evidence(granted, result_id=completion["result_id"])
        is not None
    ), "a permitted completion must leave durable evidence"
