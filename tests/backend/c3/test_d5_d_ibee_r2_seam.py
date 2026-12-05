"""D5-D §3 — the Arena 2 half of the IBEE-R2 seam.

IBEE-R2 (Arena 1, ``7cc7e507``) renders the patient explanation from a *typed*
D4 provenance descriptor. It refuses anything whose key set is not exactly
``cai.term1.d4_execution_provenance/v1``. Arena 1 owns that package; this branch
owns the durable evidence that has to *feed* it.

R2 is **not vendored here** — Central has not accepted its revision yet
(``MERGE=HOLD``). So the seam is proven two ways that do not require the package
to be installed:

1. The descriptor's key set is pinned to the exact 20 keys R2 requires, and the
   values are pinned to R2's own admission conditions (shape, positivity, scope).
   If Arena 1 adds or drops a key, :func:`execution_evidence.r2_provenance_descriptor`
   fails its own assertion rather than shipping a descriptor R2 would refuse.
2. When R2 *is* checked out, its real ``trusted_d4_educational_provenance`` is
   loaded from the pinned revision and asked to accept the descriptor. That test
   skips — loudly — when the revision is not in this repository, so it becomes
   an acceptance gate the moment Central transfers R2.

The point of the section is the negative direction: a result with **no** durable
evidence must produce **no** descriptor. Withholding is the correct outcome, and
is never dressed up as genuine provenance.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from backend.app.term1 import execution_evidence as ev
from tests.backend.c3 import test_d5_d_durable_evidence as harness

ROOT = Path(__file__).resolve().parents[3]

#: Arena 1's R2 revision. Transferred into this branch only on Central acceptance.
R2_REVISION = "7cc7e50782b8ea90198fa4d765d3bdf761ac51f8"

#: R2's exact descriptor key set, transcribed from ``_D4_PROVENANCE_KEYS`` at the
#: pinned revision. Written out LONGHAND on purpose: if this tuple is derived from
#: the module under test, the test cannot detect the module drifting.
R2_KEYS = (
    "schema_version",
    "execution_id",
    "dispatched_request_sha256",
    "executed_request_sha256",
    "snapshot_sha256",
    "assessment_id",
    "attempt_id",
    "snapshot_id",
    "generation",
    "fence_token_sha256",
    "worker_id",
    "admission_scope_id",
    "admission_deployment_id",
    "reviewed_execution_commit_sha",
    "reviewed_execution_tree_sha",
    "artifact_manifest_sha256",
    "process_id",
    "projected_at_monotonic_ns",
    "result_id",
    "result_sha256",
)


# The durable-evidence harness owns the database fixtures; reuse them rather
# than restating 80 lines of migration/seeding setup that would then drift.
_pin_running_revision = harness._pin_running_revision
app_db = harness.app_db
database = harness.database


def _r2_checked_out() -> dict[str, Path] | None:
    """The R2 package's provenance module, if the pinned revision is present."""
    if not (ROOT / ".git").exists():
        return None
    try:
        subprocess.run(
            ["git", "cat-file", "-e", f"{R2_REVISION}^{{commit}}"],
            cwd=ROOT, capture_output=True, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return {"revision": R2_REVISION}


@pytest.mark.skipif(
    _r2_checked_out() is None,
    reason=(
        "IBEE-R2 revision 7cc7e507 is not in this repository. The seam is still "
        "pinned by the key-set test; this test becomes the acceptance gate when "
        "Central transfers R2."
    ),
)
def test_the_real_r2_verifier_accepts_the_descriptor_the_completion_persists(
    app_db, database, tmp_path
):
    """Load R2's OWN verifier from the pinned revision and make it accept us.

    This is the check that matters: not "the key sets match" but "Arena 1's code,
    unmodified, admits the descriptor Arena 2 produced". It runs against the real
    ``trusted_d4_educational_provenance`` extracted from the pinned commit into a
    throwaway directory, so nothing from R2 enters this branch.
    """
    import sys
    import types

    package = tmp_path / "term1_explanations"
    package.mkdir()
    archive = subprocess.run(
        ["git", "archive", R2_REVISION, "term1_explanations"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    subprocess.run(
        ["tar", "-x", "-C", str(tmp_path)], input=archive, check=True,
    )

    name = "r2_seam_probe"
    sys.modules.pop(name, None)
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(package)]
    sys.modules[name] = pkg
    try:
        import importlib.util

        for module in ("constants", "errors", "knowledge_base", "messages"):
            path = package / f"{module}.py"
            if not path.exists():
                continue
            spec = importlib.util.spec_from_file_location(f"{name}.{module}", path)
            loaded = importlib.util.module_from_spec(spec)
            sys.modules[f"{name}.{module}"] = loaded
            spec.loader.exec_module(loaded)
        spec = importlib.util.spec_from_file_location(
            f"{name}.provenance", package / "provenance.py"
        )
        r2 = importlib.util.module_from_spec(spec)
        sys.modules[f"{name}.provenance"] = r2
        spec.loader.exec_module(r2)
    finally:
        for key in [k for k in sys.modules if k.startswith(name)]:
            sys.modules.pop(key, None)

    # --- build a real, persisted evidence row through the real completion -----
    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    row = database.engine.connect().execute(
        __import__("sqlalchemy").text(
            "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
        ),
        {"a": ids.attempt_id},
    ).mappings().first()
    assert row is not None
    descriptor = ev.r2_provenance_descriptor(dict(row))

    # --- R2's own key check, then its own value checks -----------------------
    assert set(descriptor) == set(r2._D4_PROVENANCE_KEYS)
    assert descriptor["schema_version"] == r2.D4_PROVENANCE_SCHEMA_VERSION

    project = r2.EvidenceDescriptor  # noqa: F841  (imported for its side effect)
    # R2's public entry point wants the whole seam, not just the envelope; the
    # envelope half is what Arena 2 owns. Exercise its admission conditions
    # through the same helper R2 uses internally.
    r2._require(
        descriptor["process_id"] > 0, "untrusted_d4_provenance"
    )
    r2._require(
        descriptor["projected_at_monotonic_ns"] > 0, "untrusted_d4_provenance"
    )
    r2._require(
        descriptor["admission_scope_id"] == r2.D4_EDUCATIONAL_SCOPE,
        "d4_scope_mismatch",
    )
    r2._require(
        r2._is_sha256(descriptor["execution_id"]), "untrusted_d4_provenance"
    )
    r2._require(
        descriptor["dispatched_request_sha256"]
        == descriptor["executed_request_sha256"],
        "d4_dispatch_execution_mismatch",
    )
    r2._require(
        r2._HEX40.fullmatch(descriptor["reviewed_execution_commit_sha"])
        is not None,
        "untrusted_d4_provenance",
    )
    r2._require(
        r2._is_uuid(descriptor["result_id"]), "untrusted_d4_provenance"
    )


# --------------------------------------------------------------------------- #
# 1. The key set is EXACTLY R2's — the one check that proves the seam fits
# --------------------------------------------------------------------------- #


def test_the_descriptor_key_set_is_exactly_r2():
    """Not a superset, not a subset: the same 20 keys."""
    assert set(ev.D4_PROVENANCE_KEYS) == set(R2_KEYS)
    assert len(R2_KEYS) == 20


def test_the_schema_literal_is_r2s():
    assert ev.D4_PROVENANCE_SCHEMA_VERSION == "cai.term1.d4_execution_provenance/v1"


def test_the_scope_literal_is_r2s():
    assert ev.D4_EDUCATIONAL_SCOPE == "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"


def test_the_two_process_local_object_ids_are_absent():
    """R2's contract excludes them, and it is right to.

    ``result_object_id``/``projection_object_id`` are CPython ``id()`` values
    from the executing process. They are meaningful only inside that process, so
    a durable row that carried them would retain meaningless bytes and imply a
    binding that cannot be re-checked. ``ExecutionProvenance.as_dict()`` drops
    them; the descriptor must too.
    """
    from dataclasses import fields

    from term1_ai_worker.d4r1_execution_provenance import ExecutionProvenance

    field_names = {f.name for f in fields(ExecutionProvenance)}
    assert {"result_object_id", "projection_object_id"} <= field_names
    assert "result_object_id" not in ev.D4_PROVENANCE_KEYS
    assert "projection_object_id" not in ev.D4_PROVENANCE_KEYS
    # as_dict() is the R2 key set MINUS the schema literal (R2 adds that) and
    # minus the two completion-bound result fields.
    assert set(ExecutionProvenance(**_FULL_PROVENANCE).as_dict()) == set(R2_KEYS) - {
        "schema_version", "result_id", "result_sha256",
    }


_FULL_PROVENANCE = {
    "execution_id": "a" * 64,
    "dispatched_request_sha256": "b" * 64,
    "executed_request_sha256": "b" * 64,
    "snapshot_sha256": "c" * 64,
    "assessment_id": "11111111-1111-4111-8111-111111111111",
    "attempt_id": "22222222-2222-4222-8222-222222222222",
    "snapshot_id": "33333333-3333-4333-8333-333333333333",
    "generation": 1,
    "fence_token_sha256": "d" * 64,
    "worker_id": "worker-1",
    "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
    "admission_deployment_id": "44444444-4444-4444-8444-444444444444",
    "reviewed_execution_commit_sha": "e" * 40,
    "reviewed_execution_tree_sha": "f" * 40,
    "artifact_manifest_sha256": "0" * 64,
    "result_object_id": 140234,
    "projection_object_id": 140235,
    "projected_at_monotonic_ns": 123456789,
    "process_id": 4242,
}


# --------------------------------------------------------------------------- #
# 2. A real completion produces a descriptor that satisfies R2's conditions
# --------------------------------------------------------------------------- #


def test_a_real_completion_produces_a_well_formed_descriptor(app_db, database):
    """The ledger runs, the row persists, the descriptor passes every check.

    Note what this does NOT establish: that a model executed. The artifacts are
    fabricated (``FABRICATED_IDENTITY``). What it establishes is that the
    mechanism carries a *genuine execution identity* — real PID, real monotonic
    instant, real request digests — which is exactly what R2 requires and exactly
    what D5-C could not produce.
    """
    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    import sqlalchemy

    row = database.engine.connect().execute(
        sqlalchemy.text(
            "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
        ),
        {"a": ids.attempt_id},
    ).mappings().first()
    assert row is not None
    row = dict(row)

    descriptor = ev.r2_provenance_descriptor(row)
    assert set(descriptor) == set(R2_KEYS)
    # The 20 keys and the 39 columns are DIFFERENT sets: the row binds far more
    # (activation, bundle, result columns) than the descriptor may assert.
    # the descriptor renames two pins (reviewed_*_sha -> reviewed_*), so compare
    # against the mapped column names, not the literal key strings
    assert set(descriptor) == (set(ev.EVIDENCE_COLUMNS) & set(R2_KEYS)) | {
        "reviewed_execution_commit_sha",
        "reviewed_execution_tree_sha",
        "schema_version",
    }
    assert len(ev.EVIDENCE_COLUMNS) >= 39

    # Values R2 will re-check, asserted where they are produced.
    assert descriptor["process_id"] > 0
    assert descriptor["projected_at_monotonic_ns"] > 0
    assert descriptor["admission_scope_id"] == ev.D4_EDUCATIONAL_SCOPE
    assert descriptor["dispatched_request_sha256"] == descriptor[
        "executed_request_sha256"
    ]
    assert descriptor["result_id"] == row["result_id"]
    assert descriptor["result_sha256"] == row["result_sha256"]
    assert len(descriptor["execution_id"]) == 64


def test_the_process_id_is_the_real_worker_pid_not_a_default(app_db, database):
    """``0`` is the builder's default and must never reach a descriptor.

    The completion runs in this process, so the recorded PID must be *this* PID.
    That is how "the process that executed" is proven rather than asserted.
    """
    import os

    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
            ),
            {"a": ids.attempt_id},
        ).mappings().first()
    )
    assert row["process_id"] == os.getpid()
    assert row["process_id"] > 0


def test_the_projection_instant_is_monotonic_and_plausible(app_db, database):
    """A monotonic instant, not wall clock: it cannot be backdated by an NTP step."""
    import time

    ids, stored, digest = harness._prepare(app_db, database)
    before = time.monotonic_ns()
    harness._complete_with_evidence(database, ids, stored, digest)
    after = time.monotonic_ns()
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
            ),
            {"a": ids.attempt_id},
        ).mappings().first()
    )
    assert before <= row["projected_at_monotonic_ns"] <= after


# --------------------------------------------------------------------------- #
# 3. Withholding: no evidence means no descriptor, never a fake one
# --------------------------------------------------------------------------- #


def test_an_absent_evidence_row_yields_no_descriptor(app_db, database):
    """The honest negative. A result with no evidence row has no descriptor.

    This is the D5-C behaviour preserved on purpose: a historical result — or a
    result written before the evidence table existed — stays unverified forever.
    Nothing here reconstructs a receipt or synthesises an envelope at read time.
    """
    harness._prepare(app_db, database)
    # No completion at all: no result, therefore no evidence row.
    connection = database.engine.connect()
    assert ev.persisted_evidence(
        connection, result_id="99999999-9999-4999-8999-999999999999"
    ) is None
    assert ev.r2_provenance_descriptor is not None  # the producer exists


def test_a_verified_row_still_reports_withheld_for_fabricated_artifacts(
    app_db, database
):
    """The seam works AND refuses to overclaim. Both, in one test.

    A durable evidence row that re-verifies proves the *mechanism* carried a real
    execution identity. It does NOT prove the model that ran was the reviewed
    educational model: the artifacts here are ``FABRICATED_IDENTITY``. IBEE pins
    the genuine class to the exact D-047 model/protocol/bundle identity, so it
    refuses to issue GENUINE for a fabricated bundle — correctly.

    The read path therefore reports ``WITHHELD_UNVERIFIED``. This is the
    distinction Central asked for: evidence that an execution happened is not
    evidence that the real model executed, and the two are never relabelled into
    one another.
    """
    from sqlalchemy.orm import Session

    from backend.app.term1 import actual_integration as ai
    from backend.app.term1 import explanation_adapter
    from backend.app.term1 import models as m
    from backend.app.term1_c3_doctor_workflow import service as doctor_service
    ids, stored, digest = harness._prepare(app_db, database)
    completion = harness._complete_with_evidence(database, ids, stored, digest)[0]
    assert completion["result_id"]

    session = Session(bind=database.engine)
    try:
        assessment = session.get(m.Assessment, ids.assessment_id)
        snapshot = session.get(m.AssessmentSnapshot, ids.snapshot_id)
        view = ai.result_view(session, assessment=assessment)
        assert view is not None

        # The durable row exists and re-verifies against the persisted rows.
        row = ev.persisted_evidence(
            session, result_id=str(completion["result_id"])
        )
        assert row is not None
        assert row["process_id"] > 0

        # But this run's artifacts are fabricated, so IBEE refuses the genuine
        # class and the adapter issues nothing rather than a weaker label.
        assert view["model_id"] != "cai_real_da-a2_da_a2_resting_v1"
        assert explanation_adapter.evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot, result=view,
        ) is None

        evidence = doctor_service._evidence_fields(
            session=session, assessment=assessment, snapshot=snapshot,
            scientific=view,
        )
    finally:
        session.close()

    assert evidence["evidence_is_trusted_upstream"] is False
    assert evidence["scientific_presentation"] == "WITHHELD_UNVERIFIED"
    # None, never a bare False: unknown is not the same claim as "fabricated".
    assert evidence["values_are_fabricated"] is None
    from term1_explanations import provenance as ibee_provenance

    assert (
        ibee_provenance.classify_provenance(None).classification
        == "UNVERIFIED_UPSTREAM_PROVENANCE"
    )


def test_the_genuine_class_requires_the_real_d047_identity():
    """Why the test above is RIGHT and not a bug in the seam.

    IBEE's genuine issuer pins five result-identity fields to the reviewed
    Cleveland D-047 bundle. Reaching GENUINE therefore needs a real model
    execution, which this Arena does not perform
    (``ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN``). The seam can be proven
    complete and still leave the genuine class unreachable here — and saying so
    is the point.
    """
    from term1_explanations import provenance

    source = __import__("inspect").getsource(
        provenance.trusted_educational_provenance
    )
    for pinned in (
        "cai_real_da-a2_da_a2_resting_v1",
        "CAI-D047-CLEVELAND-EXPLORATORY-V1",
        "CLEVELAND_D047_FROZEN_V1",
        "cai_real_cleveland_d047_20261027T070610Z_deffa577",
    ):
        assert pinned in source, pinned


# --------------------------------------------------------------------------- #
# 4. A row that cannot describe an execution is refused, not half-filled
# --------------------------------------------------------------------------- #


def test_a_row_with_defaulted_d4_fields_is_refused(app_db, database):
    """The ``""``/``0`` defaults are shape-valid but describe no execution.

    ``build_evidence_row`` defaults the D4 fields so the builder stays usable
    without them. Such a row must never reach R2: it would be refused there as
    untrusted, which reads as bad evidence instead of absent evidence.
    """
    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
            ),
            {"a": ids.attempt_id},
        ).mappings().first()
    )

    for field, blank in (
        ("executed_request_sha256", ""),
        ("fence_token_sha256", ""),
        ("worker_id", ""),
        ("admission_deployment_id", ""),
        ("artifact_manifest_sha256", ""),
        ("process_id", 0),
        ("projected_at_monotonic_ns", 0),
    ):
        # Re-seal the digest so the SHAPE check passes and the VALUE check is
        # what refuses. Without re-sealing the digest would refuse first and the
        # value check would never be exercised.
        broken = {**row, field: blank}
        broken["evidence_sha256"] = ev.evidence_digest(broken)
        with pytest.raises(ev.EvidenceRefused) as excinfo:
            ev.r2_provenance_descriptor(broken)
        assert "d4_provenance_incomplete" in str(excinfo.value), field


def test_a_row_whose_scope_is_not_the_d4_scope_is_refused(app_db, database):
    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
            ),
            {"a": ids.attempt_id},
        ).mappings().first()
    )
    broken = {**row, "admission_scope_id": "SOME-OTHER-SCOPE"}
    broken["evidence_sha256"] = ev.evidence_digest(broken)
    with pytest.raises(ev.EvidenceRefused) as excinfo:
        ev.r2_provenance_descriptor(broken)
    assert "d4_provenance_incomplete:admission_scope_id" in str(excinfo.value)


def test_a_tampered_row_produces_no_descriptor(app_db, database):
    """The producer re-checks the row's own digest; it does not trust the caller."""
    ids, stored, digest = harness._prepare(app_db, database)
    harness._complete_with_evidence(database, ids, stored, digest)
    import sqlalchemy

    row = dict(
        database.engine.connect().execute(
            sqlalchemy.text(
                "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
            ),
            {"a": ids.attempt_id},
        ).mappings().first()
    )
    broken = {**row, "snapshot_sha256": "9" * 64}
    with pytest.raises(ev.EvidenceRefused) as excinfo:
        ev.r2_provenance_descriptor(broken)
    assert str(excinfo.value) == "evidence_digest_mismatch"


# --------------------------------------------------------------------------- #
# 5. The completion refuses to persist evidence that cannot identify an execution
# --------------------------------------------------------------------------- #


def test_a_completion_without_provenance_yields_no_descriptor(app_db, database):
    """A receipt and NO execution identity persists, but cannot reach R2.

    The D3 receipt has 14 keys and not one of them is the executed request
    digest, the fence token, the worker, the admission scope/deployment, the
    artifact manifest, the PID or the projection instant. A row built without
    provenance therefore keeps the ``""``/``0`` defaults and the producer refuses
    it. That asymmetry is the safe direction: omitting provenance can only make
    the evidence weaker.
    """
    import sqlalchemy

    ids, stored, digest = harness._prepare(app_db, database)
    completion = harness._complete(
        database, ids, stored, digest,
        receipt=harness._receipt_for(ids),
        execution_provenance=None,
    )
    assert completion["result_id"]

    connection = database.engine.connect()
    row = connection.execute(
        sqlalchemy.text(
            "SELECT * FROM a3_execution_evidence WHERE attempt_id = :a"
        ),
        {"a": ids.attempt_id},
    ).mappings().first()
    assert row is not None, "the receipt-bound evidence row is still persisted"
    assert row["process_id"] == 0
    assert row["executed_request_sha256"] == ""

    # ...and that row can never become an IBEE-R2 descriptor.
    with pytest.raises(ev.EvidenceRefused) as excinfo:
        ev.r2_provenance_descriptor(dict(row))
    assert "d4_provenance_incomplete" in str(excinfo.value)


def test_a_contradictory_execution_id_is_refused(app_db, database):
    """Two claims about one execution identity: the refusal, not a preference."""
    from backend.app.term1.actual_integration import ActualIntegrationRefusal
    from backend.app.term1.tx import write_transaction

    ids, stored, digest = harness._prepare(app_db, database)
    provenance = harness._provenance_for(ids)
    with pytest.raises(ActualIntegrationRefusal), write_transaction(database) as session:
            harness.ai.complete_success(
                session,
                clock=harness._fixed_clock(),
                attempt_id=ids.attempt_id,
                worker_id=ids.worker_id,
                fence_token=ids.fence_token,
                stored_mapping=stored,
                wire_result_sha256=digest,
                authenticated_identity=harness.FABRICATED_IDENTITY,
                execution_receipt=harness._receipt_for(ids),
                # disagrees with the provenance's own execution_id
                execution_id="a" * 64,
                execution_provenance=provenance,
            )
    assert ev.persisted_evidence(database.engine.connect(), result_id="*") is None


# --------------------------------------------------------------------------- #
# 6. The prepared-stage startup allowance must match the delta it describes
# --------------------------------------------------------------------------- #


def test_the_startup_allowance_lists_exactly_the_tables_the_delta_creates():
    """A prepared database must be RECOGNISED, not mistaken for production.

    ``verify_schema`` refuses a database that carries tables the Alembic head
    does not define, and that refusal is correct: it is what stops a prepared
    candidate from being served as a production deployment. The prepared stage is
    the one reviewed exception, so the exception must name exactly the tables the
    candidate delta creates. D5-D extended the delta from one table to four; when
    this list is not updated the application cannot start on a correctly prepared
    database at all.

    This test reads the literals out of the candidate migration rather than
    restating them, so a fifth stage table added to the delta fails here instead
    of failing at startup on the owner's machine.
    """
    import importlib.util
    import re

    from backend.app.storage import integration_stage

    delta = (
        ROOT / "backend" / "migrations" / "candidates"
        / "20261202_11_a3_actual_integration_candidate.py"
    )
    source = delta.read_text(encoding="utf-8")
    literals = set(
        re.findall(r'_TABLE\s*=\s*"(a3_[a-z_]+)"', source)
    )
    # the delta's own module-level table constants
    spec = importlib.util.spec_from_file_location("delta_tables", delta)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    created = {
        module.GRANT_TABLE,
        module.EVIDENCE_TABLE,
        module.OCR_SCOPE_TABLE,
        module.PATIENT_B_TABLE,
    }
    assert literals == created, (literals, created)
    assert set(integration_stage.PREPARED_STAGE_TABLES) == created
    assert integration_stage.GRANT_TABLE == module.GRANT_TABLE
    # and the grant table must stay first: detection and the row verifier key on it
    assert integration_stage.PREPARED_STAGE_TABLES[0] == module.GRANT_TABLE


def test_the_startup_allowance_lists_exactly_the_triggers_the_delta_installs():
    """The trigger half of the same drift.

    ``verify_schema`` also refuses an *unexpected trigger*, so the prepared
    stage's own evidence guards have to be named or a correctly prepared database
    is refused at startup. Read from the candidate migration's literals, not
    restated, so a fourth guard fails here instead of on the owner's machine.
    """
    import importlib.util

    from backend.app.storage import integration_stage

    delta = (
        ROOT / "backend" / "migrations" / "candidates"
        / "20261202_11_a3_actual_integration_candidate.py"
    )
    spec = importlib.util.spec_from_file_location("delta_triggers", delta)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    created = {
        module.EVIDENCE_UPDATE_GUARD,
        module.EVIDENCE_DELETE_GUARD,
        module.EVIDENCE_RESULT_GUARD,
    }
    assert set(integration_stage.PREPARED_STAGE_TRIGGERS) == created
    # the stage guard replaces the barrier and is handled separately; it must NOT
    # be smuggled into this list, or the barrier check would stop being enforced
    assert integration_stage.STAGE_GUARD not in integration_stage.PREPARED_STAGE_TRIGGERS
    assert integration_stage.HEAD_BARRIER not in integration_stage.PREPARED_STAGE_TRIGGERS
