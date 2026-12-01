"""Test-only A3 transaction/signature experiment. Never imported by the app.

No production activation API, real keys, real DB or authorization. This model
is deliberately incomplete: no external clock/high-water trust or A3 grant.
"""
import base64
import hashlib
import json
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
NAMES = ('model.joblib', 'preprocessing.json', 'calibration.json', 'shap_background.json', 'evaluation_summary.json', 'protocol.md')
FIELDS = {
 'evidence': {'type','deployment','commit','tree','manifest','source','siblings','issued','expires'},
 'grant': {'type','deployment','commit','tree','manifest','source','siblings','evidence_sha256','grant_id','epoch','issued','expires'},
 'freshness': {'type','deployment','grant_id','epoch','issued','expires'},
 'revocation': {'type','deployment','grant_id','epoch','issued','expires'},
}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def envelope(payload, key):
    signature = key.sign(('cardioassist.synthetic-a3.' + payload['type'] + '/v1\0').encode() + canonical(payload))
    return canonical({'payload':payload,'signature':base64.urlsafe_b64encode(signature).decode().rstrip('=')})


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('duplicate')
        result[key] = value
    return result


def verify(raw, kind, public_key, now):
    if type(raw) is not bytes or len(raw)>16384 or type(now) is not int:
        raise ValueError('invalid_envelope')
    try:
        env = json.loads(raw.decode(), object_pairs_hook=_unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if type(env) is not dict or set(env) != {'payload','signature'} or canonical(env) != raw: raise ValueError()
        p, signature = env['payload'], env['signature']
        if type(p) is not dict or set(p) != FIELDS[kind] or p['type'] != kind: raise ValueError()
        if type(signature) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{86}', signature): raise ValueError()
        signature_bytes = base64.urlsafe_b64decode(signature + '==')
        if len(signature_bytes) != 64 or base64.urlsafe_b64encode(signature_bytes).decode().rstrip('=') != signature: raise ValueError()
        public_key.verify(signature_bytes, ('cardioassist.synthetic-a3.' + kind + '/v1\0').encode() + canonical(p))
        if type(p['deployment']) is not str or not re.fullmatch(r'[a-z0-9-]{1,64}',p['deployment']): raise ValueError()
        if type(p['issued']) is not int or type(p['expires']) is not int or not p['issued'] <= now < p['expires']: raise ValueError()
        if kind == 'freshness' and p['expires'] - p['issued'] > 300: raise ValueError()
        if 'epoch' in p and (type(p['epoch']) is not int or p['epoch'] < 0): raise ValueError()
        if 'grant_id' in p and (type(p['grant_id']) is not str or not re.fullmatch(r'[a-z0-9-]{1,64}', p['grant_id'])): raise ValueError()
        if kind in ('grant','evidence'):
            if not HEX40.fullmatch(p['commit']) or not HEX40.fullmatch(p['tree']) or not HEX64.fullmatch(p['manifest']) or not HEX64.fullmatch(p['source']): raise ValueError()
            if type(p['siblings']) is not dict or set(p['siblings']) != set(NAMES) or any(type(v) is not str or not HEX64.fullmatch(v) for v in p['siblings'].values()): raise ValueError()
        if kind == 'grant' and (type(p['evidence_sha256']) is not str or not HEX64.fullmatch(p['evidence_sha256'])): raise ValueError()
        return p
    except (ValueError, TypeError, KeyError, UnicodeError, InvalidSignature, OverflowError, RecursionError):
        raise ValueError('invalid_envelope') from None


class SyntheticHighWater:
    """A test double only; deliberately not rollback-resistant production storage."""
    def __init__(self): self.time = -1; self.epoch = -1
    def check(self, now, epoch):
        if type(now) is not int or now < self.time or epoch < self.epoch: raise ValueError('rollback')
    def advance(self, now, epoch):
        self.check(now, epoch); self.time, self.epoch = now, epoch


def verify_activation(evidence, grant, freshness, *, reviewer, owner, now, expected, highwater):
    ev = verify(evidence, 'evidence', reviewer, now)
    gr = verify(grant, 'grant', owner, now)
    fresh = verify(freshness, 'freshness', owner, now)
    fields = ('deployment','commit','tree','manifest','source','siblings')
    if any(ev[k] != expected[k] or gr[k] != expected[k] for k in fields): raise ValueError('binding')
    if gr['evidence_sha256'] != hashlib.sha256(evidence).hexdigest(): raise ValueError('binding')
    if any(fresh[k] != gr[k] for k in ('deployment','grant_id','epoch')): raise ValueError('binding')
    highwater.check(now, gr['epoch'])
    return gr


class SyntheticDatabase:
    """In-memory transaction model; no connection, DB path or application hooks."""
    def __init__(self):
        import sqlite3
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.db.executescript('''
            CREATE TABLE marker (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL,
              deployment TEXT NOT NULL, grant_id TEXT NOT NULL, epoch INTEGER NOT NULL,
              grant_expires INTEGER NOT NULL, fresh_expires INTEGER NOT NULL);
            CREATE TABLE attempt (id TEXT PRIMARY KEY, generation INTEGER NOT NULL, worker TEXT NOT NULL,
              fence TEXT NOT NULL, lease_until INTEGER NOT NULL, consent INTEGER NOT NULL, assignment INTEGER NOT NULL);
            CREATE TABLE fixture_result (id INTEGER PRIMARY KEY, attempt_id TEXT NOT NULL UNIQUE);
            CREATE TRIGGER fixture_barrier BEFORE INSERT ON fixture_result BEGIN SELECT RAISE(ABORT,'disabled'); END;
        ''')

    def activate(self, evidence, grant, freshness, *, reviewer, owner, now, expected, highwater, crash=False):
        data = verify_activation(evidence, grant, freshness, reviewer=reviewer, owner=owner, now=now, expected=expected, highwater=highwater)
        fresh = verify(freshness, 'freshness', owner, now)
        db = self.db
        db.execute('BEGIN IMMEDIATE')
        try:
            if db.execute('SELECT count(*) FROM marker').fetchone()[0]: raise ValueError('already_activated')
            db.execute('DROP TRIGGER fixture_barrier')
            db.execute("CREATE TRIGGER fixture_active_guard BEFORE INSERT ON fixture_result WHEN NOT EXISTS (SELECT 1 FROM marker WHERE id=1 AND state='ACTIVE') BEGIN SELECT RAISE(ABORT,'disabled'); END")
            db.execute('INSERT INTO marker VALUES (1,?,?,?,?,?,?)', ('ACTIVE',data['deployment'],data['grant_id'],data['epoch'],data['expires'],fresh['expires']))
            if crash: raise RuntimeError('synthetic crash')
            db.commit()
        except BaseException:
            db.rollback(); raise
        highwater.advance(now, data['epoch'])

    def publish(self, *, attempt_id, generation, worker, fence, now, highwater):
        db = self.db
        db.execute('BEGIN IMMEDIATE')
        try:
            row = db.execute('SELECT state, epoch, grant_expires, fresh_expires FROM marker WHERE id=1').fetchone()
            attempt = db.execute('SELECT generation, worker, fence, lease_until, consent, assignment FROM attempt WHERE id=?', (attempt_id,)).fetchone()
            if row is None or attempt is None: raise ValueError('unavailable')
            state, epoch, grant_end, freshness_end = row
            highwater.check(now, epoch)
            if (state != 'ACTIVE' or now >= min(grant_end, freshness_end, attempt[3])
                    or (generation,worker,fence) != attempt[:3] or attempt[4:] != (1,1)):
                raise ValueError('fenced')
            db.execute('INSERT INTO fixture_result(attempt_id) VALUES (?)', (attempt_id,))
            db.commit()
        except BaseException:
            db.rollback(); raise
        highwater.advance(now, epoch)

    def revoke(self, raw, *, owner, now, highwater):
        rv = verify(raw, 'revocation', owner, now)
        db = self.db
        db.execute('BEGIN IMMEDIATE')
        try:
            row = db.execute('SELECT state,deployment,grant_id,epoch FROM marker WHERE id=1').fetchone()
            if row is None or row[0] != 'ACTIVE' or (rv['deployment'],rv['grant_id']) != row[1:3] or rv['epoch'] <= row[3]:
                raise ValueError('revocation_refused')
            highwater.check(now, rv['epoch'])
            db.execute("UPDATE marker SET state='REVOKED', epoch=? WHERE id=1", (rv['epoch'],))
            db.execute('DROP TRIGGER fixture_active_guard')
            db.execute("CREATE TRIGGER fixture_barrier BEFORE INSERT ON fixture_result BEGIN SELECT RAISE(ABORT,'disabled'); END")
            db.commit()
        except BaseException:
            db.rollback(); raise
        highwater.advance(now, rv['epoch'])
