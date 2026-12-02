"""Explicitly fabricated SQL rows for isolated C3 route acceptance tests only.

This file is test-only. Its result seed briefly removes the unconditional
SAFE_SCOPE insert-denial trigger from one disposable test database while
constructing a labeled fake row, then restores the exact trigger SQL before any
HTTP request. It is not imported by the backend, creates no model result, and
is never positive AI/A3, owner-native, clinical, or deployment evidence.
"""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace
from typing import Any

from sqlalchemy import insert, select


def seed_fabricated_current_result_for_test(
    database, *, assessment_id: str, now_iso: str
) -> str:
    """Create one isolated fake result/attempt so real SQL-backed routes can run.

    The fixture intentionally restores ``tr_result_insert_forbidden`` byte for
    byte before returning. A separate evidence label is stored in otherwise
    non-public JSON metadata so later DB assertions can identify the test row.
    """
    from backend.app.term1.models import (
        Assessment,
        AssessmentSnapshot,
        InferenceAttempt,
        InferenceResult,
    )
    from backend.app.term1_c3_doctor_workflow.sqlalchemy_adapter import result_digest

    connection = database.engine.connect()
    trigger_rows: list[tuple[str, str]] = []
    try:
        trigger_rows = list(
            connection.exec_driver_sql(
                "SELECT name, sql FROM sqlite_master "
                "WHERE type='trigger' AND tbl_name IN "
                "('assessment','inference_attempt','inference_result') "
                "ORDER BY name"
            ).all()
        )
        connection.commit()
        if not any(name == "tr_result_insert_forbidden" for name, _ in trigger_rows):
            raise AssertionError(
                "Test fixture requires the unconditional result barrier."
            )

        connection.exec_driver_sql("BEGIN IMMEDIATE")
        for name, _sql in trigger_rows:
            quoted = '"' + name.replace('"', '""') + '"'
            connection.exec_driver_sql(f"DROP TRIGGER {quoted}")

        assessment = (
            connection.execute(
                select(Assessment.__table__).where(
                    Assessment.assessment_id == assessment_id
                )
            )
            .mappings()
            .one()
        )
        snapshot = (
            connection.execute(
                select(AssessmentSnapshot.__table__).where(
                    AssessmentSnapshot.snapshot_id == assessment["snapshot_id"]
                )
            )
            .mappings()
            .one()
        )
        previous_attempt = (
            connection.execute(
                select(InferenceAttempt.__table__)
                .where(InferenceAttempt.assessment_id == assessment_id)
                .order_by(InferenceAttempt.generation.desc())
                .limit(1)
            )
            .mappings()
            .one()
        )
        if assessment["status"] != "INFERENCE_UNAVAILABLE":
            raise AssertionError(
                "Expected the genuine SAFE_SCOPE terminal fixture state."
            )

        attempt_id = str(uuid.uuid4())
        result_id = str(uuid.uuid4())
        attempt_key = hashlib.sha256(
            f"FABRICATED_TEST_ONLY:{attempt_id}".encode("ascii")
        ).hexdigest()
        attempt_values = {
            "attempt_id": attempt_id,
            "assessment_id": assessment_id,
            "generation": 1,
            "attempt_idempotency_hash": attempt_key,
            "worker_id": "FABRICATED_TEST_ONLY_NOT_A_WORKER",
            "fence_token": hashlib.sha256(attempt_id.encode("ascii")).hexdigest(),
            "state": "INFERENCE_SUCCEEDED",
            "reason_code": None,
            "leased_at": previous_attempt["leased_at"],
            "lease_until": "2099-01-01T00:00:00.000000Z",
            "completed_at": now_iso,
        }
        connection.execute(insert(InferenceAttempt.__table__).values(**attempt_values))

        result_values: dict[str, Any] = {
            "result_id": result_id,
            "assessment_id": assessment_id,
            "attempt_id": attempt_id,
            "generation": 1,
            "snapshot_id": assessment["snapshot_id"],
            "snapshot_sha256": snapshot["snapshot_sha256"],
            "schema_version": "term1.c2.result/v1",
            "panel_id": assessment["panel_id"],
            "panel_version": assessment["panel_version"],
            "panel_contract_sha256": snapshot["panel_contract_sha256"],
            "source_contract_version": assessment["source_contract_version"],
            "source_kind": assessment["source_kind"],
            "model_id": "FABRICATED_TEST_ONLY_NOT_A_MODEL",
            "model_version": "TEST-ONLY",
            "protocol_id": "FABRICATED_TEST_ONLY",
            "execution_profile": "TEST-ONLY",
            "bundle_dir_name": "FABRICATED_TEST_ONLY",
            "manifest_sha256": "1" * 64,
            "source_sha256": "2" * 64,
            "model_joblib_sha256": "3" * 64,
            "preprocessing_json_sha256": "4" * 64,
            "calibration_json_sha256": "5" * 64,
            "shap_background_sha256": "6" * 64,
            "evaluation_summary_sha256": "7" * 64,
            "protocol_md_sha256": "8" * 64,
            "serving_eligibility": "RESEARCH_ONLY",
            "clinical_use_authorized": False,
            "raw_model_score": 0.5,
            "raw_model_log_odds": 0.0,
            "calibrated_research_score": 0.5,
            "calibrated_log_odds": 0.0,
            "calibration_meta_json": {"test_fixture": True},
            "shap_json": {"test_fixture": True},
            "lime_status": "WITHHELD_TEST_FIXTURE",
            "lime_json": None,
            "lime_meta_json": {"test_fixture": True},
            "fold_dispersion_json": {"test_fixture": True},
            "limitations_json": {"test_fixture": "FABRICATED_NOT_EVIDENCE"},
            "published_at": now_iso,
        }
        result_values["result_sha256"] = result_digest(SimpleNamespace(**result_values))
        connection.execute(insert(InferenceResult.__table__).values(**result_values))
        connection.exec_driver_sql(
            "UPDATE assessment SET status='PENDING_REVIEW', reason_code=NULL, "
            "active_attempt_id=NULL, current_generation=1, current_result_id=?, "
            "updated_at=? WHERE assessment_id=?",
            (result_id, now_iso, assessment_id),
        )

        for _name, trigger_sql in trigger_rows:
            connection.exec_driver_sql(trigger_sql)
        restored = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='trigger' "
            "AND name='tr_result_insert_forbidden'"
        ).scalar_one()
        original = next(
            sql for name, sql in trigger_rows if name == "tr_result_insert_forbidden"
        )
        if restored != original:
            raise AssertionError(
                "The test fixture failed to restore the result barrier exactly."
            )
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise AssertionError(
                "Fabricated route fixture has a foreign-key violation."
            )
        connection.commit()
        return result_id
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
