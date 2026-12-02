"""Test-only synthetic completion/publication experiment. NEVER imported by the app.

Models the A3-style *completion* transaction on a disposable synthetic schema
shaped like the C2 application tables. No production code path, real key, real
database or real authorization exists here, and this module is never imported
by the application.

Already proven elsewhere (do NOT duplicate): synthetic_a3_harness.py and
test_synthetic_a3.py prove the activation-side transaction.

This module proves the completion-side obligations (Central Engineering
sections 6 and TX-R1): assessment/snapshot binding, lease validity under the
write lock, live consent and assignment reauthorization, exact validated
scientific result identity, single-use completion eligibility,
duplicate/stale completion refusal, atomic result/attempt/assessment/audit
consistency, crash injection and rollback, independently reconstructed
row-digest postconditions — plus:

- TX-R1-01: ``PRAGMA foreign_keys=ON`` on EVERY connection, ``foreign_key_check``
  inside the critical section before COMMIT, exact cross-table PATIENT binding
  (snapshot/attempt/assessment/consent/assignment), cross-patient snapshot
  substitution refused.
- TX-R1-02: ``expected_result_sha256`` is MANDATORY for the positive route;
  strict payload typing (exact ``int``, never ``bool`` aliases), closed key
  inventory, 64-char lowercase hex digests, exact ``schema_version``, panel
  and snapshot identity, RESEARCH_ONLY / clinical_use_authorized=0.
  NOTE: this fabricated ``term1.c2.result/v1`` shape is a SYNTHETIC PLACEHOLDER,
  not the real proposed scientific wire format, and proving its delivery
  proves nothing about authenticated scientific output.
- TX-R1-03: file-backed disposable SQLite databases and at least two
  independent connections for GENUINE write-lock contention tests; bounded
  event-based determinism; no sleeps as the correctness oracle.
- TX-R1-04: an injectable, trusted-at-the-call-time synthetic clock sampled
  ONCE inside the critical section (after the write lock is acquired) — plus a
  mandatory final PRECOMMIT RECHECK (re-sampled immediately before COMMIT;
  refuse + rollback on lapse) required by the proposed contract because
  wall-clock time is NOT transactional. This is a SYNTHETIC clock; NO trusted
  production time is claimed or implied.
- TX-R1-05: ``fail_commit`` remains a PRECOMMIT failure-injection test (it
  raises BEFORE ``commit()``); it is neither a crash nor a commit-refusal.
  A genuine ENGINE-LEVEL commit refusal is provided via lock-contention at
  COMMIT time on a file-backed database (a competitor holding SHARED cannot
  block RESERVED writes, but blocks EXCLUSIVE commit with busy_timeout=0).
  Process interruption (kill between journal phases) is NOT simulated
  anywhere in this suite; where a durable outcome cannot be determined
  (commit outcome uncertainty) the ONLY safe course is fail-closed inspection
  of the persisted state — never automatic replay of the completion attempt
  (see ``inspect_completion_state``).
- TX-R1-06: the postcondition verifier checks BOTH directions of every
  relationship, records canonical per-table row counts and digests, and can
  verify an independently supplied expected result digest.

TX-R2 (2026-12-02, consolidated handoff §5.A corrections — still SYNTHETIC,
disposable, test-only; NOT production, NOT evidence of any production path):

- TX-R2-01 ROLLBACK PROTECTION FOR EVERY POST-BEGIN OPERATION: the whole
  critical section is guarded by a committed-flag ``finally`` — ANY exit
  path (validation refusal, hook exception, crash injection, precommit
  failure, engine-level COMMIT refusal, BaseException) attempts exactly one
  rollback before the original exception propagates; a committed transaction
  is never rolled back and a refused transaction leaves zero residue.
- TX-R2-02 PERSISTENT, INDEPENDENTLY ESTABLISHED HIGH-WATER AUTHORIZATION
  STATE: the previous per-call in-memory ``SyntheticHighWater`` double could
  never observe a rollback across calls (it proved nothing durable — a
  misleading label). It is REPLACED by a durable ``synthetic_high_water``
  singleton row in the disposable schema: established exactly once by an
  authority path independent of any publisher connection
  (``establish_high_water``), read inside the publisher's write lock,
  enforced monotonic in BOTH time and epoch (any regression refuses
  ``high_water_rollback``; absence refuses ``high_water_not_established``),
  and advanced ONLY inside the completion transaction, so a refused,
  crashed or commit-refused completion provably cannot advance it. LIMIT
  (honesty): single-file SQLite atomicity is still NOT the production
  rollback-resistant witness of the contemporary design §9.2/§9.6 (external
  anchor, physical countersignature); no production anti-rollback claim is
  made or implied.
- TX-R2-03 EXACT SCIENTIFIC RESULT PERSISTENCE: the optional ``scientific``
  argument persists the EXACT backend-validated §5.3 stored mapping (closed
  key inventory derived from ``proposed_response`` — single source of truth)
  atomically with the result row, together with its canonical digest and the
  wire-validated ``result_sha256`` it must equal. Binding fields are
  cross-checked against the independently validated result payload; identity
  constants (RESEARCH_ONLY / clinical_use_authorized=false) are re-enforced
  at the storage layer. The 12-key ``result`` placeholder contract is
  UNCHANGED for existing tests; ``scientific`` is additive and optional.
- TX-R2-04 COMPLETE FAIL-CLOSED UNCERTAIN-OUTCOME RECONCILIATION:
  ``inspect_completion_state`` is generalized to arbitrary attempt/assessment
  ids and classifies the FULL observable persisted state (result row, attempt
  state, assessment status/pointers/generation, publication audits, anchor,
  FK check) into COMMITTED_STATE_FOUND / NOT_COMMITTED_CLEAN_PENDING /
  AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION. It never repairs and never
  replays; anything that is not exactly one of the two clean states is
  AMBIGUOUS and requires manual reconciliation.
- TX-R2-05 EVIDENCE LABEL HONESTY: the interleaved/mislabeled TX-R1-04/05
  docstring bullets are corrected; historical pass counts (46/97) remain
  historical observations of earlier revisions, never predictions.

AUTHORIZATION LINEARIZATION POINT (proposed contract): the instant the first
protected read executes inside ``BEGIN IMMEDIATE``; ALL authorization
decisions for the attempt use the single post-lock clock sample and values
read inside the critical section. SQLite serializes writers, so predicates
checked inside cannot change beneath the transaction. Wall-clock time is not
transactional; hence the mandatory precommit recheck.

If a positive publication transaction is needed, its guard lives INSIDE this
disposable schema only (``synthetic_result_guard``). The migrated application
database keeps ``tr_result_insert_forbidden`` unconditionally; nothing here,
or anywhere else, may swap, weaken or bypass it.
"""
import hashlib
import json
import math
import re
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
  panel_contract_sha256 TEXT NOT NULL,
  -- TX-R2-03: optional exact backend-validated §5.3 stored mapping (additive;
  -- both NULL for the unchanged 12-key placeholder route).
  scientific_payload_json TEXT,
  scientific_sha256 TEXT);
CREATE TABLE workflow_audit_event (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
  subject TEXT NOT NULL, recorded_at INTEGER NOT NULL);
CREATE TABLE synthetic_a3_marker (
  id INTEGER PRIMARY KEY CHECK (id=1), state TEXT NOT NULL,
  epoch INTEGER NOT NULL, grant_expires INTEGER NOT NULL,
  freshness_expires INTEGER NOT NULL);
CREATE TABLE synthetic_high_water (
  id INTEGER PRIMARY KEY CHECK (id=1),
  last_time INTEGER NOT NULL,
  last_epoch INTEGER NOT NULL);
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

# TX-R2-03: the closed key inventory of the exact §5.3 stored mapping the
# backend validator returns. Derived from the SINGLE SOURCE OF TRUTH
# (proposed_response), never re-declared here, so the fabric can never drift
# from the reviewed wire contract. ``result_sha256``, ``status``, ``reason``,
# timestamps, ``fence_token`` and ``worker_id`` are NOT part of it (the IPC
# amendment §"Canonical persisted hash input" excludes them).
try:  # the fabric is test-only; backend contract modules are importable
    from backend.app.term1_c2.proposed_response import (
        BINDING_FIELDS as _BINDING_FIELDS, IDENTITY as _IDENTITY,
        SCORES as _SCORES, RENAMED as _RENAMED, SIBLINGS as _SIBLINGS)
    SCIENTIFIC_KEYS = frozenset(
        (k for k in _BINDING_FIELDS if k not in ('fence_token', 'worker_id'))
    ) | frozenset(_IDENTITY) | frozenset(_SCORES) | frozenset(_RENAMED.values()) | {
        'lime_status'} | frozenset(_SIBLINGS.values())
except Exception:  # pragma: no cover - hard failure beats a silent drift
    SCIENTIFIC_KEYS = frozenset()

# Binding keys the scientific payload must agree with the validated result
# payload on (storage-layer cross-check; full scientific semantics are the
# backend validator's job, exercised before completion is ever attempted).
SCIENTIFIC_BINDING_KEYS = ('assessment_id', 'attempt_id', 'snapshot_id',
                           'snapshot_sha256', 'generation', 'panel_id',
                           'panel_version', 'panel_contract_sha256',
                           'schema_version')

_HEX64 = re.compile(r'[0-9a-f]{64}')
_ID = re.compile(r'[a-z0-9-]{1,64}')
# TX-R2-03 alignment: the REAL C2 panel identifier (backend constants PANEL_ID
# = 'da_a2_resting_v1') contains underscores. The ENTITY-identifier rule stays
# strict (test_identifier_format_refused still refuses 'res_1'); only the
# panel identifier accepts the real contract's character class.
_PANEL_ID = re.compile(r'[a-z0-9_-]{1,64}')
_VER = re.compile(r'[0-9]+(\.[0-9A-Za-z-]+){0,3}')
SCHEMA_VERSION = 'term1.c2.result/v1'
# TX-R2-02: explicit "nothing observed yet" sentinel for the durable anchor.
HIGH_WATER_UNOBSERVED = (-1, -1)

# Default fabricated fabric identifiers — the historical single-assessment
# fixture shape. ``seed()`` may override every field so the integration
# candidate can run the WIRE-format contract (canonical UUID identities, the
# real panel constants) on the same disposable fabric.
DEFAULT_FABRIC = {
    'assessment_id': 'asm-1', 'attempt_id': 'atm-1', 'snapshot_id': 'snap-1',
    'patient_id': 'pat-1', 'assignment_id': 'asg-1', 'consent_id': 'cns-1',
    'worker_id': 'worker-x', 'fence_token': 'fence-x', 'generation': 3,
    'snapshot_sha256': '5' * 64,
    'panel_id': 'da-a2-resting-v1', 'panel_version': '1.0.0',
    'panel_contract_sha256': 'a' * 64,
}


def _digest_payload(payload):
    return hashlib.sha256(h.canonical(payload)).hexdigest()


def _row_digest(rows):
    return hashlib.sha256(h.canonical([list(r) for r in rows])).hexdigest()


def establish_high_water(connection, *, now, epoch):
    """TX-R2-02: authority-side establishment of the durable high-water state.

    Must be called ONCE, by an authority path independent of any publisher
    connection (in tests: a separate ``connect_independent`` connection),
    BEFORE any completion is attempted. Strict: an existing row refuses
    (``high_water_already_established``) unless byte-identical; any regression
    relative to an existing row refuses (``high_water_rollback``). The
    publisher can only READ and advance this row inside a committed
    completion transaction.
    """
    # (-1, -1) is the explicit UNOBSERVED sentinel (matches the retired
    # in-memory double's initial state); anything else must be non-negative.
    if type(now) is not int or type(epoch) is not int:
        raise ValueError('high_water_invalid_establishment')
    if (now, epoch) != HIGH_WATER_UNOBSERVED and (now < 0 or epoch < 0):
        raise ValueError('high_water_invalid_establishment')
    row = connection.execute(
        'SELECT last_time, last_epoch FROM synthetic_high_water WHERE id=1'
    ).fetchone()
    if row is not None:
        if (row[0], row[1]) != (now, epoch):
            raise ValueError('high_water_already_established')
        return
    connection.execute(
        'INSERT INTO synthetic_high_water (id, last_time, last_epoch) '
        'VALUES (1, ?, ?)', (now, epoch))


def connect_independent(path, *, busy_timeout=2000):
    """A configured independent connection to a disposable file-backed DB."""
    conn = sqlite3.connect(str(path), isolation_level=None, timeout=busy_timeout / 1000.0,
                         check_same_thread=False)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute(f'PRAGMA busy_timeout={int(busy_timeout)}')
    return conn


class MutableClock:
    """Test-only synthetic clock. NOT trusted production time."""
    def __init__(self, start):
        if type(start) is not int or start < 0:
            raise ValueError('invalid_clock')
        self._now = start
        self.samples = 0

    def __call__(self):
        self.samples += 1
        return self._now

    def set(self, value):
        if type(value) is not int or value < self._now:
            raise ValueError('clock_regression')
        self._now = value


def validate_result_payload(result):
    """Strict structural/type validation of the synthetic placeholder result.

    Returns the payload on success; raises ValueError(reason) otherwise.
    Exact integer types only (never ``bool``); closed 64-hex digests; exact
    schema_version; closed key inventory.
    """
    if type(result) is not dict or set(result) != REQUIRED_RESULT_KEYS:
        raise ValueError('result_inventory')
    if result['schema_version'] != SCHEMA_VERSION:
        raise ValueError('result_schema_version')
    for key in ('result_id', 'assessment_id', 'snapshot_id',
                'attempt_id'):
        v = result[key]
        if type(v) is not str or _ID.fullmatch(v) is None:
            raise ValueError('result_identifier')
    v = result['panel_id']
    if type(v) is not str or _PANEL_ID.fullmatch(v) is None:
        raise ValueError('result_identifier')
    v = result['panel_version']
    if type(v) is not str or _VER.fullmatch(v) is None:
        raise ValueError('result_identifier')
    for key in ('snapshot_sha256', 'panel_contract_sha256'):
        v = result[key]
        if type(v) is not str or _HEX64.fullmatch(v) is None:
            raise ValueError('result_digest_format')
    if type(result['generation']) is not int:  # bool is a subclass; type() is exact
        raise ValueError('result_generation_type')
    if result['generation'] < 1:
        raise ValueError('result_generation')
    if result['serving_eligibility'] != 'RESEARCH_ONLY':
        raise ValueError('result_identity')
    if type(result['clinical_use_authorized']) is not int:
        raise ValueError('result_clinical_flag_type')
    if result['clinical_use_authorized'] != 0:
        raise ValueError('result_identity')
    return result


class SyntheticCompletionDatabase:
    """In-memory or file-backed synthetic completion transaction.

    path=None  -> disposable :memory: database (single-process tests).
    path=Path  -> disposable file-backed database (independent-connection
                  contention tests). The file must be owned by the test.
    """

    TABLES = ('assignment', 'consent', 'assessment_snapshot', 'assessment',
              'inference_attempt', 'inference_result',
              'workflow_audit_event', 'synthetic_a3_marker',
              'synthetic_high_water')

    def __init__(self, path=None, *, busy_timeout=2000):
        self.path = path
        self.fabric = dict(DEFAULT_FABRIC)
        if path is None:
            self.db = sqlite3.connect(':memory:', isolation_level=None, check_same_thread=False)
            self.db.execute('PRAGMA busy_timeout=5000')
            self.db.executescript(SCHEMA)
        else:
            self.db = connect_independent(path, busy_timeout=busy_timeout)
            existing = self.db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            if existing:
                raise ValueError('disposable_database_not_empty')
            self.db.executescript(SCHEMA)
        self.db.execute('PRAGMA foreign_keys=ON')
        assert self.db.execute('PRAGMA foreign_keys').fetchone()[0] == 1

    @classmethod
    def attach(cls, path, *, busy_timeout=3000):
        """Attach a second independent publisher connection to an EXISTING
        disposable file-backed database (test-only; never seeds, never
        creates). Used solely for genuine-contention tests."""
        obj = cls.__new__(cls)
        obj.path = path
        obj.fabric = dict(DEFAULT_FABRIC)
        obj.db = connect_independent(path, busy_timeout=busy_timeout)
        return obj

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    # ------------------------------------------------------------------ #
    # test fixtures (synthetic prerequisites)
    # ------------------------------------------------------------------ #
    def seed(self, *, lease_until=1600, marker_state='ACTIVE',
             marker_epoch=1, grant_expires=5000, freshness_expires=2000,
             seed_high_water=True, **fabric_overrides):
        """Fixture prerequisites. TX-R2-02: the durable high-water anchor is
        established here with the UNOBSERVED sentinel by default (fixture-side
        simulation of the independent authority). Pass
        ``seed_high_water=False`` to prove a completion refuses without an
        anchor, or establish it through ``establish_high_water()`` on a
        genuinely independent connection (as the TX-R2 tests do).

        ``fabric_overrides`` (any ``DEFAULT_FABRIC`` key) re-shapes the seeded
        identities/panel so the A1.5 integration candidate can run the WIRE
        contract (canonical UUID identities, real panel constants) on this
        same disposable fabric. Defaults preserve the historical fixture
        shape exactly."""
        unknown = set(fabric_overrides) - set(DEFAULT_FABRIC)
        if unknown:
            raise ValueError('unknown_fabric_override')
        self.fabric = {**DEFAULT_FABRIC, **fabric_overrides}
        f = self.fabric
        d = self.db
        d.execute("INSERT INTO assignment VALUES (?,?,'ACTIVE')",
                  (f['assignment_id'], f['patient_id']))
        d.execute("INSERT INTO consent VALUES (?,?,'GRANTED')",
                  (f['consent_id'], f['patient_id']))
        d.execute("INSERT INTO assessment_snapshot VALUES (?,?,?)",
                  (f['snapshot_id'], f['patient_id'], f['snapshot_sha256']))
        d.execute(
            "INSERT INTO assessment VALUES (?,?,?,?,?,"
            "'INFERENCE_RUNNING',?,?,NULL,?,?,?)",
            (f['assessment_id'], f['patient_id'], f['snapshot_id'],
             f['assignment_id'], f['consent_id'], f['generation'],
             f['attempt_id'], f['panel_id'], f['panel_version'],
             f['panel_contract_sha256']))
        d.execute(
            "INSERT INTO inference_attempt VALUES (?,?,?,?,?,?,"
            "'INFERENCE_RUNNING')",
            (f['attempt_id'], f['assessment_id'], f['generation'],
             f['worker_id'], f['fence_token'], lease_until))
        d.execute("INSERT INTO synthetic_a3_marker VALUES (1,?,?,?,?)",
                  (marker_state, marker_epoch, grant_expires, freshness_expires))
        if seed_high_water:
            establish_high_water(d, now=HIGH_WATER_UNOBSERVED[0],
                                 epoch=HIGH_WATER_UNOBSERVED[1])

    def add_snapshot(self, snapshot_id, patient_id, sha256=None):
        """Synthetic helper to fabricate a (possibly hostile) snapshot row."""
        self.db.execute(
            'INSERT INTO assessment_snapshot VALUES (?,?,?)',
            (snapshot_id, patient_id, sha256 or hashlib.sha256(snapshot_id.encode()).hexdigest()))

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

    def revoke_marker(self):
        """Synthetic linearized revocation: wins the write lock against any
        uncommitted or subsequent completion attempt."""
        self.db.execute("UPDATE synthetic_a3_marker SET state='REVOKED', epoch=epoch+1 "
                        "WHERE id=1")

    def supersede_attempt(self, attempt_id='atm-2', generation=4, lease_until=2900):
        d = self.db
        f = getattr(self, 'fabric', DEFAULT_FABRIC)
        d.execute("INSERT INTO inference_attempt VALUES (?,?,?,'worker-y','fence-y',?,"
                  "'INFERENCE_RUNNING')",
                  (attempt_id, f['assessment_id'], generation, lease_until))
        d.execute("UPDATE assessment SET current_generation=?, active_attempt_id=? "
                  "WHERE assessment_id=?",
                  (generation, attempt_id, f['assessment_id']))

    # ------------------------------------------------------------------ #
    # result fabrication (synthetic placeholder — NOT the scientific wire)
    # ------------------------------------------------------------------ #
    def fabricate_result(self, **overrides):
        f = getattr(self, 'fabric', DEFAULT_FABRIC)
        payload = {
            'result_id': 'res-1', 'assessment_id': f['assessment_id'],
            'snapshot_id': f['snapshot_id'],
            'snapshot_sha256': f['snapshot_sha256'],
            'attempt_id': f['attempt_id'], 'generation': f['generation'],
            'panel_id': f['panel_id'], 'panel_version': f['panel_version'],
            'panel_contract_sha256': f['panel_contract_sha256'],
            'schema_version': SCHEMA_VERSION,
            'serving_eligibility': 'RESEARCH_ONLY', 'clinical_use_authorized': 0,
        }
        payload.update(overrides)
        return payload

    def result_digest(self, payload):
        return _digest_payload(payload)

    # ------------------------------------------------------------------ #
    # the completion transaction (synthetic; the only success path here)
    # ------------------------------------------------------------------ #
    def complete(self, *, attempt_id, generation, worker_id, fence_token,
                 result, expected_result_sha256, clock,
                 after_lock_acquired=None, before_commit=None,
                 crash_at=None, fail_commit=False,
                 scientific=None, scientific_sha256=None,
                 wire_result_sha256=None):
        """Synthetic completion. ``clock()`` — an injectable trusted synthetic
        clock — is sampled ONCE immediately after the write lock is acquired;
        a MANDATORY precommit recheck re-samples it immediately before COMMIT.

        TX-R2-01: EVERY operation after ``BEGIN IMMEDIATE`` is rollback-
        protected by a committed-flag ``finally``: any exit path attempts
        exactly one rollback before the original exception propagates, and a
        committed transaction is never rolled back.

        TX-R2-02: the durable ``synthetic_high_water`` anchor is read inside
        the write lock; an unestablished anchor refuses
        (``high_water_not_established``), any time/epoch regression refuses
        (``high_water_rollback``), and the anchor advances ONLY inside this
        transaction — a refusal, crash injection or commit refusal leaves it
        untouched (proved by row-digest residue checks).

        TX-R2-03: ``scientific`` (the exact backend-validated §5.3 stored
        mapping), its canonical ``scientific_sha256`` and the wire-validated
        ``wire_result_sha256`` are an all-or-nothing triple; the payload is
        persisted atomically with the result row after closed-inventory,
        identity-constant, digest and binding cross-checks.

        ``after_lock_acquired`` / ``before_commit`` are deterministic test
        hooks, never activation inputs. ``fail_commit`` is PRECOMMIT failure
        injection (raises before ``commit()``); it is not a process crash and
        not a commit-refusal.
        """
        if expected_result_sha256 is None:
            raise ValueError('expected_result_sha256_required')
        if type(expected_result_sha256) is not str or _HEX64.fullmatch(expected_result_sha256) is None:
            raise ValueError('expected_result_sha256_malformed')
        validate_result_payload(result)
        result_sha256 = _digest_payload(result)
        if result_sha256 != expected_result_sha256:
            raise ValueError('result_identity')

        # TX-R2-03 pre-transaction validation of the scientific triple.
        scientific_blob = scientific_digest = None
        supplied = (scientific is not None, scientific_sha256 is not None,
                    wire_result_sha256 is not None)
        if any(supplied) and not all(supplied):
            raise ValueError('scientific_bundle_required')
        if scientific is not None:
            if type(scientific) is not dict or set(scientific) != set(SCIENTIFIC_KEYS):
                raise ValueError('scientific_inventory')
            if not SCIENTIFIC_KEYS:
                raise ValueError('scientific_contract_unavailable')
            if scientific['serving_eligibility'] != 'RESEARCH_ONLY':
                raise ValueError('result_identity')
            if scientific['clinical_use_authorized'] is not False:
                raise ValueError('result_identity')
            if scientific['lime_status'] not in ('CERTIFIED',
                                                 'WITHHELD_QUALITY_NOT_MET'):
                raise ValueError('lime_status')
            if (scientific['lime_status'] == 'CERTIFIED') != (
                    scientific['lime_json'] is not None):
                raise ValueError('lime_consistency')
            for key in ('raw_model_score', 'raw_model_log_odds',
                        'calibrated_research_score', 'calibrated_log_odds'):
                value = scientific[key]
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError('scientific_score_type')
            scientific_digest = _digest_payload(scientific)
            if (type(scientific_sha256) is not str
                    or _HEX64.fullmatch(scientific_sha256) is None
                    or scientific_sha256 != scientific_digest):
                raise ValueError('scientific_digest_mismatch')
            if (type(wire_result_sha256) is not str
                    or _HEX64.fullmatch(wire_result_sha256) is None
                    or wire_result_sha256 != scientific_digest):
                raise ValueError('wire_digest_mismatch')
            scientific_blob = h.canonical(scientific).decode('utf-8')

        db = self.db
        db.execute('BEGIN IMMEDIATE')
        committed = False
        try:
            if after_lock_acquired is not None:
                after_lock_acquired(db)
            now = clock()  # post-lock authorization sample (linearization point)

            marker = db.execute(
                'SELECT state, epoch, grant_expires, freshness_expires '
                'FROM synthetic_a3_marker WHERE id=1').fetchone()
            if marker is None or marker[0] != 'ACTIVE':
                raise ValueError('activation_not_active')
            # TX-R2-02: durable, independently established high-water state.
            anchor = db.execute(
                'SELECT last_time, last_epoch FROM synthetic_high_water '
                'WHERE id=1').fetchone()
            if anchor is None:
                raise ValueError('high_water_not_established')
            if now < anchor[0] or marker[1] < anchor[1]:
                raise ValueError('high_water_rollback')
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
            # TX-R1-01: exact patient binding across the whole chain
            if snapshot[1] != patient_id:
                raise ValueError('cross_patient_snapshot')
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

            # TX-R2-03: the scientific payload's binding subset must agree
            # exactly with the independently validated result payload.
            if scientific is not None:
                for key in SCIENTIFIC_BINDING_KEYS:
                    if scientific[key] != result[key]:
                        raise ValueError('scientific_binding_mismatch')

            # live consent and assignment reauthorization inside the write lock
            # (exact OWNERSHIP included)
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
                'clinical_use_authorized, panel_id, panel_version, panel_contract_sha256, '
                'scientific_payload_json, scientific_sha256) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (result['result_id'], assessment_id, attempt_id, generation, snapshot_id,
                 result_sha256, result['serving_eligibility'],
                 result['clinical_use_authorized'], panel_id, panel_version,
                 panel_contract_sha256, scientific_blob, scientific_digest))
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
            # TX-R2-02: advance the durable high-water INSIDE the transaction;
            # monotonicity was enforced above, so this cannot regress it.
            db.execute(
                'UPDATE synthetic_high_water SET last_time=?, last_epoch=? '
                'WHERE id=1', (now, marker[1]))
            if crash_at == 'after_highwater':
                raise RuntimeError('synthetic_crash_after_highwater')
            # TX-R1-01: FK integrity re-verified INSIDE the critical section
            fk_violations = db.execute('PRAGMA foreign_key_check').fetchall()
            if fk_violations:
                raise ValueError('fk_violation_detected')
            if before_commit is not None:
                before_commit(db)
            if crash_at == 'before_commit':
                raise RuntimeError('synthetic_crash_before_commit')
            # TX-R1-04: mandatory PRECOMMIT RECHECK — wall-clock is not
            # transactional; fail-closed refuse + rollback on lapse
            recheck = clock()
            marker = db.execute(
                'SELECT grant_expires, freshness_expires FROM synthetic_a3_marker WHERE id=1'
            ).fetchone()
            if recheck >= min(marker[0], marker[1]):
                raise ValueError('authorization_window_lapsed_precommit')
            lease = db.execute('SELECT lease_until FROM inference_attempt WHERE attempt_id=?',
                               (attempt_id,)).fetchone()[0]
            if recheck >= lease:
                raise ValueError('lease_expired_precommit')
            if fail_commit:
                raise RuntimeError('synthetic_commit_failure')
            db.commit()
            committed = True
        finally:
            # TX-R2-01: EVERY post-BEGIN exit path that has not committed
            # attempts exactly one rollback before the exception propagates.
            if not committed:
                db.rollback()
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

    def row_audit(self):
        """Canonical per-table row counts and digests (independent evidence)."""
        audit = {}
        for table in self.TABLES:
            rows = self.db.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
            audit[table] = {'count': len(rows), 'digest': _row_digest(rows)}
        return audit

    def fk_integrity(self):
        return self.db.execute('PRAGMA foreign_key_check').fetchall()

    def guard_present(self):
        return self.db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' "
            "AND name='synthetic_result_guard'").fetchone()[0] == 1

    #: Terminal failure states the real C2 lifecycle can produce without any
    #: result row (TX-R2-04 reconciliation completeness).
    TERMINAL_FAILURE_STATES = ('INFERENCE_ERROR', 'INFERENCE_UNAVAILABLE',
                               'INFERENCE_ABSTAINED')

    def inspect_completion_state(self, *, attempt_id='atm-1',
                                 assessment_id='asm-1'):
        """TX-R2-04: inspection-only reconciliation of commit-outcome
        uncertainty over the FULL observable persisted state.

        Returns a structured verdict describing PERSISTED state for the named
        attempt/assessment (defaults preserve the historical single-attempt
        contract). It repairs nothing and replays nothing. Verdicts:

        * ``COMMITTED_STATE_FOUND`` — result row present and exactly bound;
          attempt SUCCEEDED; assessment SUCCEEDED with the pointer resolving
          to that result and no running pointer; exactly one publication
          audit for this attempt; no orphan publication audits; FK clean;
          anchor present.
        * ``NOT_COMMITTED_CLEAN_PENDING`` — no result anywhere for the
          attempt; attempt RUNNING; assessment RUNNING pointing at this
          attempt; zero audits for it; FK clean; anchor present.
        * ``TERMINAL_CLEAN_NO_RESULT`` — attempt and assessment both in the
          SAME terminal failure state with no running pointer, no result and
          no audit (the lifecycle's clean fail-closed completion; this fabric
          cannot produce it through ``complete()`` — it is observable state
          reconciliation only).
        * ``AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION`` — EVERYTHING else,
          including any partial cross-table combination. The only safe
          recovery is manual inspection; never auto-replay.
        """
        db = self.db
        result_row = db.execute(
            'SELECT result_id, attempt_id, generation, snapshot_id, result_sha256, '
            'scientific_sha256 FROM inference_result WHERE attempt_id=?',
            (attempt_id,)).fetchone()
        attempt = db.execute(
            'SELECT state FROM inference_attempt WHERE attempt_id=?',
            (attempt_id,)).fetchone()
        assessment = db.execute(
            'SELECT status, current_result_id, active_attempt_id, current_generation '
            'FROM assessment WHERE assessment_id=?', (assessment_id,)).fetchone()
        audits = db.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published' "
            'AND subject=?', (attempt_id,)).fetchone()[0]
        orphan_audits = db.execute(
            "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published' "
            'AND subject<>?', (attempt_id,)).fetchone()[0]
        anchor = db.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water WHERE id=1'
        ).fetchone()
        fk_violations = db.execute('PRAGMA foreign_key_check').fetchall()
        clean_integrity = (fk_violations == [] and anchor is not None
                           and orphan_audits == 0)
        if attempt is None or assessment is None:
            verdict = 'AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION'
        elif (result_row is not None
              and attempt[0] == 'INFERENCE_SUCCEEDED' and audits == 1
              and assessment[0] == 'INFERENCE_SUCCEEDED'
              and assessment[1] == result_row[0] and assessment[2] is None
              and clean_integrity):
            verdict = 'COMMITTED_STATE_FOUND'
        elif (result_row is None and attempt[0] == 'INFERENCE_RUNNING'
              and audits == 0
              and assessment[0] == 'INFERENCE_RUNNING'
              and assessment[2] == attempt_id and clean_integrity):
            verdict = 'NOT_COMMITTED_CLEAN_PENDING'
        elif (result_row is None and audits == 0
              and attempt[0] in self.TERMINAL_FAILURE_STATES
              and assessment[0] == attempt[0] and assessment[2] is None
              and clean_integrity):
            verdict = 'TERMINAL_CLEAN_NO_RESULT'
        else:
            verdict = 'AMBIGUOUS_REQUIRE_MANUAL_RECONCILIATION'
        return {'verdict': verdict, 'result': result_row,
                'attempt_state': attempt[0] if attempt is not None else None,
                'assessment_status': assessment[0] if assessment is not None else None,
                'audit_count': audits, 'orphan_audit_count': orphan_audits,
                'high_water': anchor, 'fk_violations': len(fk_violations)}

    def verify_postconditions(self, *, expected_result_sha256=None):
        """Independently reconstructed cross-table consistency checks.

        Both directions of every relationship are checked. The verifier never
        mutates anything and never trusts trigger side effects alone.
        Returns a list of violations (empty iff postconditions hold).
        """
        db, violations = self.db, []
        results = db.execute(
            'SELECT result_id, assessment_id, attempt_id, generation, snapshot_id, '
            'result_sha256, serving_eligibility, clinical_use_authorized, '
            'panel_id, panel_version, panel_contract_sha256, '
            'scientific_payload_json, scientific_sha256 '
            'FROM inference_result').fetchall()
        if len(results) > 1:
            violations.append('multiple_results')

        succeeded_attempts = {row[0] for row in db.execute(
            "SELECT attempt_id FROM inference_attempt WHERE state='INFERENCE_SUCCEEDED'")}
        result_attempt_ids = {r[2] for r in results}
        # every succeeded attempt has exactly one result (forward direction)
        for attempt_id in succeeded_attempts:
            count = sum(1 for r in results if r[2] == attempt_id)
            if count != 1:
                violations.append('succeeded_attempt_without_result')
        # every result belongs to its succeeded attempt and binds exactly
        for (result_id, assessment_id, attempt_id, generation, snapshot_id,
             result_sha256, eligibility, clinical,
             panel_id, panel_version, panel_contract_sha256,
             scientific_payload_json, scientific_sha256) in results:
            if attempt_id not in succeeded_attempts:
                violations.append('result_without_succeeded_attempt')
            attempt = db.execute(
                'SELECT state, assessment_id, generation FROM inference_attempt '
                'WHERE attempt_id=?', (attempt_id,)).fetchone()
            if attempt is None or attempt != ('INFERENCE_SUCCEEDED', assessment_id, generation):
                violations.append('result_attempt_mismatch')
            assessment = db.execute(
                'SELECT status, current_result_id, active_attempt_id, snapshot_id, '
                'current_generation, panel_id, panel_version, panel_contract_sha256 '
                'FROM assessment WHERE assessment_id=?', (assessment_id,)).fetchone()
            if assessment is None:
                violations.append('assessment_missing')
            else:
                (status, current_result_id, active_attempt_id,
                 a_snapshot_id, a_generation, a_panel_id, a_panel_version,
                 a_panel_contract) = assessment
                if status != 'INFERENCE_SUCCEEDED':
                    violations.append('assessment_not_succeeded')
                if current_result_id != result_id or active_attempt_id is not None:
                    violations.append('assessment_pointer_mismatch')
                if a_snapshot_id != snapshot_id:
                    violations.append('assessment_snapshot_mismatch')
                if a_generation != generation:
                    violations.append('generation_mismatch')
                if (panel_id, panel_version, panel_contract_sha256) != (
                        a_panel_id, a_panel_version, a_panel_contract):
                    violations.append('panel_mismatch')
            snapshot = db.execute(
                'SELECT sha256 FROM assessment_snapshot WHERE snapshot_id=?',
                (snapshot_id,)).fetchone()
            if snapshot is None:
                violations.append('snapshot_missing')
            if eligibility != 'RESEARCH_ONLY' or clinical != 0:
                violations.append('serving_or_clinical_flag')
            if _HEX64.fullmatch(result_sha256 or '') is None:
                violations.append('result_digest_malformed')
            if expected_result_sha256 is not None and result_sha256 != expected_result_sha256:
                violations.append('expected_result_digest_mismatch')
            audits = db.execute(
                "SELECT COUNT(*) FROM workflow_audit_event WHERE event='result_published' "
                'AND subject=?', (attempt_id,)).fetchone()[0]
            if audits != 1:
                violations.append('audit_event_missing_or_duplicated')
            # TX-R2-03: the persisted scientific payload, when present, must
            # be canonical, digest-consistent and binding-consistent.
            if (scientific_payload_json is None) != (scientific_sha256 is None):
                violations.append('scientific_payload_malformed')
            elif scientific_payload_json is not None:
                try:
                    payload = json.loads(scientific_payload_json)
                    if type(payload) is not dict or set(payload) != set(SCIENTIFIC_KEYS):
                        raise ValueError
                    recomputed = hashlib.sha256(
                        json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                   ensure_ascii=False,
                                   allow_nan=False).encode('utf-8')).hexdigest()
                except (ValueError, TypeError, UnicodeError):
                    violations.append('scientific_payload_malformed')
                else:
                    if recomputed != scientific_sha256:
                        violations.append('scientific_payload_digest_mismatch')
                    binding = {'assessment_id': assessment_id,
                               'attempt_id': attempt_id, 'snapshot_id': snapshot_id,
                               'generation': generation, 'panel_id': panel_id,
                               'panel_version': panel_version,
                               'panel_contract_sha256': panel_contract_sha256,
                               'schema_version': SCHEMA_VERSION,
                               'serving_eligibility': 'RESEARCH_ONLY'}
                    if any(payload.get(k) != v for k, v in binding.items()):
                        violations.append('scientific_binding_mismatch')
                    if payload.get('clinical_use_authorized') is not False:
                        violations.append('scientific_binding_mismatch')
        # every succeeded assessment's pointer resolves to exactly one result
        for (assessment_id, current_result_id) in db.execute(
                "SELECT assessment_id, current_result_id FROM assessment "
                "WHERE status='INFERENCE_SUCCEEDED'"):
            count = sum(1 for r in results if r[2] is not None and r[0] == current_result_id)
            if current_result_id is None or count != 1:
                violations.append('succeeded_assessment_without_result')
        # no orphan completion evidence: every publication audit names a real completion
        for (subject,) in db.execute(
                "SELECT subject FROM workflow_audit_event WHERE event='result_published'"):
            count = sum(1 for r in results if r[2] == subject)
            if count != 1:
                violations.append('orphan_publication_audit')
        # running-attempt pointer discipline
        for (attempt_id,) in db.execute(
                "SELECT attempt_id FROM inference_attempt WHERE state='INFERENCE_RUNNING'"):
            pointed = db.execute(
                'SELECT COUNT(*) FROM assessment WHERE active_attempt_id=?',
                (attempt_id,)).fetchone()[0]
            if pointed != 1:
                violations.append('running_attempt_without_pointer')
        # TX-R2-02: durable high-water anchor integrity
        anchors = db.execute(
            'SELECT last_time, last_epoch FROM synthetic_high_water').fetchall()
        if len(anchors) != 1:
            violations.append('high_water_anchor_invalid')
        elif results and anchors[0] == HIGH_WATER_UNOBSERVED:
            violations.append('high_water_not_advanced')
        elif results:
            newest_audit = db.execute(
                "SELECT MAX(recorded_at) FROM workflow_audit_event "
                "WHERE event='result_published'").fetchone()[0]
            if newest_audit is not None and anchors[0][0] < newest_audit:
                violations.append('high_water_not_advanced')
        return violations
