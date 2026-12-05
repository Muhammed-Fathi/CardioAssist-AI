"""URC §5 (second half) — an OCR grant revoked AFTER intake stops execution.

Why this file exists
--------------------
The existing refusal tests establish that an *unconfigured* dispatcher refuses and
that *missing* evidence refuses. Neither establishes what happens when the OCR
scope was legitimately granted, an assessment was created under it, and the grant
is then revoked while the assessment still exists. Central asked for exactly that
one narrow transition, through the real execution boundary.

What this test does NOT claim
-----------------------------
It does not execute the educational worker and it does not produce scientific
content. It measures the authorization decision at the dispatch boundary, which is
the thing a revocation must change. Evidence class: DISPOSABLE, fabricated fixture.

The important structural property it pins: the decision is recomputed at the
boundary from durable rows, so revoking the grant after intake is effective
without any in-memory cache, session flag or request-scoped state to invalidate.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from backend.app.term1 import ocr_inference_authorization
from tests.backend.c3 import ocr_scope_support


def _scope_row_state(session) -> str | None:
    row = session.execute(
        text("SELECT state FROM a3_ocr_scope_grant WHERE singleton=1")
    ).first()
    return None if row is None else row[0]


# --------------------------------------------------------------------------- #
# The prepared stage, applied the ACCEPTED way
# --------------------------------------------------------------------------- #
#
# Reuses the exact construction the D5-C OCR tests use, rather than inventing a
# second one: apply the reserved candidate delta over the reviewed seed chain, pin
# the activation ACTIVE, cross-bind the publication grant, then bind the scope row.
# Those helpers live in the D5-C module as local fixtures, so they are imported and
# called here rather than re-implemented.

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture()
def granted_scope(c2_database_url, c2_schema, tmp_path):
    """A disposable database carrying a bound ACTIVE activation and GRANTED scope."""
    from backend.app.storage.database import Database
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1.tx import write_transaction
    from tests.backend.c3.test_d5_c_ocr_intake_to_inference import (
        _seed_bound_activation,
    )

    _seed_bound_activation(c2_database_url)

    database = Database(c2_database_url)
    try:
        with write_transaction(database) as session:
            ocr_scope_support.create_scope_table(session)
            activation = ai._activation_pinned_row(session)
            assert activation is not None, "the seeded activation must be ACTIVE"
            ocr_scope_support.bind_scope(session, activation=activation)
    finally:
        database.dispose()

    check = Database(c2_database_url)
    try:
        with check.engine.begin() as connection:
            row = connection.execute(
                text("SELECT state FROM a3_ocr_scope_grant WHERE singleton=1")
            ).first()
    finally:
        check.dispose()
    assert row is not None and row[0] == "GRANTED", row

    database = Database(c2_database_url)
    yield {"database": database, "url": c2_database_url}
    database.dispose()


def test_a_granted_scope_permits_before_revocation(granted_scope):
    """The control. Without this the revocation test would prove nothing.

    If the scope were already refusing here, "it refuses after revocation" would be
    indistinguishable from "it always refuses".
    """
    from backend.app.term1.tx import read_transaction

    document_id = str(uuid.uuid4())
    with read_transaction(granted_scope["database"]) as session:
        decision = ocr_inference_authorization.ocr_inference_decision(
            session,
            document_id=document_id,
            extraction_id=str(uuid.uuid4()),
            extraction_version=1,
        )
    assert decision == ocr_inference_authorization.OCR_AUTHORIZED, decision
    assert ocr_inference_authorization.is_permitted(decision)


def test_revoking_the_scope_after_intake_stops_the_decision(granted_scope):
    """The transition Central asked for, at the dispatch boundary.

    Revoke the singleton row the production ``ocr_scope_grant.revoke_grant``
    updates, then re-ask the SAME boundary question with the SAME request binding
    that was permitted a moment earlier.
    """
    from backend.app.term1.tx import read_transaction, write_transaction

    database = granted_scope["database"]
    document_id = str(uuid.uuid4())
    extraction_id = str(uuid.uuid4())

    def decide():
        with read_transaction(database) as session:
            return ocr_inference_authorization.ocr_inference_decision(
                session,
                document_id=document_id,
                extraction_id=extraction_id,
                extraction_version=1,
            )

    before = decide()
    assert before == ocr_inference_authorization.OCR_AUTHORIZED

    with write_transaction(database) as session:
        ocr_scope_support.revoke_scope(session)
        assert _scope_row_state(session) == "REVOKED"

    after = decide()
    assert after != ocr_inference_authorization.OCR_AUTHORIZED
    assert not ocr_inference_authorization.is_permitted(after)
    # The revocation is reported as a SCOPE refusal, not as "no grant at all" --
    # the distinction matters to an operator reading the decision code.
    assert after == ocr_inference_authorization.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED


def test_the_decision_is_recomputed_and_not_cached(granted_scope):
    """Revoke -> permit is impossible, and permit -> revoke is immediate.

    A decision cached anywhere (module state, a session flag, a request-scoped
    memo) would keep permitting after the revocation above. Flip the row back and
    forth to show the boundary reads durable state every time.
    """
    from backend.app.term1.tx import read_transaction, write_transaction

    database = granted_scope["database"]

    def decide():
        with read_transaction(database) as session:
            return ocr_inference_authorization.ocr_inference_decision(session)

    assert decide() == ocr_inference_authorization.OCR_AUTHORIZED

    with write_transaction(database) as session:
        ocr_scope_support.revoke_scope(session)
    assert not ocr_inference_authorization.is_permitted(decide())

    # Re-grant the same row: the boundary must follow the durable state back.
    with write_transaction(database) as session:
        session.execute(
            text(
                "UPDATE a3_ocr_scope_grant SET state='GRANTED', revoked_at=NULL "
                "WHERE singleton=1"
            )
        )
    assert decide() == ocr_inference_authorization.OCR_AUTHORIZED


def test_the_boundary_transition_is_live_then_revoked_then_refused(granted_scope):
    """The narrow transition Central asked for, at the execution boundary.

    live -> revoke -> refused, with the refusal being a SCOPE refusal rather than
    "no grant at all", because that distinction is what tells an operator a
    withdrawal took effect rather than that the grant never existed.

    Deliberately NOT named "through HTTP": this measures the boundary function the
    route calls, not a request. The route's own refusal code is covered by
    ``test_d5_d_ocr_refusals.py``; claiming HTTP coverage here without making a
    request would be the kind of overclaim this project has been avoiding.
    """
    import uuid as _uuid

    from backend.app.term1 import ocr_inference_authorization as ocr_auth
    from backend.app.term1.tx import read_transaction, write_transaction

    database = granted_scope["database"]
    with read_transaction(database) as session:
        live = ocr_auth.ocr_inference_decision(
            session,
            document_id=str(_uuid.uuid4()),
            extraction_id=str(_uuid.uuid4()),
            extraction_version=1,
        )
    assert live == ocr_auth.OCR_AUTHORIZED

    with write_transaction(database) as session:
        ocr_scope_support.revoke_scope(session)

    with read_transaction(database) as session:
        revoked = ocr_auth.ocr_inference_decision(
            session,
            document_id=str(_uuid.uuid4()),
            extraction_id=str(_uuid.uuid4()),
            extraction_version=1,
        )
    assert revoked == ocr_auth.OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    assert not ocr_auth.is_permitted(revoked)
