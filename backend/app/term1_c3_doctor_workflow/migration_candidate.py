"""Unassigned C3 SQLite migration candidate for isolated predecessor tests only.

This module is intentionally outside ``backend/migrations/versions``. It is not
an Alembic revision, has no reserved revision ID or accepted A1 parent, and must
never be run on an owner, staging, production, or other non-disposable database.
It accepts exactly one explicitly named accepted predecessor — the local
revision ``20261128_08`` by default, or A1's linear ``20261201_09`` successor
when the caller names it — and refuses every other revision. The unconditional result-insert denial is checked before and after
upgrade and is never dropped or replaced.

The operation rebuilds only ``assessment`` to add the reciprocal deferred
review pointer and replace its two frozen review checks. All other existing
rows, table DDL, explicit indexes, triggers and digests are compared before
commit. Review/message/notification/acknowledgement triggers are additive.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url

from ..term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql

EXPECTED_PREDECESSOR = "20261128_08"
# The accepted local chain today ends at ``20261128_08``. A1 contributes a
# linear successor ``20261201_09`` (dormant activation scaffold). The candidate
# can be applied over either predecessor *only* when the caller names it
# explicitly; the default stays at the locally accepted predecessor, and the
# final parent/revision identity remains Central Engineering's decision.
ACCEPTED_PREDECESSORS = ("20261128_08", "20261201_09")
_RESULT_DENIAL_TRIGGER = "tr_result_insert_forbidden"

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
    """The exact ``tr_assessment_pointer_update`` replacement this candidate installs.

    Exposed so the integration patch can extend the startup trigger inventory
    (``backend/app/storage/database.py``) without duplicating this SQL. It is not
    installed by importing this module.
    """
    from ..term1.triggers import C2_TRIGGER_DEFINITIONS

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


def _database_path(database: str | Path) -> str:
    value = str(database)
    if value.startswith("sqlite:"):
        url = make_url(value)
        if url.get_backend_name() != "sqlite" or url.database in (None, ":memory:"):
            raise ValueError(
                "The isolated C3 candidate accepts only a file-backed SQLite URL."
            )
        return str(Path(url.database).expanduser().resolve())
    return str(Path(value).expanduser().resolve())


def _normal_trigger(connection: sqlite3.Connection, name: str) -> str | None:
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)
    ).fetchone()
    return normalize_trigger_sql(row[0]) if row and row[0] else None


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


def _assert_result_barrier(connection: sqlite3.Connection) -> None:
    expected = normalize_trigger_sql(C2_TRIGGER_DEFINITIONS[_RESULT_DENIAL_TRIGGER])
    found = _normal_trigger(connection, _RESULT_DENIAL_TRIGGER)
    if found != expected:
        raise RuntimeError(
            "The unconditional SAFE_SCOPE result-insert barrier is missing or changed."
        )


def _create_c3_tables(connection: sqlite3.Connection) -> None:
    for ddl in (_REVIEW_TABLE, _FOLLOW_UP_TABLE, _NOTIFICATION_TABLE, _ACK_TABLE):
        connection.execute(ddl)
    connection.execute(
        "CREATE INDEX ix_assessment_review_assignment_recorded "
        "ON assessment_review(assignment_id, recorded_at)"
    )
    connection.execute(
        "CREATE INDEX ix_follow_up_patient_scope "
        "ON follow_up_message(assessment_id, created_at)"
    )
    connection.execute(
        "CREATE INDEX ix_notification_recipient_created "
        "ON notification_record(recipient_user_id, created_at)"
    )
    connection.execute(
        "CREATE INDEX ix_doc_ack_assignment_time "
        "ON document_acknowledgement(assignment_id, acknowledged_at)"
    )


def upgrade_sqlite(
    database: str | Path, *, predecessor: str = EXPECTED_PREDECESSOR
) -> dict[str, Any]:
    """Apply the unassigned C3 candidate to a disposable SQLite database.

    ``predecessor`` must be one of :data:`ACCEPTED_PREDECESSORS`; the database
    must be at exactly that Alembic revision. The return value is test evidence
    only. It is not an Alembic version change and must not be used to authorize
    or migrate a deployed database.
    """
    if predecessor not in ACCEPTED_PREDECESSORS:
        raise RuntimeError(
            f"Unsupported C3 candidate predecessor {predecessor!r}; expected one "
            f"of {', '.join(ACCEPTED_PREDECESSORS)}."
        )
    path = _database_path(database)
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError(
                "Could not enable foreign-key enforcement before preflight."
            )
        version_rows = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall()
        if [row[0] for row in version_rows] != [predecessor]:
            found = ", ".join(str(row[0]) for row in version_rows) or "<none>"
            raise RuntimeError(
                "C3 migration candidate refuses a database that is not at exactly "
                f"{predecessor} (found: {found})."
            )
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(
                "SQLite integrity_check failed before C3 candidate upgrade."
            )
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(
                "SQLite foreign_key_check failed before C3 candidate upgrade."
            )
        _assert_result_barrier(connection)
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assessment_review'"
        ).fetchone():
            raise RuntimeError(
                "A C3 review table already exists; refusing to continue."
            )
        if "current_review_id" in _table_columns(connection, "assessment"):
            raise RuntimeError(
                "Assessment already has a C3 pointer; refusing to continue."
            )

        existing_tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        before_columns = {
            table: _table_columns(connection, table) for table in existing_tables
        }
        before_rows = {
            table: _row_digest(connection, table, before_columns[table])
            for table in existing_tables
        }
        before_triggers = _schema_rows(connection, kind="trigger")
        before_indexes = _schema_rows(connection, kind="index")
        assessment_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='assessment'"
        ).fetchone()[0]
        if not assessment_sql:
            raise RuntimeError("Assessment table DDL is missing.")
        index_sql = [
            row[0]
            for row in connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='assessment' "
                "AND sql IS NOT NULL ORDER BY name"
            ).fetchall()
        ]
        assessment_triggers = {
            name: sql
            for name, sql in before_triggers.items()
            if connection.execute(
                "SELECT tbl_name FROM sqlite_master WHERE type='trigger' AND name=?",
                (name,),
            ).fetchone()[0]
            == "assessment"
        }
        old_pointer = assessment_triggers.get("tr_assessment_pointer_update")
        if old_pointer is None:
            raise RuntimeError("Revision-08 assessment pointer trigger is missing.")

        # SQLite only changes foreign_keys outside a transaction. All table DDL,
        # row copying, trigger replacement and integrity checks below are inside
        # one explicit write transaction; any mismatch restores the predecessor.
        connection.execute("PRAGMA foreign_keys=OFF")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 0:
            raise RuntimeError(
                "Could not disable SQLite FK checks before candidate rebuild."
            )
        connection.execute("BEGIN IMMEDIATE")
        try:
            # SQLite reparses all schema triggers on RENAME, including triggers
            # attached to inference_attempt/document tables that reference
            # assessment. Drop-and-restore the exact inventory transactionally
            # so no trigger observes the short-lived absent table name.
            for trigger_name in before_triggers:
                quoted_name = '"' + trigger_name.replace('"', '""') + '"'
                connection.execute(f"DROP TRIGGER {quoted_name}")
            connection.execute(_assessment_rebuild_sql(assessment_sql))
            names = ", ".join(
                '"' + name.replace('"', '""') + '"'
                for name in before_columns["assessment"]
            )
            connection.execute(
                f"INSERT INTO assessment__c3 ({names}) SELECT {names} FROM assessment"
            )
            connection.execute("DROP TABLE assessment")
            connection.execute("ALTER TABLE assessment__c3 RENAME TO assessment")
            _create_c3_tables(connection)

            pointer_sql = _replace_pointer_update(old_pointer)
            for name, sql in before_triggers.items():
                connection.execute(
                    pointer_sql if name == "tr_assessment_pointer_update" else sql
                )
            for sql in index_sql:
                connection.execute(sql)
            for sql in _C3_TRIGGERS:
                connection.execute(sql)

            # The result denial is not an optional C3 concern: it must remain
            # identical even in this schema candidate.
            _assert_result_barrier(connection)
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError(
                    "SQLite integrity_check failed during C3 candidate upgrade."
                )
            fk_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if fk_errors:
                raise RuntimeError(
                    f"SQLite foreign_key_check found {len(fk_errors)} violations."
                )

            after_tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            if not set(existing_tables).issubset(after_tables):
                raise RuntimeError("An existing predecessor table was lost.")
            preservation: dict[str, dict[str, Any]] = {}
            for table in existing_tables:
                columns = before_columns[table]
                after = _row_digest(connection, table, columns)
                if after != before_rows[table]:
                    raise RuntimeError(f"Predecessor rows changed in table {table}.")
                preservation[table] = {
                    "rows": after[0],
                    "sha256_before": before_rows[table][1],
                    "sha256_after": after[1],
                }
            after_triggers = _schema_rows(connection, kind="trigger")
            for name, sql in before_triggers.items():
                expected_sql = (
                    pointer_sql if name == "tr_assessment_pointer_update" else sql
                )
                if after_triggers.get(name) != expected_sql:
                    raise RuntimeError(
                        f"Predecessor trigger changed unexpectedly: {name}."
                    )
            after_indexes = _schema_rows(connection, kind="index")
            for name, sql in before_indexes.items():
                # Internal sqlite_autoindex entries have no SQL and were not
                # included. All named indexes, including assessment indexes,
                # must be byte-for-byte preserved.
                if after_indexes.get(name) != sql:
                    raise RuntimeError(
                        f"Predecessor index changed unexpectedly: {name}."
                    )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("SQLite foreign-key enforcement was not restored.")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("SQLite foreign_key_check failed after upgrade commit.")
        _assert_result_barrier(connection)
        version_after = [
            row[0]
            for row in connection.execute("SELECT version_num FROM alembic_version")
        ]
        if version_after != [predecessor]:
            raise RuntimeError(
                "Candidate changed the Alembic version table unexpectedly."
            )
        return {
            "candidate": f"C3-unassigned-{predecessor}-predecessor",
            "alembic_revision": version_after[0],
            "preserved_tables": preservation,
            "preexisting_trigger_count": len(before_triggers),
            "preexisting_index_count": len(before_indexes),
            "c3_tables": [
                "assessment_review",
                "follow_up_message",
                "notification_record",
                "document_acknowledgement",
            ],
            "result_barrier": "tr_result_insert_forbidden preserved byte-for-byte",
            "foreign_key_check": "ok",
            "integrity_check": "ok",
        }
    finally:
        connection.close()


def downgrade_sqlite(_database: str | Path) -> None:
    """No downgrade is offered until Central Engineering ratifies the schema."""
    raise RuntimeError(
        "The unassigned C3 migration candidate has no supported downgrade; "
        "restore a verified disposable predecessor snapshot instead."
    )


__all__ = [
    "ACCEPTED_PREDECESSORS",
    "C3_TRIGGER_NAMES",
    "EXPECTED_PREDECESSOR",
    "c3_pointer_update_trigger",
    "c3_trigger_names",
    "downgrade_sqlite",
    "upgrade_sqlite",
]
