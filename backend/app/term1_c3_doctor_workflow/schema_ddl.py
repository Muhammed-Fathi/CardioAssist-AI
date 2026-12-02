"""Reviewed C3 DDL — the single source of truth for the C3 schema delta.

Every statement in this module is the *reviewed* C3 schema text. It is imported
(never copied) by both:

* ``migration_candidate.upgrade_sqlite`` — the unassigned, disposable-database
  helper the independent compatibility evidence was produced with; and
* ``backend/migrations/versions/20261202_10_c3_shared_workflow.py`` — the
  **actual Alembic revision** on the unified integration branch, parent
  ``20261201_09``.

Keeping one module means the operative revision and the candidate evidence
cannot drift apart: a change here changes both, and the parity test in
``tests/backend/c3/test_orm_migration_parity.py`` plus the migration tests in
``tests/backend/integration`` fail if the served schema stops matching.

Importing this module installs nothing and touches no database.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable
from typing import Any

from ..term1.triggers import C2_TRIGGER_DEFINITIONS

#: The reviewed unconditional SAFE_SCOPE result-publication barrier. It is in
#: the frozen revision-07 inventory and must never be replaced on this branch.
_RESULT_DENIAL_TRIGGER = "tr_result_insert_forbidden"

#: The names of the four C3 tables, in the order the revision creates them.
C3_TABLES: tuple[str, ...] = (
    "assessment_review",
    "follow_up_message",
    "notification_record",
    "document_acknowledgement",
)

_REVIEW_TABLE = """CREATE TABLE assessment_review (
    review_id VARCHAR(36) NOT NULL,
    assessment_id VARCHAR(36) NOT NULL,
    assignment_id VARCHAR(36) NOT NULL,
    reviewer_user_id VARCHAR(36) NOT NULL,
    decision VARCHAR(32) NOT NULL,
    reason_code VARCHAR(64) NOT NULL,
    rationale VARCHAR(500) NOT NULL,
    idempotency_key_hash VARCHAR(64) NOT NULL,
    recorded_at VARCHAR(32) NOT NULL,
    PRIMARY KEY (review_id),
    CONSTRAINT fk_assessment_review_assignment
      FOREIGN KEY (assessment_id, assignment_id)
      REFERENCES assessment (assessment_id, assignment_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assessment_review_current_pointer
      FOREIGN KEY (assessment_id, review_id)
      REFERENCES assessment (assessment_id, current_review_id)
      ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT fk_assessment_review_reviewer
      FOREIGN KEY (reviewer_user_id) REFERENCES user_account (user_id) ON DELETE RESTRICT,
    CONSTRAINT ck_assessment_review_decision
      CHECK (decision IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED')),
    CONSTRAINT ck_assessment_review_reason CHECK (
      (decision = 'ACCEPTED' AND reason_code = 'REVIEW_COMPLETE') OR
      (decision = 'REJECTED' AND reason_code IN
        ('OUT_OF_SCOPE','UNSUPPORTED_INPUT','DUPLICATE_OR_SUPERSEDED')) OR
      (decision = 'REASSESSMENT_REQUESTED' AND reason_code IN
        ('INPUT_CLARIFICATION_REQUESTED','DOCUMENT_CLARIFICATION_REQUESTED',
         'UPDATED_INFORMATION_REQUESTED'))
    ),
    CONSTRAINT ck_assessment_review_rationale
      CHECK (length(rationale) BETWEEN 1 AND 500),
    CONSTRAINT ck_assessment_review_idempotency_hash
      CHECK (length(idempotency_key_hash) = 64 AND idempotency_key_hash NOT GLOB '*[^0-9a-f]*'),
    CONSTRAINT ux_assessment_review_assessment UNIQUE (assessment_id),
    CONSTRAINT ux_assessment_review_id_assessment UNIQUE (review_id, assessment_id),
    CONSTRAINT ux_assessment_review_ass_assignment_review
      UNIQUE (assessment_id, assignment_id, review_id),
    CONSTRAINT ux_assessment_review_idempotency UNIQUE (idempotency_key_hash)
)"""

_FOLLOW_UP_TABLE = """CREATE TABLE follow_up_message (
    message_id VARCHAR(36) NOT NULL,
    assessment_id VARCHAR(36) NOT NULL,
    assignment_id VARCHAR(36) NOT NULL,
    review_id VARCHAR(36) NOT NULL,
    author_user_id VARCHAR(36) NOT NULL,
    body VARCHAR(2000) NOT NULL,
    prescription_json JSON,
    idempotency_key_hash VARCHAR(64) NOT NULL,
    created_at VARCHAR(32) NOT NULL,
    PRIMARY KEY (message_id),
    CONSTRAINT fk_follow_up_review_scope
      FOREIGN KEY (assessment_id, assignment_id, review_id)
      REFERENCES assessment_review (assessment_id, assignment_id, review_id)
      ON DELETE RESTRICT,
    CONSTRAINT fk_follow_up_author
      FOREIGN KEY (author_user_id) REFERENCES user_account (user_id) ON DELETE RESTRICT,
    CONSTRAINT ck_follow_up_body CHECK (length(body) BETWEEN 1 AND 2000),
    CONSTRAINT ck_follow_up_prescription_json
      CHECK (prescription_json IS NULL OR json_valid(prescription_json)),
    CONSTRAINT ck_follow_up_idempotency_hash
      CHECK (length(idempotency_key_hash) = 64 AND idempotency_key_hash NOT GLOB '*[^0-9a-f]*'),
    CONSTRAINT ux_follow_up_review UNIQUE (review_id),
    CONSTRAINT ux_follow_up_message_assessment_review
      UNIQUE (message_id, assessment_id, review_id),
    CONSTRAINT ux_follow_up_idempotency UNIQUE (idempotency_key_hash)
)"""

_NOTIFICATION_TABLE = """CREATE TABLE notification_record (
    notification_id VARCHAR(36) NOT NULL,
    recipient_user_id VARCHAR(36) NOT NULL,
    patient_id VARCHAR(36) NOT NULL,
    assessment_id VARCHAR(36) NOT NULL,
    review_id VARCHAR(36) NOT NULL,
    message_id VARCHAR(36),
    notification_type VARCHAR(48) NOT NULL,
    system_event_key VARCHAR(36),
    idempotency_key_hash VARCHAR(64) NOT NULL,
    delivery_state VARCHAR(16) NOT NULL,
    version INTEGER NOT NULL,
    created_at VARCHAR(32) NOT NULL,
    read_at VARCHAR(32),
    PRIMARY KEY (notification_id),
    CONSTRAINT fk_notification_assessment_patient
      FOREIGN KEY (assessment_id, patient_id)
      REFERENCES assessment (assessment_id, patient_id) ON DELETE RESTRICT,
    CONSTRAINT fk_notification_review_source
      FOREIGN KEY (assessment_id, review_id)
      REFERENCES assessment_review (assessment_id, review_id) ON DELETE RESTRICT,
    CONSTRAINT fk_notification_follow_up_source
      FOREIGN KEY (message_id, assessment_id, review_id)
      REFERENCES follow_up_message (message_id, assessment_id, review_id) ON DELETE RESTRICT,
    CONSTRAINT fk_notification_recipient
      FOREIGN KEY (recipient_user_id) REFERENCES user_account (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_notification_patient
      FOREIGN KEY (patient_id) REFERENCES patient_profile (patient_id) ON DELETE RESTRICT,
    CONSTRAINT ck_notification_type
      CHECK (notification_type IN ('FOLLOW_UP_AVAILABLE','system_review_recorded')),
    CONSTRAINT ck_notification_source_kind CHECK (
      (notification_type = 'FOLLOW_UP_AVAILABLE' AND message_id IS NOT NULL
       AND system_event_key IS NULL) OR
      (notification_type = 'system_review_recorded' AND message_id IS NULL
       AND system_event_key IS NOT NULL)
    ),
    CONSTRAINT ck_notification_state
      CHECK (delivery_state IN ('PENDING','DELIVERED','READ')),
    CONSTRAINT ck_notification_version CHECK (version BETWEEN 0 AND 2),
    CONSTRAINT ck_notification_state_version_pair CHECK (
      (delivery_state = 'PENDING' AND version = 0 AND read_at IS NULL) OR
      (delivery_state = 'DELIVERED' AND version = 1 AND read_at IS NULL) OR
      (delivery_state = 'READ' AND version IN (1,2) AND read_at IS NOT NULL)
    ),
    CONSTRAINT ck_notification_idempotency_hash
      CHECK (length(idempotency_key_hash) = 64 AND idempotency_key_hash NOT GLOB '*[^0-9a-f]*'),
    CONSTRAINT ux_notification_message UNIQUE (message_id),
    CONSTRAINT ux_notification_system_event UNIQUE (system_event_key),
    CONSTRAINT ux_notification_idempotency UNIQUE (idempotency_key_hash)
)"""

_ACK_TABLE = """CREATE TABLE document_acknowledgement (
    acknowledgement_id VARCHAR(36) NOT NULL,
    assignment_id VARCHAR(36) NOT NULL,
    assessment_id VARCHAR(36) NOT NULL,
    document_id VARCHAR(36) NOT NULL,
    binding_id VARCHAR(36) NOT NULL,
    extraction_id VARCHAR(36),
    extraction_version INTEGER,
    extraction_event_id VARCHAR(36) NOT NULL,
    actor_user_id VARCHAR(36) NOT NULL,
    acknowledged_at VARCHAR(32) NOT NULL,
    idempotency_key_hash VARCHAR(64) NOT NULL,
    PRIMARY KEY (acknowledgement_id),
    CONSTRAINT fk_doc_ack_assessment_assignment
      FOREIGN KEY (assessment_id, assignment_id)
      REFERENCES assessment (assessment_id, assignment_id) ON DELETE RESTRICT,
    CONSTRAINT fk_doc_ack_binding
      FOREIGN KEY (assessment_id, binding_id)
      REFERENCES assessment_document (assessment_id, binding_id) ON DELETE RESTRICT,
    CONSTRAINT fk_doc_ack_extraction_pair
      FOREIGN KEY (extraction_id, document_id, extraction_version)
      REFERENCES document_extraction (extraction_id, document_id, extraction_version)
      ON DELETE RESTRICT,
    CONSTRAINT fk_doc_ack_event
      FOREIGN KEY (extraction_event_id) REFERENCES extraction_event (event_id)
      ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT fk_doc_ack_actor
      FOREIGN KEY (actor_user_id) REFERENCES user_account (user_id) ON DELETE RESTRICT,
    CONSTRAINT ck_doc_ack_extraction_pair CHECK (
      (extraction_id IS NULL AND extraction_version IS NULL) OR
      (extraction_id IS NOT NULL AND extraction_version IS NOT NULL)
    ),
    CONSTRAINT ck_doc_ack_idempotency_hash
      CHECK (length(idempotency_key_hash) = 64 AND idempotency_key_hash NOT GLOB '*[^0-9a-f]*'),
    CONSTRAINT ux_doc_ack_assignment_assessment_binding
      UNIQUE (assignment_id, assessment_id, binding_id),
    CONSTRAINT ux_doc_ack_event UNIQUE (extraction_event_id),
    CONSTRAINT ux_doc_ack_idempotency UNIQUE (idempotency_key_hash)
)"""


def _trigger_name(sql: str) -> str:
    match = re.search(r"CREATE\s+TRIGGER\s+([A-Za-z0-9_]+)", sql)
    if match is None:
        raise RuntimeError("A C3 candidate trigger has no CREATE TRIGGER name.")
    return match.group(1)


def c3_trigger_names() -> frozenset[str]:
    """The exact names of the 13 additive C3 triggers this candidate installs.

    Exposed so an integrating startup verifier can admit exactly this reviewed
    set as additive and nothing else. Importing this module installs nothing.
    """
    return frozenset(_trigger_name(sql) for sql in _C3_TRIGGERS)


def c3_pointer_update_trigger() -> str:
    """The exact ``tr_assessment_pointer_update`` replacement this delta installs.

    Exposed so startup verification can extend the frozen C2 trigger inventory
    without duplicating this SQL. It is not installed by importing this module.
    """
    return _replace_pointer_update(
        C2_TRIGGER_DEFINITIONS["tr_assessment_pointer_update"]
    )


_C3_TRIGGERS: tuple[str, ...] = (
    """CREATE TRIGGER tr_assessment_review_insert_guard
BEFORE INSERT ON assessment_review
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1
    FROM assessment a
    JOIN doctor_patient_assignment ap
      ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id
    JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id
    JOIN user_account du ON du.user_id = dp.user_id
    JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id
    JOIN inference_result r ON r.result_id = a.current_result_id
    JOIN inference_attempt it
      ON it.assessment_id = r.assessment_id AND it.attempt_id = r.attempt_id
     AND it.generation = r.generation
    JOIN assessment_snapshot sn ON sn.snapshot_id = a.snapshot_id
    WHERE a.assessment_id = NEW.assessment_id
      AND a.assignment_id = NEW.assignment_id
      AND a.status = 'PENDING_REVIEW'
      AND a.review_state = 'NOT_REVIEWED' AND a.review_version = 0
      AND a.current_review_id IS NULL AND a.current_result_id IS NOT NULL
      AND ap.revoked_at IS NULL
      AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE'
      AND du.user_id = NEW.reviewer_user_id
      AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo'
      AND c.scope = 'patient_wide_synthetic_demo'
      AND c.contract_version = 'term1-c1-v1'
      AND r.assessment_id = a.assessment_id AND r.snapshot_id = a.snapshot_id
      AND r.snapshot_sha256 = sn.snapshot_sha256
      AND r.generation = a.current_generation
      AND r.schema_version = 'term1.c2.result/v1'
      AND r.serving_eligibility = 'RESEARCH_ONLY'
      AND r.clinical_use_authorized = 0
      AND it.state = 'INFERENCE_SUCCEEDED'
      AND it.completed_at IS NOT NULL
      AND ((NEW.decision = 'ACCEPTED' AND NEW.reason_code = 'REVIEW_COMPLETE') OR
           (NEW.decision = 'REJECTED' AND NEW.reason_code IN
             ('OUT_OF_SCOPE','UNSUPPORTED_INPUT','DUPLICATE_OR_SUPERSEDED')) OR
           (NEW.decision = 'REASSESSMENT_REQUESTED' AND NEW.reason_code IN
             ('INPUT_CLARIFICATION_REQUESTED','DOCUMENT_CLARIFICATION_REQUESTED',
              'UPDATED_INFORMATION_REQUESTED')))
)
BEGIN
    SELECT RAISE(ABORT, 'assessment_review_insert_forbidden');
END""",
    """CREATE TRIGGER tr_assessment_review_no_update
BEFORE UPDATE ON assessment_review
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'assessment_review_update_forbidden');
END""",
    """CREATE TRIGGER tr_assessment_review_no_delete
BEFORE DELETE ON assessment_review
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'assessment_review_delete_forbidden');
END""",
    """CREATE TRIGGER tr_follow_up_insert_guard
BEFORE INSERT ON follow_up_message
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1
    FROM assessment_review rv
    JOIN assessment a ON a.assessment_id = rv.assessment_id
    JOIN doctor_patient_assignment ap
      ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id
    JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id
    JOIN user_account du ON du.user_id = dp.user_id
    JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id
    JOIN inference_result r ON r.result_id = a.current_result_id
    JOIN inference_attempt it
      ON it.assessment_id = r.assessment_id AND it.attempt_id = r.attempt_id
     AND it.generation = r.generation
    JOIN assessment_snapshot sn ON sn.snapshot_id = a.snapshot_id
    WHERE rv.review_id = NEW.review_id
      AND rv.assessment_id = NEW.assessment_id
      AND rv.assignment_id = NEW.assignment_id
      AND rv.reviewer_user_id = NEW.author_user_id
      AND rv.decision IN ('ACCEPTED','REASSESSMENT_REQUESTED')
      AND a.current_review_id = rv.review_id
      AND a.review_state = rv.decision AND a.review_version = 1
      AND a.status = 'PENDING_REVIEW' AND a.current_result_id IS NOT NULL
      AND ap.revoked_at IS NULL
      AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE'
      AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo'
      AND c.scope = 'patient_wide_synthetic_demo'
      AND c.contract_version = 'term1-c1-v1'
      AND r.assessment_id = a.assessment_id AND r.snapshot_id = a.snapshot_id
      AND r.snapshot_sha256 = sn.snapshot_sha256
      AND r.generation = a.current_generation
      AND r.schema_version = 'term1.c2.result/v1'
      AND r.serving_eligibility = 'RESEARCH_ONLY'
      AND r.clinical_use_authorized = 0
      AND it.state = 'INFERENCE_SUCCEEDED' AND it.completed_at IS NOT NULL
      AND (NEW.prescription_json IS NULL OR (
          json_valid(NEW.prescription_json)
          AND json_type(NEW.prescription_json) = 'object'
          AND json_array_length(NEW.prescription_json, '$.items') BETWEEN 1 AND 3
          AND json_type(NEW.prescription_json, '$.items') = 'array'
          AND json_extract(NEW.prescription_json, '$.kind') = 'EDUCATIONAL_DEMO'
          AND (SELECT COUNT(*) FROM json_each(NEW.prescription_json)) = 2
          AND NOT EXISTS (
              SELECT 1 FROM json_each(NEW.prescription_json, '$.items') item
              WHERE item.type != 'text' OR item.value NOT IN (
                  'REVIEW_FABRICATED_REPORT','PRACTICE_INPUT_COMPLETENESS',
                  'DISCUSS_DEMO_LIMITATIONS','PREPARE_DEMO_FOLLOW_UP_QUESTIONS'
              )
          )
          AND (SELECT COUNT(DISTINCT item.value)
               FROM json_each(NEW.prescription_json, '$.items') item)
              = json_array_length(NEW.prescription_json, '$.items')
      ))
)
BEGIN
    SELECT RAISE(ABORT, 'follow_up_insert_forbidden');
END""",
    """CREATE TRIGGER tr_follow_up_no_update
BEFORE UPDATE ON follow_up_message
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'follow_up_update_forbidden');
END""",
    """CREATE TRIGGER tr_follow_up_no_delete
BEFORE DELETE ON follow_up_message
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'follow_up_delete_forbidden');
END""",
    """CREATE TRIGGER tr_notification_insert_guard
BEFORE INSERT ON notification_record
FOR EACH ROW
WHEN NEW.delivery_state != 'PENDING' OR NEW.version != 0 OR NEW.read_at IS NOT NULL
  OR NOT EXISTS (
    SELECT 1
    FROM assessment a
    JOIN patient_profile pp ON pp.patient_id = a.patient_id
    JOIN assessment_review rv ON rv.assessment_id = a.assessment_id
      AND rv.review_id = NEW.review_id
    JOIN user_account recipient ON recipient.user_id = NEW.recipient_user_id
    WHERE a.assessment_id = NEW.assessment_id
      AND a.patient_id = NEW.patient_id
      AND pp.user_id = NEW.recipient_user_id
      AND recipient.role = 'patient' AND recipient.status = 'ACTIVE'
      AND ((NEW.notification_type = 'system_review_recorded'
            AND NEW.message_id IS NULL AND NEW.system_event_key IS NOT NULL)
        OR (NEW.notification_type = 'FOLLOW_UP_AVAILABLE'
            AND NEW.message_id IS NOT NULL AND NEW.system_event_key IS NULL
            AND EXISTS (
                SELECT 1 FROM follow_up_message fm
                WHERE fm.message_id = NEW.message_id
                  AND fm.assessment_id = NEW.assessment_id
                  AND fm.review_id = NEW.review_id
                  AND fm.assignment_id = a.assignment_id
            )))
  )
BEGIN
    SELECT RAISE(ABORT, 'notification_insert_invalid');
END""",
    """CREATE TRIGGER tr_notification_transition_guard
BEFORE UPDATE ON notification_record
FOR EACH ROW
WHEN OLD.notification_id IS NOT NEW.notification_id
  OR OLD.recipient_user_id IS NOT NEW.recipient_user_id
  OR OLD.patient_id IS NOT NEW.patient_id
  OR OLD.assessment_id IS NOT NEW.assessment_id
  OR OLD.review_id IS NOT NEW.review_id
  OR OLD.message_id IS NOT NEW.message_id
  OR OLD.notification_type IS NOT NEW.notification_type
  OR OLD.system_event_key IS NOT NEW.system_event_key
  OR OLD.idempotency_key_hash IS NOT NEW.idempotency_key_hash
  OR OLD.created_at IS NOT NEW.created_at
  OR NOT (
       (OLD.delivery_state = 'PENDING' AND OLD.version = 0
        AND OLD.read_at IS NULL AND NEW.delivery_state = 'DELIVERED'
        AND NEW.version = 1 AND NEW.read_at IS NULL)
    OR (OLD.delivery_state = 'PENDING' AND OLD.version = 0
        AND OLD.read_at IS NULL AND NEW.delivery_state = 'READ'
        AND NEW.version = 1 AND NEW.read_at IS NOT NULL
        AND NEW.read_at >= OLD.created_at)
    OR (OLD.delivery_state = 'DELIVERED' AND OLD.version = 1
        AND OLD.read_at IS NULL AND NEW.delivery_state = 'READ'
        AND NEW.version = 2 AND NEW.read_at IS NOT NULL
        AND NEW.read_at >= OLD.created_at)
  )
BEGIN
    SELECT RAISE(ABORT, 'notification_transition_forbidden');
END""",
    """CREATE TRIGGER tr_notification_no_delete
BEFORE DELETE ON notification_record
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'notification_delete_forbidden');
END""",
    """CREATE TRIGGER tr_doc_ack_scope_guard
BEFORE INSERT ON document_acknowledgement
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1
    FROM assessment a
    JOIN doctor_patient_assignment ap
      ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id
    JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id
    JOIN user_account du ON du.user_id = dp.user_id
    JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id
    JOIN assessment_document b
      ON b.assessment_id = a.assessment_id AND b.binding_id = NEW.binding_id
    JOIN medical_document md
      ON md.document_id = b.document_id AND md.patient_id = b.patient_id
    WHERE a.assessment_id = NEW.assessment_id
      AND a.assignment_id = NEW.assignment_id
      AND a.patient_id = b.patient_id
      AND b.document_id = NEW.document_id
      AND b.extraction_id IS NEW.extraction_id
      AND b.extraction_version IS NEW.extraction_version
      AND NEW.actor_user_id = dp.user_id
      AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE'
      AND ap.revoked_at IS NULL
      AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo'
      AND c.scope = 'patient_wide_synthetic_demo'
      AND c.contract_version = 'term1-c1-v1'
      AND md.upload_status = 'STORED'
      AND md.content_sha256 = b.document_sha256_at_bind
)
BEGIN
    SELECT RAISE(ABORT, 'document_ack_scope_invalid');
END""",
    """CREATE TRIGGER tr_doc_ack_no_update
BEFORE UPDATE ON document_acknowledgement
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'document_ack_update_forbidden');
END""",
    """CREATE TRIGGER tr_doc_ack_no_delete
BEFORE DELETE ON document_acknowledgement
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'document_ack_delete_forbidden');
END""",
    """CREATE TRIGGER tr_extraction_event_ack_guard
BEFORE INSERT ON extraction_event
FOR EACH ROW
WHEN NEW.event_type = 'DOCTOR_ACKNOWLEDGED'
  AND NOT EXISTS (
    SELECT 1
    FROM document_acknowledgement da
    JOIN assessment_document b
      ON b.assessment_id = da.assessment_id AND b.binding_id = da.binding_id
    WHERE da.extraction_event_id = NEW.event_id
      AND da.actor_user_id = NEW.actor_user_id
      AND da.document_id = NEW.document_id
      AND da.extraction_id IS NEW.extraction_id
      AND da.extraction_version IS NEW.extraction_version
      AND da.acknowledged_at = NEW.recorded_at
      AND b.document_id = NEW.document_id
      AND b.extraction_id IS NEW.extraction_id
      AND b.extraction_version IS NEW.extraction_version
      AND NEW.actor_role = 'DOCTOR'
      AND NEW.field_diffs_json = '{}'
  )
BEGIN
    SELECT RAISE(ABORT, 'doctor_ack_event_unbound');
END""",
)


def _assessment_rebuild_sql(original_sql: str) -> str:
    if not re.match(
        r"^CREATE TABLE assessment\s*\(", original_sql, flags=re.IGNORECASE
    ):
        raise RuntimeError("Predecessor assessment DDL is not the expected table.")
    rebuilt = re.sub(
        r"^CREATE TABLE assessment\s*\(",
        "CREATE TABLE assessment__c3 (",
        original_sql,
        count=1,
        flags=re.IGNORECASE,
    )
    rebuilt, count = re.subn(
        r",\s*PRIMARY KEY\s*\(assessment_id\)",
        ",\n    current_review_id VARCHAR(36),\n    PRIMARY KEY (assessment_id)",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError("Predecessor assessment primary key could not be retained.")
    rebuilt, count = re.subn(
        r"CONSTRAINT\s+ck_assessment_review_state\s+CHECK\s*\(review_state\s*=\s*'NOT_REVIEWED'\)",
        "CONSTRAINT ck_assessment_review_state CHECK "
        "(review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED','REASSESSMENT_REQUESTED'))",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError("Predecessor review-state check did not match exactly once.")
    rebuilt, count = re.subn(
        r"CONSTRAINT\s+ck_assessment_review_version\s+CHECK\s*\(review_version\s*=\s*0\)",
        "CONSTRAINT ck_assessment_review_version CHECK ("
        "(review_state = 'NOT_REVIEWED' AND review_version = 0 AND current_review_id IS NULL) OR "
        "(review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED') "
        "AND review_version = 1 AND current_review_id IS NOT NULL))",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError(
            "Predecessor review-version check did not match exactly once."
        )
    if not rebuilt.rstrip().endswith(")"):
        raise RuntimeError("Predecessor assessment DDL has an unexpected terminator.")
    additions = """,
    CONSTRAINT ux_assessment_id_current_review UNIQUE (assessment_id, current_review_id),
    CONSTRAINT fk_assessment_current_review
      FOREIGN KEY (assessment_id, current_review_id)
      REFERENCES assessment_review (assessment_id, review_id)
      ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED"""
    return rebuilt.rstrip()[:-1] + additions + "\n)"


def _replace_pointer_update(old_sql: str) -> str:
    unchanged_checks = (
        "  OR NEW.review_state IS NOT OLD.review_state\n"
        "  OR NEW.review_version IS NOT OLD.review_version\n"
    )
    if unchanged_checks not in old_sql:
        raise RuntimeError("Revision-08 pointer trigger review guard did not match.")
    updated = old_sql.replace(unchanged_checks, "", 1)
    marker = "  OR NEW.current_generation < OLD.current_generation\n"
    review_guard = """  OR NOT (
       (NEW.review_state IS OLD.review_state
        AND NEW.review_version = OLD.review_version
        AND NEW.current_review_id IS OLD.current_review_id)
    OR (OLD.review_state = 'NOT_REVIEWED'
        AND OLD.review_version = 0 AND OLD.current_review_id IS NULL
        AND NEW.review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED')
        AND NEW.review_version = 1 AND NEW.current_review_id IS NOT NULL
        AND EXISTS (
            SELECT 1 FROM assessment_review r
            WHERE r.review_id = NEW.current_review_id
              AND r.assessment_id = NEW.assessment_id
              AND r.assignment_id = NEW.assignment_id
              AND r.decision = NEW.review_state
        ))
  )
"""
    if updated.count(marker) != 1:
        raise RuntimeError("Revision-08 pointer trigger insertion point is ambiguous.")
    return updated.replace(marker, review_guard + marker, 1)


C3_TRIGGER_NAMES: frozenset[str] = c3_trigger_names()

#: The reviewed pointer trigger is a *replacement*, not an addition: it is in
#: the frozen C2 inventory already and must never be listed as an extra.
assert "tr_assessment_pointer_update" not in C3_TRIGGER_NAMES

#: The complete reviewed C3 trigger inventory: 13 additive triggers plus the
#: replacement. Startup verification compares ALL of these by
#: whitespace-normalized SQL equality, so a missing or altered C3 trigger
#: refuses exactly like a missing or altered C1/C2 trigger.
C3_TRIGGER_DEFINITIONS: dict[str, str] = {
    **{_trigger_name(sql): sql for sql in _C3_TRIGGERS},
    "tr_assessment_pointer_update": c3_pointer_update_trigger(),
}


def c3_trigger_definitions() -> dict[str, str]:
    """The exact reviewed C3 trigger SQL, keyed by trigger name."""
    return dict(C3_TRIGGER_DEFINITIONS)


#: The four reviewed C3 indexes, exactly as the candidate created them.
C3_INDEX_DDL: tuple[str, ...] = (
    (
        "CREATE INDEX ix_assessment_review_assignment_recorded "
        "ON assessment_review(assignment_id, recorded_at)"
    ),
    (
        "CREATE INDEX ix_follow_up_patient_scope "
        "ON follow_up_message(assessment_id, created_at)"
    ),
    (
        "CREATE INDEX ix_notification_recipient_created "
        "ON notification_record(recipient_user_id, created_at)"
    ),
    (
        "CREATE INDEX ix_doc_ack_assignment_time "
        "ON document_acknowledgement(assignment_id, acknowledged_at)"
    ),
)

#: The four table DDL statements in creation order (review tables first).
C3_TABLE_DDL: tuple[str, ...] = (
    _REVIEW_TABLE,
    _FOLLOW_UP_TABLE,
    _NOTIFICATION_TABLE,
    _ACK_TABLE,
)


def _table_columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def _canonical_cell(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__blob_hex__": value.hex()}
    return value


def _row_digest(
    connection: sqlite3.Connection,
    table: str,
    columns: Iterable[str] | None = None,
) -> tuple[int, str]:
    names = list(columns or _table_columns(connection, table))
    quoted = ", ".join('"' + name.replace('"', '""') + '"' for name in names)
    rows = connection.execute(f'SELECT {quoted} FROM "{table}"').fetchall()
    encoded = sorted(
        json.dumps(
            [_canonical_cell(value) for value in tuple(row)],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        for row in rows
    )
    payload = "\n".join(encoded).encode("utf-8")
    return len(rows), hashlib.sha256(payload).hexdigest()


def _schema_rows(connection: sqlite3.Connection, *, kind: str) -> dict[str, str]:
    return {
        name: sql
        for name, sql in connection.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE type=? AND sql IS NOT NULL AND name NOT LIKE 'sqlite_%'",
            (kind,),
        ).fetchall()
    }


def _assessment_rebuild_sql(original_sql: str) -> str:
    if not re.match(
        r"^CREATE TABLE assessment\s*\(", original_sql, flags=re.IGNORECASE
    ):
        raise RuntimeError("Predecessor assessment DDL is not the expected table.")
    rebuilt = re.sub(
        r"^CREATE TABLE assessment\s*\(",
        "CREATE TABLE assessment__c3 (",
        original_sql,
        count=1,
        flags=re.IGNORECASE,
    )
    rebuilt, count = re.subn(
        r",\s*PRIMARY KEY\s*\(assessment_id\)",
        ",\n    current_review_id VARCHAR(36),\n    PRIMARY KEY (assessment_id)",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError("Predecessor assessment primary key could not be retained.")
    rebuilt, count = re.subn(
        r"CONSTRAINT\s+ck_assessment_review_state\s+CHECK\s*\(review_state\s*=\s*'NOT_REVIEWED'\)",
        "CONSTRAINT ck_assessment_review_state CHECK "
        "(review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED','REASSESSMENT_REQUESTED'))",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError("Predecessor review-state check did not match exactly once.")
    rebuilt, count = re.subn(
        r"CONSTRAINT\s+ck_assessment_review_version\s+CHECK\s*\(review_version\s*=\s*0\)",
        "CONSTRAINT ck_assessment_review_version CHECK ("
        "(review_state = 'NOT_REVIEWED' AND review_version = 0 AND current_review_id IS NULL) OR "
        "(review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED') "
        "AND review_version = 1 AND current_review_id IS NOT NULL))",
        rebuilt,
        count=1,
        flags=re.IGNORECASE,
    )
    if count != 1:
        raise RuntimeError(
            "Predecessor review-version check did not match exactly once."
        )
    if not rebuilt.rstrip().endswith(")"):
        raise RuntimeError("Predecessor assessment DDL has an unexpected terminator.")
    additions = """,
    CONSTRAINT ux_assessment_id_current_review UNIQUE (assessment_id, current_review_id),
    CONSTRAINT fk_assessment_current_review
      FOREIGN KEY (assessment_id, current_review_id)
      REFERENCES assessment_review (assessment_id, review_id)
      ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED"""
    return rebuilt.rstrip()[:-1] + additions + "\n)"


def _replace_pointer_update(old_sql: str) -> str:
    unchanged_checks = (
        "  OR NEW.review_state IS NOT OLD.review_state\n"
        "  OR NEW.review_version IS NOT OLD.review_version\n"
    )
    if unchanged_checks not in old_sql:
        raise RuntimeError("Revision-08 pointer trigger review guard did not match.")
    updated = old_sql.replace(unchanged_checks, "", 1)
    marker = "  OR NEW.current_generation < OLD.current_generation\n"
    review_guard = """  OR NOT (
       (NEW.review_state IS OLD.review_state
        AND NEW.review_version = OLD.review_version
        AND NEW.current_review_id IS OLD.current_review_id)
    OR (OLD.review_state = 'NOT_REVIEWED'
        AND OLD.review_version = 0 AND OLD.current_review_id IS NULL
        AND NEW.review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED')
        AND NEW.review_version = 1 AND NEW.current_review_id IS NOT NULL
        AND EXISTS (
            SELECT 1 FROM assessment_review r
            WHERE r.review_id = NEW.current_review_id
              AND r.assessment_id = NEW.assessment_id
              AND r.assignment_id = NEW.assignment_id
              AND r.decision = NEW.review_state
        ))
  )
"""
    if updated.count(marker) != 1:
        raise RuntimeError("Revision-08 pointer trigger insertion point is ambiguous.")
    return updated.replace(marker, review_guard + marker, 1)


C3_TRIGGER_NAMES: frozenset[str] = c3_trigger_names()

#: The reviewed pointer trigger is a *replacement*, not an addition: it is in
#: the frozen C2 inventory already and must never be listed as an extra.
assert "tr_assessment_pointer_update" not in C3_TRIGGER_NAMES


def row_digest(connection, table: str, columns: list[str] | None = None):
    """Canonical ``(row_count, sha256)`` digest of a table's stored rows."""
    return _row_digest(connection, table, columns)


def schema_rows(connection, *, kind: str) -> dict[str, str]:
    """``{name: sql}`` for every trigger or index in ``sqlite_master``."""
    return _schema_rows(connection, kind=kind)


__all__ = [
    "C3_INDEX_DDL",
    "C3_TABLES",
    "C3_TABLE_DDL",
    "C3_TRIGGER_DEFINITIONS",
    "C3_TRIGGER_NAMES",
    "c3_pointer_update_trigger",
    "c3_trigger_definitions",
    "c3_trigger_names",
    "row_digest",
    "schema_rows",
]
