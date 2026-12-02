"""C2 schema verification: combined 07/08 trigger inventory and fail-closed checks.

The integrated 06→07→08 chain has fifteen clinical-core trigger names and
fourteen document/OCR trigger names. Migration 08 replaces the scope and
attempt-insert guards; startup pins all 29 fresh-upgrade ``sqlite_master``
statements against their frozen sources and refuses missing or modified DDL.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from backend.app.storage.database import Database
from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql
from backend.app.term1_c2_documents.triggers import (
    ASSESSMENT_SCOPE_TRIGGER_OVERRIDE,
    ATTEMPT_INSERT_TRIGGER_OVERRIDE,
    DOCUMENT_TRIGGER_DEFINITIONS,
)


def _trigger_map(url: str) -> dict[str, str]:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            rows = connection.exec_driver_sql(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
            return {
                str(name): normalize_trigger_sql(str(sql or ""))
                for name, sql in rows
            }
    finally:
        engine.dispose()


def test_fresh_integrated_upgrade_creates_exactly_the_frozen_plus_c3_triggers(migrated_database_url):
    actual = _trigger_map(migrated_database_url)
    definitions = C2_TRIGGER_DEFINITIONS | DOCUMENT_TRIGGER_DEFINITIONS
    definitions["tr_assessment_scope_insert"] = ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
    definitions["tr_attempt_insert_guard"] = ATTEMPT_INSERT_TRIGGER_OVERRIDE
    expected = {
        name: normalize_trigger_sql(sql) for name, sql in definitions.items()
    }
    assert len(C2_TRIGGER_DEFINITIONS) == 15
    assert len(DOCUMENT_TRIGGER_DEFINITIONS) == 14
    assert (
        ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
        != C2_TRIGGER_DEFINITIONS["tr_assessment_scope_insert"]
    )
    assert (
        ATTEMPT_INSERT_TRIGGER_OVERRIDE
        != C2_TRIGGER_DEFINITIONS["tr_attempt_insert_guard"]
    )
    # Migration 08 replaces two core guards and adds fourteen DOC triggers:
    # the frozen 29-name inventory is exact.
    assert len(expected) == 29

    # The integrated head adds exactly the reviewed C3 delta on top of it:
    # 13 additive triggers plus ONE replacement of an already-expected trigger
    # (``tr_assessment_pointer_update``). Nothing else may appear, and every
    # C3 definition is compared by whitespace-normalized SQL equality - so a
    # missing or altered C3 trigger fails here as hard as a C1/C2 one.
    from backend.app.term1_c3_doctor_workflow.schema_ddl import (
        C3_TRIGGER_DEFINITIONS,
    )

    assert len(C3_TRIGGER_DEFINITIONS) == 14
    assert set(C3_TRIGGER_DEFINITIONS) - set(expected) == {
        "tr_assessment_review_insert_guard",
        "tr_assessment_review_no_delete",
        "tr_assessment_review_no_update",
        "tr_doc_ack_no_delete",
        "tr_doc_ack_no_update",
        "tr_doc_ack_scope_guard",
        "tr_extraction_event_ack_guard",
        "tr_follow_up_insert_guard",
        "tr_follow_up_no_delete",
        "tr_follow_up_no_update",
        "tr_notification_insert_guard",
        "tr_notification_no_delete",
        "tr_notification_transition_guard",
    }
    c3 = {
        name: normalize_trigger_sql(sql)
        for name, sql in C3_TRIGGER_DEFINITIONS.items()
    }
    expected = {**expected, **c3}
    assert len(expected) == 42
    assert set(actual) == set(expected), sorted(set(actual) ^ set(expected))
    for name, sql in expected.items():
        assert actual[name] == sql, name


def test_assessment_review_and_terminal_reason_constraints_are_closed(migrated_database_url):
    engine = create_engine(migrated_database_url)
    try:
        with engine.connect() as connection:
            assessment_sql = connection.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
            ).scalar_one()
            attempt_sql = connection.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='inference_attempt'"
            ).scalar_one()
    finally:
        engine.dispose()

    assert "review_state = 'NOT_REVIEWED'" in assessment_sql
    assert "review_version = 0" in assessment_sql
    assessment_reason_check = assessment_sql.split("ck_assessment_status_reason", 1)[1]
    attempt_reason_check = attempt_sql.split("ck_inference_attempt_state_reason", 1)[1]
    assert "reason_code IS NOT NULL" in assessment_reason_check
    assert "reason_code IS NOT NULL" in attempt_reason_check


def test_startup_verification_accepts_an_untouched_head_database(migrated_database_url):
    database = Database(migrated_database_url)
    try:
        database.verify_schema()  # complete, unmodified head: no exception
    finally:
        database.dispose()


def test_startup_verification_refuses_a_missing_c2_trigger(migrated_database_url):
    engine = create_engine(migrated_database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql('DROP TRIGGER "tr_result_no_delete"')
    engine.dispose()

    database = Database(migrated_database_url)
    try:
        with pytest.raises(RuntimeError, match="expected triggers missing: tr_result_no_delete"):
            database.verify_schema()
    finally:
        database.dispose()


def test_startup_verification_refuses_a_modified_c2_trigger(migrated_database_url):
    engine = create_engine(migrated_database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql('DROP TRIGGER "tr_result_no_delete"')
        connection.exec_driver_sql(
            "CREATE TRIGGER tr_result_no_delete "
            "BEFORE DELETE ON inference_result FOR EACH ROW "
            "BEGIN SELECT RAISE(ABORT, 'tampered'); END"
        )
    engine.dispose()

    database = Database(migrated_database_url)
    try:
        with pytest.raises(RuntimeError, match="trigger modified: tr_result_no_delete"):
            database.verify_schema()
    finally:
        database.dispose()


def test_c2_trigger_failures_never_modify_the_database(migrated_database_url):
    """Verification is read-only: a refused startup leaves rows and DDL intact."""
    engine = create_engine(migrated_database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql('DROP TRIGGER "tr_snapshot_no_delete"')
    engine.dispose()

    before = _trigger_map(migrated_database_url)
    database = Database(migrated_database_url)
    try:
        with pytest.raises(RuntimeError, match="expected triggers missing: tr_snapshot_no_delete"):
            database.verify_schema()
    finally:
        database.dispose()
    assert _trigger_map(migrated_database_url) == before
    with create_engine(migrated_database_url).connect() as connection:
        assert connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "20261202_10"
