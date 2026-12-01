"""A1.4 — revision-08 source/schema invariants on a disposable migrated database.

Verifies the accepted, uneditable revision-08 checkpoint on a throwaway database
created by the integrated Alembic head: table inventory presence, exact trigger
name inventory and byte-exact ``tr_result_insert_forbidden``, current-head state,
and the absence of any activation artifact. This is design-verification only —
no migration is authored or reserved, and ``tr_result_insert_forbidden`` must
remain intact byte-for-byte.
"""
import pytest
from sqlalchemy import inspect

from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql
from backend.app.term1_c2_documents.triggers import (
    ASSESSMENT_SCOPE_TRIGGER_OVERRIDE, ATTEMPT_INSERT_TRIGGER_OVERRIDE,
    DOCUMENT_TRIGGER_DEFINITIONS)


def _expected_triggers():
    expected = {**C2_TRIGGER_DEFINITIONS, **DOCUMENT_TRIGGER_DEFINITIONS}
    expected['tr_assessment_scope_insert'] = ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
    expected['tr_attempt_insert_guard'] = ATTEMPT_INSERT_TRIGGER_OVERRIDE
    return expected


def _path(c2_schema):
    path = c2_schema.removeprefix('sqlite:///')
    assert not path.startswith('/:memory:')
    return path


def test_revision08_alembic_head_and_tables(c2_schema):
    import sqlite3
    db = sqlite3.connect(_path(c2_schema))
    try:
        revision = db.execute('SELECT version_num FROM alembic_version').fetchall()
        assert revision == [('20261128_08',)]
        tables = {name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for required in ('assessment_snapshot', 'inference_attempt', 'inference_result',
                         'medical_document', 'document_extraction', 'alembic_version'):
            assert required in tables
        # The activation scaffold must NOT exist at revision 08.
        assert 'a3_activation_state' not in tables
        assert not any(name.startswith('a3_') for name in tables)
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    finally:
        db.close()


def test_revision08_exact_trigger_inventory_and_barrier(c2_schema):
    import sqlite3
    expected = _expected_triggers()
    db = sqlite3.connect(_path(c2_schema))
    try:
        rows = db.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall()
        actual = {name: normalize_trigger_sql(sql or '') for name, sql in rows}
        missing = sorted(set(expected) - set(actual))
        assert missing == [], f'missing revision-08 triggers: {missing}'
        modified = sorted(name for name, want in expected.items()
                          if normalize_trigger_sql(want) != actual[name])
        assert modified == [], f'modified revision-08 triggers: {modified}'
        assert normalize_trigger_sql(actual['tr_result_insert_forbidden']) == \
            normalize_trigger_sql(C2_TRIGGER_DEFINITIONS['tr_result_insert_forbidden'])
    finally:
        db.close()


def test_revision08_no_activation_artifacts_anywhere(c2_schema):
    import sqlite3
    db = sqlite3.connect(_path(c2_schema))
    try:
        names = [name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE '%activation%' OR name LIKE '%a3%'").fetchall()]
        assert names == []
        sql = db.execute(
            "SELECT sql FROM sqlite_master WHERE name='tr_result_insert_forbidden'").fetchone()[0]
        assert 'a3_activation_state' not in sql
    finally:
        db.close()
