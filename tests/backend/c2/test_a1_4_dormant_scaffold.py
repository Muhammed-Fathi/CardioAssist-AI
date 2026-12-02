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
from alembic.script import ScriptDirectory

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
#: The integrated head on the unified Term 1 candidate. Revision 09 produces the
#: dormant scaffold; a database that *startup verification* accepts must be at
#: the graph head (revision 10, C3). A1's invariants are therefore asserted
#: against that head, which is a strict superset of the scaffold.
HEAD = '20261202_10'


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
    _pinned_upgrade(url, HEAD)
    database = Database(url)
    try:
        database.verify_schema()
        database.verify_schema()
    finally:
        database.dispose()


def test_orm_metadata_parity_with_dormant_schema(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, HEAD)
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
    _pinned_upgrade(url, HEAD)
    _force_active(path)
    database = Database(url)
    try:
        with pytest.raises(RuntimeError, match='dormant-scaffold'):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_refuses_missing_singleton(tmp_path):
    path, url, _ = _seed_and_digest(tmp_path)
    _pinned_upgrade(url, HEAD)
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
    _pinned_upgrade(url, HEAD)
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
        # Two independent verifiers refuse it, and they agree: the integrated
        # trigger inventory reports the unreviewed trigger, and the A1
        # dormant-scaffold verifier refuses the same database on its own.
        with pytest.raises(RuntimeError, match='unexpected triggers: tr_a3_bogus_activation'):
            database.verify_schema()
        with database.engine.connect() as connection:
            with pytest.raises(RuntimeError, match='dormant-scaffold'):
                database._verify_dormant_activation_scaffold(connection)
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
    # Exactly one successor: the operative C3 revision. A second one would be a
    # competing branch, which this asserts against.
    assert consumers == ['20261202_10_c3_shared_workflow.py'], consumers
    owners = [name for name, down in down_revisions if down == PREDECESSOR]
    assert owners == ['20261201_09_a1_dormant_activation_scaffold.py']
    # ...and that successor is the single graph head; A3's reserved 11 stays
    # outside the revision graph.
    heads = tuple(
        ScriptDirectory.from_config(Config(str(ROOT / 'alembic.ini'))).get_heads()
    )
    assert heads == (HEAD,), heads
    later = [name for name, down in down_revisions if down == HEAD]
    assert later == [], f'{HEAD} already has successors: {later}'


# --------------------------------------------------------------------------- #
# A14-R1-03 — realistic fabricated clinical-chain preservation (revision 08)
# --------------------------------------------------------------------------- #

C2_DOC_FIXTURES = Path(__file__).resolve().parents[3] / 'backend' / 'app' / 'term1_c2_documents' / 'fixtures'


def _populate_clinical_chain(tmp_path: Path, url: str) -> None:
    """Drive the real application service/HTTP flows against the PREDECESSOR.

    Everything created here is fabricated synthetic material produced by the
    application's own services and triggers (never by raw INSERT-only fixture
    writes). The document extraction uses the genuine local text-layer engine
    path; no interaction with any owner or production store occurs.
    """
    import uuid

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import tests.backend.c2.conftest as c2conf
    from tests.backend.c1 import factories as c1f
    from tests.backend.c2_core import conftest as c2core_conf
    from tests.backend.c2_core.test_c2_services import seed_patient, submit_s1

    from backend.app.storage.database import Database
    from backend.app.term1.api import Term1Handler, register_term1_routes
    from backend.app.term1.c2_api import register_c2_routes
    from backend.app.term1.settings import Term1Settings
    from backend.app.term1.timeutil import Clock
    from backend.app.term1_c2_documents.api import (
        DocumentHandler, register_document_routes)
    from backend.app.term1_c2_documents.fixture_manifest import load_manifest
    from backend.app.term1_c2_documents.service import DocumentService
    from backend.app.term1_c2_documents.storage import PrivateDocStore
    from backend.app.term1_c2_documents.worker_client import LocalOcrWorkerClient

    settings = Term1Settings(
        identity_match_key=c2core_conf.TEST_IDENTITY_MATCH_KEY,
        subject_key=c2core_conf.TEST_SUBJECT_KEY,
        pepper=c2core_conf.TEST_PEPPER,
        admin_bootstrap_secret=c2core_conf.TEST_BOOTSTRAP_SECRET,
        identity_key_id='demo-v1',
    )
    clock = c2core_conf.MutableClock()

    def _source_key(request):
        client = request.client
        return client.host if client is not None and client.host else 'unknown-source'

    doc_store = PrivateDocStore(
        c2conf.provision_private_doc_root(tmp_path / 'private-docs', allowed_base=tmp_path))
    database = Database(url)
    document_service = DocumentService(
        database=database, clock=Clock(clock), pepper=settings.pepper,
        store=doc_store, manifest=load_manifest(),
        worker=LocalOcrWorkerClient(doc_store, c2conf.ocr_engine_config()))
    try:
        term1_clock = Clock(clock)
        term1_handler = Term1Handler(
            database=database, clock=term1_clock, settings=settings,
            source_key_for=_source_key)
        app = FastAPI(docs_url=None, redoc_url=None, redirect_slashes=False)
        app.state.database = database
        app.state.term1 = term1_handler
        register_term1_routes(app, handler=term1_handler)
        register_c2_routes(
            app, handler=term1_handler,
            document_service_provider=lambda: document_service)
        doc_handler = DocumentHandler(
            database=database, term1=term1_handler, service=document_service)
        app.state.doc = doc_handler
        register_document_routes(app, handler=doc_handler)

        with TestClient(app) as client:
            seeded = seed_patient(app, client)
            token = seeded['token']
            profile = seeded['profile']
            created = submit_s1(
                client, token, seeded['assignment_id'], profile['health_profile_id'])
            assert created.status_code == 201, created.text

            # Document and extraction lifecycle through the genuine flows.
            data = (C2_DOC_FIXTURES / 'resting_text.pdf').read_bytes()
            upload = client.post(
                '/v1/me/documents',
                headers={'Authorization': f'Bearer {token}',
                         'Idempotency-Key': f'up-{uuid.uuid4()}'},
                data={'contract_version': 'v1',
                      'document_kind': 'RESTING_CARDIAC_DEMO_REPORT',
                      'fixture_template_id': 'CAI-DEMO-RESTING-CARDIAC-REPORT-V1'},
                files={'file': ('resting_text.pdf', data, 'application/octet-stream')})
            assert upload.status_code == 201, upload.text
            document_id = upload.json()['document_id']
            extracted = client.post(
                f'/v1/me/documents/{document_id}/extract',
                headers={'Authorization': f'Bearer {token}',
                         'Idempotency-Key': f'ex-{uuid.uuid4()}'})
            assert extracted.status_code == 200, extracted.text
            extraction = extracted.json()
            confirmed = client.post(
                f'/v1/me/documents/{document_id}/confirm',
                headers={'Authorization': f'Bearer {token}',
                         'Idempotency-Key': f'cf-{uuid.uuid4()}'},
                json={'contract_version': 'v1',
                      'extraction_id': extraction['extraction_id'],
                      'extraction_version': extraction['extraction_version'],
                      'confirmed_inputs': {'age': 54, 'sex': 1, 'cp': 2,
                                           'trestbps': 130, 'restecg': 0},
                      'units': {'age': 'years', 'trestbps': 'mmHg'},
                      'missing_reasons': {},
                      'confirm_fabricated_demo_inputs': True})
            assert confirmed.status_code == 200, confirmed.text
    finally:
        database.dispose()


def test_populated_clinical_chain_is_preserved_across_the_integrated_head(tmp_path):
    """A real clinical chain written through the application survives to the head.

    Recorded shared-interface dependency: on the unified tree the *shared*
    ``Assessment`` mapping carries ``current_review_id``, so a pre-C3 assessment
    can no longer be written by the ORM (see the integration handoff). The chain
    is therefore created through the real application flows **at the head**, and
    what is asserted is what still matters and is still true:

    * every application table is really populated by application code;
    * ``inference_result`` stays empty (the SAFE_SCOPE barrier);
    * the unconditional barrier is byte-exact at the head;
    * no row drifts while the C3 revision's own guards hold, and a second
      ``upgrade head`` is a no-op that changes nothing.

    Predecessor *migration* preservation (rows present before the C3 revision)
    is proven with genuine C1 rows by
    ``tests/backend/c3/test_migration_preservation.py``.
    """
    path = tmp_path / 'clinical_chain.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, HEAD)
    _populate_clinical_chain(tmp_path, url)

    before = _application_row_digests(path)
    required = {
        'user_account', 'doctor_profile', 'patient_identity', 'patient_profile',
        'doctor_patient_assignment', 'consent_record', 'health_profile',
        'assessment', 'assessment_snapshot', 'inference_attempt',
        'medical_document', 'document_extraction', 'extraction_field',
        'extraction_event', 'durable_idempotency', 'workflow_audit_event',
        'identity_key_check',
    }
    for table in sorted(required):
        assert before.get(table, {}).get('count', 0) > 0, (
            f'fixture failed to populate {table}')
    assert before['inference_result']['count'] == 0
    # The C3 extension exists and is empty: C3 writes nothing on its own.
    for table in ('assessment_review', 'follow_up_message', 'notification_record',
                  'document_acknowledgement'):
        assert before[table]['count'] == 0, table

    # Re-running the graph is a no-op: nothing drifts, nothing is re-created.
    _pinned_upgrade(url, HEAD)
    after = _application_row_digests(path)
    assert after == before

    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(HEAD,)]
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        assert db.execute('SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
        assert db.execute(
            'SELECT state, grant_id FROM a3_activation_state').fetchall() == [
            ('DISABLED', None)]
    finally:
        db.close()
    triggers = _triggers(path)
    assert _barrier_byte_exact(triggers['tr_result_insert_forbidden'])


# --------------------------------------------------------------------------- #
# A14-R1-01 — adversarial controls for the exact scaffold verifier
# --------------------------------------------------------------------------- #

def _pristine_scaffold_ddl(tmp_path):
    path = tmp_path / 'pristine_ref.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, SCAFFOLD)
    db = sqlite3.connect(path)
    try:
        return db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name='a3_activation_state'").fetchone()[0]
    finally:
        db.close()


def _tampered_scaffold_db(tmp_path, name, *, ddl_transform=None, post_create=None):
    """Fabricate a tampered scaffold fixture over a PREDECESSOR database.

    This constructs a deliberately invalid state solely to prove that startup
    verification refuses it. The alembic_version stamp is part of the fixture,
    which never leaves the disposable test file. Nothing here is an acceptance
    of, or a repair of, an incomplete migration.
    """
    reference = _pristine_scaffold_ddl(tmp_path)
    ddl = ddl_transform(reference) if ddl_transform else reference
    path = tmp_path / f'{name}.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, PREDECESSOR)
    db = sqlite3.connect(path)
    try:
        db.execute(ddl)
        if post_create is not None:
            post_create(db)
        db.execute("UPDATE alembic_version SET version_num='20261201_09'")
        db.commit()
    finally:
        db.close()
    return path, url


def _verify_refuses(path, url, match):
    from backend.app.storage.database import Database
    database = Database(url)
    try:
        with database.engine.connect() as connection:
            with pytest.raises(RuntimeError, match=match):
                database._verify_dormant_activation_scaffold(connection)
    finally:
        database.dispose()
    database = Database(url)
    try:
        with pytest.raises(RuntimeError):
            database.verify_schema()
    finally:
        database.dispose()


def _scaffold_artifact(path):
    db = sqlite3.connect(path)
    try:
        table_sql = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name='a3_activation_state'").fetchone()
        rows = db.execute('SELECT * FROM a3_activation_state').fetchall()
        extras = db.execute(
            "SELECT type, name FROM sqlite_master WHERE tbl_name='a3_activation_state' "
            "AND NOT (type='table' AND name='a3_activation_state')").fetchall()
        return table_sql[0] if table_sql else None, rows, extras
    finally:
        db.close()


@pytest.mark.parametrize('name,ddl_transform,match', [
    ('check_expression_modified',
     lambda sql: sql.replace('revocation_epoch >= 0', 'revocation_epoch >= 1'),
     r'ck_a3_activation_state_epoch CHECK expression modified'),
    ('check_removed',
     lambda sql: sql.replace(
         "\n\tCONSTRAINT ck_a3_activation_state_epoch CHECK (revocation_epoch >= 0),", ''),
     r'expected exactly 4 CHECK'),
    ('check_extra',
     lambda sql: sql.replace(
         "\tCONSTRAINT ck_a3_activation_state_singleton",
         "\tCONSTRAINT ck_a3_activation_state_extra CHECK (updated_at <> ''),\n"
         "\tCONSTRAINT ck_a3_activation_state_singleton"),
     r'expected exactly 4 CHECK'),
    ('unnamed_check_extra',
     lambda sql: sql.replace(
         "\tCONSTRAINT ck_a3_activation_state_singleton",
         "\tCHECK (updated_at <> ''),\n\tCONSTRAINT ck_a3_activation_state_singleton"),
     r'expected exactly 5 CHECK|unnamed CHECK'),
    ('singleton_check_modified',
     lambda sql: sql.replace(
         'ck_a3_activation_state_singleton CHECK (singleton = 1)',
         'ck_a3_activation_state_singleton CHECK (singleton = 2)'),
     r'ck_a3_activation_state_singleton CHECK expression modified'),
    ('server_default_modified',
     lambda sql: sql.replace("DEFAULT '0'", "DEFAULT '1'"),
     r'column inventory'),
    ('column_type_modified',
     lambda sql: sql.replace('state VARCHAR(8)', 'state VARCHAR(16)'),
     r'column inventory'),
], ids=['modified-expression', 'removed-check', 'extra-check', 'unnamed-extra-check',
        'singleton-modified', 'server-default-modified', 'column-type-modified'])
def test_tampered_scaffold_variants_refuse_without_repair(
        tmp_path, name, ddl_transform, match):
    path, url = _tampered_scaffold_db(
        tmp_path, name, ddl_transform=ddl_transform)
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, match)
    assert _scaffold_artifact(path) == before, 'refusal must not repair or modify'


def test_missing_seed_row_refuses_without_repair(tmp_path):
    path, url = _tampered_scaffold_db(
        tmp_path, 'seed_missing',
        post_create=lambda db: db.execute('DELETE FROM a3_activation_state'))
    before = _scaffold_artifact(path)
    _verify_refuses(path, url,
                    r'fresh DISABLED singleton row|untampered seeded DISABLED row')
    assert _scaffold_artifact(path) == before


def test_altered_seed_row_refuses_without_repair(tmp_path):
    path, url = _tampered_scaffold_db(
        tmp_path, 'seed_altered',
        post_create=lambda db: db.execute(
            "UPDATE a3_activation_state SET created_at='1971-01-01T00:00:00Z'"))
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, r'untampered seeded DISABLED row')
    assert _scaffold_artifact(path) == before


def test_extra_activation_object_refuses_without_repair(tmp_path):
    def add_extra(db):
        db.execute('CREATE TABLE a3_activation_ledger (seq INTEGER PRIMARY KEY)')
    path, url = _tampered_scaffold_db(
        tmp_path, 'extra_object', post_create=add_extra)
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, r'activation objects')
    assert _scaffold_artifact(path) == before


def test_scaffold_child_object_refuses_without_repair(tmp_path):
    def add_child(db):
        db.execute('CREATE INDEX ix_a3_activation_state_state ON a3_activation_state (state)')
    path, url = _tampered_scaffold_db(
        tmp_path, 'child_object', post_create=add_child)
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, r'child objects|indexes')
    assert _scaffold_artifact(path) == before


# --------------------------------------------------------------------------- #
# A14-R1-04 — real controlled failure during the dormant migration
# --------------------------------------------------------------------------- #

def test_controlled_migration_failure_refuses_startup_and_documented_recovery_preserves_predecessor(tmp_path):
    """Inject a real failure inside the 09 upgrade (seed INSERT aborted).

    Observes the resulting SQLite/Alembic state, proves startup refuses the
    incomplete state, then executes the documented operator recovery:
    inventory the partial object, explicitly DROP the incomplete scaffold
    (never the ``alembic downgrade`` path, which refuses by policy), re-apply
    the migration, and verify every predecessor row is preserved. Nothing is
    stamped, repaired or accepted silently.
    """
    from sqlalchemy import create_engine, event

    path = tmp_path / 'interrupted.sqlite3'
    url = f'sqlite:///{path.as_posix()}'
    _pinned_upgrade(url, PREDECESSOR)
    _seed_predecessor(path)
    before = _application_row_digests(path)

    injected = RuntimeError('injected_migration_failure_for_test')
    engine = create_engine(url)

    @event.listens_for(engine, 'before_cursor_execute', retval=True)
    def _injected_failure(conn, cursor, statement, parameters, context, executemany):
        if 'INSERT INTO a3_activation_state' in statement:
            raise injected
        return statement, parameters

    config = _config(url)
    connection = engine.connect()
    config.attributes['connection'] = connection
    try:
        with pytest.raises(RuntimeError, match='injected_migration_failure_for_test'):
            # Target 09 explicitly: the injected failure is inside that revision
            # and must not be attributed to the later C3 revision.
            command.upgrade(config, SCAFFOLD)
    finally:
        connection.close()
        engine.dispose()

    # Observe the resulting SQLite/Alembic state: migration aborted AFTER the
    # CREATE TABLE was persisted (SQLite is non-transactional DDL), BEFORE the
    # seed INSERT, and BEFORE the version stamp.
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(PREDECESSOR,)]
        assert db.execute(
            "SELECT type FROM sqlite_master WHERE name='a3_activation_state'"
        ).fetchall() == [('table',)]
        assert db.execute('SELECT COUNT(*) FROM a3_activation_state').fetchone()[0] == 0
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        db.close()

    # Startup refuses the incomplete state, fail closed. Which check fires
    # first depends on the head: at 09 the version pointer is the first
    # mismatch; at the integrated head 10 the missing C3 tables are reported
    # before the pointer is compared. Both are the same refusal - startup never
    # repairs, never stamps and never accepts a half-migrated database.
    database = Database(url)
    try:
        with pytest.raises(
            RuntimeError,
            match='revision mismatch|missing required tables',
        ):
            database.verify_schema()
    finally:
        database.dispose()

    # Documented operator recovery (operator-driven; never automatic):
    # inventory the incomplete object, drop it explicitly, re-apply 09 cleanly.
    db = sqlite3.connect(path)
    try:
        extras = db.execute(
            "SELECT type, name FROM sqlite_master "
            "WHERE name LIKE '%a3_activation%' ORDER BY name").fetchall()
        assert extras == [('table', 'a3_activation_state')]
        db.execute('DROP TABLE a3_activation_state')
        db.commit()
    finally:
        db.close()
    _pinned_upgrade(url, HEAD)

    after = _application_row_digests(path)
    # Revision 09 supplies the scaffold, revision 10 the four C3 tables.
    assert set(after) - set(before) == {
        'a3_activation_state',
        'assessment_review',
        'follow_up_message',
        'notification_record',
        'document_acknowledgement',
    }
    for table in sorted(before):
        assert before[table] == after[table], f'predecessor drift in {table}'

    database = Database(url)
    try:
        database.verify_schema()
    finally:
        database.dispose()
    db = sqlite3.connect(path)
    try:
        assert db.execute('SELECT version_num FROM alembic_version').fetchall() == [(HEAD,)]
        assert db.execute('SELECT COUNT(*) FROM inference_result').fetchone()[0] == 0
        seed = db.execute(
            "SELECT singleton, state, revocation_epoch, created_at FROM a3_activation_state"
        ).fetchall()
        assert seed == [(1, 'DISABLED', 0, '1970-01-01T00:00:00Z')]
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# A14-R2-01 — exact whole-DDL verification (COLLATE NOCASE counterexample)
# --------------------------------------------------------------------------- #

def test_collate_nocase_refuses_even_though_metadata_is_identical(tmp_path):
    """Central Engineering's reproduced counterexample, as a refusal control.

    Adding ``COLLATE NOCASE`` preserves the ``PRAGMA table_info`` tuples and
    leaves the CHECK expressions textually identical, yet changes the stored
    definition to accept lowercase 'disabled'. The exact whole-definition
    comparison must refuse it; the metadata corroboration alone cannot.
    """
    ddl_transform = lambda sql: sql.replace(
        'state VARCHAR(8) NOT NULL,',
        'state VARCHAR(8) COLLATE NOCASE NOT NULL,', 1)
    path, url = _tampered_scaffold_db(tmp_path, 'collate_nocase', ddl_transform=ddl_transform)
    # Corroboration signal: metadata really is identical to the pristine shape.
    reference = _pristine_scaffold_ddl(tmp_path)
    import sqlite3 as _sqlite3
    db = _sqlite3.connect(path)
    try:
        actual_columns = [
            (int(r[0]), str(r[1]), str(r[2]), int(r[3]),
             None if r[4] is None else str(r[4]), int(r[5]))
            for r in db.execute("PRAGMA table_info('a3_activation_state')").fetchall()]
    finally:
        db.close()
    import sqlite3 as _sqlite3b
    pristine_path = tmp_path / 'pristine_meta.sqlite3'
    # (reference DDL strings are stored in pristine_ref file; compare tuples)
    ref_conn = _sqlite3b.connect(tmp_path / 'pristine_ref.sqlite3')
    try:
        expected_columns = [
            (int(r[0]), str(r[1]), str(r[2]), int(r[3]),
             None if r[4] is None else str(r[4]), int(r[5]))
            for r in ref_conn.execute("PRAGMA table_info('a3_activation_state')").fetchall()]
    finally:
        ref_conn.close()
    assert actual_columns == expected_columns, (
        'COLLATE NOCASE variant unexpectedly changed PRAGMA table_info; '
        'the A14-R2-01 counterexample no longer holds')
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, r'reviewed DDL')
    assert _scaffold_artifact(path) == before, 'refusal must not repair or modify'


@pytest.mark.parametrize('name,ddl_transform', [
    ('generated_virtual_column',
     lambda sql: sql.replace(
         "\tupdated_at VARCHAR(32) NOT NULL, \n",
         "\tupdated_at VARCHAR(32) NOT NULL, \n"
         "\tprobe_col INTEGER GENERATED ALWAYS AS (revocation_epoch + 1) VIRTUAL, \n", 1)),
    ('without_rowid_option',
     lambda sql: sql + "\nWITHOUT ROWID"),
    ('column_conflict_clause',
     lambda sql: sql.replace(
         'created_at VARCHAR(32) NOT NULL,',
         'created_at VARCHAR(32) NOT NULL ON CONFLICT IGNORE,', 1)),
    ('misleading_comment_constraint_like',
     lambda sql: sql.replace(
         "CONSTRAINT ck_a3_activation_state_epoch CHECK (revocation_epoch >= 0),",
         "-- ck_a3_activation_state_epoch CHECK (revocation_epoch >= 0),", 1)),
    ('comment_injected_constraint_like',
     lambda sql: sql.replace(
         "\tsingleton INTEGER NOT NULL, ",
         "\t/* CHECK (singleton = 2) */ singleton INTEGER NOT NULL, ", 1)),
    ('comment_before_close_paren',
     lambda sql: sql.replace(
         "\n)", "\n-- CHECK (revocation_epoch >= 999)\n)", 1)),
], ids=['generated-virtual-column', 'without-rowid', 'column-conflict-clause',
        'misleading-comment-epoch', 'comment-injected-constraint',
        'comment-before-close-paren'])
def test_unreviewed_ddl_variations_refuse_without_repair(
        tmp_path, name, ddl_transform):
    path, url = _tampered_scaffold_db(
        tmp_path, name, ddl_transform=ddl_transform)
    before = _scaffold_artifact(path)
    _verify_refuses(path, url, r'reviewed DDL|expected exactly 4 CHECK')
    assert _scaffold_artifact(path) == before, 'refusal must not repair or modify'


def test_normalize_ddl_preserving_literals_rules():
    from backend.app.storage import database as db_mod
    baseline = db_mod._DORMANT_SCAFFOLD_EXACT_TABLE_SQL
    # Internal whitespace inside quoted literals is preserved byte-exactly.
    variant = baseline.replace("IN ('DISABLED','ACTIVE','REVOKED')",
                               "IN ('DIS  ABLED','ACTIVE','REVOKED')", 1)
    assert db_mod._normalize_ddl_preserving_literals(variant) != \
        db_mod._normalize_ddl_preserving_literals(baseline)
    # Escaped single quotes are honoured inside literals.
    escaped = "SELECT 'it''s  spaced'"
    assert db_mod._normalize_ddl_preserving_literals(escaped) == "SELECT 'it''s  spaced'"
    # Whitespace outside literals collapses; case is preserved.
    spaced = "CREATE   TABLE\n\ta3_activation_state (\n\t  singleton   INTEGER )"
    assert db_mod._normalize_ddl_preserving_literals(spaced) == \
        "CREATE TABLE a3_activation_state ( singleton INTEGER )"
    assert db_mod._normalize_ddl_preserving_literals(
        "CREATE TABLE x (y INT)") != db_mod._normalize_ddl_preserving_literals(
        "create table x (y INT)")
