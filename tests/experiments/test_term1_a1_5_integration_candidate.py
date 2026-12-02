"""A1.5 — AI integration candidate: the complete positive path, exercised on
DISPOSABLE synthetic fabric with a FABRICATED TRAINED BUNDLE.

Evidence class (binding): Linux synthetic, Python 3.11.2, fabricated material.
This is implementation-wiring evidence ONLY. It is NOT A2, NOT A3, NOT B, NOT
admission, NOT custody of any real artifact, NOT production publication and
NOT a clinical claim. The operational disabled worker still answers every live
request ``503 real_ai_not_authorized``; the migrated application database
still carries ``tr_result_insert_forbidden`` unconditionally; the production
publication integration remains BLOCKED pending a separate owner decision and
a reviewed A3-class migration.

What this suite proves, end to end, with the ACCEPTED components reused
unchanged (A1.3 isolated worker/IPC/harness, proposed scientific wire +
backend validator, C2 snapshot-digest discipline, TX-R2 corrected completion
transaction):

1. An immutable snapshot is fabricated with the REAL C2 digest functions and
   the wire request can ONLY be built from it (divergence refuses pre-dispatch).
2. A real separate worker process performs the actual prediction,
   calibration, grouped SHAP and quality-controlled LIME computation on a
   fabricated trained package, across authenticated bounded loopback IPC.
3. The backend validates the ACTUAL received response bytes against the
   independently authenticated artifact boundary.
4. The validated §5.3 mapping is published ATOMICALLY and DURABLY on the
   disposable fabric: exact bindings, live lease/generation/worker/fence,
   consent+assignment reauthorization, durable independently established
   high-water, exactly-once completion, atomic result/attempt/assessment/audit
   consistency, scientific payload digest binding.
5. Projections are correct: patient STRICTLY status-only; doctor research
   output only over a current assignment, rebuilt from the persisted
   digest-verified payload, always carrying the mandatory RESEARCH_ONLY
   interpretation and clinical_use_authorized=false.
6. The production barrier is INTACT on a genuinely migrated disposable
   database: a direct result insert is refused by
   ``tr_result_insert_forbidden`` (the candidate has no bypass and needs
   none); operational import roots stay inert.
"""
from __future__ import annotations

import ast
import json
import sqlite3
import uuid
from pathlib import Path

import pytest

from backend.app.term1 import constants as c2_constants
from tests.backend.term1_c2 import synthetic_publication_harness as synth
from term1_ai_worker import integration_candidate as cand
from term1_ai_worker import synthetic_ipc_harness as harness

REPO_ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'cd' * 32
CLOCK_NOW = 1100  # synthetic clock sample; lease_until seeds at 1600


@pytest.fixture(scope='module')
def package(tmp_path_factory):
    """The FABRICATED TRAINED BUNDLE (A1.3 discipline: genuinely trained
    synthetic D-047-profile package, test-only signing key)."""
    root = tmp_path_factory.mktemp('a15_integration_artifact')
    return harness.build_synthetic_development_package(root)


@pytest.fixture()
def fabric(tmp_path):
    path = tmp_path / 'a15_fabric.sqlite3'
    db = synth.SyntheticCompletionDatabase(path)
    try:
        yield path, db
    finally:
        db.close()


def _ids():
    return cand.fabricated_ids()


def _run(fabric, package, ids=None, *, clock=None, **kwargs):
    path, db = fabric
    ids = ids or _ids()
    run = cand.run_candidate(db=db, package=package, token=TOKEN, ids=ids,
                             clock=clock or synth.MutableClock(CLOCK_NOW),
                             **kwargs)
    return path, db, ids, run


def _valid_stored(request, snapshot_sha256):
    """A fully valid 37-key §5.3 stored mapping built from the wire request
    bindings and fabricated scientific material (digest-consistent). Used by
    the high-water independence test to reach the in-transaction checks."""
    import hashlib
    import math

    def logit(p):
        return math.log(p / (1.0 - p))

    raw, cal = 0.4, 0.42
    stored = {key: request[key] for key in harness.BINDING_FIELDS
              if key not in ('fence_token', 'worker_id')}
    stored.update({
        'model_id': 'fabricated_synthetic_model', 'model_version': '0.0.1',
        'protocol_id': 'FABRICATED-PROTOCOL-V1',
        'execution_profile': 'FABRICATED_PROFILE_V1',
        'bundle_dir_name': 'fabricated_synth_bundle_v1',
        'manifest_sha256': 'b' * 64, 'source_sha256': 'c' * 64,
        'serving_eligibility': 'RESEARCH_ONLY',
        'clinical_use_authorized': False,
        'raw_model_score': raw, 'raw_model_log_odds': logit(raw),
        'calibrated_research_score': cal, 'calibrated_log_odds': logit(cal),
        'calibration_meta_json': {'intercept': 0.1, 'slope': 1.0,
                                  'input_link': 'exact_raw_log_odds',
                                  'fit_scope': 'FULL_DEVELOPMENT_OOF_FINAL',
                                  'development_prevalence': 0.5},
        'shap_json': {'method': 'linear_shap_interventional',
                      'attributions': {f: 0.0 for f in
                                       ('age', 'sex', 'cp', 'trestbps',
                                        'restecg')},
                      'sum_check_passed': True, 'max_abs_discrepancy': 0.0},
        'lime_json': None,
        'lime_meta_json': {'quality_status': 'QUALITY_NOT_MET',
                           'evidence': {'fabricated': True}},
        'fold_dispersion_json': {'min': 0.3, 'max': 0.5, 'mean': 0.4,
                                 'std': 0.05},
        'limitations_json': ['FABRICATED LIMITATION — synthetic test material'],
        'lime_status': 'WITHHELD_QUALITY_NOT_MET'})
    stored.update({target: hashlib.sha256(target.encode()).hexdigest()
                   for target in harness.SIBLINGS.values()})
    assert set(stored) == set(synth.SCIENTIFIC_KEYS)
    digest = hashlib.sha256(harness.canonical(stored)).hexdigest()
    return stored, digest


# --------------------------------------------------------------------------- #
# 1–4: the complete positive path
# --------------------------------------------------------------------------- #

def test_full_positive_path_publishes_atomically(fabric, package):
    path, db, ids, run = _run(fabric, package)
    assert run.status == 'PUBLISHED_CANDIDATE'
    assert db.verify_postconditions() == []
    # atomic consistency across all four stores + audit + anchor
    assert db.db.execute(
        'SELECT status, active_attempt_id, current_result_id FROM assessment '
        'WHERE assessment_id=?', (ids['assessment_id'],)).fetchone() == \
        ('INFERENCE_SUCCEEDED', None, run.result_row['result_id'])
    assert db.db.execute(
        'SELECT state FROM inference_attempt WHERE attempt_id=?',
        (ids['attempt_id'],)).fetchone()[0] == 'INFERENCE_SUCCEEDED'
    audits = db.db.execute(
        "SELECT event, subject, recorded_at FROM workflow_audit_event "
        'WHERE event=?', ('result_published',)).fetchall()
    assert audits == [('result_published', ids['attempt_id'], CLOCK_NOW)]
    # durable high-water advanced exactly once, inside the transaction
    assert db.db.execute(
        'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() \
        == (CLOCK_NOW, 1)
    # independent-connection verification (a third party sees the same truth)
    verifier = synth.connect_independent(path)
    attached = synth.SyntheticCompletionDatabase.attach(path)
    try:
        assert attached.verify_postconditions() == []
        row = verifier.execute(
            'SELECT scientific_sha256, result_sha256 FROM inference_result '
            'WHERE attempt_id=?', (ids['attempt_id'],)).fetchone()
        assert row[0] == run.wire_result_sha256
        import hashlib
        payload_digest = hashlib.sha256(
            harness.canonical(run.stored)).hexdigest()
        assert row[0] == payload_digest
        assert verifier.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        verifier.close()
        attached.close()


def test_scientific_payload_is_the_exact_validated_wire_mapping(fabric, package):
    path, db, ids, run = _run(fabric, package)
    verifier = synth.connect_independent(path)
    try:
        row = verifier.execute(
            'SELECT scientific_payload_json FROM inference_result').fetchone()
        persisted = json.loads(row[0])
        # byte-exact canonical re-encode equality against the validated mapping
        assert persisted == run.stored
        assert synth.h.canonical(persisted) == harness.canonical(run.stored)
    finally:
        verifier.close()
    # the persisted scientific mapping carries the real C2 bindings
    assert persisted['panel_id'] == c2_constants.PANEL_ID
    assert persisted['panel_version'] == c2_constants.PANEL_VERSION
    assert persisted['panel_contract_sha256'] == \
        c2_constants.PANEL_CONTRACT_SHA256
    assert persisted['schema_version'] == 'term1.c2.result/v1'
    assert persisted['source_kind'] == c2_constants.SOURCE_KIND_MANUAL
    assert persisted['assessment_id'] == ids['assessment_id']
    assert persisted['attempt_id'] == ids['attempt_id']
    assert persisted['snapshot_sha256'] == run.snapshot['snapshot_sha256']
    assert persisted['serving_eligibility'] == 'RESEARCH_ONLY'
    assert persisted['clinical_use_authorized'] is False


def test_exactly_once_completion_on_the_positive_path(fabric, package):
    path, db, ids, run = _run(fabric, package)
    with pytest.raises(ValueError):
        cand.complete_publication(
            db, request=run.request, stored=run.stored,
            wire_result_sha256=run.wire_result_sha256,
            clock=synth.MutableClock(CLOCK_NOW),
            result_id=ids['result_id'])
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 1
    assert db.db.execute(
        'SELECT last_time FROM synthetic_high_water').fetchone()[0] == CLOCK_NOW


# --------------------------------------------------------------------------- #
# 5: projections — patient strictly status-only; doctor gated + mandatory
# --------------------------------------------------------------------------- #

def test_patient_projection_is_strictly_status_only(fabric, package):
    path, db, ids, run = _run(fabric, package)
    projection = cand.project_patient(
        assessment_id=ids['assessment_id'], status='INFERENCE_SUCCEEDED',
        reason_code=None, created_at='2026-12-02T00:00:00Z',
        review_state='NOT_REVIEWED', result_row=run.result_row)
    assert projection['research_output'] is None
    serialized = harness.canonical(projection).decode('utf-8')
    for forbidden in ('calibrated_research_score', 'calibrated_log_odds',
                      'raw_model_score', 'shap', 'lime', 'exploratory_threshold',
                      'RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK'):
        assert forbidden not in serialized
    assert set(projection) == {'contract_version', 'assessment_id', 'status',
                               'reason_code', 'created_at', 'review_state',
                               'research_output'}


def test_doctor_projection_carries_verified_research_output(fabric, package):
    path, db, ids, run = _run(fabric, package)
    envelope = run.snapshot['envelope']
    projection = cand.project_doctor(
        assessment_id=ids['assessment_id'], status='INFERENCE_SUCCEEDED',
        reason_code=None, assignment_id=ids['assignment_id'],
        health_profile_id=ids['health_profile_id'],
        snapshot_id=ids['snapshot_id'],
        snapshot_sha256=run.snapshot['snapshot_sha256'],
        envelope=envelope, result_row=run.result_row, assignment_ok=True)
    output = projection['research_output']
    assert output['score_interpretation'] == \
        'RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK'
    assert output['serving_eligibility'] == 'RESEARCH_ONLY'
    assert output['clinical_use_authorized'] is False
    assert output['result_sha256'] == run.wire_result_sha256
    assert 0 < output['calibrated_research_score'] < 1
    assert output['shap']['method'] == 'linear_shap_interventional'
    assert output['lime_status'] in ('CERTIFIED', 'WITHHELD_QUALITY_NOT_MET')
    assert (output['lime'] is not None) == (output['lime_status'] == 'CERTIFIED')
    assert output['limitations'] == run.stored['limitations_json']
    assert set(output['sibling_sha256s']) == set(harness.SIBLINGS)
    # the research output was REBUILT FROM THE PERSISTED payload, not the
    # in-memory response: tampering with the persisted bytes must refuse
    db.db.execute(
        "UPDATE inference_result SET scientific_payload_json="
        "'{\"tampered\":true}' WHERE attempt_id=?", (ids['attempt_id'],))
    tampered_row = cand.read_result_row(db, ids['attempt_id'])
    with pytest.raises(cand.IntegrationRefusal) as excinfo:
        cand.project_doctor(
            assessment_id=ids['assessment_id'], status='INFERENCE_SUCCEEDED',
            reason_code=None, assignment_id=ids['assignment_id'],
            health_profile_id=ids['health_profile_id'],
            snapshot_id=ids['snapshot_id'],
            snapshot_sha256=run.snapshot['snapshot_sha256'],
            envelope=envelope, result_row=tampered_row, assignment_ok=True)
    assert excinfo.value.code == 'scientific_payload_digest_mismatch'


def test_doctor_projection_refuses_without_current_assignment(fabric, package):
    path, db, ids, run = _run(fabric, package)
    with pytest.raises(cand.IntegrationRefusal) as excinfo:
        cand.project_doctor(
            assessment_id=ids['assessment_id'], status='INFERENCE_SUCCEEDED',
            reason_code=None, assignment_id=ids['assignment_id'],
            health_profile_id=ids['health_profile_id'],
            snapshot_id=ids['snapshot_id'],
            snapshot_sha256=run.snapshot['snapshot_sha256'],
            envelope=run.snapshot['envelope'], result_row=run.result_row,
            assignment_ok=False)
    assert excinfo.value.code == 'assignment_not_current'


# --------------------------------------------------------------------------- #
# Snapshot immutability and dispatch binding
# --------------------------------------------------------------------------- #

def test_dispatch_refuses_any_divergence_from_the_immutable_snapshot(fabric,
                                                                      package):
    ids = _ids()
    snapshot = cand.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
        missing_reasons={}, source_kind=c2_constants.SOURCE_KIND_MANUAL)
    request = cand.build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=1, fence_token=ids['fence_token'],
        worker_id=ids['worker_id'])
    # hostile: the dispatch builder derives the request from the envelope it
    # is given — a mutated envelope fails the stored-digest check first.
    hostile = json.loads(harness.canonical(snapshot['envelope']))
    hostile['inputs']['age'] = 99
    with pytest.raises(cand.IntegrationRefusal) as excinfo:
        cand.build_dispatch_request(
            hostile, snapshot['snapshot_sha256'],
            snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
            generation=1, fence_token=ids['fence_token'],
            worker_id=ids['worker_id'])
    assert excinfo.value.code == 'snapshot_digest_mismatch'
    # hostile: a request whose inputs diverge from the immutable snapshot
    # (digest intact) is refused by the binding re-verification.
    diverging = json.loads(harness.canonical(request))
    diverging['inputs'] = dict(diverging['inputs'], age=99)
    with pytest.raises(cand.IntegrationRefusal) as excinfo:
        cand.verify_snapshot_binding(snapshot['envelope'],
                                     snapshot['snapshot_sha256'], diverging)
    assert excinfo.value.code == 'snapshot_input_mismatch'


def test_snapshot_uses_the_real_c2_digest_functions():
    ids = _ids()
    snapshot = cand.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
        missing_reasons={}, source_kind=c2_constants.SOURCE_KIND_MANUAL)
    from backend.app.term1.assessments import snapshot_digest
    from backend.app.term1.idempotency import canonical_public
    envelope = snapshot['envelope']
    # exact production key set (S1 snapshot pipeline shape)
    assert set(envelope) == {
        'schema_version', 'schema_sha256', 'assessment_id', 'patient_id',
        'assignment_id', 'consent_id', 'health_profile_id', 'panel',
        'source_contract_version', 'source_kind', 'inputs', 'units',
        'missing_reasons', 'provenance', 'attached_documents'}
    assert envelope['schema_version'] == c2_constants.SNAPSHOT_SCHEMA_VERSION
    from backend.app.term1.crypto import sha256_hex
    assert snapshot['snapshot_sha256'] == snapshot_digest(envelope)
    assert snapshot['snapshot_sha256'] == sha256_hex(canonical_public(envelope))


# --------------------------------------------------------------------------- #
# Fail-closed negatives on the fabric: nothing publishes
# --------------------------------------------------------------------------- #

def test_lease_expired_refuses_with_zero_residue(fabric, package):
    path, db = fabric
    ids = _ids()
    with pytest.raises(ValueError, match='lease_expired'):
        _run(fabric, package, ids=ids, clock=synth.MutableClock(1600))
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    assert db.db.execute(
        'SELECT last_time FROM synthetic_high_water').fetchone()[0] == -1


def test_consent_withdrawn_inside_lock_refuses(fabric, package):
    path, db = fabric
    ids = _ids()

    def withdraw(db_conn):
        db_conn.execute("UPDATE consent SET state='WITHDRAWN' WHERE consent_id=?",
                        (ids['consent_id'],))

    with pytest.raises(ValueError, match='consent_not_current'):
        cand.run_candidate(db=db, package=package, token=TOKEN, ids=ids,
                           clock=synth.MutableClock(CLOCK_NOW),
                           after_lock_acquired=withdraw)
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    assert db.row_audit()['workflow_audit_event']['count'] == 0


def test_assignment_revoked_inside_lock_refuses(fabric, package):
    path, db = fabric
    ids = _ids()

    def revoke(db_conn):
        db_conn.execute(
            "UPDATE assignment SET state='REVOKED' WHERE assignment_id=?",
            (ids['assignment_id'],))

    with pytest.raises(ValueError, match='assignment_not_current'):
        cand.run_candidate(db=db, package=package, token=TOKEN, ids=ids,
                           clock=synth.MutableClock(CLOCK_NOW),
                           after_lock_acquired=revoke)
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0


def test_durable_high_water_independence_at_integration_level(fabric, package):
    """The anchor is established by an INDEPENDENT authority connection and
    the full positive path still requires it (TX-R2-02 at integration level).
    """
    path, db = fabric
    ids = _ids()
    snapshot = cand.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
        missing_reasons={}, source_kind=c2_constants.SOURCE_KIND_MANUAL)
    db.seed(seed_high_water=False,
            assessment_id=ids['assessment_id'],
            attempt_id=ids['attempt_id'], snapshot_id=ids['snapshot_id'],
            patient_id=ids['patient_id'],
            assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
            worker_id=ids['worker_id'], fence_token=ids['fence_token'],
            generation=ids['generation'],
            snapshot_sha256=snapshot['snapshot_sha256'],
            panel_id=c2_constants.PANEL_ID,
            panel_version=c2_constants.PANEL_VERSION,
            panel_contract_sha256=c2_constants.PANEL_CONTRACT_SHA256)
    # without an anchor the completion refuses (pre-transaction scientific
    # validation passes first, proving the refusal is the anchor itself)
    request = cand.build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=1, fence_token=ids['fence_token'],
        worker_id=ids['worker_id'])
    stored, digest = _valid_stored(request, snapshot['snapshot_sha256'])
    with pytest.raises(ValueError, match='high_water_not_established'):
        cand.complete_publication(
            db, request=request, stored=stored,
            wire_result_sha256=digest, clock=synth.MutableClock(CLOCK_NOW))
    authority = synth.connect_independent(path)
    try:
        synth.establish_high_water(authority, now=1000, epoch=1)
    finally:
        authority.close()
    # the anchor exists now; a time regression refuses
    with pytest.raises(ValueError, match='high_water_rollback'):
        cand.complete_publication(
            db, request=request, stored=stored, wire_result_sha256=digest,
            clock=synth.MutableClock(900))
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    # and with the anchor honoured the same completion publishes
    cand.complete_publication(
        db, request=request, stored=stored, wire_result_sha256=digest,
        clock=synth.MutableClock(CLOCK_NOW))
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 1
    assert db.verify_postconditions() == []


def test_tampered_worker_response_never_publishes(fabric, package):
    """Component-level: a mutated success document fails backend validation;
    the fabric keeps zero residue."""
    path, db = fabric
    ids = _ids()
    snapshot = cand.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
        missing_reasons={}, source_kind=c2_constants.SOURCE_KIND_MANUAL)
    cand.seed_disposable_fabric(db, ids, snapshot=snapshot)
    request = cand.build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=1, fence_token=ids['fence_token'],
        worker_id=ids['worker_id'])
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)
    identity = {k: v for k, v in binding.items()
                if k not in ('calibration', 'sibling_sha256s')}
    binding_path = Path(package.root) / 'binding_tamper_test.json'
    binding_path.write_bytes(harness.canonical(binding))
    proc, port = cand.spawn_isolated_worker(package, binding_path=binding_path,
                                            token=TOKEN)
    try:
        status, body = cand.post_inference_request(port, request, token=TOKEN)
        assert status == 200
        doc = json.loads(body.decode('utf-8'))
        assert doc['status'] == 'PENDING_REVIEW'
        doc['calibrated_research_score'] = 0.99  # tamper in flight
        tampered = harness.canonical(doc)
        with pytest.raises(ValueError, match='invalid_response'):
            cand.validate_worker_response(
                request, 200, tampered, expected_identity=identity,
                sibling_sha256s=binding['sibling_sha256s'],
                trusted_calibration=binding['calibration'])
    finally:
        cand._terminate(proc)
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    assert db.row_audit()['workflow_audit_event']['count'] == 0


def _substituted_binding_fixture(fabric, package):
    """Shared setup: seeds a fabric, spawns the worker with a substituted
    (wrong-but-well-formed) expected binding, asserts the in-worker refusal
    before load and zero publication. Returns the substituted binding."""
    path, db = fabric
    ids = _ids()
    snapshot = cand.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
        missing_reasons={}, source_kind=c2_constants.SOURCE_KIND_MANUAL)
    cand.seed_disposable_fabric(db, ids, snapshot=snapshot)
    request = cand.build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=1, fence_token=ids['fence_token'],
        worker_id=ids['worker_id'])
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)
    substituted = json.loads(harness.canonical(binding))
    # flip one character of the pinned manifest digest
    pinned_manifest = binding['manifest_sha256']
    flipped = ('0' if pinned_manifest[0] != '0' else '1') + pinned_manifest[1:]
    substituted['manifest_sha256'] = flipped
    binding_path = Path(package.root) / 'binding_substituted.json'
    binding_path.write_bytes(harness.canonical(substituted))
    proc, port = cand.spawn_isolated_worker(package, binding_path=binding_path,
                                            token=TOKEN)
    try:
        status, body = cand.post_inference_request(port, request, token=TOKEN)
        doc = json.loads(body.decode('utf-8'))
        assert status == 200
        assert doc['status'] == 'INFERENCE_ERROR'
        assert doc['reason_code'] == 'worker_error'
    finally:
        cand._terminate(proc)
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    return substituted


def test_substituted_bundle_binding_refused_in_worker_before_load(fabric,
                                                                   package):
    """A wrong-but-well-formed expected binding refuses INSIDE the isolated
    worker before any deserialization; the backend sees only a failure shape
    and publishes nothing."""
    _substituted_binding_fixture(fabric, package)


def test_parent_side_independent_pin_refuses_before_spawn(fabric, package,
                                                           tmp_path):
    """The independently pinned expectation (as an earlier reviewed run would
    supply) refuses BEFORE any worker spawn — no process, no publication."""
    substituted = _substituted_binding_fixture(fabric, package)
    other = synth.SyntheticCompletionDatabase(tmp_path / 'other_fabric.sqlite3')
    try:
        with pytest.raises(cand.IntegrationRefusal) as excinfo:
            cand.run_candidate(db=other, package=package, token=TOKEN,
                               ids=_ids(), clock=synth.MutableClock(CLOCK_NOW),
                               expected_bundle_binding=substituted)
        assert excinfo.value.code == 'expected_artifact_binding_mismatch'
        assert other.db.execute(
            'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    finally:
        other.close()


def test_abstention_failure_shape_publishes_nothing(fabric, package):
    """Optional-field missingness abstention is a validated FAILURE shape:
    it terminalizes through lifecycle semantics (real DB, A3 scope) and
    publishes nothing on the fabric; the attempt stays untouched."""
    inputs = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': None, 'restecg': 0}
    units = {'age': 'years'}
    missing = {'trestbps': 'not_measured'}
    path, db = fabric
    with pytest.raises(cand.IntegrationRefusal) as excinfo:
        _run(fabric, package, inputs=inputs, units=units,
             missing_reasons=missing)
    assert excinfo.value.code == 'worker_failure_shape'
    assert db.db.execute(
        'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    assert db.db.execute(
        'SELECT state FROM inference_attempt WHERE attempt_id=?',
        (db.fabric['attempt_id'],)).fetchone()[0] == 'INFERENCE_RUNNING'
    assert db.row_audit()['workflow_audit_event']['count'] == 0


# --------------------------------------------------------------------------- #
# 6: production barrier intact + operational inertness
# --------------------------------------------------------------------------- #

def test_production_barrier_intact_on_migrated_disposable_database(tmp_path):
    """The genuinely migrated application schema (disposable!) keeps
    ``tr_result_insert_forbidden`` byte-exact and refusing. The candidate has
    no bypass and needs none: its publication exists ONLY on the disposable
    synthetic fabric."""
    from alembic import command
    from alembic.config import Config
    from backend.app.term1.triggers import (C2_TRIGGER_DEFINITIONS,
                                            normalize_trigger_sql)
    path = tmp_path / 'migrated_disposable.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    config = Config(str(REPO_ROOT / 'alembic.ini'))
    config.attributes['database_url'] = url
    command.upgrade(config, 'head')
    db = sqlite3.connect(path)
    try:
        row = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_forbidden'").fetchone()
        assert row is not None
        expected = C2_TRIGGER_DEFINITIONS['tr_result_insert_forbidden']
        assert normalize_trigger_sql(row[0]) == normalize_trigger_sql(expected)
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "INSERT INTO inference_result (result_id, assessment_id, "
                "attempt_id, snapshot_id, generation, serving_eligibility, "
                "clinical_use_authorized, result_sha256, published_at) "
                "VALUES ('r1', 'a1', 't1', 's1', 1, 'RESEARCH_ONLY', 0, ?, ?)",
                ('e' * 64, '2026-12-02T00:00:00Z'))
        assert 'inference_result_publication_not_authorized' in str(
            excinfo.value)
        assert db.execute(
            'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    finally:
        db.close()


def test_operational_import_roots_stay_inert():
    """No operational module imports the candidate (or the A1.3 harness);
    the candidate itself has no CLI, no env-driven activation and no DB-URL
    parameter — it cannot be turned on by configuration."""
    inert_roots = (
        'backend/app/main.py',
        'backend/app/term1_c2/worker.py',
        'backend/app/term1_c2/worker_client.py',
        'backend/app/term1_c2/proposed_response.py',
        'backend/app/term1/inference_lifecycle.py',
        'backend/app/term1/assessments.py',
        'backend/app/term1/c2_api.py',
        'backend/app/term1/api.py',
    )
    # A1's own non-operational modules. On the unified integration branch
    # ``backend/app/main.py`` legitimately composes the C3 doctor-workflow
    # package (``term1_c3_doctor_workflow.integration_candidate``), which is a
    # reviewed served-routes module, not A1's inference candidate; the tokens
    # are therefore qualified to A1's module paths instead of matched as bare
    # substrings.
    forbidden = ('term1_ai_worker.integration_candidate',
                 'term1_ai_worker.synthetic_ipc_harness',
                 'synthetic_publication_harness',
                 'term1_ai_worker.contemporary_admission_candidate',
                 'term1_ai_worker.empirical_authorization')
    for rel in inert_roots:
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding='utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        for name in imported:
            for token in forbidden:
                assert token not in name, f'{rel} imports {name}'
    source = (REPO_ROOT / 'term1_ai_worker/integration_candidate.py').read_text(
        encoding='utf-8')
    tree = ast.parse(source)
    assert 'argparse' not in source and 'sys.argv' not in source
    # os.environ is read ONLY inside the sanitized spawn plumbing
    # (_child_env); nowhere else can configuration influence behavior.
    child_env = next(node for node in tree.body
                     if isinstance(node, ast.FunctionDef)
                     and node.name == '_child_env')
    child_env_src = ast.get_source_segment(source, child_env)
    outside = source.replace(child_env_src, '')
    assert 'os.environ' not in outside and 'getenv' not in outside
    functions = {node.name for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert 'main' not in functions
    # the disabled operational worker still refuses inference over loopback
    from backend.app.term1_c2.worker import DisabledWorkerServer
    from backend.app.term1_c2.worker_client import (DisabledWorkerClient,
                                                    WorkerUnavailable)
    server = DisabledWorkerServer(0, 'ab' * 32)
    import threading
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = DisabledWorkerClient(
            f'http://127.0.0.1:{server.server_address[1]}', 'ab' * 32)
        payload = harness.build_request(
            inputs=cand.FABRICATED_INPUTS, units=cand.FABRICATED_UNITS,
            missing_reasons={}, lime_seed=1,
            ids={'assessment_id': str(uuid.uuid4()),
                 'attempt_id': str(uuid.uuid4()),
                 'snapshot_id': str(uuid.uuid4())})
        with pytest.raises(WorkerUnavailable) as excinfo:
            client.probe(payload)
        assert excinfo.value.args[0] == 'real_ai_not_authorized'
    finally:
        server.shutdown()
        server.server_close()
