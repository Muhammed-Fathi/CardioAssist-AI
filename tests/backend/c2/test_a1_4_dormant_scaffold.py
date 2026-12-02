"""A1.4 — disposable populated-predecessor upgrade verification (M′, dormant scaffold).

Every database here is disposable and fabricated. The predecessor is pinned to
the exact accepted checkpoint (``20261128_08``) before seeding; no database is
ever connected to the owner's or any production store; the migration chain is
linear and append-only. Row preservation is checked per table with
independently reconstructed canonical row digests; the barrier
``tr_result_insert_forbidden`` remains byte-exact at every stage.
"""
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy import create_engine
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from backend.app.storage.database import Database
from backend.app.storage.models import Base
import backend.app.term1.models  # noqa: F401
import backend.app.term1_c2_documents.models  # noqa: F401
from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql
from backend.app.term1_c2_documents.triggers import (
    ASSESSMENT_SCOPE_TRIGGER_OVERRIDE,
    ATTEMPT_INSERT_TRIGGER_OVERRIDE,
    DOCUMENT_TRIGGER_DEFINITIONS)

ROOT = Path(__file__).resolve().parents[3]
PREDECESSOR = '20261128_08'
SCAFFOLD = '20261201_09'


def _config(url):
    config = Config(str(ROOT / 'alembic.ini'))
    config.attributes['database_url'] = url
    return config


def _pinned_upgrade(url, revision):
    command.upgrade(_config(url), revision)


def _pinned_downgrade(url, revision):
    command.downgrade(_config(url), revision)


def _seed_predecessor(path: Path):
    db = sqlite3.connect(path)
    try:
        db.execute(
            "INSERT INTO user_account (user_id, email_norm, role, status, "
            "password_alg, password_version, password_iterations, "
            "password_salt_b64, password_verifier_b64, password_change_required, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ('u-doctor-000000000000000000000001', 'doctor@example.test', 'doctor', 'ACTIVE',
             'pbkdf2_sha256', 1, 1000, 'c2FsdA==', 'dmVyaWZpZXI=', 0, '2026-11-28T06:00:00Z'))
        db.execute(
            "INSERT INTO user_account (user_id, email_norm, role, status, "
            "password_alg, password_version, password_iterations, "
            "password_salt_b64, password_verifier_b64, password_change_required, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ('u-patient-00000000000000000000001', 'patient@example.test', 'patient', 'ACTIVE',
             'pbkdf2_sha256', 1, 1000, 'c2FsdA==', 'dmVyaWZpZXI=', 0, '2026-11-28T06:01:00Z'))
        db.execute(
            "INSERT INTO doctor_profile (doctor_id, user_id, display_name, active, created_at) "
            "VALUES (?,?,?,?,?)",
            ('d-0000000000000000000000000001', 'u-doctor-000000000000000000000001',
             'Dr Synthetic', 1, '2026-11-28T06:02:00Z'))
        db.execute(
            "INSERT INTO patient_identity (identity_id, identifier_key_id, identifier_hmac, "
            "canonical_subject_id, subject_label, created_at) VALUES (?,?,?,?,?,?)",
            ('i-00000000000000000000000000001', 'a' * 64, 'b' * 64, 'c' * 64,
             'SUBJECT-1', '2026-11-28T06:03:00Z'))
        db.execute(
            "INSERT INTO patient_profile (patient_id, user_id, patient_identity_id, "
            "display_label, created_at) VALUES (?,?,?,?,?)",
            ('p-00000000000000000000000000001', 'u-patient-00000000000000000000001',
             'i-00000000000000000000000000001', 'Patient Synthetic', '2026-11-28T06:04:00Z'))
        db.execute(
            "INSERT INTO health_profile (health_profile_id, patient_id, version_number, status, "
            "superseded_at, panel_id, panel_version, schema_version, fields_json, "
            "provenance_json, profile_sha256, actor_user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ('h-00000000000000000000000000001', 'p-00000000000000000000000000001', 1, 'COMPLETE',
             None, 'da_a2_resting_v1', '1.0.0', 'term1.health_profile/v1',
             '{"age":52,"sex":1,"cp":3,"trestbps":130,"restecg":0}',
             '{"source_kind":"SYNTHETIC_CONFIRMED"}', 'd' * 64,
             'u-doctor-000000000000000000000001', '2026-11-28T06:05:00Z'))
        db.commit()
    finally:
        db.close()


def _application_row_digests(path: Path):
    """Independently reconstructed per-table canonical row digests."""
    db = sqlite3.connect(path)
    try:
        tables = [row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        digests = {}
        for table in sorted(tables):
            if table == 'alembic_version':
                continue
            columns = [c[1] for c in db.execute(f"PRAGMA table_info('{table}')")]
            rows = db.execute(f"SELECT * FROM '{table}'").fetchall()
            canon = sorted(
                json.dumps(dict(zip(columns, row)), sort_keys=True,
                           separators=(',', ':'), default=str)
                for row in rows)
            digest = hashlib.sha256(
                b'cardioassist.a1.4.row-digest/v1\x00'
                + json.dumps({'table': table, 'rows': canon},
                             sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
            digests[table] = {'count': len(rows), 'digest': digest}
        return digests
    finally:
        db.close()


def _triggers(path: Path):
    db = sqlite3.connect(path)
    try:
        return {name: sql or '' for name, sql in db.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall()}
    finally:
        db.close()


def _expected_triggers():
    expected = {**C2_TRIGGER_DEFINITIONS, **DOCUMENT_TRIGGER_DEFINITIONS}
    expected['tr_assessment_scope_insert'] = ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
    expected['tr_attempt_insert_guard'] = ATTEMPT_INSERT_TRIGGER_OVERRIDE
    return expected


def _barrier_byte_exact(actual_sql: str) -> bool:
    return actual_sql == C2_TRIGGER_DEFINITIONS['tr_result_insert_forbidden'].rstrip().rstrip(';')


def _seed_and_digest(tmp_path):
    path = tmp_path / 'populated.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, PREDECESSOR)
    _seed_predecessor(path)
    return path, url, _application_row_digests(path)


def test_populated_predecessor_upgrade_preserves_every_application_table(tmp_path):
    path, url, before = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    after = _application_row_digests(path)
    added = set(after) - set(before)
    assert added == {'a3_activation_state'}
    assert set(before) <= set(after)
    for table in sorted(before):
        assert before[table] == after[table], f'row drift in {table}'
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(SCAFFOLD,)]
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        row = db.execute(
            'SELECT singleton, state, grant_id, grant_sha256, revocation_epoch, '
            'reviewed_commit, reviewed_tree, deployment_id, created_at, updated_at '
            'FROM a3_activation_state').fetchall()
        assert row == [(1, 'DISABLED', None, None, 0, None, None, None,
                        '1970-01-01T00:00:00Z', '1970-01-01T00:00:00Z')]
    finally:
        db.close()
    triggers = _triggers(path)
    expected = _expected_triggers()
    assert set(triggers) == set(expected), 'trigger inventory must remain exact (29)'
    for name, want in expected.items():
        if name == 'tr_result_insert_forbidden':
            assert _barrier_byte_exact(triggers[name])
        else:
            assert normalize_trigger_sql(triggers[name]) == normalize_trigger_sql(want)


def test_scaffold_structure_columns_keys_and_checks(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    engine = create_engine(url)
    try:
        insp = inspect(engine)
        cols = {c['name']: c for c in insp.get_columns('a3_activation_state')}
        assert list(cols) == ['singleton', 'state', 'grant_id', 'grant_sha256',
                              'revocation_epoch', 'reviewed_commit', 'reviewed_tree',
                              'deployment_id', 'created_at', 'updated_at']
        assert cols['singleton']['nullable'] is False
        assert cols['state']['nullable'] is False
        assert cols['revocation_epoch']['nullable'] is False
        assert cols['created_at']['nullable'] is False
        assert cols['updated_at']['nullable'] is False
        assert insp.get_pk_constraint('a3_activation_state')['constrained_columns'] == ['singleton']
        db = sqlite3.connect(path)
        try:
            table_sql = db.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' "
                "AND name='a3_activation_state'").fetchone()[0]
            for constraint in ('ck_a3_activation_state_singleton',
                               'ck_a3_activation_state_state',
                               'ck_a3_activation_state_epoch',
                               'ck_a3_activation_state_consistency'):
                assert constraint in table_sql
        finally:
            db.close()
    finally:
        engine.dispose()


def test_startup_verification_accepts_exact_dormant_schema(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    database = Database(url)
    try:
        database.verify_schema()
        database.verify_schema()
    finally:
        database.dispose()


def test_orm_metadata_parity_with_dormant_schema(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            ctx = MigrationContext.configure(
                connection, opts={'compare_type': True})
            differences = compare_metadata(ctx, Base.metadata)
        assert list(differences) == []
    finally:
        engine.dispose()


def _force_active(path: Path):
    db = sqlite3.connect(path)
    try:
        db.execute('DELETE FROM a3_activation_state')
        db.execute(
            "INSERT INTO a3_activation_state (singleton, state, grant_id, grant_sha256, "
            "revocation_epoch, reviewed_commit, reviewed_tree, deployment_id, "
            "created_at, updated_at) "
            "VALUES (1, 'ACTIVE', ?, ?, 1, ?, ?, ?, ?, ?)",
            ('g' * 36, 'e' * 64, 'f' * 40, 'a' * 40, 'd' * 36,
             '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z'))
        db.commit()
    finally:
        db.close()


def test_startup_verification_refuses_active_state(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    _force_active(path)
    database = Database(url)
    try:
        with pytest.raises(RuntimeError, match='dormant-scaffold'):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_refuses_missing_singleton(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    db = sqlite3.connect(path)
    try:
        db.execute('DELETE FROM a3_activation_state')
        db.commit()
    finally:
        db.close()
    database = Database(url)
    try:
        with pytest.raises(RuntimeError, match='dormant-scaffold'):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_refuses_extra_trigger(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TRIGGER tr_a3_bogus_activation BEFORE INSERT ON a3_activation_state "
            "BEGIN SELECT 1; END")
        db.commit()
    finally:
        db.close()
    database = Database(url)
    try:
        with pytest.raises(RuntimeError, match='dormant-scaffold'):
            database.verify_schema()
    finally:
        database.dispose()


def test_interrupted_upgrade_leaves_mixed_state_fails_closed(tmp_path):
    """alembic_version at the predecessor with a half-created scaffold: refused."""
    path, url, _ = _seed_and_digest(tmp_path)
    db = sqlite3.connect(path)
    try:
        # Simulated crash after CREATE TABLE but before the seed row and before
        # the revision bump (a mixed, unknown state).
        db.execute(
            "CREATE TABLE a3_activation_state (singleton INTEGER PRIMARY KEY "
            "CHECK (singleton = 1))")
        db.commit()
    finally:
        db.close()
    database = Database(url)
    try:
        with pytest.raises(RuntimeError):
            database.verify_schema()
    finally:
        database.dispose()


def test_result_insert_still_forbidden_after_upgrade(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    db = sqlite3.connect(path)
    try:
        with pytest.raises(Exception) as excinfo:
            db.execute(
                "INSERT INTO inference_result (result_id, assessment_id, attempt_id, "
                "snapshot_id, generation, serving_eligibility, clinical_use_authorized, "
                "result_sha256, published_at) "
                "VALUES ('r1', 'a1', 't1', 's1', 1, 'RESEARCH_ONLY', 0, ?, ?)",
                ('e' * 64, '2026-11-28T07:00:00Z'))
        assert 'inference_result_publication_not_authorized' in str(excinfo.value)
    finally:
        db.close()


def test_downgrade_roundtrip_restores_revision08_pristine_database(tmp_path):
    """Downgrade is supported only on a pristine disposable database; it
    restores revision 08 with every application table still empty."""
    path = tmp_path / 'pristine.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, PREDECESSOR)
    before = _application_row_digests(path)
    _pinned_upgrade(url, SCAFFOLD)
    _pinned_downgrade(url, PREDECESSOR)
    after = _application_row_digests(path)
    for table in sorted(before):
        assert before[table] == after[table]
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(PREDECESSOR,)]
        assert db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='a3_activation_state'"
        ).fetchone()[0] == 0
        triggers = _triggers(path)
        assert set(triggers) == set(_expected_triggers())
        assert _barrier_byte_exact(triggers['tr_result_insert_forbidden'])
    finally:
        db.close()


def test_downgrade_refuses_populated_predecessor_before_any_ddl(tmp_path):
    """A seeded predecessor must survive a refused downgrade untouched."""
    path, url, before = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    with pytest.raises(RuntimeError, match='persisted state is present'):
        _pinned_downgrade(url, PREDECESSOR)
    after = _application_row_digests(path)
    for table in sorted(before):
        assert before[table] == after[table]
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(SCAFFOLD,)]
        assert db.execute('SELECT state FROM a3_activation_state').fetchall() == [('DISABLED',)]
    finally:
        db.close()


def test_downgrade_refuses_active_scaffold(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    _force_active(path)
    with pytest.raises(RuntimeError, match='downgrade refused'):
        command.downgrade(_config(url), PREDECESSOR)
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(SCAFFOLD,)]
        assert db.execute('SELECT state FROM a3_activation_state').fetchall() == [('ACTIVE',)]
    finally:
        db.close()


def test_downgrade_refuses_missing_seed_row(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    db = sqlite3.connect(path)
    try:
        db.execute('DELETE FROM a3_activation_state')
        db.commit()
    finally:
        db.close()
    with pytest.raises(RuntimeError, match='downgrade refused'):
        command.downgrade(_config(url), PREDECESSOR)


def test_downgrade_refuses_offline_as_sql(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, SCAFFOLD)
    config = _config(url)  # offline as-sql rendering of the 09 -> 08 downgrade
    with pytest.raises(Exception) as excinfo:
        command.downgrade(config, f'{SCAFFOLD}:{PREDECESSOR}', sql=True)
    assert 'online verification' in str(excinfo.value)


def test_migration_chain_has_single_linear_head_and_fresh_revision():
    import re
    versions = ROOT / 'backend' / 'migrations' / 'versions'
    down_revisions = []
    for file in versions.glob('*.py'):
        match = re.search(r'^down_revision\s*:\s*[^=]*=\s*["\']([^"\']+)["\']',
                          file.read_text(encoding='utf-8'), re.M)
        if match:
            down_revisions.append((file.name, match.group(1)))
    consumers = [name for name, down in down_revisions if down == SCAFFOLD]
    assert consumers == [], f'revision {SCAFFOLD} already has successors: {consumers}'
    owners = [name for name, down in down_revisions if down == PREDECESSOR]
    assert owners == ['20261201_09_a1_dormant_activation_scaffold.py']
