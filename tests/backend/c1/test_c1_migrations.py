"""C1.1 migration foundation: schema, ordering, preservation and startup checks."""

from __future__ import annotations

import pathlib
import re

import pytest
from sqlalchemy import create_engine, inspect, text

from backend.app.storage.database import Database, _expected_migration_heads
from backend.app.term1.models import Base
from tests.backend.c1.conftest import alembic_config, downgrade, upgrade

LEGACY_TABLES = {"monitoring_observation", "monitoring_metric", "audit_event"}
C1_TABLES = {
    "user_account",
    "doctor_profile",
    "patient_identity",
    "patient_profile",
    "identity_key_check",
    "session",
    "login_attempt",
    "verified_visit",
    "patient_invitation",
    "invitation_attempt",
    "doctor_patient_assignment",
    "consent_record",
    "invitation_redemption",
    "durable_idempotency",
    "workflow_audit_event",
    "admin_bootstrap_record",
}
C2_CORE_TABLES = {
    "health_profile",
    "assessment",
    "assessment_snapshot",
    "inference_attempt",
    "inference_result",
}
C2_DOCUMENT_TABLES = {
    "medical_document",
    "document_extraction",
    "extraction_field",
    "extraction_event",
    "assessment_document",
    "document_inflight_operation",
}
# C3's four tables arrive with the integrated head 20261202_10.
LATER_STAGE_TABLES = {
    "assessment_review",
    "follow_up_message",
    "notification_record",
    "document_acknowledgement",
}

REVISION_ORDER = [
    "20261017_01",
    "20261126_02",
    "20261126_03",
    "20261126_04",
    "20261126_05",
    "20261126_06",
    "20261128_07",
    "20261128_08",
    "20261201_09",
    # The unified Term 1 integration candidate: C3's shared doctor-workflow
    # revision. A3's prepared delta stays outside the graph (reserved 11).
    "20261202_10",
]


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_migration_head_graph_is_the_integrated_06_to_10_chain(migrated_url):
    # Exactly one head: no competing branches anywhere in the graph.
    assert _expected_migration_heads() == (REVISION_ORDER[-1],)
    config = alembic_config(migrated_url)
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(config)
    order = []
    revision = script.get_current_head()
    while revision is not None:
        order.append(revision)
        obj = script.get_revision(revision)
        revision = obj.down_revision
    assert list(reversed(order)) == REVISION_ORDER


def test_legacy_migration_is_unchanged_and_preserved(migrated_url):
    engine = create_engine(migrated_url)
    try:
        inspector = inspect(engine)
        assert LEGACY_TABLES <= set(inspector.get_table_names())
        # Exact legacy index and constraint inventory is untouched by C1.
        assert {i["name"] for i in inspector.get_indexes("monitoring_observation")} == {
            "ix_monitoring_observation_public_id",
            "ix_monitoring_observation_patient_time",
        }
        assert {i["name"] for i in inspector.get_indexes("audit_event")} == {
            "ix_audit_event_public_id",
            "ix_audit_event_recorded_at",
        }
        assert inspector.get_foreign_keys("audit_event")[0]["referred_table"] == (
            "monitoring_observation"
        )
    finally:
        engine.dispose()


def test_integrated_inventory_has_all_eleven_c2_tables_and_the_c3_extension(
    migrated_url,
):
    tables = _tables(migrated_url)
    assert C1_TABLES <= tables
    assert C2_CORE_TABLES <= tables, sorted(C2_CORE_TABLES - tables)
    assert C2_DOCUMENT_TABLES <= tables, sorted(C2_DOCUMENT_TABLES - tables)
    assert len(C2_CORE_TABLES | C2_DOCUMENT_TABLES) == 11
    # On the unified candidate the C3 extension IS part of the served schema,
    # and it is exactly the four reviewed tables - nothing else.
    assert LATER_STAGE_TABLES <= tables, sorted(LATER_STAGE_TABLES - tables)
    assert tables - (LATER_STAGE_TABLES | {"alembic_version"}) == set(
        Base.metadata.tables
    ) - LATER_STAGE_TABLES
    # Every declared table is mapped; nothing is created outside Base.metadata.
    assert tables - {"alembic_version"} == set(Base.metadata.tables)


def test_referenced_tables_are_created_before_dependents():
    """Each migration revision only references tables from earlier revisions."""
    from alembic.script import ScriptDirectory

    from tests.backend.c1.conftest import alembic_config

    script = ScriptDirectory.from_config(alembic_config("sqlite://"))
    declared: dict[str, set[str]] = {}
    for revision in script.walk_revisions():
        source = (pathlib.Path(revision.path)).read_text(encoding="utf-8")
        declared[revision.revision] = set(
            re.findall(r'op\.create_table\(\s*\n?\s*"([a-z_]+)"', source)
        )
    order = list(REVISION_ORDER)
    assert list(declared) == list(reversed(order)) or set(declared) == set(order)
    seen: set[str] = set()
    for revision in order:
        # The legacy revision references nothing (its FKs are intra-revision, and
        # the first table it creates is the FK target of the others).
        created = declared[revision]
        source = pathlib.Path(script.get_revision(revision).path).read_text(encoding="utf-8")
        referenced = set(re.findall(r"sa\.ForeignKeyConstraint\(\s*\[[^\]]*\],\s*\[\s*\"([a-z_]+)\.", source))
        missing = (referenced - seen) - declared[revision]
        assert not missing, (revision, sorted(missing))
        seen |= created


def test_foreign_keys_and_uniqueness_constraints_are_enforced(migrated_url):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            # UNIQUE(email_norm)
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u1", "a@cardioassist.local", "admin", "ACTIVE", "pbkdf2_hmac_sha256",
                    1, 1, "s", "v", 0, None, "t", None, None, None,
                ),
            )
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "u2", "a@cardioassist.local", "admin", "ACTIVE",
                        "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                    ),
                )
            # CHECK(role) and CHECK(status) are closed vocabularies.
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "u3", "b@cardioassist.local", "superuser", "ACTIVE",
                        "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                    ),
                )
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "u4", "c@cardioassist.local", "doctor", "PENDING",
                        "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                    ),
                )
            # Foreign keys are enforced (doctor_profile -> user_account).
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO doctor_profile VALUES (?,?,?,?,?)",
                    ("d1", "missing-user", "Dr X", 1, "t"),
                )
    finally:
        engine.dispose()


def test_invitation_cannot_be_both_consumed_and_revoked(migrated_url):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u1", "doc@cardioassist.local", "doctor", "ACTIVE",
                    "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO doctor_profile VALUES (?,?,?,?,?)", ("d1", "u1", "Dr", 1, "t")
            )
            connection.exec_driver_sql(
                "INSERT INTO verified_visit VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    "v1", "d1", "ref", "hmac", "demo-v1", "L", "t", "t",
                    "PRIOR_IN_PERSON_VISIT_DEMO", None,
                ),
            )
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO patient_invitation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "i1", "v1", "u1", "ver", "hmac", "demo-v1", "t", "t",
                        "t", "t", 0, 5, None, None, None,
                    ),
                )
    finally:
        engine.dispose()


def test_only_one_active_assignment_per_doctor_patient_pair(migrated_url):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u1", "d@cardioassist.local", "doctor", "ACTIVE",
                    "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO doctor_profile VALUES (?,?,?,?,?)", ("d1", "u1", "Dr", 1, "t")
            )
            connection.exec_driver_sql(
                "INSERT INTO patient_identity VALUES (?,?,?,?,?,?)",
                ("i1", "demo-v1", "h1", "c1", "L", "t"),
            )
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u2", "p@cardioassist.local", "patient", "ACTIVE",
                    "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO patient_profile VALUES (?,?,?,?,?)", ("p1", "u2", "i1", "L", "t")
            )
            connection.exec_driver_sql(
                "INSERT INTO doctor_patient_assignment VALUES (?,?,?,?,?,?,?,?)",
                ("a1", "d1", "p1", "t", None, None, None, None),
            )
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO doctor_patient_assignment VALUES (?,?,?,?,?,?,?,?)",
                    ("a2", "d1", "p1", "t", None, None, None, None),
                )
            # A revoked pair may be re-assigned (partial unique index).
            connection.exec_driver_sql(
                "UPDATE doctor_patient_assignment SET revoked_at='t' WHERE assignment_id='a1'"
            )
            connection.exec_driver_sql(
                "INSERT INTO doctor_patient_assignment VALUES (?,?,?,?,?,?,?,?)",
                ("a3", "d1", "p1", "t", None, None, None, None),
            )
    finally:
        engine.dispose()


def test_only_one_active_consent_per_patient(migrated_url):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u2", "p@cardioassist.local", "patient", "ACTIVE",
                    "pbkdf2_hmac_sha256", 1, 1, "s", "v", 0, None, "t", None, None, None,
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO patient_identity VALUES (?,?,?,?,?,?)",
                ("i1", "demo-v1", "h1", "c1", "L", "t"),
            )
            connection.exec_driver_sql(
                "INSERT INTO patient_profile VALUES (?,?,?,?,?)", ("p1", "u2", "i1", "L", "t")
            )
            values = ("cid", "p1", "synthetic_demo", "patient_wide_synthetic_demo", "t", None, None, "v")
            connection.exec_driver_sql(
                "INSERT INTO consent_record VALUES (?,?,?,?,?,?,?,?)", ("c1",) + values[1:]
            )
            with pytest.raises(Exception):
                connection.exec_driver_sql(
                    "INSERT INTO consent_record VALUES (?,?,?,?,?,?,?,?)", ("c2",) + values[1:]
                )
    finally:
        engine.dispose()


def downgrade_to_baseline(url: str) -> None:
    """Return a disposable database to the legacy baseline.

    The integrated head carries C3, whose revision has no supported in-place
    downgrade (it would destroy clinical-workflow evidence). Disposable
    baselines are therefore produced by resetting the version pointer to the
    pre-C1 revision and dropping the newer tables, exactly as a fresh legacy
    database would look; this is test scaffolding on a throwaway file.
    """
    from sqlalchemy import inspect as sa_inspect

    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            current = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).all()
            assert len(current) == 1, current
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            tables = sa_inspect(connection).get_table_names()
            for table in tables:
                if table in {"alembic_version", "monitoring_observation",
                             "monitoring_metric", "audit_event"}:
                    continue
                quoted = '"' + table.replace('"', '""') + '"'
                connection.exec_driver_sql(f"DROP TABLE {quoted}")
            connection.exec_driver_sql("DELETE FROM alembic_version")
            connection.exec_driver_sql(
                "INSERT INTO alembic_version (version_num) VALUES ('20261017_01')"
            )
    finally:
        engine.dispose()


def test_legacy_rows_survive_upgrade_to_c1(migrated_url):
    """A database populated at the legacy revision keeps its monitoring rows."""
    url = migrated_url
    # The C3 revision (and therefore the integrated head) has no in-place
    # downgrade by policy, so the disposable baseline is reached in two steps:
    # back to the C3 parent through C3's own refused-then-verified path is not
    # available either - these tests instead build their baseline directly.
    downgrade_to_baseline(url)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO monitoring_observation VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    "r1", "o1", "req1", "patient_legacy", "consent_legacy",
                    "2026-10-16T10:25:00Z", "simulated_wearable", None,
                    "2026-10-16T10:25:01Z",
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO monitoring_metric VALUES (?,?,?,?,?,?,?,?)",
                ("m1", "r1", 0, "mock_metric_heart_rate", "64", "u_rate", None, None),
            )
            connection.exec_driver_sql(
                "INSERT INTO audit_event VALUES (?,?,?,?,?,?,?,?)",
                (
                    "a1", "r1", "o1", "monitoring.observation.recorded",
                    "/v1/monitoring/observations", "req1", "0" * 64,
                    "2026-10-16T10:25:02Z",
                ),
            )
    finally:
        engine.dispose()

    upgrade(url, "head")
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT patient_ref FROM monitoring_observation")
            ).scalar_one() == "patient_legacy"
            assert connection.execute(text("SELECT COUNT(*) FROM monitoring_metric")).scalar_one() == 1
            assert connection.execute(text("SELECT COUNT(*) FROM audit_event")).scalar_one() == 1
            # C1 workflow audit is a separate table and stays empty.
            assert connection.execute(
                text("SELECT COUNT(*) FROM workflow_audit_event")
            ).scalar_one() == 0
    finally:
        engine.dispose()
    Database(url).verify_schema()


def test_disposable_downgrade_and_reupgrade_preserves_legacy_data(migrated_url):
    url = migrated_url
    downgrade_to_baseline(url)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO monitoring_observation VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    "r1", "o1", "req1", "patient_keep", "consent", "2026-10-16T10:25:00Z",
                    "simulated_wearable", None, "2026-10-16T10:25:01Z",
                ),
            )
    finally:
        engine.dispose()
    upgrade(url, "head")
    # Legacy data must be readable after the C1 upgrade.
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT patient_ref FROM monitoring_observation")
            ).scalar_one() == "patient_keep"
    finally:
        engine.dispose()

    # Downgrade on a *disposable* database: only the C1 revisions are removed and
    # the legacy monitoring data survives the round trip.
    downgrade_to_baseline(url)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT patient_ref FROM monitoring_observation")
            ).scalar_one() == "patient_keep"
        assert not (C1_TABLES & _tables(url))
    finally:
        engine.dispose()
    upgrade(url, "head")
    database = Database(url)
    try:
        database.verify_schema()
    finally:
        database.dispose()
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT patient_ref FROM monitoring_observation")
            ).scalar_one() == "patient_keep"
    finally:
        engine.dispose()


def test_alembic_check_reports_no_drift(migrated_url):
    from tests.backend.c1.conftest import alembic_check

    alembic_check(migrated_url)


@pytest.mark.parametrize(
    "mutation",
    [
        "DROP TABLE workflow_audit_event",
        "DROP INDEX ix_workflow_audit_subject_time",
        "DROP TABLE identity_key_check",
    ],
)
def test_startup_verification_rejects_missing_c1_schema(migrated_url, mutation):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.exec_driver_sql(mutation)
    finally:
        engine.dispose()
    database = Database(migrated_url)
    try:
        with pytest.raises(RuntimeError):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_rejects_wrong_database_collation_of_columns(migrated_url):
    """A removed C1 column is schema drift and must fail closed, not self-heal."""
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE user_account DROP COLUMN password_change_required"
            )
    finally:
        engine.dispose()
    database = Database(migrated_url)
    try:
        with pytest.raises(RuntimeError, match="incompatible"):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_is_read_only(migrated_url):
    database = Database(migrated_url)
    try:
        database.verify_schema()
        database.verify_schema()
    finally:
        database.dispose()
    # No repair happened: alembic head and table inventory are unchanged.
    assert _expected_migration_heads() == ("20261202_10",)
    assert C1_TABLES <= _tables(migrated_url)


def test_timestamps_and_digests_are_stored_as_text_not_numbers(migrated_url):
    """Regression for the Windows SQLite numeric-parsing defect seen in C0.

    Fixed-width timestamp text and 64-hex digests must round-trip byte-exactly and
    must never be interpreted as numeric values by a report/export path.
    """
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO user_account VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "u1", "typed@cardioassist.local", "admin", "ACTIVE",
                    "pbkdf2_hmac_sha256", 1, 600000, "c2FsdA==", "dmVyaWZpZXI=", 0,
                    None, "2026-11-26T09:00:00.000000Z", None, None, None,
                ),
            )
            row = connection.execute(
                text("SELECT typeof(created_at), created_at, typeof(email_norm) FROM user_account")
            ).one()
    finally:
        engine.dispose()
    assert row[0] == "text"
    assert row[1] == "2026-11-26T09:00:00.000000Z"
    assert row[2] == "text"


def test_bound_c1_downgrade_refused_before_ddl_preserves_all_state(
    client, app, app_factory, migrated_url
):
    """A real enrolled database cannot lose its binding or replay evidence."""
    from fastapi.testclient import TestClient

    from tests.backend.c1.conftest import bearer
    from tests.backend.c1.factories import (
        register_patient,
        setup_doctor_with_invitation,
    )

    chain = setup_doctor_with_invitation(app, client)
    patient = register_patient(client, chain["invitation"]["access_code"])

    def snapshot():
        engine = create_engine(migrated_url)
        try:
            with engine.connect() as connection:
                tables = sorted(inspect(connection).get_table_names())
                schema = tuple(connection.exec_driver_sql(
                    "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
                ).all())
                rows = {}
                for table in tables:
                    # Names originate from the disposable test database's metadata.
                    quoted = '"' + table.replace('"', '""') + '"'
                    rows[table] = sorted(
                        (tuple(row) for row in connection.exec_driver_sql(
                            f"SELECT * FROM {quoted}"
                        )), key=repr
                    )
                assert connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
                assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
                return schema, rows
        finally:
            engine.dispose()

    before = snapshot()
    assert len(before[1]["identity_key_check"]) == 3
    assert before[1]["durable_idempotency"]
    assert before[1]["patient_profile"]
    assert before[1]["alembic_version"] == [("20261202_10",)]
    with pytest.raises(RuntimeError, match="downgrade"):
        downgrade(migrated_url, "20261126_05")
    # The entire schema and every durable row must be untouched, including
    # Alembic metadata and the security binding; no temporary tables remain.
    assert snapshot() == before
    with TestClient(app_factory()) as restarted:
        response = restarted.get("/v1/auth/me", headers=bearer(patient["session_token"]))
        assert response.status_code == 200
        assert response.json()["user_id"] == patient["user_id"]


def test_admin_only_c1_state_also_refuses_downgrade(app, client, migrated_url):
    """Even a database not yet used for visits cannot silently lose accounts."""
    from tests.backend.c1.conftest import bootstrap_admin

    bootstrap_admin(app)
    with pytest.raises(RuntimeError, match="downgrade"):
        downgrade(migrated_url, "20261017_01")
    db = Database(migrated_url)
    try:
        db.verify_schema()
        with db.engine.connect() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM user_account")).scalar_one() == 1
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261202_10"
    finally:
        db.dispose()
