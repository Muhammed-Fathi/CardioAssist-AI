"""A1.4 — revision-08 source/schema invariants on a disposable migrated database.

Design-verification only — no migration is authored by this module and
``tr_result_insert_forbidden`` must remain byte-exact. Distinguishes the two
legitimately different comparisons:

* **Literal byte equality** for the acceptance barrier
  ``tr_result_insert_forbidden`` against the exact string constant in
  ``C2_TRIGGER_DEFINITIONS``, modulo one documented normalization: SQLite does
  not retain the statement-terminating semicolon in ``sqlite_master.sql``, so
  the comparison strips trailing semicolons/whitespace on the constant side.
  Nothing else is normalized for the barrier.
* **Normalized equality** (whitespace/rendering-insensitive, via the reviewed
  ``normalize_trigger_sql``) for the remaining 28 triggers, because migration
  rendering may differ in incidental whitespace while remaining identical.

Trigger-name inventories are required to be EXACT in both directions: an
unexpected extra trigger fails this test even when every expected trigger is
present and unmodified. The revision pinned here is the historical, accepted
revision-08 checkpoint (``20261128_08``) — not whatever happens to be the
current Alembic head after later additions; this check is meant to keep
passing unchanged through any future head.
"""
import pytest

from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql
from backend.app.term1_c2_documents.triggers import (
    ASSESSMENT_SCOPE_TRIGGER_OVERRIDE,
    ATTEMPT_INSERT_TRIGGER_OVERRIDE,
    DOCUMENT_TRIGGER_DEFINITIONS)

EXPECTED_REVISION = '20261128_08'


def _expected_triggers():
    expected = {**C2_TRIGGER_DEFINITIONS, **DOCUMENT_TRIGGER_DEFINITIONS}
    expected['tr_assessment_scope_insert'] = ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
    expected['tr_attempt_insert_guard'] = ATTEMPT_INSERT_TRIGGER_OVERRIDE
    return expected


def _path(c2_schema):
    path = c2_schema.removeprefix('sqlite:///')
    assert not path.startswith('/:memory:')
    return path


def _revision08_schema(tmp_path):
    """Build an isolated revision-08 database by pinning the 07->08 chain only."""
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    url = f'sqlite:///{(tmp_path / "revision08.sqlite3").as_posix()}'
    config = Config(str(root / 'alembic.ini'))
    config.attributes['database_url'] = url
    command.upgrade(config, '20261128_08')
    return url


def test_trigger_name_inventory_is_exact_both_directions(tmp_path):
    import sqlite3
    url = _revision08_schema(tmp_path)
    path = url.removeprefix('sqlite:///')
    expected = _expected_triggers()
    db = sqlite3.connect(path)
    try:
        revision = db.execute('SELECT version_num FROM alembic_version').fetchall()
        assert revision == [(EXPECTED_REVISION,)]
        actual_names = {name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()}
        missing = sorted(set(expected) - actual_names)
        unexpected = sorted(actual_names - set(expected))
        assert missing == [], f'missing revision-08 triggers: {missing}'
        assert unexpected == [], f'unexpected triggers at revision-08: {unexpected}'
    finally:
        db.close()


def test_trigger_sql_normalized_equality_except_barrier_byte_equality(tmp_path):
    import sqlite3
    url = _revision08_schema(tmp_path)
    path = url.removeprefix('sqlite:///')
    expected = _expected_triggers()
    db = sqlite3.connect(path)
    try:
        rows = db.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall()
        actual = {name: (sql or '') for name, sql in rows}
        modified = []
        for name, want in expected.items():
            if name == 'tr_result_insert_forbidden':
                # Literal byte equality (modulo the trailing semicolon SQLite
                # does not retain).
                barrier = C2_TRIGGER_DEFINITIONS['tr_result_insert_forbidden'].rstrip().rstrip(';')
                if actual[name] != barrier:
                    modified.append(name + ' (byte)')
            elif normalize_trigger_sql(actual[name]) != normalize_trigger_sql(want):
                modified.append(name)
        assert modified == [], f'modified revision-08 triggers: {modified}'
    finally:
        db.close()


def test_revision08_alembic_head_tables_and_barrier_byte_exact(tmp_path):
    import sqlite3
    url = _revision08_schema(tmp_path)
    path = url.removeprefix('sqlite:///')
    db = sqlite3.connect(path)
    try:
        revision = db.execute('SELECT version_num FROM alembic_version').fetchall()
        assert revision == [(EXPECTED_REVISION,)]
        tables = {name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for required in ('assessment_snapshot', 'inference_attempt', 'inference_result',
                         'medical_document', 'document_extraction', 'alembic_version'):
            assert required in tables
        # No activation artifacts at the revision-08 checkpoint.
        assert 'a3_activation_state' not in tables
        assert not any(name.startswith('a3_') for name in tables)
        assert db.execute("SELECT COUNT(*) FROM inference_result").fetchone()[0] == 0
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        literal = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_forbidden'").fetchone()[0]
        barrier = C2_TRIGGER_DEFINITIONS['tr_result_insert_forbidden'].rstrip().rstrip(';')
        assert literal == barrier
        names = [name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE '%activation%' "
            "OR name LIKE 'a3_%'").fetchall()]
        assert names == []
    finally:
        db.close()
