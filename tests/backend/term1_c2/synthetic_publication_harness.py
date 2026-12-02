"""Test-only synthetic completion/publication experiment. NEVER imported by the app.

Models the A3-style *completion* transaction on a disposable, in-memory
synthetic schema shaped like the C2 application tables. No production code
path, real key, real database or real authorization exists here, and this
module is never imported by the application.

Already proven elsewhere (do NOT duplicate): synthetic_a3_harness.py and
test_synthetic_a3.py prove the activation-side transaction — signature and
binding verification, high-water monotonicity, atomic barrier swap and
rollback, fence/lease/consent/assignment reauthorization inside
``BEGIN IMMEDIATE`` for the *activation* path.

This module adds the completion-side obligations (Central Engineering §6):
assessment/snapshot binding, lease validity under the write lock, live
consent and assignment reauthorization, exact validated scientific result
identity, single-use completion eligibility, duplicate/stale completion
refusal, atomic result/attempt/assessment/audit consistency, crash at each
transaction boundary, commit failure and rollback, and independently
reconstructed row-digest postcondition verification.

If a positive publication transaction is needed, its guard lives INSIDE
this disposable schema only (``synthetic_result_guard``). The migrated
application database keeps ``tr_result_insert_forbidden`` unconditionally;
nothing here, or anywhere else, may swap, weaken or bypass it.
"""
import hashlib
import sqlite3

from tests.backend.term1_c2 import synthetic_a3_harness as h

SCHEMA = """
CREATE TABLE assignment (
  assignment_id TEXT PRIMARY KEY, patient_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('ACTIVE','REVOKED')));
CREATE TABLE consent (
  consent_id TEXT PRIMARY KEY, patient_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('GRANTED','WITHDRAWN')));
CREATE TABLE assessment_snapshot (
  snapshot_id TEXT PRIMARY KEY, patient_id TEXT NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE assessment (
  assessment_id TEXT PRIMARY KEY, patient_id TEXT NOT NULL,
  snapshot_id TEXT NOT NULL REFERENCES assessment_snapshot(snapshot_id),
  assignment_id TEXT NOT NULL REFERENCES assignment(assignment_id),
  consent_id TEXT NOT NULL REFERENCES consent(consent_id),
  status TEXT NOT NULL, current_generation INTEGER NOT NULL,
  active_attempt_id TEXT, current_result_id TEXT,
  panel_id TEXT NOT NULL, panel_version TEXT NOT NULL,
  panel_contract_sha256 TEXT NOT NULL);
CREATE TABLE inference_attempt (
  attempt_id TEXT PRIMARY KEY,
  assessment_id TEXT NOT NULL REFERENCES assessment(assessment_id),
  generation INTEGER NOT NULL, worker_id TEXT NOT NULL,
  fence_token TEXT NOT NULL, lease_until INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('INFERENCE_RUNNING','INFERENCE_SUCCEEDED','INFERENCE_ERROR')));
CREATE TABLE inference_result (
  result_id TEXT PRIMARY KEY,
  assessment_id TEXT NOT NULL REFERENCES assessment(assessment_id),
  attempt_id TEXT NOT NULL UNIQUE REFERENCES inference_attempt(attempt_id),
  generation INTEGER NOT NULL,
  snapshot_id TEXT NOT NULL REFERENCES assessment_snapshot(snapshot_id),
  result_sha256 TEXT NOT NULL,
  serving_eligibility TEXT NOT NULL CHECK (serving_eligibility='RESEARCH_ONLY'),
  clinical_use_authorized INTEGER NOT NULL CHECK (clinical_use_authorized=0),
  panel_id TEXT NOT NULL, panel_version TEXT NOT NULL,
  panel_contract_sha256 TEXT NOT NULL);
CREATE TABLE workflow_audit_event (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
  subject TEXT NOT NULL, recorded_at INTEGER NOT NULL);
CREATE TABLE synthetic_a3_marker (
  id INTEGER PRIMARY KEY CHECK (id=1), state TEXT NOT NULL,
  epoch INTEGER NOT NULL, grant_expires INTEGER NOT NULL,
  freshness_expires INTEGER NOT NULL);
CREATE TRIGGER synthetic_result_guard BEFORE INSERT ON inference_result
WHEN NOT EXISTS (SELECT 1 FROM synthetic_a3_marker WHERE id=1 AND state='ACTIVE')
BEGIN SELECT RAISE(ABORT, 'synthetic_publication_not_authorized'); END;
"""

REQUIRED_RESULT_KEYS = frozenset((
    'result_id', 'assessment_id', 'snapshot_id', 'snapshot_sha256',
    'attempt_id', 'generation', 'panel_id', 'panel_version',
    'panel_contract_sha256', 'schema_version',
    'serving_eligibility', 'clinical_use_authorized',
))


def _digest_payload(payload):
    return hashlib.sha256(h.canonical(payload)).hexdigest()


def _row_digest(rows):
    return hashlib.sha256(h.canonical([list(r) for r in rows])).hexdigest()


class SyntheticCompletionDatabase:
    """In-memory synthetic completion transaction; no connection/DB path exists elsewhere."""

    TABLES = ('assignment', 'consent', 'assessment_snapshot', 'assessment',
              'inference_attempt', 'inference_result',
              'workflow_audit_event', 'synthetic_a3_marker')

    def __init__(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.db.executescript(SCHEMA)

    # ------------------------------------------------------------------ #
    # test fixtures (synthetic prerequisites)
    # ------------------------------------------------------------------ #
    def seed(self, *, now=1000, lease_until=1600, marker_state='ACTIVE',
             marker_epoch=1, grant_expires=5000, freshness_expires=2000):
        d = self.db
        d.execute("INSERT INTO assignment VALUES ('asg-1','pat-1','ACTIVE')")
        d.execute("INSERT INTO consent VALUES ('cns-1','pat-1','GRANTED')")
        d.execute("INSERT INTO assessment_snapshot VALUES ('snap-1','pat-1',?)", ('s' * 64,))
        d.execute(
            "INSERT INTO assessment VALUES ('asm-1','pat-1','snap-1','asg-1','cns-1',"
            "'INFERENCE_RUNNING',3,'atm-1',NULL,"
            "'da_a2_resting_v1','1.0.0',?)", ('p' * 64,))
        d.execute(
            "INSERT INTO inference_attempt VALUES ('atm-1','asm-1',3,'worker-x','fence-x',?,"
            "'INFERENCE_RUNNING')", (lease_until,))
        d.execute("INSERT INTO synthetic_a3_marker VALUES (1,?,?,?,?)",
                  (marker_state, marker_epoch, grant_expires, freshness_expires))
        d.commit()

    def withdraw_consent(self, consent_id='cns-1'):
        self.db.execute("UPDATE consent SET state='WITHDRAWN' WHERE consent_id=?",
                        (consent_id,))

    def restore_consent(self, consent_id='cns-1'):
        self.db.execute("UPDATE consent SET state='GRANTED' WHERE consent_id=?",
                        (consent_id,))

    def revoke_assignment(self, assignment_id='asg-1'):
        self.db.execute("UPDATE assignment SET state='REVOKED' WHERE assignment_id=?",
                        (assignment_id,))

    def restore_assignment(self, assignment_id='asg-1'):
        self.db.execute("UPDATE assignment SET state='ACTIVE' WHERE assignment_id=?",
                        (assignment_id,))

    def revoke_marker(self, *, now=1001):
        """Synthetic linearized revocation: wins the write lock against any
        uncommitted or subsequent completion attempt."""
        self.db.execute("UPDATE synthetic_a3_marker SET state='REVOKED', epoch=epoch+1 "
                        "WHERE id=1")

    def supersede_attempt(self, attempt_id='atm-2', generation=4, now=1001):
        """Register a newer generation attempt and move the assessment pointer."""
        d = self.db
        d.execute("INSERT INTO inference_attempt VALUES (?,'asm-1',?,'worker-y','fence-y',2000,"
                  "'INFERENCE_RUNNING')", (attempt_id, generation))
        d.execute("UPDATE assessment SET current_generation=?, active_attempt_id=? "
                  "WHERE assessment_id='asm-1'", (generation, attempt_id))

    def fabricate_result(self, **overrides):
        payload = {
            'result_id': 'res-1', 'assessment_id': 'asm-1', 'snapshot_id': 'snap-1',
            'snapshot_sha256': 's' * 64, 'attempt_id': 'atm-1', 'generation': 3,
            'panel_id': 'da_a2_resting_v1', 'panel_version': '1.0.0',
            'panel_contract_sha256': 'p' * 64, 'schema_version': 'term1.c2.result/v1',
            'serving_eligibility': 'RESEARCH_ONLY', 'clinical_use_authorized': 0,
        }
        payload.update(overrides)
        return payload

    # ------------------------------------------------------------------ #
    # the completion transaction (synthetic; the only success path here)
    # ------------------------------------------------------------------ #
    def complete(self, *, attempt_id, generation, worker_id, fence_token,
                 result, now, highwater, expected_result_sha256=None,
                 crash_at=None, fail_commit=False):
        if set(result) != REQUIRED_RESULT_KEYS:
            raise ValueError('result_inventory')
        result_sha256 = _digest_payload(result)
        if expected_result_sha256 is not None and result_sha256 != expected_result_sha256:
            raise ValueError('result_identity')
        db = self.db
        db.execute('BEGIN IMMEDIATE')
        try:
            marker = db.execute(
                'SELECT state, epoch, grant_expires, freshness_expires '
                'FROM synthetic_a3_marker WHERE id=1').fetchone()
            if marker is None or marker[0] != 'ACTIVE':
                raise ValueError('activation_not_active')
            highwater.check(now, marker[1])
            if now >= min(marker[2], marker[3]):
                raise ValueError('authorization_window_lapsed')

            attempt = db.execute(
                "SELECT assessment_id, generation, worker_id, fence_token, lease_until, state "
                "FROM inference_attempt WHERE attempt_id=?", (attempt_id,)).fetchone()
            if attempt is None:
                raise ValueError('attempt_unavailable')
            assessment_id, a_gen, a_worker, a_fence, lease_until, a_state = attempt
            if a_state != 'INFERENCE_RUNNING':
                raise ValueError('attempt_not_running')
            if (generation, worker_id, fence_token) != (a_gen, a_worker, a_fence):
                raise ValueError('fenced')
            if now >= lease_until:
                raise ValueError('lease_expired')

            assessment = db.execute(
                'SELECT patient_id, snapshot_id, assignment_id, consent_id, status, '
                'current_generation, active_attempt_id, current_result_id, '
                'panel_id, panel_version, panel_contract_sha256 '
                'FROM assessment WHERE assessment_id=?', (assessment_id,)).fetchone()
            if assessment is None:
                raise ValueError('assessment_unavailable')
            (patient_id, snapshot_id, assignment_id, consent_id, status,
             current_generation, active_attempt_id, current_result_id,
             panel_id, panel_version, panel_contract_sha256) = assessment
            if status != 'INFERENCE_RUNNING':
                raise ValueError('assessment_not_running')
            if active_attempt_id != attempt_id:
                raise ValueError('stale_attempt_pointer')
            if current_generation != generation:
                raise ValueError('stale_generation')
            if current_result_id is not None:
                raise ValueError('already_completed')

            snapshot = db.execute(
                'SELECT sha256, patient_id FROM assessment_snapshot WHERE snapshot_id=?',
                (snapshot_id,)).fetchone()
            if snapshot is None:
                raise ValueError('snapshot_unavailable')
            # exact validated scientific result identity
            if result['assessment_id'] != assessment_id:
                raise ValueError('result_identity')
            if result['snapshot_id'] != snapshot_id:
                raise ValueError('result_identity')
            if result['snapshot_sha256'] != snapshot[0]:
                raise ValueError('result_identity')
            if result['attempt_id'] != attempt_id or result['generation'] != generation:
                raise ValueError('result_identity')
            if (result['panel_id'], result['panel_version'],
                    result['panel_contract_sha256']) != (panel_id, panel_version,
                                                         panel_contract_sha256):
                raise ValueError('result_identity')
            if result['serving_eligibility'] != 'RESEARCH_ONLY':
                raise ValueError('result_identity')
            if result['clinical_use_authorized'] != 0:
                raise ValueError('result_identity')

            # live consent and assignment reauthorization inside the write lock
            consent = db.execute('SELECT state, patient_id FROM consent WHERE consent_id=?',
                                 (consent_id,)).fetchone()
            assignment = db.execute('SELECT state, patient_id FROM assignment WHERE assignment_id=?',
                                    (assignment_id,)).fetchone()
            if consent is None or consent != ('GRANTED', patient_id):
                raise ValueError('consent_not_current')
            if assignment is None or assignment != ('ACTIVE', patient_id):
                raise ValueError('assignment_not_current')

            # single-use completion eligibility
            if db.execute('SELECT COUNT(*) FROM inference_result WHERE attempt_id=?',
                          (attempt_id,)).fetchone()[0] != 0:
                raise ValueError('completion_already_used')
            if db.execute('SELECT COUNT(*) FROM inference_result WHERE assessment_id=? '
                          "AND snapshot_id=?", (assessment_id, snapshot_id)).fetchone()[0] != 0:
                raise ValueError('completion_already_used')

            db.execute(
                'INSERT INTO inference_result (result_id, assessment_id, attempt_id, '
                'generation, snapshot_id, result_sha256, serving_eligibility, '
                'clinical_use_authorized, panel_id, panel_version, panel_contract_sha256) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (result['result_id'], assessment_id, attempt_id, generation, snapshot_id,
                 result_sha256, result['serving_eligibility'],
                 result['clinical_use_authorized'], panel_id, panel_version,
                 panel_contract_sha256))
            if crash_at == 'after_result':
                raise RuntimeError('synthetic_crash_after_result')
            db.execute(
                "UPDATE assessment SET status='INFERENCE_SUCCEEDED', active_attempt_id=NULL, "
                "current_result_id=? WHERE assessment_id=?", (result['result_id'], assessment_id))
            if crash_at == 'after_assessment':
                raise RuntimeError('synthetic_crash_after_assessment')
            db.execute(
                "UPDATE inference_attempt SET state='INFERENCE_SUCCEEDED' "
                "WHERE attempt_id=?", (attempt_id,))
            if crash_at == 'after_attempt':
                raise RuntimeError('synthetic_crash_after_attempt')
            db.execute(
                "INSERT INTO workflow_audit_event (event, subject, recorded_at) "
                "VALUES ('result_published', ?, ?)", (attempt_id, now))
            if crash_at == 'after_audit':
                raise RuntimeError('synthetic_crash_after_audit')
            if crash_at == 'before_commit':
                raise RuntimeError('synthetic_crash_before_commit')
            if fail_commit:
                raise RuntimeError('synthetic_commit_failure')
            db.commit()
        except BaseException:
            db.rollback()
            raise
        return result_sha256

    # ------------------------------------------------------------------ #
    # digests and postconditions
    # ------------------------------------------------------------------ #
    def row_digests(self):
        return {
            table: _row_digest(self.db.execute(
                f'SELECT * FROM {table} ORDER BY 1').fetchall())
            for table in self.TABLES
        }

    def guard_present(self):
        return self.db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' "
            "AND name='synthetic_result_guard'").fetchone()[0] == 1

    def verify_postconditions(self):
        """Independently reconstructed cross-table consistency checks.

        Returns a list of violations (empty iff postconditions hold). This
        never mutates anything and never trusts trigger side effects alone.
        """
        db, violations = self.db, []
        results = db.execute(
            'SELECT result_id, assessment_id, attempt_id, generation, snapshot_id, '
            'result_sha256, serving_eligibility, clinical_use_authorized '
            'FROM inference_result').fetchall()
        if len(results) > 1:
            violations.append('multiple_results')
        for (result_id, assessment_id, attempt_id, generation, snapshot_id,
             result_sha256, eligibility, clinical) in results:
            attempt = db.execute(
                'SELECT state, assessment_id, generation FROM inference_attempt '
                'WHERE attempt_id=?', (attempt_id,)).fetchone()
            if attempt is None or attempt != ('INFERENCE_SUCCEEDED', assessment_id, generation):
                violations.append('result_attempt_mismatch')
            assessment = db.execute(
                'SELECT status, current_result_id, active_attempt_id, snapshot_id '
                'FROM assessment WHERE assessment_id=?', (assessment_id,)).fetchone()
            if assessment is None or assessment[0] != 'INFERENCE_SUCCEEDED':
                violations.append('assessment_not_succeeded')
            elif assessment[1] != result_id or assessment[2] is not None:
                violations.append('assessment_pointer_mismatch')
            elif assessment[3] != snapshot_id:
                violations.append('assessment_snapshot_mismatch')
            if eligibility != 'RESEARCH_ONLY' or clinical != 0:
                violations.append('serving_or_clinical_flag')
            import re
            if not isinstance(result_sha256, str) or re.fullmatch(r'[0-9a-f]{64}', result_sha256 or '') is None:
                violations.append('result_digest_malformed')
            audits = db.execute(
                "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published' "
                'AND subject=?', (attempt_id,)).fetchone()[0]
            if audits != 1:
                violations.append('audit_event_missing_or_duplicated')
        for (attempt_id,) in db.execute(
                "SELECT attempt_id FROM inference_attempt WHERE state='INFERENCE_RUNNING'"):
            assessment = db.execute(
                "SELECT COUNT(*) FROM assessment WHERE active_attempt_id=?", (attempt_id,)).fetchone()[0]
            if assessment != 1:
                violations.append('running_attempt_without_pointer')
        return violations
