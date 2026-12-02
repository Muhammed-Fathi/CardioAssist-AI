"""Exact shared-file integration patch for the C3 candidate (coordination-gated).

The C3 package, routes, adapter and migration candidate live in their own
modules. Four *shared, owner-controlled* places still have to change before C3
can be registered in the real application:

1. ``backend/app/term1/constants.py`` — the closed C1 audit vocabularies
   (``WORKFLOW_EVENT_TYPES`` and ``AUDIT_SUBJECT_TYPES``) do not contain the four
   C3 event labels or their subject types, so ``audit.record()`` would reject
   them.
2. ``backend/app/term1/models.py`` — the mapped ``Assessment`` must declare the
   C3 review pointer (column, unique pair, reciprocal deferred foreign key and
   the two review CHECK constraints) so ``Database.verify_schema`` can start the
   integrated application over the C3-migrated schema.
3. ``backend/app/storage/database.py`` — startup trigger verification must
   expect the C3 ``tr_assessment_pointer_update`` replacement.
4. ``backend/app/main.py`` — the composed application must mount the C3 routes
   and layer the candidate OpenAPI paths.

This module applies those edits idempotently to an *already materialised* tree
and can assert them. :func:`apply_shared_integration` is never imported by the
application; it is used by the isolated integration test and by the operator who
applies the patch after Central Engineering approval. ``main.py`` remains
unregistered on this branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CONSTANTS_PATH = Path("backend/app/term1/constants.py")
MODELS_PATH = Path("backend/app/term1/models.py")
MAIN_PATH = Path("backend/app/main.py")
DATABASE_PATH = Path("backend/app/storage/database.py")

C3_EVENT_TYPES: tuple[str, ...] = (
    "C3_REVIEW_RECORDED",
    "C3_FOLLOW_UP_CREATED",
    "C3_NOTIFICATION_READ",
    "C3_DOCUMENT_ACKNOWLEDGED",
)
C3_SUBJECT_TYPES: tuple[str, ...] = (
    "ASSESSMENT",
    "FOLLOW_UP_MESSAGE",
    "NOTIFICATION",
    "DOCUMENT_BINDING",
)

CONSTANTS_ANCHOR = "    EVENT_INFERENCE_ATTEMPT_TERMINATED,\n)\n"
CONSTANTS_INSERTION = (
    "    EVENT_INFERENCE_ATTEMPT_TERMINATED,\n"
    "    # C3 candidate labels (approved in the separate C3 integration patch).\n"
    + "".join(f'    "{value}",\n' for value in C3_EVENT_TYPES)
    + ")\n"
)
SUBJECT_ANCHOR = "    SUBJECT_INFERENCE_ATTEMPT,\n)\n"
SUBJECT_INSERTION = (
    "    SUBJECT_INFERENCE_ATTEMPT,\n"
    "    # C3 candidate subject types (same approved integration patch).\n"
    + "".join(f'    "{value}",\n' for value in C3_SUBJECT_TYPES)
    + ")\n"
)

# --- shared C1 Assessment mapping: the C3 review pointer -------------------
# ``Database.verify_schema`` compares mapped metadata with the migrated schema,
# so the integrated application's metadata must declare exactly the C3 pointer,
# its unique pair and its deferred reciprocal foreign key.
MODELS_CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "review_state check",
        (
            "        CheckConstraint(\n"
            '            "review_state = \'NOT_REVIEWED\'", name="ck_assessment_review_state"\n'
            "        ),\n"
        ),
        (
            "        CheckConstraint(\n"
            "            \"review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED',\"\n"
            "            \"'REASSESSMENT_REQUESTED')\",\n"
            '            name="ck_assessment_review_state",\n'
            "        ),\n"
        ),
    ),
    (
        "review_version check",
        (
            '        CheckConstraint("review_version = 0", '
            'name="ck_assessment_review_version"),\n'
        ),
        (
            "        CheckConstraint(\n"
            "            \"(review_state = 'NOT_REVIEWED' AND review_version = 0 \"\n"
            '            "AND current_review_id IS NULL) OR "\n'
            "            \"(review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED') \"\n"
            '            "AND review_version = 1 AND current_review_id IS NOT NULL)",\n'
            '            name="ck_assessment_review_version",\n'
            "        ),\n"
        ),
    ),
    (
        "review pointer unique pair",
        (
            '        UniqueConstraint("current_result_id", '
            'name="ux_assessment_current_result"),\n'
        ),
        (
            '        UniqueConstraint("current_result_id", '
            'name="ux_assessment_current_result"),\n'
            "        UniqueConstraint(\n"
            '            "assessment_id", "current_review_id", '
            'name="ux_assessment_id_current_review"\n'
            "        ),\n"
        ),
    ),
    (
        "reciprocal deferred review foreign key",
        (
            "        ForeignKeyConstraint(\n"
            '            ["reassessment_of_id"],\n'
            '            ["assessment.assessment_id"],\n'
            '            ondelete="RESTRICT",\n'
            '            name="fk_assessment_reassessment",\n'
            "        ),\n"
        ),
        (
            "        ForeignKeyConstraint(\n"
            '            ["reassessment_of_id"],\n'
            '            ["assessment.assessment_id"],\n'
            '            ondelete="RESTRICT",\n'
            '            name="fk_assessment_reassessment",\n'
            "        ),\n"
            "        # C3: reciprocal pointer to the one immutable review of this\n"
            "        # assessment. Deferred because the review insert and the state CAS\n"
            "        # commit in one transaction.\n"
            "        ForeignKeyConstraint(\n"
            '            ["assessment_id", "current_review_id"],\n'
            '            ["assessment_review.assessment_id", '
            '"assessment_review.review_id"],\n'
            '            ondelete="RESTRICT",\n'
            "            deferrable=True,\n"
            '            initially="DEFERRED",\n'
            '            name="fk_assessment_current_review",\n'
            "        ),\n"
        ),
    ),
    (
        "review pointer column",
        (
            "    current_result_id: Mapped[str | None] = "
            "mapped_column(String(36), nullable=True)\n"
            "    review_state: Mapped[str] = mapped_column(String(32), nullable=False)\n"
        ),
        (
            "    current_result_id: Mapped[str | None] = "
            "mapped_column(String(36), nullable=True)\n"
            "    current_review_id: Mapped[str | None] = "
            "mapped_column(String(36), nullable=True)\n"
            "    review_state: Mapped[str] = mapped_column(String(32), nullable=False)\n"
        ),
    ),
)

# --- startup schema verification: the C3 pointer trigger -------------------
# ``Database._verify_c2_triggers`` compares the live trigger inventory with the
# frozen C2 definitions. The C3 candidate intentionally replaces
# ``tr_assessment_pointer_update`` with the review-transition guard, so the
# integrated verifier must expect the C3 definition (imported from the C3
# module, never duplicated).
DATABASE_ANCHOR = (
    '        expected_triggers["tr_attempt_insert_guard"] = '
    "ATTEMPT_INSERT_TRIGGER_OVERRIDE\n"
)
DATABASE_IMPORT_ANCHOR = (
    "        from ..term1_c2_documents import models as _term1_c2_document_models  "
    "# noqa: F401\n"
)
DATABASE_IMPORT_INSERTION = (
    DATABASE_IMPORT_ANCHOR + "        from ..term1_c3_doctor_workflow import (  "
    "# noqa: F401\n"
    "            sqlalchemy_models as _term1_c3_models,\n"
    "        )\n"
)
DATABASE_INSERTION = (
    DATABASE_ANCHOR
    + "        # C3 candidate: the assessment pointer trigger admits exactly one\n"
    "        # NOT_REVIEWED -> terminal review transition (see the C3 migration\n"
    "        # candidate and its integration patch).\n"
    "        from ..term1_c3_doctor_workflow.migration_candidate import (\n"
    "            c3_pointer_update_trigger,\n"
    "        )\n"
    "\n"
    '        expected_triggers["tr_assessment_pointer_update"] = (\n'
    "            c3_pointer_update_trigger()\n"
    "        )\n"
)

MAIN_IMPORT_ANCHOR = (
    "from .term1_c2_documents.api import DocumentHandler, register_document_routes\n"
)
MAIN_IMPORT_INSERTION = (
    MAIN_IMPORT_ANCHOR + "from .term1_c3_doctor_workflow.integration_candidate import "
    "integrate_c3_candidate\n"
)
# The C3 integration must run *after* the served OpenAPI renderer is installed,
# because it wraps that renderer to layer the candidate C3 paths on top.
MAIN_CALL_ANCHOR = "    app.openapi = compose_openapi(contracts)\n"
MAIN_CALL_INSERTION = (
    MAIN_CALL_ANCHOR
    + "    # C3 candidate routes + composed candidate OpenAPI paths. Applied after\n"
    + "    # the served renderer so the wrapper layers onto the composed document.\n"
    + "    integrate_c3_candidate(app, handler=term1_handler)\n"
)


@dataclass(frozen=True)
class PatchResult:
    constants_changed: tuple[str, ...]
    models_changed: tuple[str, ...]
    database_changed: bool
    main_changed: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return bool(
            self.constants_changed
            or self.models_changed
            or self.database_changed
            or self.main_changed
        )


def _replace_once(
    text: str, anchor: str, replacement: str, *, label: str
) -> tuple[str, bool]:
    if replacement in text:
        return text, False
    if text.count(anchor) != 1:
        raise RuntimeError(
            f"{label}: anchor matched {text.count(anchor)} times, expected 1."
        )
    return text.replace(anchor, replacement, 1), True


def apply_shared_integration(root: Path) -> PatchResult:
    """Apply the three shared-file edits idempotently to a materialised tree."""
    root = Path(root)
    constants_path = root / CONSTANTS_PATH
    models_path = root / MODELS_PATH
    main_path = root / MAIN_PATH

    constants_text = constants_path.read_text(encoding="utf-8")
    constants_text, events_changed = _replace_once(
        constants_text, CONSTANTS_ANCHOR, CONSTANTS_INSERTION, label="constants/events"
    )
    constants_text, subjects_changed = _replace_once(
        constants_text, SUBJECT_ANCHOR, SUBJECT_INSERTION, label="constants/subjects"
    )
    changed_constants = tuple(
        name
        for name, changed in (
            ("WORKFLOW_EVENT_TYPES", events_changed),
            ("AUDIT_SUBJECT_TYPES", subjects_changed),
        )
        if changed
    )
    if changed_constants:
        constants_path.write_text(constants_text, encoding="utf-8")

    models_text = models_path.read_text(encoding="utf-8")
    changed_models: list[str] = []
    for label, anchor, replacement in MODELS_CHECKS:
        models_text, changed = _replace_once(
            models_text, anchor, replacement, label=f"models/{label}"
        )
        if changed:
            changed_models.append(label)
    if changed_models:
        models_path.write_text(models_text, encoding="utf-8")

    database_path = root / DATABASE_PATH
    database_text = database_path.read_text(encoding="utf-8")
    database_text, database_import_changed = _replace_once(
        database_text,
        DATABASE_IMPORT_ANCHOR,
        DATABASE_IMPORT_INSERTION,
        label="database/metadata-import",
    )
    database_text, database_trigger_changed = _replace_once(
        database_text, DATABASE_ANCHOR, DATABASE_INSERTION, label="database/triggers"
    )
    database_changed = database_import_changed or database_trigger_changed
    if database_changed:
        database_path.write_text(database_text, encoding="utf-8")

    main_text = main_path.read_text(encoding="utf-8")
    main_text, import_changed = _replace_once(
        main_text, MAIN_IMPORT_ANCHOR, MAIN_IMPORT_INSERTION, label="main/import"
    )
    main_text, call_changed = _replace_once(
        main_text, MAIN_CALL_ANCHOR, MAIN_CALL_INSERTION, label="main/register"
    )
    changed_main = tuple(
        name
        for name, changed in (("import", import_changed), ("register", call_changed))
        if changed
    )
    if changed_main:
        main_path.write_text(main_text, encoding="utf-8")

    return PatchResult(
        changed_constants, tuple(changed_models), database_changed, changed_main
    )


def assert_shared_integration(root: Path) -> None:
    """Fail unless the three shared files carry the exact integration edits."""
    root = Path(root)
    constants = (root / CONSTANTS_PATH).read_text(encoding="utf-8")
    database = (root / DATABASE_PATH).read_text(encoding="utf-8")
    models = (root / MODELS_PATH).read_text(encoding="utf-8")
    main = (root / MAIN_PATH).read_text(encoding="utf-8")

    for value in C3_EVENT_TYPES:
        assert f'    "{value}",' in constants, value
    for value in C3_SUBJECT_TYPES:
        assert f'    "{value}",' in constants, value

    assert (
        "current_review_id: Mapped[str | None] = mapped_column(String(36), nullable=True)"
        in models
    )
    assert 'name="fk_assessment_current_review"' in models
    assert 'name="ux_assessment_id_current_review"' in models
    assert "current_review_id IS NOT NULL" in models

    assert "c3_pointer_update_trigger()" in database
    assert 'expected_triggers["tr_assessment_pointer_update"]' in database

    assert "integrate_c3_candidate" in main
    assert "integrate_c3_candidate(app, handler=term1_handler)" in main
    registered = main.index("register_document_routes(app, handler=document_handler)")
    composed = main.index("app.openapi = compose_openapi(contracts)")
    integrated = main.index("integrate_c3_candidate(app, handler=term1_handler)")
    assert registered < composed < integrated


__all__ = [
    "C3_EVENT_TYPES",
    "C3_SUBJECT_TYPES",
    "PatchResult",
    "apply_shared_integration",
    "assert_shared_integration",
]
