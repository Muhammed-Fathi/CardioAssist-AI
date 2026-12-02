"""Test-only DDL crash behavior on a disposable genuinely migrated database."""
import sqlite3
import pytest


def test_disposable_migrated_barrier_transaction_rollback(c2_schema):
    path = c2_schema.removeprefix('sqlite:///')
    db = sqlite3.connect(path, isolation_level=None)
    original = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='tr_result_insert_forbidden'").fetchone()[0]
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('CREATE TABLE synthetic_a3_marker (state TEXT NOT NULL)')
        db.execute('DROP TRIGGER tr_result_insert_forbidden')
        db.execute("INSERT INTO synthetic_a3_marker VALUES ('ACTIVE')")
        # Deliberate crash at the transition boundary; never commit this test.
    finally:
        db.rollback()
    assert db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='tr_result_insert_forbidden'").fetchone()[0] == original
    assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='synthetic_a3_marker'").fetchone()[0] == 0
    assert db.execute('SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
    db.close()
