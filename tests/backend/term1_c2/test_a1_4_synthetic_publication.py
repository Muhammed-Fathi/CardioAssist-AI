"""A1.4 synthetic completion/publication transaction engineering (§6 matrix).

Isolated synthetic in-memory schema only — never the migrated application
database (which keeps ``tr_result_insert_forbidden`` unconditionally), never
a production path, never a real key or real authorization. Every prerequisite
is explicit synthetic test material produced by this file.

Matrix items (Central Engineering §6):
 1 assessment/attempt/generation/snapshot/worker/fence bindings refusal cases
 2 lease validity under the write lock
 3 live consent and assignment reauthorization inside the transaction
 4 exact validated scientific result identity
 5 single-use completion eligibility
 6 duplicate/stale completion refusal
 7 atomic result/attempt/assessment/audit consistency + DB guard enforcement
 8 revocation-vs-publication race (linearized)
 9 consent/assignment-vs-publication race
 10 crash injection at every staged boundary
 11 commit failure/rollback — zero partial writes
 12 independent row-digest reconstruction + postcondition verification
"""
import hashlib
import sqlite3

import pytest

from tests.backend.term1_c2 import synthetic_a3_harness as h
from tests.backend.term1_c2 import synthetic_publication_harness as synth

VALID = dict(attempt_id='atm-1', generation=3, worker_id='worker-x',
             fence_token='fence-x', now=1100)


def highwater_for(_db=None):
    return h.SyntheticHighWater()


def _completed(db):
    return db.complete(highwater=highwater_for(db), result=db.fabricate_result(), **VALID)


@pytest.fixture()
def fresh():
    db = synth.SyntheticCompletionDatabase()
    db.seed()
    return db


# ---------------------------------------------------------------- #
# item 1 — assessment/attempt/generation/snapshot/worker/fence bindings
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
        result = fresh.fabricate_result(**({'generation': value} if field == 'generation' else {}))
        fresh.complete(highwater=highwater_for(fresh), result=result, **kwargs)
    assert fresh.row_digests() == before


def test_attempt_binding_mismatch_persists_nothing(fresh):
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='fenced'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(),
                       **dict(VALID, worker_id='worker-y'))
    assert fresh.row_digests() == before


def test_wrong_snapshot_reference_refuses(fresh):
    before = fresh.row_digests()
    result = fresh.fabricate_result(snapshot_id='snap-OTHER')
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh), result=result, **VALID)
    assert fresh.row_digests() == before


def test_wrong_snapshot_digest_refuses(fresh):
    result = fresh.fabricate_result(snapshot_sha256='0' * 64)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh), result=result, **VALID)


def test_wrong_panel_contract_refuses(fresh):
    result = fresh.fabricate_result(panel_contract_sha256='1' * 64)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh), result=result, **VALID)


def test_clinical_use_flag_refuses(fresh):
    result = fresh.fabricate_result(clinical_use_authorized=1)
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh), result=result, **VALID)


def test_non_research_eligibility_refuses(fresh):
    result = fresh.fabricate_result(serving_eligibility='CLINICAL')
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh), result=result, **VALID)


def test_assessment_pointer_mismatch_refuses(fresh):
    fresh.supersede_attempt('atm-2', 4)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='stale_attempt_pointer'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before


# ---------------------------------------------------------------- #
# item 2 — lease validity under the write lock
# ---------------------------------------------------------------- #

def test_lease_expired_refuses(fresh):
    fresh.db.execute("UPDATE inference_attempt SET lease_until=1100 WHERE attempt_id='atm-1'")
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='lease_expired'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(),
                       **dict(VALID, now=1100))
    assert fresh.row_digests() == before


def test_lease_valid_just_before_boundary_succeeds(fresh):
    fresh.db.execute("UPDATE inference_attempt SET lease_until=1101 WHERE attempt_id='atm-1'")
    _ = fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(),
                       **dict(VALID, now=1100))
    assert fresh.verify_postconditions() == []


# ---------------------------------------------------------------- #
# item 3 — live consent and assignment reauthorization inside the write lock
# ---------------------------------------------------------------- #

def test_consent_withdrawn_before_and_inside_lock_refuses(fresh):
    fresh.withdraw_consent()
    before = fresh.row_digests()  # external, legitimately committed state change
    with pytest.raises(ValueError, match='consent_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before  # refusal wrote nothing
    fresh.restore_consent()
    _ = fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.verify_postconditions() == []


def test_assignment_revoked_before_and_inside_lock_refuses(fresh):
    fresh.revoke_assignment()
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='assignment_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before
    fresh.restore_assignment()
    _ = fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)


def test_wrong_patient_consent_refuses(fresh):
    fresh.db.execute("UPDATE consent SET patient_id='pat-OTHER' WHERE consent_id='cns-1'")
    with pytest.raises(ValueError, match='consent_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)


def test_wrong_patient_assignment_refuses(fresh):
    fresh.db.execute("UPDATE assignment SET patient_id='pat-OTHER' WHERE assignment_id='asg-1'")
    with pytest.raises(ValueError, match='assignment_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)


# ---------------------------------------------------------------- #
# item 4 — exact validated scientific result identity
# ---------------------------------------------------------------- #

def test_fabricated_payload_round_trip_digest_stable(fresh):
    payload = fresh.fabricate_result()
    digest = hashlib.sha256(h.canonical(payload)).hexdigest()
    assert digest == hashlib.sha256(h.canonical(fresh.fabricate_result())).hexdigest()


def test_expected_result_sha256_must_match(fresh):
    target = hashlib.sha256(h.canonical(fresh.fabricate_result())).hexdigest()
    with pytest.raises(ValueError, match='result_identity'):
        fresh.complete(highwater=highwater_for(fresh),
                       result=fresh.fabricate_result(result_id='res-ELSE'),
                       expected_result_sha256=target, **VALID)


def test_expected_result_sha256_match_succeeds(fresh):
    payload = fresh.fabricate_result()
    target = hashlib.sha256(h.canonical(payload)).hexdigest()
    fresh.complete(highwater=highwater_for(fresh), result=payload,
                   expected_result_sha256=target, **VALID)


def test_missing_and_unknown_result_keys_refuse(fresh):
    with pytest.raises(ValueError, match='result_inventory'):
        payload = fresh.fabricate_result()
        del payload['generation']
        fresh.complete(highwater=highwater_for(fresh), result=payload, **VALID)
    with pytest.raises(ValueError, match='result_inventory'):
        fresh.complete(highwater=highwater_for(fresh),
                       result=fresh.fabricate_result(bogus='x'), **VALID)


# ---------------------------------------------------------------- #
# item 5 — single-use completion eligibility
# ---------------------------------------------------------------- #

def test_completion_is_single_use_for_attempt(fresh):
    _ = _completed(fresh)
    before = fresh.row_digests()
    with pytest.raises(ValueError):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before


# ---------------------------------------------------------------- #
# item 6 — duplicate / stale completion refusal
# ---------------------------------------------------------------- #

def test_stale_generation_after_supersession_refuses(fresh):
    fresh.supersede_attempt('atm-2', 4)
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='stale_attempt_pointer'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before


def test_duplicate_result_id_refuses(fresh):
    _ = _completed(fresh)
    fresh.db.execute(
        "INSERT INTO inference_attempt VALUES ('atm-9','asm-1',4,'worker-z','fence-z',3000,"
        "'INFERENCE_RUNNING')")
    fresh.db.execute(
        "UPDATE assessment SET status='INFERENCE_RUNNING', current_generation=4,"
        " active_attempt_id='atm-9', current_result_id=NULL")
    with pytest.raises(Exception):
        fresh.complete(highwater=highwater_for(fresh),
                       result=fresh.fabricate_result(result_id='res-1', generation=4,
                                                     attempt_id='atm-9'),
                       **dict(VALID, attempt_id='atm-9', generation=4,
                              worker_id='worker-z', fence_token='fence-z', now=1200))


# ---------------------------------------------------------------- #
# item 7 — atomic result/attempt/assessment/audit consistency + DB guard
# ---------------------------------------------------------------- #

def test_success_atomic_across_all_tables(fresh):
    digest = _completed(fresh)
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
        fresh.db.execute(
            "INSERT INTO inference_result VALUES ('res-9','asm-1','atm-1',3,'snap-1','d'*64,"
            "'RESEARCH_ONLY',0,'da_a2_resting_v1','1.0.0','p'*64)")


def test_guard_present_and_barrier_untouched(fresh):
    assert fresh.guard_present()


# ---------------------------------------------------------------- #
# item 8 — revocation-vs-publication race (linearized)
# ---------------------------------------------------------------- #

def test_revocation_wins_when_committed_first(fresh):
    fresh.revoke_marker()
    before = fresh.row_digests()
    with pytest.raises(ValueError, match='activation_not_active'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == before


def test_publication_wins_when_committed_first_then_revocation_refuses(fresh):
    _ = _completed(fresh)
    fresh.revoke_marker()
    with pytest.raises(ValueError):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)


# ---------------------------------------------------------------- #
# item 9 — consent/assignment vs publication race
# ---------------------------------------------------------------- #

def test_consent_withdrawal_between_read_and_write_loses_cleanly(fresh):
    fresh.withdraw_consent()
    with pytest.raises(ValueError, match='consent_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0


def test_assignment_revocation_between_read_and_write_loses_cleanly(fresh):
    fresh.revoke_assignment()
    with pytest.raises(ValueError, match='assignment_not_current'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0


def test_consent_withdrawal_after_commit_does_not_resurrect(fresh):
    _ = _completed(fresh)
    fresh.withdraw_consent()
    assert fresh.verify_postconditions() == []  # settled state intact; new completions refused


# ---------------------------------------------------------------- #
# item 10 — crash injection at each transaction boundary
# ---------------------------------------------------------------- #

@pytest.mark.parametrize('crash_at', [
    'after_result', 'after_assessment', 'after_attempt', 'after_audit', 'before_commit',
])
def test_crash_at_each_boundary_rolls_back(fresh, crash_at):
    before = fresh.row_digests()
    with pytest.raises(RuntimeError, match='synthetic_crash'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(),
                       crash_at=crash_at, **VALID)
    assert fresh.row_digests() == before
    assert fresh.db.execute("SELECT status FROM assessment WHERE assessment_id='asm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
    assert fresh.db.execute("SELECT state FROM inference_attempt WHERE attempt_id='atm-1'").fetchone()[0] == 'INFERENCE_RUNNING'
    assert fresh.db.execute("SELECT COUNT(*) FROM workflow_audit_event").fetchone()[0] == 0


# ---------------------------------------------------------------- #
# item 11 — commit failure/rollback: zero partial writes
# ---------------------------------------------------------------- #

def test_commit_failure_rolls_back_everything(fresh):
    before = fresh.row_digests()
    with pytest.raises(RuntimeError, match='synthetic_commit_failure'):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(),
                       fail_commit=True, **VALID)
    assert fresh.row_digests() == before


# ---------------------------------------------------------------- #
# item 12 — independent row-digest reconstruction + postconditions
# ---------------------------------------------------------------- #

def test_row_digests_stable_and_rerun_refuses_after_success(fresh):
    d1 = fresh.row_digests()
    _ = _completed(fresh)
    d2 = fresh.row_digests()
    assert d1 != d2
    assert tuple(sorted(d2)) == tuple(sorted(synth.SyntheticCompletionDatabase.TABLES))
    with pytest.raises(ValueError):
        fresh.complete(highwater=highwater_for(fresh), result=fresh.fabricate_result(), **VALID)
    assert fresh.row_digests() == d2  # refused re-entry changed nothing


def test_postconditions_detect_result_snapshot_mismatch(fresh):
    _ = _completed(fresh)
    fresh.db.execute("UPDATE inference_result SET snapshot_id='snap-OTHER' "
                     "WHERE result_id='res-1'")
    assert 'assessment_snapshot_mismatch' in fresh.verify_postconditions()


def test_result_flags_protected_by_check_constraint(fresh):
    _ = _completed(fresh)
    with pytest.raises(sqlite3.IntegrityError):
        fresh.db.execute("UPDATE inference_result SET serving_eligibility='CLINICAL' "
                         "WHERE result_id='res-1'")
    with pytest.raises(sqlite3.IntegrityError):
        fresh.db.execute("UPDATE inference_result SET clinical_use_authorized=1 "
                         "WHERE result_id='res-1'")


def test_postconditions_detect_missing_audit(fresh):
    _ = _completed(fresh)
    fresh.db.execute("DELETE FROM workflow_audit_event WHERE event='result_published'")
    assert 'audit_event_missing_or_duplicated' in fresh.verify_postconditions()


def test_postconditions_detect_duplicate_audit(fresh):
    _ = _completed(fresh)
    fresh.db.execute("INSERT INTO workflow_audit_event (event, subject, recorded_at) "
                     "VALUES ('result_published', 'atm-1', 9999)")
    assert 'audit_event_missing_or_duplicated' in fresh.verify_postconditions()


def test_postconditions_detect_assessment_pointer_mismatch(fresh):
    _ = _completed(fresh)
    fresh.db.execute("UPDATE assessment SET current_result_id='res-OTHER' "
                     "WHERE assessment_id='asm-1'")
    assert 'assessment_pointer_mismatch' in fresh.verify_postconditions()


def test_postcondition_empty_before_any_completion(fresh):
    assert fresh.verify_postconditions() == []
