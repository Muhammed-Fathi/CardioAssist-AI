"""Isolated synthetic signature/clock/rollback exercises, not production A3."""
import copy
import hashlib
import json
import sqlite3
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from tests.backend.term1_c2 import synthetic_a3_harness as h


@pytest.fixture
def materials():
    reviewer, owner = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    binding = {'deployment':'synthetic-deployment','commit':'a'*40,'tree':'b'*40,'manifest':'c'*64,'source':'d'*64,
               'siblings':{name:format(i+1,'064x') for i,name in enumerate(h.NAMES)}}
    evidence = h.envelope(dict(type='evidence', **binding, issued=100,expires=1000), reviewer)
    grant = h.envelope(dict(type='grant', **binding, issued=100,expires=1000,grant_id='synthetic-grant',epoch=1,
                            evidence_sha256=hashlib.sha256(evidence).hexdigest()), owner)
    freshness = h.envelope(dict(type='freshness',deployment=binding['deployment'],grant_id='synthetic-grant',epoch=1,issued=100,expires=400), owner)
    return reviewer,owner,binding,evidence,grant,freshness


def check(m, now=101, water=None):
    r,o,b,e,g,f = m
    return h.verify_activation(e,g,f,reviewer=r.public_key(),owner=o.public_key(),now=now,expected=b,highwater=water or h.SyntheticHighWater())


def test_signatures_and_exact_bindings(materials):
    assert check(materials)['epoch'] == 1
    r,o,b,e,g,f = materials
    with pytest.raises(ValueError): h.verify_activation(e,g,f,reviewer=o.public_key(),owner=o.public_key(),now=101,expected=b,highwater=h.SyntheticHighWater())
    bad = dict(b, tree='e'*40)
    with pytest.raises(ValueError): h.verify_activation(e,g,f,reviewer=r.public_key(),owner=o.public_key(),now=101,expected=bad,highwater=h.SyntheticHighWater())
    with pytest.raises(ValueError): h.verify(g[:-1]+b' ', 'grant', o.public_key(), 101)
    with pytest.raises(ValueError): h.verify(b'{"payload":{},"payload":{},"signature":"x"}', 'grant', o.public_key(), 101)
    with pytest.raises(ValueError): check(materials, now=400)


def test_rollback_and_revocation_epoch(materials):
    water = h.SyntheticHighWater(); water.advance(200, 2)
    with pytest.raises(ValueError, match='rollback'): check(materials, now=199, water=water)
    with pytest.raises(ValueError, match='rollback'): check(materials, now=201, water=water)
    r,o,b,e,g,f = materials
    revoke = h.envelope(dict(type='revocation',deployment=b['deployment'],grant_id='synthetic-grant',epoch=2,issued=100,expires=300),o)
    assert h.verify(revoke, 'revocation', o.public_key(), 201)['epoch'] == 2


def test_synthetic_sql_transaction_rolls_back_on_crash():
    db = sqlite3.connect(':memory:', isolation_level=None)
    db.execute('CREATE TABLE fixture_result(id INTEGER PRIMARY KEY, value TEXT NOT NULL)')
    db.execute("INSERT INTO fixture_result VALUES (1, 'preserve')")
    db.execute("CREATE TRIGGER fixture_barrier BEFORE INSERT ON fixture_result BEGIN SELECT RAISE(ABORT, 'disabled'); END")
    for point in (1,2,3):
        with pytest.raises(RuntimeError):
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('CREATE TABLE fixture_activation(state TEXT NOT NULL)')
                if point == 1: raise RuntimeError()
                db.execute('DROP TRIGGER fixture_barrier')
                if point == 2: raise RuntimeError()
                db.execute("INSERT INTO fixture_activation VALUES ('ACTIVE')")
                raise RuntimeError()
            finally:
                db.rollback()
        assert db.execute('SELECT value FROM fixture_result').fetchall() == [('preserve',)]
        assert db.execute("SELECT count(*) FROM sqlite_master WHERE name='fixture_barrier'").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM sqlite_master WHERE name='fixture_activation'").fetchone()[0] == 0
    db.close()


def test_synthetic_activation_fence_and_revocation(materials):
    r,o,b,e,g,f = materials
    db, water = h.SyntheticDatabase(), h.SyntheticHighWater()
    db.db.execute("INSERT INTO attempt VALUES ('a',1,'worker','fence',250,1,1)")
    with pytest.raises(RuntimeError):
        db.activate(e,g,f,reviewer=r.public_key(),owner=o.public_key(),now=101,expected=b,highwater=water,crash=True)
    assert db.db.execute("SELECT count(*) FROM sqlite_master WHERE name='fixture_barrier'").fetchone()[0] == 1
    db.activate(e,g,f,reviewer=r.public_key(),owner=o.public_key(),now=101,expected=b,highwater=water)
    with pytest.raises(ValueError, match='already_activated'):
        db.activate(e,g,f,reviewer=r.public_key(),owner=o.public_key(),now=102,expected=b,highwater=water)
    for generation,worker,fence,now in [(2,'worker','fence',103),(1,'other','fence',103),
                                        (1,'worker','wrong',103),(1,'worker','fence',250)]:
        with pytest.raises(ValueError): db.publish(attempt_id='a',generation=generation,worker=worker,fence=fence,now=now,highwater=water)
    for col in ('consent','assignment'):
        db.db.execute(f'UPDATE attempt SET {col}=0')
        with pytest.raises(ValueError): db.publish(attempt_id='a',generation=1,worker='worker',fence='fence',now=103,highwater=water)
        db.db.execute(f'UPDATE attempt SET {col}=1')
    db.publish(attempt_id='a',generation=1,worker='worker',fence='fence',now=103,highwater=water)
    revocation = h.envelope(dict(type='revocation',deployment=b['deployment'],grant_id='synthetic-grant',epoch=2,issued=100,expires=300),o)
    db.revoke(revocation,owner=o.public_key(),now=104,highwater=water)
    assert db.db.execute('SELECT COUNT(*) FROM fixture_result').fetchone()[0] == 1
    with pytest.raises(ValueError): db.publish(attempt_id='a',generation=1,worker='worker',fence='fence',now=105,highwater=water)
    with pytest.raises(ValueError): db.revoke(revocation,owner=o.public_key(),now=105,highwater=water)
