"""ORM mapping for the isolated C3 persistence candidate.

These mappings are additive to the shared C1/C2 metadata only when this module
is imported. The corresponding schema change is deliberately kept out of
``backend/migrations/versions`` until Central Engineering assigns the accepted
A1 parent and revision identity. Do not call ``metadata.create_all`` in an
application; use the separately reviewed migration path.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..storage.models import Base

# Register the already accepted C1/C2 tables in this shared Base metadata.
from ..term1 import models as _c1_models  # noqa: F401
from ..term1_c2_documents import models as _c2_models  # noqa: F401

REVIEW_DECISION_CHECK = (
    "(decision = 'ACCEPTED' AND reason_code = 'REVIEW_COMPLETE') OR "
    "(decision = 'REJECTED' AND reason_code IN "
    "('OUT_OF_SCOPE','UNSUPPORTED_INPUT','DUPLICATE_OR_SUPERSEDED')) OR "
    "(decision = 'REASSESSMENT_REQUESTED' AND reason_code IN "
    "('INPUT_CLARIFICATION_REQUESTED','DOCUMENT_CLARIFICATION_REQUESTED',"
    "'UPDATED_INFORMATION_REQUESTED'))"
)
NOTIFICATION_STATE_VERSION_CHECK = (
    "(delivery_state = 'PENDING' AND version = 0 AND read_at IS NULL) OR "
    "(delivery_state = 'DELIVERED' AND version = 1 AND read_at IS NULL) OR "
    "(delivery_state = 'READ' AND version IN (1,2) AND read_at IS NOT NULL)"
)


def _review_pointer_foreign_key() -> tuple[ForeignKeyConstraint, ...]:
    """Declare the deferred reciprocal pointer only when C1 maps the column."""
    columns = Base.metadata.tables["assessment"].columns
    if "current_review_id" not in columns:
        return ()
    return (
        ForeignKeyConstraint(
            ["assessment_id", "review_id"],
            ["assessment.assessment_id", "assessment.current_review_id"],
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
            name="fk_assessment_review_current_pointer",
        ),
    )


_REVIEW_POINTER_FOREIGN_KEY = _review_pointer_foreign_key()


class AssessmentReview(Base):
    """One immutable decision per eligible assessment."""

    __tablename__ = "assessment_review"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "assignment_id"],
            ["assessment.assessment_id", "assessment.assignment_id"],
            ondelete="RESTRICT",
            name="fk_assessment_review_assignment",
        ),
        # The reciprocal ``assessment.current_review_id`` pointer is added to
        # the shared C1 ``assessment`` table by (a) the isolated C3 migration and
        # (b) the separate integration patch for ``app/term1/models.py``. This
        # candidate may not edit that owned mapping, so the constraint is
        # declared only when the shared column exists. On an unpatched tree the
        # mapping is intentionally one constraint short of the migrated schema
        # and application startup is expected to refuse; once the integration
        # patch is applied the mapped metadata matches the migrated schema
        # exactly and ``Database.verify_schema`` passes.
        *_REVIEW_POINTER_FOREIGN_KEY,
        ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["user_account.user_id"],
            ondelete="RESTRICT",
            name="fk_assessment_review_reviewer",
        ),
        CheckConstraint(
            "decision IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED')",
            name="ck_assessment_review_decision",
        ),
        CheckConstraint(REVIEW_DECISION_CHECK, name="ck_assessment_review_reason"),
        CheckConstraint(
            "length(rationale) BETWEEN 1 AND 500", name="ck_assessment_review_rationale"
        ),
        UniqueConstraint("assessment_id", name="ux_assessment_review_assessment"),
        UniqueConstraint(
            "review_id", "assessment_id", name="ux_assessment_review_id_assessment"
        ),
        UniqueConstraint(
            "assessment_id",
            "assignment_id",
            "review_id",
            name="ux_assessment_review_ass_assignment_review",
        ),
        UniqueConstraint(
            "idempotency_key_hash", name="ux_assessment_review_idempotency"
        ),
        Index(
            "ix_assessment_review_assignment_recorded", "assignment_id", "recorded_at"
        ),
    )

    review_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assignment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reviewer_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_at: Mapped[str] = mapped_column(String(32), nullable=False)


class FollowUpMessage(Base):
    """One doctor-authored educational message per review."""

    __tablename__ = "follow_up_message"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "assignment_id", "review_id"],
            [
                "assessment_review.assessment_id",
                "assessment_review.assignment_id",
                "assessment_review.review_id",
            ],
            ondelete="RESTRICT",
            name="fk_follow_up_review_scope",
        ),
        ForeignKeyConstraint(
            ["author_user_id"],
            ["user_account.user_id"],
            ondelete="RESTRICT",
            name="fk_follow_up_author",
        ),
        CheckConstraint("length(body) BETWEEN 1 AND 2000", name="ck_follow_up_body"),
        CheckConstraint(
            "prescription_json IS NULL OR json_valid(prescription_json)",
            name="ck_follow_up_prescription_json",
        ),
        UniqueConstraint("review_id", name="ux_follow_up_review"),
        UniqueConstraint(
            "message_id",
            "assessment_id",
            "review_id",
            name="ux_follow_up_message_assessment_review",
        ),
        UniqueConstraint("idempotency_key_hash", name="ux_follow_up_idempotency"),
        Index("ix_follow_up_patient_scope", "assessment_id", "created_at"),
    )

    message_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assignment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    review_id: Mapped[str] = mapped_column(String(36), nullable=False)
    author_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    body: Mapped[str] = mapped_column(String(2000), nullable=False)
    prescription_json: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)


class NotificationRecordModel(Base):
    """Durable patient-owned in-app notification and monotonic read state."""

    __tablename__ = "notification_record"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "patient_id"],
            ["assessment.assessment_id", "assessment.patient_id"],
            ondelete="RESTRICT",
            name="fk_notification_assessment_patient",
        ),
        ForeignKeyConstraint(
            ["assessment_id", "review_id"],
            ["assessment_review.assessment_id", "assessment_review.review_id"],
            ondelete="RESTRICT",
            name="fk_notification_review_source",
        ),
        ForeignKeyConstraint(
            ["message_id", "assessment_id", "review_id"],
            [
                "follow_up_message.message_id",
                "follow_up_message.assessment_id",
                "follow_up_message.review_id",
            ],
            ondelete="RESTRICT",
            name="fk_notification_follow_up_source",
        ),
        ForeignKeyConstraint(
            ["recipient_user_id"],
            ["user_account.user_id"],
            ondelete="RESTRICT",
            name="fk_notification_recipient",
        ),
        ForeignKeyConstraint(
            ["patient_id"],
            ["patient_profile.patient_id"],
            ondelete="RESTRICT",
            name="fk_notification_patient",
        ),
        CheckConstraint(
            "notification_type IN ('FOLLOW_UP_AVAILABLE','system_review_recorded')",
            name="ck_notification_type",
        ),
        CheckConstraint(
            "(notification_type = 'FOLLOW_UP_AVAILABLE' AND message_id IS NOT NULL "
            "AND system_event_key IS NULL) OR "
            "(notification_type = 'system_review_recorded' AND message_id IS NULL "
            "AND system_event_key IS NOT NULL)",
            name="ck_notification_source_kind",
        ),
        CheckConstraint(
            "delivery_state IN ('PENDING','DELIVERED','READ')",
            name="ck_notification_state",
        ),
        CheckConstraint("version BETWEEN 0 AND 2", name="ck_notification_version"),
        CheckConstraint(
            f"({NOTIFICATION_STATE_VERSION_CHECK})",
            name="ck_notification_state_version_pair",
        ),
        UniqueConstraint("message_id", name="ux_notification_message"),
        UniqueConstraint("system_event_key", name="ux_notification_system_event"),
        UniqueConstraint("idempotency_key_hash", name="ux_notification_idempotency"),
        Index("ix_notification_recipient_created", "recipient_user_id", "created_at"),
    )

    notification_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    recipient_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    patient_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assessment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    review_id: Mapped[str] = mapped_column(String(36), nullable=False)
    message_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    system_event_key: Mapped[str | None] = mapped_column(String(36), nullable=True)
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_state: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    read_at: Mapped[str | None] = mapped_column(String(32), nullable=True)


class DocumentAcknowledgement(Base):
    """DOC9 acknowledgement exactly bound to a C2 binding and event."""

    __tablename__ = "document_acknowledgement"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "assignment_id"],
            ["assessment.assessment_id", "assessment.assignment_id"],
            ondelete="RESTRICT",
            name="fk_doc_ack_assessment_assignment",
        ),
        ForeignKeyConstraint(
            ["assessment_id", "binding_id"],
            ["assessment_document.assessment_id", "assessment_document.binding_id"],
            ondelete="RESTRICT",
            name="fk_doc_ack_binding",
        ),
        ForeignKeyConstraint(
            ["extraction_id", "document_id", "extraction_version"],
            [
                "document_extraction.extraction_id",
                "document_extraction.document_id",
                "document_extraction.extraction_version",
            ],
            ondelete="RESTRICT",
            name="fk_doc_ack_extraction_pair",
        ),
        ForeignKeyConstraint(
            ["extraction_event_id"],
            ["extraction_event.event_id"],
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
            name="fk_doc_ack_event",
        ),
        ForeignKeyConstraint(
            ["actor_user_id"],
            ["user_account.user_id"],
            ondelete="RESTRICT",
            name="fk_doc_ack_actor",
        ),
        CheckConstraint(
            "(extraction_id IS NULL AND extraction_version IS NULL) OR "
            "(extraction_id IS NOT NULL AND extraction_version IS NOT NULL)",
            name="ck_doc_ack_extraction_pair",
        ),
        UniqueConstraint(
            "assignment_id",
            "assessment_id",
            "binding_id",
            name="ux_doc_ack_assignment_assessment_binding",
        ),
        UniqueConstraint("extraction_event_id", name="ux_doc_ack_event"),
        UniqueConstraint("idempotency_key_hash", name="ux_doc_ack_idempotency"),
        Index("ix_doc_ack_assignment_time", "assignment_id", "acknowledged_at"),
    )

    acknowledgement_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assignment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assessment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    document_id: Mapped[str] = mapped_column(String(36), nullable=False)
    binding_id: Mapped[str] = mapped_column(String(36), nullable=False)
    extraction_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    extraction_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    actor_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    acknowledged_at: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)


__all__ = [
    "AssessmentReview",
    "DocumentAcknowledgement",
    "FollowUpMessage",
    "NotificationRecordModel",
]
