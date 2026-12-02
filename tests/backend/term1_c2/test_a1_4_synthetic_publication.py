"""A1.4 synthetic completion/publication transaction engineering (CE §6 + TX-R1).

Isolated disposable synthetic schema only — never the migrated application
database (which keeps ``tr_result_insert_forbidden`` unconditionally), never
a production path, never a real key or real authorization. Every prerequisite
is explicit synthetic test material produced by this file.

Item map:
 §6  1 bindings 2 lease-under-lock 3 live consent/assignment reauth
     4 exact validated result identity 5 single-use 6 duplicate/stale
     7 atomicity + DB guard 8 revocation-vs-publication race
     9 consent/assignment-vs-publication race 10 crash injection
     11 commit failure/rollback 12 independent digest reconstruction
 TX-R1-01 foreign keys + cross-patient binding · TX-R1-02 mandatory
           independently-established expected result digest + strict types
 TX-R1-03 genuine file-backed independent-connection contention (deterministic
           event orchestration; no sleeps as the correctness oracle)
 TX-R1-04 post-lock trusted synthetic clock + mandatory precommit recheck
 TX-R1-05 genuine engine-level COMMIT refusal vs injected precommit exception
 TX-R1-06 bidirectional postconditions; canonical per-table row audit
"""
import hashlib
import os
import sqlite3
import threading

import pytest

from tests.backend.term1_c2 import synthetic_a3_harness as h
from tests.backend.term1_c2 import synthetic_publication_harness as synth

VALID = dict(attempt_id='atm-1', generation=3, worker_id='worker-x',
             fence_token='fence-x')


def _ok(db, **overrides):
    """One-call positive-route helper with sane defaults."""
    payload = overrides.pop('result', db.fabricate_result())
    expiry = overrides.pop('now', 1100)
    clock = overrides.pop('clock', synth.MutableClock(expiry))
    expected = overrides.pop('expected_result_sha256', db.result_digest(payload))
    kwargs = dict(VALID)
    kwargs.update(overrides)
    kwargs.update(result=payload, expected_result_sha256=expected, clock=clock)
    return db.complete(**kwargs)


@pytest.fixture()
def fresh():
    db = synth.SyntheticCompletionDatabase()
    db.seed()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def file_db(tmp_path):
    """Seeded disposable FILE-BACKED database for contention tests."""
    path = tmp_path / 'synthetic_completion.sqlite3'
    db = synth.SyntheticCompletionDatabase(path)
    db.seed()
    try:
        yield path, db
    finally:
        db.close()


def _verifier(path):
    return synth.connect_independent(path, busy_timeout=3000)


# ---------------------------------------------------------------- #
# §6 items 1-7 (authorization semantics; rewritten to TX-R1 API)
# ---------------------------------------------------------------- #

@pytest.mark.parametrize('field,value', [
    ('generation', 4), ('generation', 2),
    ('worker_id', 'worker-y'), ('fence_token', 'fence-y'),
    ('attempt_id', 'atm-x'),
])
def test_binding_mismatch_refuses_without_writes(fresh, field, value):
    before = fresh.row_digests()
    kwargs = dict(VALID)
    kwargs[field] = value
    with pytest.raises(ValueError):
        payload = fresh.fabricate_result(
            **({'generation': value, 'attempt_id': 'atm-x'} if field == 'attempt_id' else {}))
        if field == 'generation':
            payload = fresh.fabricate_result(generation=value)
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **kwargs)
    assert fresh.row_digests() == before


def test_wrong_snapshot_reference_refuses(fresh):
    before = fresh.row_digests()
    payload = fresh.fabricate_result(snapshot_id='snap-other')
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)
    assert fresh.row_digests() == before


def test_wrong_snapshot_digest_refuses(fresh):
    payload = fresh.fabricate_result(snapshot_sha256='0' * 64)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)


def test_wrong_panel_contract_refuses(fresh):
    payload = fresh.fabricate_result(panel_contract_sha256='1' * 64)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)


def test_clinical_use_flag_refuses(fresh):
    payload = fresh.fabricate_result(clinical_use_authorized=1)
    with pytest.raises(ValueError):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)


def test_non_research_eligibility_refuses(fresh):
    payload = fresh.fabricate_result(serving_eligibility='CLINICAL')
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)


def test_assessment_pointer_mismatch_refuses(fresh):
    fresh.supersede_attempt('atm-2', 4)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='stale_attempt_pointer'):
        _ok(fresh)
    assert fresh.row_digests() == before


def test_lease_expired_refuses(fresh):
    fresh.db.execute("UPDATE inference_attempt SET lease_until=1100 WHERE attempt_id='atm-1'")
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='lease_expired'):
        _ok(fresh, now=1100)
    assert fresh.row_digests() == before


def test_lease_valid_just_before_boundary_succeeds(fresh):
    fresh.db.execute("UPDATE inference_attempt SET lease_until=1101 WHERE attempt_id='atm-1'")
    _ok(fresh, now=1100)
    assert fresh.verify_postconditions() == []


def test_consent_withdrawn_refuses(fresh):
    fresh.withdraw_consent()
    before = fresh.row_digests()   # external, legitimately committed state
    with pytest.raises(ValueError, match='consent_not_current'):
        _ok(fresh)
    assert fresh.row_digests() == before
    fresh.restore_consent()
    _ok(fresh)
    assert fresh.verify_postconditions() == []


def test_assignment_revoked_refuses(fresh):
    fresh.revoke_assignment()
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='assignment_not_current'):
        _ok(fresh)
    assert fresh.row_digests() == before
    fresh.restore_assignment()
    _ok(fresh)


def test_wrong_patient_consent_refuses(fresh):
    fresh.db.execute("UPDATE consent SET patient_id='pat-OTHER' WHERE consent_id='cns-1'")
    with pytest.raises(ValueError, match='consent_not_current'):
        _ok(fresh)


def test_wrong_patient_assignment_refuses(fresh):
    fresh.db.execute("UPDATE assignment SET patient_id='pat-OTHER' WHERE assignment_id='asg-1'")
    with pytest.raises(ValueError, match='assignment_not_current'):
        _ok(fresh)


def test_fabricated_payload_round_trip_digest_stable(fresh):
    payload = fresh.fabricate_result()
    assert (hashlib.sha256(h.canonical(payload)).hexdigest()
            == hashlib.sha256(h.canonical(fresh.fabricate_result())).hexdigest())


def test_expected_result_sha256_must_match(fresh):
    target = hashlib.sha256(h.canonical(fresh.fabricate_result())).hexdigest()
    with pytest.raises(ValueError, match='result_identity'):
        _ok(fresh, result=fresh.fabricate_result(result_id='res-else'),
            expected_result_sha256=target)


def test_expected_result_sha256_match_succeeds(fresh):
    payload = fresh.fabricate_result()
    _ok(fresh, result=payload,
        expected_result_sha256=hashlib.sha256(h.canonical(payload)).hexdigest())


def test_missing_and_unknown_result_keys_refuse(fresh):
    payload = fresh.fabricate_result()
    del payload['generation']
    with pytest.raises(ValueError, match='result_inventory'):
        fresh.complete(result=payload,
                       expected_result_sha256=hashlib.sha256(h.canonical(payload)).hexdigest(),
                       clock=synth.MutableClock(1100), **VALID)
    with pytest.raises(ValueError, match='result_inventory'):
        _ok(fresh, result=fresh.fabricate_result(bogus='x'))


def test_completion_is_single_use_for_attempt(fresh):
    _ok(fresh)
    before = fresh.row_digests()
    with pytest.raises(ValueError):
        _ok(fresh)
    assert fresh.row_digests() == before


def test_stale_generation_after_supersession_refuses(fresh):
    fresh.supersede_attempt('atm-2', 4)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='stale_attempt_pointer'):
        _ok(fresh)
    assert fresh.row_digests() == before


def test_duplicate_result_id_refuses(fresh):
    _ok(fresh)
    fresh.db.execute(
        "INSERT INTO inference_attempt VALUES ('atm-9','asm-1',4,'worker-z','fence-z',3000,"
        "'INFERENCE_RUNNING')")
    fresh.db.execute(
        "UPDATE assessment SET status='INFERENCE_RUNNING', current_generation=4,"
        " active_attempt_id='atm-9', current_result_id=NULL")
    with pytest.raises(ValueError):
        _ok(fresh, result=fresh.fabricate_result(result_id='res-1', generation=4,
                                                 attempt_id='atm-9'),
            attempt_id='atm-9', generation=4, worker_id='worker-z',
            fence_token='fence-z', now=1200)


def test_success_atomic_across_all_tables(fresh):
    digest = _ok(fresh)
    assert len(digest) == 64
    rows = fresh.db.execute(
        "SELECT (SELECT COUNT(*) FROM inference_result), (SELECT COUNT(*) FROM "
        "workflow_audit_event WHERE event='result_published'), (SELECT status "
        "FROM assessment WHERE assessment_id='asm-1'), (SELECT state FROM "
        "inference_attempt WHERE attempt_id='atm-1')").fetchone()
    assert rows == (1, 1, 'INFERENCE_SUCCEEDED', 'INFERENCE_SUCCEEDED')
    assert fresh.verify_postconditions() == []


def test_db_guard_refuses_direct_insert_when_revoked(fresh):
    fresh.db.execute("UPDATE synthetic_a3_marker SET state='REVOKED', epoch=2 WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError):
        # TX-R2: explicit column list (the schema gained two additive,
        # nullable scientific columns); the asserted guard refusal is unchanged.
        fresh.db.execute(
            "INSERT INTO inference_result (result_id, assessment_id, attempt_id, "
            "generation, snapshot_id, result_sha256, serving_eligibility, "
            "clinical_use_authorized, panel_id, panel_version, panel_contract_sha256) "
            "VALUES ('res-9','asm-1','atm-1',3,'snap-1','d'*64,"
            "'RESEARCH_ONLY',0,'da-a2-resting-v1','1.0.0','a'*64)")


def test_guard_present(fresh):
    assert fresh.guard_present()


def test_revocation_wins_when_committed_first(fresh):
    fresh.revoke_marker()
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='activation_not_active'):
        _ok(fresh)
    assert fresh.row_digests() == before


def test_publication_wins_when_committed_first_then_revocation_refuses(fresh):
    _ok(fresh)
    fresh.revoke_marker()
    with pytest.raises(ValueError):
        _ok(fresh)


def test_consent_withdrawal_before_commit_refuses(fresh):
    fresh.withdraw_consent()
    with pytest.raises(ValueError, match='consent_not_current'):
        _ok(fresh)
    assert fresh.db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0


def test_assignment_revocation_before_commit_refuses(fresh):
    fresh.revoke_assignment()
    with pytest.raises(ValueError, match='assignment_not_current'):
        _ok(fresh)
    assert fresh.db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0


def test_consent_withdrawal_after_commit_does_not_resurrect(fresh):
    _ok(fresh)
    fresh.withdraw_consent()
    assert fresh.verify_postconditions() == []


@pytest.mark.parametrize('crash_at', [
    'after_result', 'after_assessment', 'after_attempt', 'after_audit', 'before_commit',
])
def test_crash_at_each_boundary_rolls_back(fresh, crash_at):
    before = fresh.row_digests()
    with pytest.raises(RuntimeError, match='synthetic_crash'):
        _ok(fresh, crash_at=crash_at)
    assert fresh.row_digests() == before
    assert fresh.db.execute("SELECT status FROM assessment WHERE assessment_id='asm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
    assert fresh.db.execute("SELECT state FROM inference_attempt WHERE attempt_id='atm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
    assert fresh.db.execute("SELECT COUNT(*) FROM workflow_audit_event").fetchone()[0] == 0


def test_commit_failure_rolls_back_everything(fresh):
    before = fresh.row_digests()
    with pytest.raises(RuntimeError, match='synthetic_commit_failure'):
        _ok(fresh, fail_commit=True)
    assert fresh.row_digests() == before


def test_row_digests_stable_and_rerun_refuses_after_success(fresh):
    d1 = fresh.row_digests()
    _ok(fresh)
    d2 = fresh.row_digests()
    assert d1 != d2
    assert tuple(sorted(d2)) == tuple(sorted(synth.SyntheticCompletionDatabase.TABLES))
    with pytest.raises(ValueError):
        _ok(fresh)
    assert fresh.row_digests() == d2


def test_postconditions_detect_result_snapshot_mismatch(fresh):
    _ok(fresh)
    # FK enforcement (correctly) blocks snap-other; introduce FK-valid but
    # contradictory state: a second same-patient snapshot swapped into the result
    fresh.add_snapshot('snap-2', 'pat-1')
    fresh.db.execute("UPDATE inference_result SET snapshot_id='snap-2' "
                     "WHERE result_id='res-1'")
    assert 'assessment_snapshot_mismatch' in fresh.verify_postconditions()


def test_result_flags_protected_by_check_constraint(fresh):
    _ok(fresh)
    with pytest.raises(sqlite3.IntegrityError):
        fresh.db.execute("UPDATE inference_result SET serving_eligibility='CLINICAL' "
                         "WHERE result_id='res-1'")
    with pytest.raises(sqlite3.IntegrityError):
        fresh.db.execute("UPDATE inference_result SET clinical_use_authorized=1 "
                         "WHERE result_id='res-1'")


def test_postconditions_detect_missing_audit(fresh):
    _ok(fresh)
    fresh.db.execute("DELETE FROM workflow_audit_event WHERE event='result_published'")
    assert 'audit_event_missing_or_duplicated' in fresh.verify_postconditions()


def test_postconditions_detect_duplicate_audit(fresh):
    _ok(fresh)
    fresh.db.execute("INSERT INTO workflow_audit_event (event, subject, recorded_at) "
                     "VALUES ('result_published', 'atm-1', 9999)")
    assert 'audit_event_missing_or_duplicated' in fresh.verify_postconditions()


def test_postconditions_detect_assessment_pointer_mismatch(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE assessment SET current_result_id='res-OTHER' "
                     "WHERE assessment_id='asm-1'")
    assert 'assessment_pointer_mismatch' in fresh.verify_postconditions()


def test_postcondition_empty_before_any_completion(fresh):
    assert fresh.verify_postconditions() == []


# ================================================================ #
# TX-R1-01 — FK enforcement and exact patient/ownership binding
# ================================================================ #

def test_foreign_keys_enabled_and_fk_check_clean_before_after(fresh):
    assert fresh.db.execute('PRAGMA foreign_keys').fetchone()[0] == 1
    assert fresh.fk_integrity() == []
    _ok(fresh)
    assert fresh.fk_integrity() == []


def test_independent_file_connection_enables_fk(file_db):
    path, _ = file_db
    conn = _verifier(path)
    try:
        assert conn.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        conn.close()


def _swap_to_foreign_patient_snapshot(db):
    """Fabricate an internally-consistent cross-patient substitution:
    a second snapshot (different patient) is pointed at by the assessment,
    and the fabricated result binds it self-consistently. Under the old
    boundary (no patient comparison) this would have completed."""
    sha = hashlib.sha256(b'foreign-snapshot').hexdigest()
    db.add_snapshot('snap-foreign', 'pat-OTHER', sha)
    db.db.execute("UPDATE assessment SET snapshot_id='snap-foreign' WHERE assessment_id='asm-1'")
    payload = db.fabricate_result(snapshot_id='snap-foreign', snapshot_sha256=sha)
    return payload


def test_cross_patient_snapshot_substitution_refuses(fresh):
    payload = _swap_to_foreign_patient_snapshot(fresh)
    before = fresh.row_digests()   # state AFTER the substitution materialized
    with pytest.raises(ValueError, match='cross_patient_snapshot'):
        fresh.complete(result=payload,
                       expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), **VALID)
    assert fresh.row_digests() == before


def test_assignment_ownership_wrong_patient_refuses_zero_writes(fresh):
    fresh.db.execute("UPDATE assignment SET patient_id='pat-2' WHERE assignment_id='asg-1'")
    after_setup = fresh.row_digests()
    with pytest.raises(ValueError, match='assignment_not_current'):
        _ok(fresh)
    assert fresh.row_digests() == after_setup


def test_consent_ownership_wrong_patient_refuses_zero_writes(fresh):
    fresh.db.execute("UPDATE consent SET patient_id='pat-2' WHERE consent_id='cns-1'")
    after_setup = fresh.row_digests()
    with pytest.raises(ValueError, match='consent_not_current'):
        _ok(fresh)
    assert fresh.row_digests() == after_setup


# ================================================================ #
# TX-R1-02 — mandatory independently-established expected digest
# ================================================================ #

def test_expected_result_sha256_omitted_refuses(fresh):
    payload = fresh.fabricate_result()
    with pytest.raises(ValueError, match='expected_result_sha256_required'):
        fresh.complete(result=payload, expected_result_sha256=None,
                       clock=synth.MutableClock(1100), **VALID)


@pytest.mark.parametrize('bad', ['A' * 64, 'f' * 63, 'g' * 64, '0x' + 's' * 62, '', 123])
def test_expected_result_sha256_malformed_refuses(fresh, bad):
    with pytest.raises(ValueError, match='expected_result_sha256_malformed'):
        fresh.complete(result=fresh.fabricate_result(),
                       expected_result_sha256=bad,
                       clock=synth.MutableClock(1100), **VALID)


def test_correctly_recomputed_hash_of_tampered_payload_does_not_authorize(fresh):
    """The expected digest must be established independently of the call.
    Tampering any bound field refuses against the committed expectation —
    even with a correctly recomputed hash offered by the attacker."""
    good = fresh.fabricate_result()
    expected = fresh.result_digest(good)
    for field, value in [('result_id', 'res-tampered'),
                         ('snapshot_sha256', '0' * 64),
                         ('panel_contract_sha256', 'b' * 64),
                         ('schema_version', 'term1.c2.result/v1'),  # no-op tamper
                         ]:
        tampered = fresh.fabricate_result(**{field: value})
        if field == 'schema_version':
            continue  # no-op by construction; covered elsewhere
        with pytest.raises(ValueError, match='result_identity'):
            fresh.complete(result=tampered, expected_result_sha256=expected,
                           clock=synth.MutableClock(1100), **VALID)


def test_generation_substituted_under_original_expected_refuses(fresh):
    good = fresh.fabricate_result()
    expected = fresh.result_digest(good)
    tampered = fresh.fabricate_result(generation=4)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=tampered, expected_result_sha256=expected,
                       clock=synth.MutableClock(1100), **dict(VALID, generation=4))


def test_substituting_another_valid_payload_under_original_expected_refuses(fresh):
    good = fresh.fabricate_result()
    expected = fresh.result_digest(good)
    other = fresh.fabricate_result(panel_version='9.9.9')
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(result=other, expected_result_sha256=expected,
                       clock=synth.MutableClock(1100), **VALID)


def test_schema_version_must_be_exact(fresh):
    payload = fresh.fabricate_result(schema_version='term1.c2.result/v2')
    with pytest.raises(ValueError, match='result_schema_version'):
        fresh.complete(result=payload,
                       expected_result_sha256=hashlib.sha256(
                           h.canonical(payload)).hexdigest(),
                       clock=synth.MutableClock(1100), **VALID)


def test_generation_bool_alias_refused(fresh):
    payload = fresh.fabricate_result(generation=True)  # bool is an int subclass
    with pytest.raises(ValueError, match='result_generation_type'):
        fresh.complete(result=payload,
                       expected_result_sha256=hashlib.sha256(
                           h.canonical(payload)).hexdigest(),
                       clock=synth.MutableClock(1100), **dict(VALID, generation=True))


def test_clinical_flag_bool_alias_refused(fresh):
    payload = fresh.fabricate_result(clinical_use_authorized=False)  # False == 0
    with pytest.raises(ValueError, match='result_clinical_flag_type'):
        fresh.complete(result=payload,
                       expected_result_sha256=hashlib.sha256(
                           h.canonical(payload)).hexdigest(),
                       clock=synth.MutableClock(1100), **VALID)


def test_identifier_format_refused(fresh):
    for bad in ('Res-1', 'res 1', 'res_1', 'x' * 65, ''):
        payload = fresh.fabricate_result(result_id=bad)
        with pytest.raises(ValueError, match='result_identifier'):
            fresh.complete(result=payload,
                           expected_result_sha256=hashlib.sha256(
                               h.canonical(payload)).hexdigest(),
                           clock=synth.MutableClock(1100), **VALID)


def test_digest_fields_must_be_lower_hex(fresh):
    for field in ('snapshot_sha256', 'panel_contract_sha256'):
        payload = fresh.fabricate_result(**{field: 'A' * 64})
        with pytest.raises(ValueError, match='result_digest_format'):
            fresh.complete(result=payload,
                           expected_result_sha256=hashlib.sha256(
                               h.canonical(payload)).hexdigest(),
                           clock=synth.MutableClock(1100), **VALID)


def test_synthetic_schema_version_is_a_labelled_placeholder():
    """The fabricated result shape is a placeholder; completeness here says
    NOTHING about the real scientific wire or authenticated scientific output."""
    assert synth.SCHEMA_VERSION == 'term1.c2.result/v1'
    doc = open('tests/backend/term1_c2/synthetic_publication_harness.py').read()
    assert 'SYNTHETIC PLACEHOLDER' in doc.upper()


# ================================================================ #
# TX-R1-03 — genuine independent-connection contention (file-backed)
#
# Every test races an independent competitor connection against the
# publisher using bounded event orchestration. No sleep is used as the
# correctness oracle; where a winner must be forced, events order the
# hand-off deterministically. All connections are closed explicitly.
# ================================================================ #

def _run_publisher(db_obj, out, **overrides):
    try:
        payload = overrides.pop('result', db_obj.fabricate_result())
        out['result'] = db_obj.complete(
            attempt_id='atm-1', generation=overrides.pop('generation', 3),
            worker_id=overrides.pop('worker_id', 'worker-x'),
            fence_token=overrides.pop('fence_token', 'fence-x'),
            result=payload, expected_result_sha256=db_obj.result_digest(payload),
            clock=overrides.pop('clock', synth.MutableClock(overrides.pop('now', 1100))),
            **overrides)
    except Exception as exc:  # noqa: BLE001 - the test asserts the exact refusal
        out['error'] = exc


def _revoke_marker(path):
    conn = _verifier(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("UPDATE synthetic_a3_marker SET state='REVOKED', epoch=2 WHERE id=1")
        conn.commit()
    finally:
        conn.close()


def test_contention_revocation_wins_by_committing_first(file_db):
    """Revocation is committed by an independent connection BEFORE publication
    starts; the publisher's in-lock check observes the committed state."""
    path, publisher = file_db
    _revoke_marker(path)
    out = {}
    _run_publisher(publisher, out)
    assert isinstance(out.get('error'), ValueError)
    assert str(out['error']) == 'activation_not_active'
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
        assert verifier.execute("SELECT COUNT(*) FROM workflow_audit_event").fetchone()[0] == 0
    finally:
        verifier.close()


def test_contention_publication_wins_then_revocation_applies(file_db):
    path, publisher = file_db
    publication_committed = threading.Event()
    release_commit = threading.Event()

    out = {}

    def publisher_thread():
        try:
            payload = publisher.fabricate_result()
            publisher.complete(
                attempt_id='atm-1', generation=3, worker_id='worker-x',
                fence_token='fence-x', result=payload,
                expected_result_sha256=publisher.result_digest(payload),
                clock=synth.MutableClock(1100),
                before_commit=lambda _db: (publication_committed.set(),
                                           release_commit.wait(5)))
            out['result'] = 'committed'
        except Exception as exc:  # noqa: BLE001
            out['error'] = exc

    t = threading.Thread(target=publisher_thread)
    t.start()
    assert publication_committed.wait(5)   # publisher wrote everything, pre-commit
    # revocation attempts the write lock NOW and must BLOCK until commit; it
    # therefore applies strictly AFTER the committed publication
    revoker = _verifier(path)
    raced = {}

    def revoke_after_commit():
        try:
            revoker.execute('BEGIN IMMEDIATE')
            revoker.execute("UPDATE synthetic_a3_marker SET state='REVOKED', epoch=2 WHERE id=1")
            revoker.commit()
            raced['done'] = True
        except Exception as exc:  # noqa: BLE001
            raced['error'] = exc
        finally:
            revoker.close()

    rt = threading.Thread(target=revoke_after_commit)
    rt.start()
    release_commit.set()   # publisher proceeds to COMMIT (releasing the lock)
    t.join(5)
    rt.join(5)
    assert not t.is_alive() and not rt.is_alive()
    assert out.get('result') == 'committed'
    assert raced.get('done') is True
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
        assert verifier.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published'"
        ).fetchone()[0] == 1
        assert verifier.execute(
            "SELECT state FROM synthetic_a3_marker WHERE id=1").fetchone()[0] == 'REVOKED'
        assert verifier.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        verifier.close()


def test_contention_consent_withdrawal_wins_by_committing_first(file_db):
    path, publisher = file_db
    withdraw = _verifier(path)
    try:
        withdraw.execute('BEGIN IMMEDIATE')
        withdraw.execute("UPDATE consent SET state='WITHDRAWN' WHERE consent_id='cns-1'")
        withdraw.commit()
    finally:
        withdraw.close()
    out = {}
    _run_publisher(publisher, out)
    assert str(out.get('error')) == 'consent_not_current'
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
    finally:
        verifier.close()


def test_contention_publication_wins_then_consent_withdraws(file_db):
    path, publisher = file_db
    publication_committed = threading.Event()
    release_commit = threading.Event()
    out = {}

    def publisher_thread():
        try:
            payload = publisher.fabricate_result()
            publisher.complete(
                attempt_id='atm-1', generation=3, worker_id='worker-x',
                fence_token='fence-x', result=payload,
                expected_result_sha256=publisher.result_digest(payload),
                clock=synth.MutableClock(1100),
                before_commit=lambda _db: (publication_committed.set(),
                                           release_commit.wait(5)))
            out['result'] = 'committed'
        except Exception as exc:  # noqa: BLE001
            out['error'] = exc

    t = threading.Thread(target=publisher_thread)
    t.start()
    assert publication_committed.wait(5)
    withdraw = _verifier(path)
    raced = {}

    def withdraw_after_commit():
        try:
            withdraw.execute('BEGIN IMMEDIATE')
            withdraw.execute("UPDATE consent SET state='WITHDRAWN' WHERE consent_id='cns-1'")
            withdraw.commit()
            raced['done'] = True
        finally:
            withdraw.close()

    wt = threading.Thread(target=withdraw_after_commit)
    wt.start()
    release_commit.set()
    t.join(5)
    wt.join(5)
    assert not t.is_alive() and not wt.is_alive()
    assert out.get('result') == 'committed' and raced.get('done') is True
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
    finally:
        verifier.close()


def test_contention_assignment_revocation_wins_by_committing_first(file_db):
    path, publisher = file_db
    revoke = _verifier(path)
    try:
        revoke.execute('BEGIN IMMEDIATE')
        revoke.execute("UPDATE assignment SET state='REVOKED' WHERE assignment_id='asg-1'")
        revoke.commit()
    finally:
        revoke.close()
    out = {}
    _run_publisher(publisher, out)
    assert str(out.get('error')) == 'assignment_not_current'
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
    finally:
        verifier.close()


def test_contention_publication_wins_then_assignment_revokes(file_db):
    path, publisher = file_db
    _ok(publisher)   # publication commits first
    revoke = _verifier(path)
    try:
        revoke.execute('BEGIN IMMEDIATE')
        revoke.execute("UPDATE assignment SET state='REVOKED' WHERE assignment_id='asg-1'")
        revoke.commit()
    finally:
        revoke.close()
    out = {}
    _run_publisher(publisher, out)  # NEW attempt (full re-fence) — must refuse
    assert isinstance(out.get('error'), ValueError)
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
    finally:
        verifier.close()


def test_contention_duplicate_completion_exactly_one_wins(file_db):
    path, publisher = file_db
    attached = synth.SyntheticCompletionDatabase.attach(path, busy_timeout=5000)
    p1_locked, p2_waiting = threading.Event(), threading.Event()
    out1, out2 = {}, {}

    def first_publisher():
        def after_lock(_db):
            p1_locked.set()
            assert p2_waiting.wait(5)
        _run_publisher(publisher, out1, after_lock_acquired=after_lock)

    def second_publisher():
        assert p1_locked.wait(5)
        p2_waiting.set()
        # blocks on BEGIN IMMEDIATE until p1 commits; then its in-transaction
        # reads observe the committed state and must refuse
        _run_publisher(attached, out2)

    t1 = threading.Thread(target=first_publisher)
    t2 = threading.Thread(target=second_publisher)
    t1.start()
    t2.start()
    t1.join(10)
    t2.join(10)
    assert not t1.is_alive() and not t2.is_alive()  # bounded shutdown
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
        assert verifier.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published'"
        ).fetchone()[0] == 1
        assert verifier.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        verifier.close()
        attached.close()
    assert 'error' in out2
    assert isinstance(out2['error'], ValueError)


def test_contention_supersession_wins_by_committing_first(file_db):
    path, publisher = file_db
    sup = _verifier(path)
    try:
        sup.execute('BEGIN IMMEDIATE')
        sup.execute("INSERT INTO inference_attempt VALUES ('atm-2','asm-1',4,'worker-y',"
                    "'fence-y',2900,'INFERENCE_RUNNING')")
        sup.execute("UPDATE assessment SET current_generation=4, active_attempt_id='atm-2' "
                    "WHERE assessment_id='asm-1'")
        sup.commit()
    finally:
        sup.close()
    out = {}
    _run_publisher(publisher, out)
    assert str(out.get('error')) == 'stale_attempt_pointer'


def test_contention_supersession_applied_after_publication_commit(file_db):
    path, publisher = file_db
    _ok(publisher)   # publication commits first
    sup = _verifier(path)
    try:
        sup.execute('BEGIN IMMEDIATE')
        sup.execute("INSERT INTO inference_attempt VALUES ('atm-2','asm-1',4,'worker-y',"
                    "'fence-y',2900,'INFERENCE_RUNNING')")
        sup.execute("UPDATE assessment SET current_generation=4, active_attempt_id='atm-2' "
                    "WHERE assessment_id='asm-1'")
        sup.commit()
    finally:
        sup.close()
    out = {}
    _run_publisher(publisher, out)   # original attempt now stale — must refuse
    assert isinstance(out.get('error'), ValueError)
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
        assert verifier.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published'"
        ).fetchone()[0] == 1
    finally:
        verifier.close()


# ================================================================ #
# TX-R1-04 — post-lock trusted synthetic clock + precommit recheck
# ================================================================ #

def test_clock_sample_is_post_lock_not_call_time(file_db):
    """The competitor holds the write lock while the clock races ahead past
    the lease; the authorization sample is taken AFTER lock acquisition, so
    expiry while blocked means refusal — not a stale pass."""
    path, publisher = file_db
    clock = synth.MutableClock(1100)
    competitor_holds_lock = threading.Event()
    publisher_thread_started = threading.Event()

    def competitor():
        conn = _verifier(path)
        try:
            conn.execute('BEGIN IMMEDIATE')
            clock.set(2000)  # lease_until == 1600; freshness == 2000
            conn.execute("UPDATE synthetic_a3_marker SET epoch=1 WHERE id=1")
            competitor_holds_lock.set()
            publisher_thread_started.wait(5)
            conn.commit()  # releases the lock; publisher proceeds at clock==2000
        finally:
            conn.close()

    t = threading.Thread(target=competitor)
    t.start()
    assert competitor_holds_lock.wait(5)
    publisher_thread_started.set()
    out = {}
    main = threading.Thread(target=_run_publisher, args=(publisher, out),
                            kwargs=dict(clock=clock))
    main.start()
    t.join(5)
    main.join(5)
    assert not t.is_alive() and not main.is_alive()
    assert out.get('error') is not None
    assert isinstance(out['error'], ValueError)
    assert str(out['error']) in ('lease_expired', 'authorization_window_lapsed')
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
    finally:
        verifier.close()


def test_grant_expiry_at_authorization_point_refuses(file_db):
    path, publisher = file_db
    clock = synth.MutableClock(1100)
    publisher.db.execute("UPDATE synthetic_a3_marker SET grant_expires=1500 WHERE id=1")
    before = publisher.row_digests()
    clock.set(1501)
    with pytest.raises(ValueError, match='authorization_window_lapsed'):
        _ok(publisher, clock=clock)
    assert publisher.row_digests() == before


def test_freshness_expiry_at_authorization_point_refuses(file_db):
    path, publisher = file_db
    clock = synth.MutableClock(1100)
    before = publisher.row_digests()
    clock.set(2000)  # freshness_expires == 2000
    with pytest.raises(ValueError, match='authorization_window_lapsed'):
        _ok(publisher, clock=clock)
    assert publisher.row_digests() == before


def test_precommit_recheck_refuses_on_activation_lapse(fresh):
    calls = iter([1100, 2001])  # post-lock sample, precommit recheck
    clock = lambda: next(calls)  # noqa: E731 - deliberately minimal scripted clock
    before = fresh.row_digests()
    payload = fresh.fabricate_result()
    with pytest.raises(ValueError, match='authorization_window_lapsed_precommit'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=clock, **VALID)
    assert fresh.row_digests() == before
    assert fresh.db.execute("SELECT COUNT(*) FROM workflow_audit_event").fetchone()[0] == 0


def test_precommit_recheck_refuses_on_lease_lapse(fresh):
    calls = iter([1100, 1600])  # lease_until == 1600
    clock = lambda: next(calls)  # noqa: E731
    before = fresh.row_digests()
    payload = fresh.fabricate_result()
    with pytest.raises(ValueError, match='lease_expired_precommit'):
        fresh.complete(result=payload, expected_result_sha256=fresh.result_digest(payload),
                       clock=clock, **VALID)
    assert fresh.row_digests() == before
    assert fresh.db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0


def test_linearization_spec_and_honesty_documented():
    doc = open('tests/backend/term1_c2/synthetic_publication_harness.py').read()
    for phrase in ('AUTHORIZATION LINEARIZATION POINT', 'precommit recheck',
                   'synthetic', 'tr_result_insert_forbidden',
                   'wall-clock', 'production time is claimed or implied'):
        assert phrase in doc


# ================================================================ #
# TX-R1-05 — genuine engine-level COMMIT refusal vs injected precommit
# ================================================================ #

def test_fail_commit_branch_is_precommit_injection_not_commit_refusal(fresh):
    """The ``fail_commit`` branch raises BEFORE commit(): it is NEITHER a
    process crash NOR a genuine commit-stage refusal."""
    before = fresh.row_digests()
    with pytest.raises(RuntimeError, match='synthetic_commit_failure'):
        _ok(fresh, fail_commit=True)
    assert fresh.row_digests() == before


def test_genuine_commit_refusal_shared_reader_blocks_exclusive_commit(file_db):
    """Real engine-level COMMIT refusal on a file-backed disposable DB: a
    competitor holding a SHARED read transaction does not block the
    publisher's RESERVED writes, but it DOES block the EXCLUSIVE phase the
    engine needs at COMMIT time. With busy_timeout=0 the COMMIT raises
    sqlite3.OperationalError. Rollback proves zero residue. This is the
    genuine commit-refusal path; it is distinct from the precommit
    injection above and from a process interruption (not simulated)."""
    path, publisher = file_db
    publisher.close()  # drop the FK-enabled 2000ms connection
    publisher = synth.SyntheticCompletionDatabase.attach(path, busy_timeout=0)
    competitor_ready = threading.Event()
    release_reader = threading.Event()

    def shared_reader():
        conn = _verifier(path)
        try:
            conn.execute('BEGIN DEFERRED')
            conn.execute('SELECT COUNT(*) FROM assessment').fetchone()  # SHARED lock
            competitor_ready.set()
            assert release_reader.wait(5)
            conn.rollback()
        finally:
            conn.close()

    reader = threading.Thread(target=shared_reader)
    reader.start()
    assert competitor_ready.wait(5)

    def before_commit(_db):
        # the publisher has finished its writes; only the COMMIT remains;
        # the competitor is holding SHARED at this instant
        pass

    payload = publisher.fabricate_result()
    with pytest.raises(sqlite3.OperationalError):
        publisher.complete(result=payload,
                           expected_result_sha256=publisher.result_digest(payload),
                           clock=synth.MutableClock(1100),
                           before_commit=before_commit, **VALID)
    release_reader.set()
    reader.join(5)
    assert not reader.is_alive()
    verifier = _verifier(path)
    try:
        assert verifier.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
        assert verifier.execute("SELECT COUNT(*) FROM workflow_audit_event").fetchone()[0] == 0
        assert verifier.execute(
            "SELECT status FROM assessment WHERE assessment_id='asm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
        assert verifier.execute(
            "SELECT state FROM inference_attempt WHERE attempt_id='atm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
        assert verifier.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        verifier.close()
    # AFTER the definite rollback, a later uncontended retry completes
    # exactly once. This is manual recovery after a KNOWN rollback — never
    # automatic replay after commit uncertainty.
    attached = synth.SyntheticCompletionDatabase.attach(path, busy_timeout=3000)
    try:
        _ok(attached)
        assert attached.verify_postconditions() == []
    finally:
        attached.close()


def test_commit_outcome_uncertainty_is_fail_closed(fresh):
    """Process interruption is NOT simulated. Where a durable outcome cannot
    be determined, recovery is inspection-only from persisted state — never
    automatic replay."""
    assert fresh.inspect_completion_state()['verdict'] == 'NOT_COMMITTED_CLEAN_PENDING'
    _ok(fresh)
    assert fresh.inspect_completion_state()['verdict'] == 'COMMITTED_STATE_FOUND'


def test_uncertainty_and_process_interruption_honesty_documented():
    doc = open('tests/backend/term1_c2/synthetic_publication_harness.py').read()
    for phrase in ('Process interruption', 'commit outcome uncertainty', 'never automatic replay'):
        assert phrase in doc


# ================================================================ #
# TX-R1-06 — bidirectional postconditions + canonical row audit
# ================================================================ #

def test_row_audit_counts_and_digests_canonical(fresh):
    audit = fresh.row_audit()
    assert tuple(sorted(audit)) == tuple(sorted(synth.SyntheticCompletionDatabase.TABLES))
    assert audit['inference_result']['count'] == 0
    _ok(fresh)
    audit2 = fresh.row_audit()
    assert audit2['inference_result']['count'] == 1
    assert audit2['workflow_audit_event']['count'] == 1
    assert len(audit2['inference_result']['digest']) == 64
    assert fresh.row_audit() == audit2   # deterministic re-read


def test_postconditions_detect_succeeded_attempt_without_result(fresh):
    _ok(fresh)
    fresh.db.execute("DELETE FROM inference_result WHERE result_id='res-1'")
    assert 'succeeded_attempt_without_result' in fresh.verify_postconditions()


def test_postconditions_detect_shell_succeeded_attempt_no_result(fresh):
    fresh.db.execute("UPDATE inference_attempt SET state='INFERENCE_SUCCEEDED' "
                     "WHERE attempt_id='atm-1'")
    assert 'succeeded_attempt_without_result' in fresh.verify_postconditions()


def test_postconditions_detect_result_with_running_attempt(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE inference_attempt SET state='INFERENCE_RUNNING' "
                     "WHERE attempt_id='atm-1'")
    assert 'result_without_succeeded_attempt' in fresh.verify_postconditions()


def test_postconditions_detect_succeeded_assessment_without_result(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE assessment SET current_result_id='res-NONE' "
                     "WHERE assessment_id='asm-1'")
    violations = fresh.verify_postconditions()
    assert 'succeeded_assessment_without_result' in violations
    assert 'assessment_pointer_mismatch' in violations


def test_postconditions_detect_orphan_audit(fresh):
    _ok(fresh)
    fresh.db.execute("INSERT INTO workflow_audit_event (event, subject, recorded_at) "
                     "VALUES ('result_published','atm-GHOST',1234)")
    assert 'orphan_publication_audit' in fresh.verify_postconditions()


def test_postconditions_detect_panel_mismatch(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE inference_result SET panel_contract_sha256=:p "
                     "WHERE result_id='res-1'", {'p': '9' * 64})
    assert 'panel_mismatch' in fresh.verify_postconditions()


def test_postconditions_detect_generation_mismatch(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE inference_result SET generation=77 WHERE result_id='res-1'")
    assert 'generation_mismatch' in fresh.verify_postconditions()


def test_postconditions_detect_expected_digest_mismatch(fresh):
    _ok(fresh)
    assert 'expected_result_digest_mismatch' in fresh.verify_postconditions(
        expected_result_sha256='f' * 64)


def test_postconditions_detect_malformed_result_digest(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE inference_result SET result_sha256='ZZ' WHERE result_id='res-1'")
    assert 'result_digest_malformed' in fresh.verify_postconditions()


def test_postconditions_detect_without_modifying(fresh):
    _ok(fresh)
    fresh.db.execute("UPDATE assessment SET current_result_id='res-OTHER' "
                     "WHERE assessment_id='asm-1'")
    corrupted = fresh.row_digests()
    violations = fresh.verify_postconditions()
    assert violations
    assert fresh.row_digests() == corrupted  # the verifier never modifies


def test_all_test_connections_close_cleanly(file_db):
    path, _publisher = file_db
    verifier = _verifier(path)
    verifier.close()
    attached = synth.SyntheticCompletionDatabase.attach(path)
    attached.close()
    assert os.path.exists(path)


# ================================================================ #
# TX-R2 (2026-12-02 consolidated handoff §5.A) — corrections proved
# on the SAME disposable synthetic fabric. Still SYNTHETIC, test-only,
# never production, never the migrated application database.
# ================================================================ #

import math as _math


def _logit(p):
    return _math.log(p / (1.0 - p))


def _scientific_payload(*, lime_certified=False, **overrides):
    """Fabricate the exact closed §5.3 stored-mapping shape (37 keys) with
    synthetic values consistent with the seeded fabric rows. The closed key
    inventory is derived from the SINGLE SOURCE OF TRUTH (proposed_response),
    never re-declared in this file."""
    from backend.app.term1_c2.proposed_response import (
        BINDING_FIELDS, IDENTITY, SCORES, RENAMED, SIBLINGS)
    binding = {
        'assessment_id': 'asm-1', 'attempt_id': 'atm-1', 'snapshot_id': 'snap-1',
        'schema_version': synth.SCHEMA_VERSION, 'generation': 3,
        'snapshot_sha256': '5' * 64, 'panel_id': 'da-a2-resting-v1',
        'panel_version': '1.0.0', 'panel_contract_sha256': 'a' * 64,
        'source_contract_version': 'term1.c2.intake/v1',
        'source_kind': 'synthetic_demo_patient_manual',
    }
    payload = {key: binding[key] for key in BINDING_FIELDS
               if key not in ('fence_token', 'worker_id')}
    identity = dict(IDENTITY)
    identity.update({  # clearly fabricated material, never historical literals
        'model_id': 'fabricated_synthetic_model', 'model_version': '0.0.1',
        'protocol_id': 'FABRICATED-PROTOCOL-V1',
        'execution_profile': 'FABRICATED_PROFILE_V1',
        'bundle_dir_name': 'fabricated_synth_bundle_v1',
        'manifest_sha256': 'b' * 64, 'source_sha256': 'c' * 64,
        'serving_eligibility': 'RESEARCH_ONLY',
        'clinical_use_authorized': False})
    payload.update({k: v for k, v in identity.items()
                    if k not in payload or k in ('serving_eligibility',
                                                 'clinical_use_authorized')})
    raw, cal = 0.4, 0.42
    payload.update({'raw_model_score': raw, 'raw_model_log_odds': _logit(raw),
                    'calibrated_research_score': cal,
                    'calibrated_log_odds': _logit(cal)})
    assert set(SCORES) <= set(payload)
    payload.update({
        'calibration_meta_json': {'intercept': 0.1, 'slope': 1.0,
                                  'input_link': 'exact_raw_log_odds',
                                  'fit_scope': 'FULL_DEVELOPMENT_OOF_FINAL',
                                  'development_prevalence': 0.5},
        'shap_json': {'method': 'linear_shap_interventional',
                      'attributions': {'age': 0.0} * 5 if False else
                      {f: 0.0 for f in ('age', 'sex', 'cp', 'trestbps', 'restecg')},
                      'sum_check_passed': True, 'max_abs_discrepancy': 0.0},
        'lime_json': ({'scale': 'calibrated_log_odds',
                       'weights': {f: 0.2 for f in ('age', 'sex', 'cp',
                                                    'trestbps', 'restecg')}}
                      if lime_certified else None),
        'lime_meta_json': {'quality_status': 'ACCEPTABLE_LOCAL_APPROXIMATION'
                           if lime_certified else 'QUALITY_NOT_MET',
                           'evidence': {'fabricated': True}},
        'fold_dispersion_json': {'min': 0.3, 'max': 0.5, 'mean': 0.4, 'std': 0.05},
        'limitations_json': ['FABRICATED LIMITATION — synthetic test material'],
        'lime_status': 'CERTIFIED' if lime_certified else 'WITHHELD_QUALITY_NOT_MET'})
    payload.update({target: hashlib.sha256(target.encode()).hexdigest()
                    for target in SIBLINGS.values()})
    assert set(payload) == set(synth.SCIENTIFIC_KEYS)
    payload.update(overrides)
    return payload


def _scientific_triple(payload):
    try:
        digest = hashlib.sha256(synth.h.canonical(payload)).hexdigest()
    except ValueError:
        # non-JSON-encodable material (e.g. NaN): the fabric's own strict
        # type check must fire first; the placeholder digest is never used
        digest = 'f' * 64
    return dict(scientific=payload, scientific_sha256=digest,
                wire_result_sha256=digest)


def _anchor(db):
    return db.db.execute(
        'SELECT last_time, last_epoch FROM synthetic_high_water').fetchall()


# ---------------- TX-R2-01 — rollback protection, every exit path ---------- #

@pytest.mark.parametrize('crash_at', [
    'after_result', 'after_assessment', 'after_attempt', 'after_audit',
    'after_highwater', 'before_commit'])
def test_r2_crash_at_every_boundary_leaves_anchor_untouched(fresh, crash_at):
    before = fresh.row_digests()
    payload = fresh.fabricate_result()
    with pytest.raises(RuntimeError):
        fresh.complete(result=payload,
                       expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100), crash_at=crash_at,
                       **VALID)
    assert fresh.row_digests() == before
    assert _anchor(fresh) == [(-1, -1)]
    assert fresh.verify_postconditions() == []


def test_r2_precommit_injection_leaves_anchor_untouched(fresh):
    before = _anchor(fresh)
    with pytest.raises(RuntimeError, match='synthetic_commit_failure'):
        _ok(fresh, fail_commit=True)
    assert _anchor(fresh) == before
    assert fresh.db.execute('SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0


def test_r2_hook_exception_rolls_back_everything(fresh):
    before = fresh.row_digests()

    def hostile(_db):
        raise RuntimeError('hostile_hook')

    payload = fresh.fabricate_result()
    with pytest.raises(RuntimeError, match='hostile_hook'):
        fresh.complete(result=payload,
                       expected_result_sha256=fresh.result_digest(payload),
                       clock=synth.MutableClock(1100),
                       after_lock_acquired=hostile, **VALID)
    assert fresh.row_digests() == before


def test_r2_baseexception_rolls_back_everything(fresh):
    """TX-R2-01 covers BaseException exit paths (not only Exception)."""
    before = fresh.row_digests()

    def interrupted():
        raise KeyboardInterrupt

    payload = fresh.fabricate_result()
    with pytest.raises(KeyboardInterrupt):
        fresh.complete(result=payload,
                       expected_result_sha256=fresh.result_digest(payload),
                       clock=interrupted, **VALID)
    assert fresh.row_digests() == before
    assert _anchor(fresh) == [(-1, -1)]


def test_r2_committed_transaction_is_never_rolled_back(fresh):
    _ok(fresh)
    assert fresh.db.execute(
        "SELECT COUNT(*) FROM inference_result").fetchone()[0] == 1
    assert _anchor(fresh) == [(1100, 1)]


# ---------------- TX-R2-02 — durable independent high-water ---------------- #

def test_r2_completion_refuses_without_established_anchor(fresh):
    fresh.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='high_water_not_established'):
        _ok(fresh)
    assert fresh.row_digests() == before


def test_r2_anchor_seed_can_be_deferred_to_independent_authority(file_db):
    """The anchor is established by a genuinely independent connection — the
    publisher never creates its own authorization state."""
    path, publisher = file_db
    publisher.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    authority = _verifier(path)
    try:
        synth.establish_high_water(authority, now=1000, epoch=1)
    finally:
        authority.close()
    _ok(publisher)
    assert _anchor(publisher) == [(1100, 1)]
    verifier = _verifier(path)
    try:
        assert verifier.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() == (1100, 1)
        assert synth.SyntheticCompletionDatabase.attach(path).verify_postconditions() == []
    finally:
        verifier.close()


def test_r2_anchor_time_regression_refuses(fresh):
    fresh.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    synth.establish_high_water(fresh.db, now=1200, epoch=1)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='high_water_rollback'):
        _ok(fresh)  # clock 1100 < anchor 1200
    assert fresh.row_digests() == before
    assert _anchor(fresh) == [(1200, 1)]


def test_r2_anchor_epoch_regression_refuses(fresh):
    fresh.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    synth.establish_high_water(fresh.db, now=1000, epoch=5)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='high_water_rollback'):
        _ok(fresh)  # marker epoch 1 < anchor epoch 5
    assert fresh.row_digests() == before


def test_r2_anchor_is_durable_across_reopen(file_db):
    path, publisher = file_db
    _ok(publisher)
    publisher.close()
    reopened = sqlite3.connect(path, isolation_level=None)
    try:
        reopened.execute('PRAGMA foreign_keys=ON')
        assert reopened.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() == (1100, 1)
    finally:
        reopened.close()


def test_r2_establishment_is_strict(file_db):
    path, publisher = file_db
    publisher.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    authority = _verifier(path)
    try:
        synth.establish_high_water(authority, now=1000, epoch=1)
        synth.establish_high_water(authority, now=1000, epoch=1)  # idempotent
        with pytest.raises(ValueError, match='high_water_already_established'):
            synth.establish_high_water(authority, now=1001, epoch=1)
        with pytest.raises(ValueError, match='high_water_invalid_establishment'):
            synth.establish_high_water(authority, now=-5, epoch=1)
    finally:
        authority.close()


def test_r2_duplicate_completion_refusal_leaves_anchor_intact(file_db):
    path, publisher = file_db
    _ok(publisher)
    attached = synth.SyntheticCompletionDatabase.attach(path)
    try:
        out = {}
        _run_publisher(attached, out)
        assert isinstance(out.get('error'), ValueError)
        verifier = _verifier(path)
        try:
            assert verifier.execute(
                'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() == (1100, 1)
            assert verifier.execute(
                'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 1
        finally:
            verifier.close()
    finally:
        attached.close()


def test_r2_highwater_contention_exactly_one_winner_advances_anchor(file_db):
    """Two independent publishers race the same attempt; exactly one commits
    and exactly one advance of the anchor is durable."""
    path, publisher = file_db
    attached = synth.SyntheticCompletionDatabase.attach(path, busy_timeout=5000)
    p1_locked, p2_waiting = threading.Event(), threading.Event()
    out1, out2 = {}, {}

    def first():
        def hold(_db):
            p1_locked.set()
            assert p2_waiting.wait(5)
        _run_publisher(publisher, out1, after_lock_acquired=hold)

    def second():
        assert p1_locked.wait(5)
        p2_waiting.set()
        _run_publisher(attached, out2)

    t1 = threading.Thread(target=first)
    t2 = threading.Thread(target=second)
    t1.start()
    t2.start()
    t1.join(10)
    t2.join(10)
    assert not t1.is_alive() and not t2.is_alive()
    assert 'result' in out1 and 'error' in out2
    verifier = _verifier(path)
    try:
        assert verifier.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() == (1100, 1)
        assert verifier.execute(
            'SELECT COUNT(*) FROM inference_result').fetchone()[0] == 1
    finally:
        verifier.close()
        attached.close()


# ---------------- TX-R2-03 — exact scientific payload ---------------------- #

def test_r2_scientific_round_trip_and_independent_verification(file_db):
    path, publisher = file_db
    payload = _scientific_payload()
    _ok(publisher, **_scientific_triple(payload))
    assert publisher.verify_postconditions() == []
    verifier = _verifier(path)
    attached = None
    try:
        row = verifier.execute(
            'SELECT scientific_payload_json, scientific_sha256, result_sha256 '
            'FROM inference_result').fetchone()
        assert row[0] is not None and row[1] is not None
        recomputed = hashlib.sha256(synth.h.canonical(payload)).hexdigest()
        assert row[1] == recomputed
        # the persisted bytes re-encode canonically to the same payload
        import json as _json
        assert _json.loads(row[0]) == payload
        attached = synth.SyntheticCompletionDatabase.attach(path)
        assert attached.verify_postconditions() == []
    finally:
        verifier.close()
        if attached is not None:
            attached.close()


def test_r2_scientific_certified_lime_shape_accepted(file_db):
    _ok(file_db[1], **_scientific_triple(_scientific_payload(lime_certified=True)))
    assert file_db[1].verify_postconditions() == []


def test_r2_scientific_triple_is_all_or_none(fresh):
    payload = _scientific_payload()
    digest = hashlib.sha256(synth.h.canonical(payload)).hexdigest()
    before = fresh.row_digests()
    for kwargs in ({'scientific': payload},
                   {'scientific_sha256': digest},
                   {'wire_result_sha256': digest},
                   {'scientific': payload, 'scientific_sha256': digest},
                   {'scientific': payload, 'wire_result_sha256': digest},
                   {'scientific_sha256': digest, 'wire_result_sha256': digest}):
        with pytest.raises(ValueError, match='scientific_bundle_required'):
            _ok(fresh, **kwargs)
    assert fresh.row_digests() == before


def test_r2_scientific_closed_inventory(fresh):
    payload = _scientific_payload()
    before = fresh.row_digests()
    for broken in ({k: v for k, v in payload.items() if k != 'lime_status'},
                   {**payload, 'injected_key': 1}):
        with pytest.raises(ValueError, match='scientific_inventory'):
            _ok(fresh, **_scientific_triple(broken))
    assert fresh.row_digests() == before


def test_r2_scientific_digest_and_wire_must_match(fresh):
    payload = _scientific_payload()
    triple = _scientific_triple(payload)
    for broken in ({**triple, 'scientific_sha256': 'f' * 64},
                   {**triple, 'wire_result_sha256': 'e' * 64},
                   {**triple, 'scientific_sha256': 'ZZ'},
                   {**triple, 'wire_result_sha256': 'ZZ' * 32}):
        with pytest.raises(ValueError, match='digest_mismatch'):
            _ok(fresh, **broken)
    assert fresh.db.execute('SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0


def test_r2_scientific_wire_digest_must_equal_payload_digest(fresh):
    payload = _scientific_payload()
    triple = _scientific_triple(payload)
    # a caller-recomputed digest of a TAMPERED payload never satisfies the
    # independently established wire expectation
    tampered = {**payload, 'calibrated_research_score': 0.9}
    with pytest.raises(ValueError, match='wire_digest_mismatch'):
        _ok(fresh, scientific=tampered,
            scientific_sha256=hashlib.sha256(synth.h.canonical(tampered)).hexdigest(),
            wire_result_sha256=triple['wire_result_sha256'])


def test_r2_scientific_binding_cross_check(fresh):
    payload = _scientific_payload(assessment_id='asm-OTHER')
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='scientific_binding_mismatch'):
        _ok(fresh, **_scientific_triple(payload))
    assert fresh.row_digests() == before


def test_r2_scientific_identity_constants(fresh):
    for override, match in (({'serving_eligibility': 'CLINICAL'}, 'result_identity'),
                            ({'clinical_use_authorized': True}, 'result_identity'),
                            ({'clinical_use_authorized': 0}, 'result_identity')):
        with pytest.raises(ValueError, match=match):
            _ok(fresh, **_scientific_triple(_scientific_payload(**override)))


def test_r2_scientific_lime_consistency(fresh):
    certified_missing_weights = _scientific_payload(lime_certified=True)
    certified_missing_weights['lime_json'] = None
    with pytest.raises(ValueError, match='lime_consistency'):
        _ok(fresh, **_scientific_triple(certified_missing_weights))
    withheld_with_weights = _scientific_payload(lime_certified=False)
    withheld_with_weights['lime_json'] = {'scale': 'calibrated_log_odds',
                                          'weights': {'age': 1.0}}
    with pytest.raises(ValueError, match='lime_consistency'):
        _ok(fresh, **_scientific_triple(withheld_with_weights))
    with pytest.raises(ValueError, match='lime_status'):
        _ok(fresh, **_scientific_triple(
            _scientific_payload(lime_status='CERTIFIED_MAYBE')))


def test_r2_scientific_score_types(fresh):
    for bad in (True, '0.4', float('nan')):
        with pytest.raises(ValueError, match='scientific_score_type'):
            _ok(fresh, **_scientific_triple(
                _scientific_payload(raw_model_score=bad)))


def test_r2_postconditions_detect_scientific_tampering(fresh):
    _ok(fresh, **_scientific_triple(_scientific_payload()))
    tampered = dict(_scientific_payload())
    tampered['calibrated_research_score'] = 0.99
    fresh.db.execute(
        'UPDATE inference_result SET scientific_payload_json=? '
        "WHERE result_id='res-1'",
        (synth.h.canonical(tampered).decode('utf-8'),))
    assert 'scientific_payload_digest_mismatch' in fresh.verify_postconditions()
    fresh.db.execute("UPDATE inference_result SET scientific_payload_json="
                     "'{\"tampered\":true}' WHERE result_id='res-1'")
    assert 'scientific_payload_malformed' in fresh.verify_postconditions()
    fresh.db.execute('UPDATE inference_result SET scientific_payload_json=NULL '
                     "WHERE result_id='res-1'")
    assert 'scientific_payload_malformed' in fresh.verify_postconditions()


def test_r2_postconditions_detect_highwater_violations(fresh):
    _ok(fresh)
    fresh.db.execute('DELETE FROM synthetic_high_water WHERE id=1')
    assert 'high_water_anchor_invalid' in fresh.verify_postconditions()
    synth.establish_high_water(fresh.db, now=-1, epoch=-1)
    assert 'high_water_not_advanced' in fresh.verify_postconditions()


# ---------------- TX-R2-04 — complete fail-closed reconciliation ----------- #

def test_r2_inspection_pending_committed_and_parameterized(file_db):
    path, publisher = file_db
    assert publisher.inspect_completion_state()['verdict'] == 'NOT_COMMITTED_CLEAN_PENDING'
    publisher.supersede_attempt('atm-2', generation=4, lease_until=2900)
    # the orphaned superseded attempt is NOT a clean pending state: the
    # assessment no longer points at it -> fail-closed ambiguous
    orphan = publisher.inspect_completion_state(attempt_id='atm-1',
                                                assessment_id='asm-1')
    assert orphan['verdict'] == 'AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION'
    second = publisher.inspect_completion_state(attempt_id='atm-2',
                                                assessment_id='asm-1')
    assert second['verdict'] == 'NOT_COMMITTED_CLEAN_PENDING'
    _ok(publisher, attempt_id='atm-2', generation=4, worker_id='worker-y',
        fence_token='fence-y',
        result=publisher.fabricate_result(attempt_id='atm-2', generation=4))
    state = publisher.inspect_completion_state(attempt_id='atm-2',
                                               assessment_id='asm-1')
    assert state['verdict'] == 'COMMITTED_STATE_FOUND'
    assert _anchor(publisher) == [(1100, 1)]
    verifier = _verifier(path)
    try:
        assert verifier.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water').fetchone() == (1100, 1)
    finally:
        verifier.close()


def test_r2_inspection_ambiguous_on_partial_state(fresh):
    _ok(fresh)
    fresh.db.execute("DELETE FROM inference_result WHERE result_id='res-1'")
    assert fresh.inspect_completion_state()['verdict'] == \
        'AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION'


def test_r2_inspection_terminal_clean_no_result(fresh):
    fresh.db.execute("UPDATE inference_attempt SET state='INFERENCE_ERROR' "
                     "WHERE attempt_id='atm-1'")
    fresh.db.execute("UPDATE assessment SET status='INFERENCE_ERROR', "
                     "active_attempt_id=NULL WHERE assessment_id='asm-1'")
    state = fresh.inspect_completion_state()
    assert state['verdict'] == 'TERMINAL_CLEAN_NO_RESULT'
    assert state['result'] is None and state['audit_count'] == 0


def test_r2_inspection_missing_rows_are_ambiguous(fresh):
    fresh.db.execute("DELETE FROM inference_attempt WHERE attempt_id='atm-1'")
    # FK enforcement makes orphan deletion refuse; instead simulate a missing
    # assessment row via a fresh empty fabric without prerequisites
    empty = synth.SyntheticCompletionDatabase()
    empty.db.executescript('DELETE FROM assessment;')
    try:
        assert empty.inspect_completion_state()['verdict'] == \
            'AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION'
    finally:
        empty.close()


def test_r2_inspection_never_modifies(fresh):
    _ok(fresh, **_scientific_triple(_scientific_payload()))
    before = fresh.row_digests()
    for kwargs in ({}, {'attempt_id': 'atm-2', 'assessment_id': 'asm-1'},
                   {'attempt_id': 'atm-GHOST', 'assessment_id': 'asm-GHOST'}):
        fresh.inspect_completion_state(**kwargs)
    assert fresh.row_digests() == before


def test_r2_uncertainty_honesty_labels_unchanged():
    doc = open('tests/backend/term1_c2/synthetic_publication_harness.py').read()
    for phrase in ('Process interruption', 'commit outcome uncertainty',
                   'never automatic replay', 'TX-R2-02', 'TX-R2-04'):
        assert phrase in doc
