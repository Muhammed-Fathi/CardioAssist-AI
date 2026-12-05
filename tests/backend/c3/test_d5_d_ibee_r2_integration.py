"""D5-D §4 — the actual IBEE-R2 durable-provenance integration.

This is the integration Central asked for, and the distinction it turns on:

* A verified durable evidence row proves **an execution happened** and that the
  mechanism bound it correctly (request digests, fence token, worker, admission,
  PIDs, monotonic instant, result digest).
* It does **not** prove the real D-047 model produced the numbers. IBEE-R2 pins that
  identity, and it is right to.

So the same durable descriptor must produce two different, correct outcomes
depending only on the artifact identity in the persisted result. If it produced
"genuine" for fabricated artifacts the pin would be broken; if it produced nothing
for a real-shaped identity the integration would be incomplete. Both directions are
asserted here.

**What this does NOT do:** it does not execute the original model, does not touch an
owner database, and does not establish genuine scientific content. The "real-shaped"
case below substitutes the reviewed identity into a disposable test row purely to
prove the *seam* carries it through — exactly the substitution the accepted D4-R3
test pattern uses, and it is labelled as such.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy.orm import Session

from backend.app.term1 import execution_evidence as ev
from backend.app.term1 import explanation_adapter
from tests.backend.c3 import test_d5_d_durable_evidence as harness

pytestmark = pytest.mark.skipif(
    not harness.CANDIDATE_DELTA.exists(),
    reason="Requires the reserved actual-integration candidate (rev 20261202_11).",
)

# The durable-evidence harness owns the migration and seeding fixtures; reusing
# them keeps one canonical construction of the clinical chain. They ``return``
# rather than ``yield``, so they are called directly.
@pytest.fixture(autouse=True)
def _pin_running_revision(monkeypatch):
    harness._pin_running_revision.__wrapped__(monkeypatch)


#: ``harness._prepare`` wants the raw ``(path, url)`` tuple, which the fixture
#: wraps. Keep the tuple so the harness helpers can be reused unchanged.
_RAW_APP_DB: list[tuple] = []


@pytest.fixture()
def app_db(tmp_path):
    raw = harness.app_db.__wrapped__(tmp_path)
    _RAW_APP_DB.clear()
    _RAW_APP_DB.append(raw)
    return raw


@pytest.fixture()
def database(app_db):
    instance = harness.database.__wrapped__(app_db)
    _DATABASE_HOLDER.clear()
    _DATABASE_HOLDER.append(instance)
    return instance


def _prepare():
    """``harness._prepare`` against this test's database."""
    return harness._prepare(_RAW_APP_DB[-1], _DATABASE_HOLDER[-1])


_DATABASE_HOLDER: list = []

#: The reviewed D-047 identity R2 pins. Present here ONLY to prove the seam can
#: carry it through; no model with this identity executes in Arena.
REVIEWED_IDENTITY = {
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
}


#: The reviewed D-047 artifact boundary, in the shape ``complete_success`` wants.
#: Only the four identity fields change; the six sibling digests stay those of the
#: disposable fixture, because they are content hashes this test does not possess.
REVIEWED_AUTHENTICATED_IDENTITY = {
    **harness.FABRICATED_IDENTITY,
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
}


def _complete(*, identity: dict | None = None):
    """Complete through the real transaction, optionally with an identity overlay.

    ``identity`` rewrites only the four identity fields of the stored mapping, and
    the matching authenticated identity is supplied alongside it, so the
    ``artifact_identity_not_bound`` gate is satisfied the way production satisfies
    it: the authenticating boundary and the wire document AGREE.

    This is a FIXTURE-class substitution. It exists to prove the provenance seam can
    carry a reviewed identity to IBEE's genuine class. It is not a claim that the
    model executed, and the sibling digests remain the fixture's — a real run would
    supply the real ones.
    """
    ids, stored, digest = _prepare()
    authenticated = harness.FABRICATED_IDENTITY
    if identity is not None:
        stored = {**stored, **identity}
        authenticated = {**harness.FABRICATED_IDENTITY, **identity}
        from backend.app.term1 import constants
        from backend.app.term1.crypto import sha256_hex
        from backend.app.term1.idempotency import canonical_public

        digest = sha256_hex(
            canonical_public({key: stored[key] for key in constants.RESULT_STORED_KEYS})
        )
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1.tx import write_transaction

    with write_transaction(_DATABASE_HOLDER[-1]) as session:
        completion = ai.complete_success(
            session,
            clock=harness._fixed_clock(),
            attempt_id=ids.attempt_id,
            worker_id=ids.worker_id,
            fence_token=ids.fence_token,
            stored_mapping=stored,
            wire_result_sha256=digest,
            authenticated_identity=authenticated,
            # The receipt is what makes the evidence row durable. Supply the
            # harness's real, executor-envelope-shaped receipt: without it the
            # transaction refuses ``execution_evidence_required`` and nothing
            # commits, which is the atomicity property asserted in §4 below.
            execution_receipt=harness._receipt_for(ids),
            execution_provenance=harness._provenance_for(ids),
        )
    return ids, completion


def _descriptor_for(database, result_id):
    row = database.engine.connect().execute(
        __import__("sqlalchemy").text(
            "SELECT * FROM a3_execution_evidence WHERE result_id = :r"
        ),
        {"r": result_id},
    ).mappings().first()
    assert row is not None
    return ev.r2_provenance_descriptor(dict(row))


# --------------------------------------------------------------------------- #
# 1. The descriptor is R2's, and it binds to the real persisted rows
# --------------------------------------------------------------------------- #


def test_the_durable_descriptor_satisfies_every_r2_binding(app_db, database):
    """Result, assessment, snapshot, digest and current-result pointer, all bound.

    Uses the durable row and the persisted rows to rebuild exactly the checks R2
    applies, so a divergence is reported here rather than swallowed by the
    adapter's ``None``.
    """
    ids, completion = _complete()
    descriptor = _descriptor_for(database, completion["result_id"])

    from backend.app.term1 import models as m

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        result_row = session.get(m.InferenceResult, completion["result_id"])
        assert result_row is not None

        # the five bindings R2 cross-checks
        assert descriptor["assessment_id"] == assessment.assessment_id
        assert descriptor["snapshot_id"] == assessment.snapshot_id
        assert descriptor["result_id"] == result_row.result_id
        assert descriptor["result_sha256"] == result_row.result_sha256
        assert assessment.current_result_id == result_row.result_id

        # and the snapshot digest matches the persisted snapshot, not the result
        assert descriptor["snapshot_sha256"] == snapshot.snapshot_sha256
    finally:
        session.close()


def test_the_descriptor_binding_fingerprint_matches_r2_expectation(app_db, database):
    """R2 recomputes this fingerprint and refuses a mismatch.

    The contract is: sha256 of the canonical JSON of the five identity fields. If
    the adapter handed R2 a descriptor whose binding disagreed with the rows, R2's
    ``patient_b_provenance_binding_mismatch`` would fire. Asserting it here means
    the seam is proven at the fingerprint level, not just field by field.
    """
    ids, completion = _complete()
    descriptor = _descriptor_for(database, completion["result_id"])

    from backend.app.term1 import models as m

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        result_row = session.get(m.InferenceResult, completion["result_id"])
        expected = {
            "assessment_id": assessment.assessment_id,
            "snapshot_id": snapshot.snapshot_id,
            "snapshot_sha256": snapshot.snapshot_sha256,
            "result_id": result_row.result_id,
            "result_sha256": result_row.result_sha256,
        }
    finally:
        session.close()

    from term1_explanations.provenance import _canonical

    fingerprint = hashlib.sha256(
        _canonical(dict(**expected))
    ).hexdigest()
    # R2 computes the same thing from the SAME five values; the descriptor's own
    # copy of them must be those values.
    from_descriptor = {
        "assessment_id": descriptor["assessment_id"],
        "snapshot_id": descriptor["snapshot_id"],
        "snapshot_sha256": descriptor["snapshot_sha256"],
        "result_id": descriptor["result_id"],
        "result_sha256": descriptor["result_sha256"],
    }
    assert hashlib.sha256(_canonical(from_descriptor)).hexdigest() == fingerprint


# --------------------------------------------------------------------------- #
# 2. Fabricated identity -> R2 refuses -> nothing is served
# --------------------------------------------------------------------------- #


def test_a_fabricated_identity_yields_no_descriptor_at_the_served_boundary(
    app_db, database
):
    """The honest refusal, at the exact place a doctor read would reach it.

    A verified durable row exists, so the *mechanism* is satisfied. R2 still
    refuses, because the persisted identity is not the reviewed artifact. The
    adapter returns ``None`` — never a weaker descriptor and never a fabricated
    genuine one.
    """
    ids, completion = _complete()  # fabricated identity from the harness
    from backend.app.term1 import models as m

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        from backend.app.term1 import actual_integration as ai

        view = ai.result_view(session, assessment=assessment)
        assert view is not None
        assert view["model_id"] != REVIEWED_IDENTITY["model_id"]

        issued = explanation_adapter.evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot, result=view
        )
    finally:
        session.close()

    assert issued is None, (
        "R2 issued a descriptor for a fabricated artifact identity; the D-047 "
        "pin is not being enforced"
    )


def test_the_tri_state_classification_is_preserved_for_fabricated_content(
    app_db, database
):
    """``WITHHELD_UNVERIFIED`` and ``values_are_fabricated is None``.

    The served read must not claim the numbers are real, and must not claim they are
    fabricated either — the evidence cannot say. ``None`` is that honest third
    state.
    """
    from backend.app.term1 import models as m
    from backend.app.term1_c3_doctor_workflow import service as doctor_service

    ids, completion = _complete()
    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        from backend.app.term1 import actual_integration as ai

        view = ai.result_view(session, assessment=assessment)
        fields = doctor_service._evidence_fields(
            session=session, assessment=assessment, snapshot=snapshot,
            scientific=view,
        )
    finally:
        session.close()

    assert fields["presentation_evidence_class"] == "UNVERIFIED_UPSTREAM_PROVENANCE"
    assert fields["evidence_is_trusted_upstream"] is False
    assert fields["scientific_presentation"] == "WITHHELD_UNVERIFIED"
    assert fields["values_are_fabricated"] is None


# --------------------------------------------------------------------------- #
# 3. Reviewed-shaped identity -> the seam carries it to GENUINE
# --------------------------------------------------------------------------- #


def test_a_reviewed_shape_identity_reaches_the_genuine_class(app_db, database):
    """The positive direction: the seam is COMPLETE, not merely safe.

    With the four identity fields set to the reviewed values, the same durable
    descriptor passes R2's D4 issuer and yields GENUINE_EDUCATIONAL_INFERENCE with
    ``trusted_upstream=True`` and the D4 basis.

    This proves the integration reaches the genuine class. It does NOT establish that
    a model executed, and nothing is served from it in an operational path: the
    substitution is confined to this disposable test database, exactly as the
    accepted D4-R3 fixture pattern does. Labelled FIXTURE-class, not real.
    """
    ids, completion = _complete(identity=REVIEWED_IDENTITY)
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1 import models as m

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        view = ai.result_view(session, assessment=assessment)
        assert view is not None, "the read boundary refused the rewritten row"
        assert view["model_id"] == REVIEWED_IDENTITY["model_id"]

        issued = explanation_adapter.evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot, result=view
        )
    finally:
        session.close()

    assert issued is not None, (
        "the D4 descriptor did not reach IBEE-R2's issuer; the integration is "
        "incomplete"
    )
    assert issued.classification == "GENUINE_EDUCATIONAL_INFERENCE"
    assert issued.trusted_upstream is True
    from term1_explanations.provenance import D4_PROVENANCE_BASIS

    assert issued.basis == D4_PROVENANCE_BASIS
    # the fingerprint R2 computed is a canonical sha256 over the bound rows
    assert isinstance(issued.binding_fingerprint, str)
    assert len(issued.binding_fingerprint) == 64


def test_the_genuine_descriptor_is_what_patient_b_requires(app_db, database):
    """The same descriptor is acceptable to R2's Patient B evidence gate.

    ``patient_b._require_d4_evidence`` demands exactly: classification
    GENUINE, basis D4_PROVENANCE_BASIS, and a binding fingerprint matching the five
    bound values. If the doctor path issued a descriptor Patient B would reject, the
    two reads would disagree about the same result.
    """
    ids, completion = _complete(identity=REVIEWED_IDENTITY)
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1 import models as m

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        view = ai.result_view(session, assessment=assessment)
        issued = explanation_adapter.evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot, result=view
        )
        projected = explanation_adapter.project_snapshot(
            assessment=assessment, snapshot=snapshot
        )
        assessment_row = {
            "assessment_id": assessment.assessment_id,
            "snapshot_id": assessment.snapshot_id,
            "status": assessment.status,
            "current_result_id": assessment.current_result_id,
        }
    finally:
        session.close()

    from term1_explanations.patient_b import _require_d4_evidence

    evidence = _require_d4_evidence(
        issued, snapshot=projected, assessment=assessment_row, result=dict(view)
    )
    assert evidence.classification == "GENUINE_EDUCATIONAL_INFERENCE"


# --------------------------------------------------------------------------- #
# 4. Tampering, absence and misbinding all withhold
# --------------------------------------------------------------------------- #


def test_an_altered_evidence_row_withholds(app_db, database):
    """The descriptor is only issued from a row whose own digest verifies."""
    ids, completion = _complete(identity=REVIEWED_IDENTITY)
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE result_id = :r"
            ),
            {"r": completion["result_id"]},
        ).mappings().first()
    )
    tampered = {**row, "fence_token_sha256": "0" * 64}
    with pytest.raises(ev.EvidenceRefused):
        ev.r2_provenance_descriptor(tampered)


def test_missing_evidence_withholds_even_with_the_reviewed_identity(app_db, database):
    """A correct-looking result with NO evidence row must not be served.

    The identity being right does not make the execution provable. This is the case
    that a naive implementation would get wrong by inferring provenance from the
    artifact identity alone — which Central explicitly prohibited.
    """
    ids, stored, digest = _prepare()
    stored = {**stored, **REVIEWED_IDENTITY}
    from backend.app.term1 import constants
    from backend.app.term1.crypto import sha256_hex
    from backend.app.term1.idempotency import canonical_public

    digest = sha256_hex(
        canonical_public({key: stored[key] for key in constants.RESULT_STORED_KEYS})
    )
    # complete WITHOUT evidence -> the table exists, so this is refused outright
    from backend.app.term1.actual_integration import ActualIntegrationRefusal

    with pytest.raises(ActualIntegrationRefusal):
        harness._complete(database, ids, stored, digest, receipt=None)
    import sqlalchemy

    count = database.engine.connect().execute(
        sqlalchemy.text("SELECT COUNT(*) FROM inference_result")
    ).scalar_one()
    assert count == 0, "a result was committed without its execution evidence"
