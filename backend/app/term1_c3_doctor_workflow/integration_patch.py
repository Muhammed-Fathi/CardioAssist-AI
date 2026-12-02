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
   expect the complete reviewed inventory (see below); on the unified tree this
   is one shared mapping, ``backend/app/storage/schema_triggers.py``.
4. ``backend/app/main.py`` — the composed application must mount the C3 routes
   and layer the candidate OpenAPI paths.

Two published shared-file baselines exist and both must be supported, because
Central Engineering integrates against Arena 1's actual application candidate
(branch ``arena/7f525839-cardioassist-ai``) as well as the pre-A1 head:

* **P0 — pre-A1** (``20261128_08`` content): ``WORKFLOW_EVENT_TYPES`` ends at
  ``EVENT_INFERENCE_ATTEMPT_TERMINATED``; ``AUDIT_SUBJECT_TYPES`` ends at
  ``SUBJECT_INFERENCE_ATTEMPT``; ``database.py`` has exactly one
  ``expected_triggers["tr_attempt_insert_guard"]`` assignment.
* **P1 — A1 revision ``20261201_09``** (Arena 1 ``c3c1705``): the vocabularies
  additionally carry ``EVENT_INFERENCE_RESULT_PUBLISHED``; ``database.py``
  declares the trigger inventory in **two** methods
  (``_verify_c2_triggers`` and ``_verify_dormant_activation_scaffold``), so a
  single text anchor matches twice.

A third, already-integrated shape exists on the unified integration branch: the
inventory lives in exactly one place (``storage/schema_triggers.py``) and
``database.py`` only calls it, so there is no guard anchor left to patch. That
shape is detected by :data:`DATABASE_UNIFIED_ANCHOR` and asserted, never
rewritten -- re-assembling a per-verifier inventory there would reintroduce the
two-expectations defect this module exists to avoid.

The patch is therefore **anchor-family based instead of literal-anchor based**:
it locates the two vocabularies by name and appends before their closing
paren, locates every trigger-inventory site by its guard assignment, and
locates the two ``Assessment`` constraint groups by the constraints themselves.
This removes the duplicate-text-anchor defect (a single literal anchor silently
matching twice and therefore being rejected, or worse being replaced in only
one of two verifiers) and makes the patch idempotent on both baselines.

This module applies those edits idempotently to an *already materialised* tree
and can assert them. :func:`apply_shared_integration` is never imported by the
application; it is used by the isolated integration test and by the operator who
applies the patch after Central Engineering approval. ``main.py`` remains
unregistered on this branch.
"""

from __future__ import annotations

import re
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

#: The A1 event label that shifts the vocabulary tail on the P1 baseline. Its
#: presence is how the patch recognises Arena 1's published head without
#: pinning a commit hash (the tree, not the commit, is the integration input).
A1_EVENT_LABEL = "INFERENCE_RESULT_PUBLISHED"
A1_EVENT_CONSTANT = "EVENT_INFERENCE_RESULT_PUBLISHED"

#: Constraint names that C3 must own on the shared ``Assessment`` mapping. The
#: primary keys below identify the two constraint names; the secondary keys are
#: the *replacement* constraint names that prove the edit landed.
MODELS_CHECKS: tuple[tuple[str, str, str], ...] = (
    ("review_state check", "ck_assessment_review_state", "ck_assessment_review_state"),
    (
        "review_version check",
        "ck_assessment_review_version",
        "ck_assessment_review_version",
    ),
    (
        "review pointer unique pair",
        "ux_assessment_current_result",
        "ux_assessment_id_current_review",
    ),
    (
        "reciprocal deferred review foreign key",
        "fk_assessment_reassessment",
        "fk_assessment_current_review",
    ),
    (
        "review pointer column",
        "review_state: Mapped[str]",
        "current_review_id: Mapped[str",
    ),
)

_REVIEW_STATE_CHECK = (
    "        CheckConstraint(\n"
    "            \"review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED',\"\n"
    "            \"'REASSESSMENT_REQUESTED')\",\n"
    '            name="ck_assessment_review_state",\n'
    "        ),\n"
)
_REVIEW_VERSION_CHECK = (
    "        CheckConstraint(\n"
    "            \"(review_state = 'NOT_REVIEWED' AND review_version = 0 \"\n"
    '            "AND current_review_id IS NULL) OR "\n'
    "            \"(review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED') \"\n"
    '            "AND review_version = 1 AND current_review_id IS NOT NULL)",\n'
    '            name="ck_assessment_review_version",\n'
    "        ),\n"
)
_CURRENT_REVIEW_UNIQUE = (
    "        UniqueConstraint(\n"
    '            "assessment_id", "current_review_id", '
    'name="ux_assessment_id_current_review"\n'
    "        ),\n"
)
_CURRENT_REVIEW_FK = (
    "        # C3: reciprocal pointer to the one immutable review of this\n"
    "        # assessment. Deferred because the review insert and the state CAS\n"
    "        # commit in one transaction.\n"
    "        ForeignKeyConstraint(\n"
    '            ["assessment_id", "current_review_id"],\n'
    '            ["assessment_review.assessment_id", "assessment_review.review_id"],\n'
    '            ondelete="RESTRICT",\n'
    "            deferrable=True,\n"
    '            initially="DEFERRED",\n'
    '            name="fk_assessment_current_review",\n'
    "        ),\n"
)
_CURRENT_REVIEW_COLUMN = (
    "    # C3: the one immutable review this assessment points at (0 or 1).\n"
    "    # Mirrors ``assessment.current_review_id`` from the C3 migration\n"
    "    # candidate; declared last so the pointer column block stays readable.\n"
    "    current_review_id: Mapped[str | None] = mapped_column(String(36), nullable=True)\n"
)

# --- startup schema verification: the C3 pointer trigger -------------------
# Both A1 verifiers build the expected inventory from the frozen C2 definitions
# and then override the two migration-08 guards. The C3 candidate replaces one
# of those guards (``tr_assessment_pointer_update``) with the review-transition
# guard, so EVERY inventory site must carry the C3 definition. The insertion is
# anchored to the guard assignment rather than to a literal single line, so a
# second or third verifier in a future Arena 1 revision is patched as well.
DATABASE_GUARD_ANCHOR = (
    '        expected_triggers["tr_attempt_insert_guard"] = '
    "ATTEMPT_INSERT_TRIGGER_OVERRIDE\n"
)
DATABASE_INSERTION = (
    DATABASE_GUARD_ANCHOR
    + "        # C3 candidate: the assessment pointer trigger admits exactly one\n"
    "        # NOT_REVIEWED -> terminal review transition (see the C3 migration\n"
    "        # candidate and its integration patch).\n"
    "        from ..term1_c3_doctor_workflow.migration_candidate import (\n"
    "            C3_TRIGGER_NAMES,\n"
    "            c3_pointer_update_trigger,\n"
    "        )\n"
    "\n"
    '        expected_triggers["tr_assessment_pointer_update"] = (\n'
    "            c3_pointer_update_trigger()\n"
    "        )\n"
)

#: The A1 dormant-scaffold verifier is the only baseline verifier that ALSO
#: refuses *extra* triggers. C3 installs 13 reviewed additive triggers, so that
#: verifier must be told which extras are the C3 set. The allowance names the
#: C3 triggers explicitly (never a wildcard, never "allow anything extra"), so
#: any other added trigger still refuses startup exactly as before.
DATABASE_EXTRA_ANCHOR = (
    "        extra = sorted(set(actual_triggers) - set(expected_triggers))\n"
)
DATABASE_EXTRA_INSERTION = (
    "        extra = sorted(\n"
    "            set(actual_triggers) - set(expected_triggers) - C3_TRIGGER_NAMES\n"
    "        )\n"
)
#: Marker proving one inventory site has been patched already.
DATABASE_SITE_MARKER = '        expected_triggers["tr_assessment_pointer_update"] = (\n'
#: Marker of the already-integrated (unified-head) shape: startup builds no
#: inventory of its own and asks the single reviewed mapping instead.
DATABASE_UNIFIED_ANCHOR = "from .schema_triggers import observed_triggers, trigger_inventory_problems"
DATABASE_IMPORT_ANCHOR = (
    "        from ..term1_c2_documents import models as _term1_c2_document_models  "
    "# noqa: F401\n"
)
DATABASE_IMPORT_INSERTION = (
    DATABASE_IMPORT_ANCHOR
    + "        from ..term1_c3_doctor_workflow import (  # noqa: F401\n"
    "            sqlalchemy_models as _term1_c3_models,\n"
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

_TUPLE_HEADER = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=\s*\(\n", re.MULTILINE)


@dataclass(frozen=True)
class PatchResult:
    constants_changed: tuple[str, ...]
    models_changed: tuple[str, ...]
    database_changed: tuple[int, int]
    main_changed: tuple[str, ...]

    @property
    def changed(self) -> bool:
        # ``database_changed`` is ``(sites, newly_patched)``: a re-apply reports
        # ``(sites, 0)`` and is therefore not a change.
        return bool(
            self.constants_changed
            or self.models_changed
            or self.database_changed[1]
            or self.main_changed
        )


def _append_to_tuple(
    text: str, name: str, values: tuple[str, ...], *, comment: str
) -> tuple[str, bool]:
    """Append ``values`` to the top-level ``name = (...)`` literal.

    The tuple is located by its assignment name and closed by the first line
    that is exactly ``)`` at column 0. Re-running is a no-op because every
    value is checked for presence first.
    """
    match = None
    for candidate in _TUPLE_HEADER.finditer(text):
        if candidate.group(1) == name:
            match = candidate
            break
    if match is None:
        raise RuntimeError(
            f"constants/{name}: assignment not found in the shared file."
        )
    start = match.end()
    end = text.find("\n)\n", start)
    if end < 0:
        raise RuntimeError(f"constants/{name}: tuple terminator not found.")
    body = text[start:end]
    if all(f'    "{value}",' in body for value in values):
        return text, False
    existing = {line.strip() for line in body.splitlines()}
    missing = [f'    "{value}",' for value in values if f'"{value}",' not in existing]
    if not missing:
        return text, False
    addition = f"    # {comment}\n" + "".join(f"{line}\n" for line in missing)
    return text[: end + 1] + addition + text[end + 1 :], True


def _replace_once(
    text: str, anchor: str, replacement: str, *, label: str
) -> tuple[str, bool]:
    if replacement in text:
        return text, False
    count = text.count(anchor)
    if count != 1:
        raise RuntimeError(f"{label}: anchor matched {count} times, expected 1.")
    return text.replace(anchor, replacement, 1), True


def _apply_models(text: str) -> tuple[str, list[str]]:
    """Apply the five ``Assessment`` mapping edits by locating their constraints."""
    changed: list[str] = []

    if (
        'name="ck_assessment_review_state"' in text
        and "REASSESSMENT_REQUESTED" not in text
    ):
        anchor = (
            "        CheckConstraint(\n"
            '            "review_state = \'NOT_REVIEWED\'", name="ck_assessment_review_state"\n'
            "        ),\n"
        )
        text, done = _replace_once(
            text, anchor, _REVIEW_STATE_CHECK, label="models/state"
        )
        if done:
            changed.append("review_state check")

    if (
        'name="ck_assessment_review_version"' in text
        and "current_review_id IS NULL" not in text
    ):
        anchor = (
            '        CheckConstraint("review_version = 0", '
            'name="ck_assessment_review_version"),\n'
        )
        text, done = _replace_once(
            text, anchor, _REVIEW_VERSION_CHECK, label="models/version"
        )
        if done:
            changed.append("review_version check")

    if 'name="ux_assessment_current_result"' in text and (
        'name="ux_assessment_id_current_review"' not in text
    ):
        anchor = (
            '        UniqueConstraint("current_result_id", '
            'name="ux_assessment_current_result"),\n'
        )
        text, done = _replace_once(
            text, anchor, anchor + _CURRENT_REVIEW_UNIQUE, label="models/unique"
        )
        if done:
            changed.append("review pointer unique pair")

    if 'name="fk_assessment_reassessment"' in text and (
        'name="fk_assessment_current_review"' not in text
    ):
        anchor = (
            "        ForeignKeyConstraint(\n"
            '            ["reassessment_of_id"],\n'
            '            ["assessment.assessment_id"],\n'
            '            ondelete="RESTRICT",\n'
            '            name="fk_assessment_reassessment",\n'
            "        ),\n"
        )
        text, done = _replace_once(
            text, anchor, anchor + _CURRENT_REVIEW_FK, label="models/fk"
        )
        if done:
            changed.append("reciprocal deferred review foreign key")

    if "current_review_id: Mapped[str" not in text:
        anchor = (
            "    current_result_id: Mapped[str | None] = "
            "mapped_column(String(36), nullable=True)\n"
        )
        text, done = _replace_once(
            text, anchor, anchor + _CURRENT_REVIEW_COLUMN, label="models/column"
        )
        if done:
            changed.append("review pointer column")

    return text, changed


#: The insertion minus its leading guard line: what must immediately follow a
#: guard line for that site to count as already patched.
_DATABASE_INSERTION_TAIL = DATABASE_INSERTION[len(DATABASE_GUARD_ANCHOR) :]


def _patch_trigger_sites_text(text: str) -> str:
    """Insert the C3 override after every *unpatched* trigger-inventory site."""
    parts = text.split(DATABASE_GUARD_ANCHOR)
    rebuilt = parts[0]
    for part in parts[1:]:
        if part.startswith(_DATABASE_INSERTION_TAIL):
            rebuilt += DATABASE_GUARD_ANCHOR + part
        else:
            rebuilt += DATABASE_INSERTION + part
    return rebuilt


def _patch_trigger_sites(text: str) -> tuple[int, int]:
    """Return ``(sites, newly_patched)`` for the trigger-inventory anchors."""
    parts = text.split(DATABASE_GUARD_ANCHOR)
    sites = len(parts) - 1
    already = sum(1 for part in parts[1:] if part.startswith(_DATABASE_INSERTION_TAIL))
    return sites, sites - already


def apply_shared_integration(root: Path) -> PatchResult:
    """Apply the four shared-file edits idempotently to a materialised tree."""
    root = Path(root)

    constants_path = root / CONSTANTS_PATH
    constants_text = constants_path.read_text(encoding="utf-8")
    constants_text, events_changed = _append_to_tuple(
        constants_text,
        "WORKFLOW_EVENT_TYPES",
        C3_EVENT_TYPES,
        comment="C3 candidate labels (approved in the separate C3 integration patch).",
    )
    constants_text, subjects_changed = _append_to_tuple(
        constants_text,
        "AUDIT_SUBJECT_TYPES",
        C3_SUBJECT_TYPES,
        comment="C3 candidate subject types (same approved integration patch).",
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

    models_path = root / MODELS_PATH
    models_text = models_path.read_text(encoding="utf-8")
    models_text, changed_models = _apply_models(models_text)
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
    if DATABASE_UNIFIED_ANCHOR in database_text:
        # Already-integrated shape: one reviewed inventory, nothing to patch.
        databases = (0, 0)
    else:
        databases = _patch_trigger_sites(database_text)
        if databases[1]:
            database_text = _patch_trigger_sites_text(database_text)
    # The strict extra-trigger site exists only on the A1 baseline; absence is
    # correct on P0 (the pre-A1 verifier accepts extra triggers by design).
    extra_changed = False
    if DATABASE_UNIFIED_ANCHOR not in database_text and DATABASE_EXTRA_ANCHOR in database_text:
        database_text, extra_changed = _replace_once(
            database_text,
            DATABASE_EXTRA_ANCHOR,
            DATABASE_EXTRA_INSERTION,
            label="database/extra-triggers",
        )
    database_changed = database_import_changed or databases[1] > 0 or extra_changed
    if database_changed:
        database_path.write_text(database_text, encoding="utf-8")
    # Report the change as ``(sites, newly_patched)`` only when something was
    # written; a re-apply reports ``(sites, 0)`` so ``changed`` stays False.
    reported = databases

    main_path = root / MAIN_PATH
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

    return PatchResult(changed_constants, tuple(changed_models), reported, changed_main)


def assert_shared_integration(root: Path) -> None:
    """Fail unless the shared files carry the exact integration edits."""
    root = Path(root)
    constants = (root / CONSTANTS_PATH).read_text(encoding="utf-8")
    database = (root / DATABASE_PATH).read_text(encoding="utf-8")
    models = (root / MODELS_PATH).read_text(encoding="utf-8")
    main = (root / MAIN_PATH).read_text(encoding="utf-8")

    for value in C3_EVENT_TYPES:
        assert f'    "{value}",' in constants, value
    for value in C3_SUBJECT_TYPES:
        assert f'    "{value}",' in constants, value
    # The A1 label must survive: the patch appends to the tuple, it never
    # rewrites or reorders an existing member (A1 declares it as a constant).
    if A1_EVENT_LABEL in constants:
        assert (
            f'    "{A1_EVENT_LABEL}",' in constants
            or f"    {A1_EVENT_CONSTANT}," in constants
        )

    assert (
        "current_review_id: Mapped[str | None] = mapped_column(String(36), nullable=True)"
        in models
    )
    assert 'name="fk_assessment_current_review"' in models
    assert 'name="ux_assessment_id_current_review"' in models
    assert "current_review_id IS NOT NULL" in models

    assert "sqlalchemy_models as _term1_c3_models" in database
    if DATABASE_UNIFIED_ANCHOR in database:
        # Unified head: exactly one reviewed inventory, with no local
        # re-assembly and no "unexpected" subtraction anywhere in database.py.
        from ..storage.schema_triggers import (
            C3_ADDITIVE_TRIGGER_NAMES,
            EXPECTED_TRIGGERS,
            REVIEWED_TRIGGER_COUNT,
        )
        from ..term1_c3_doctor_workflow.schema_ddl import C3_TRIGGER_DEFINITIONS

        assert REVIEWED_TRIGGER_COUNT == len(EXPECTED_TRIGGERS) == 42
        for name in C3_TRIGGER_DEFINITIONS:
            assert name in EXPECTED_TRIGGERS, name
        assert len(C3_ADDITIVE_TRIGGER_NAMES) == 13
        assert "C2_TRIGGER_DEFINITIONS" not in database, (
            "database/inventory: the unified head must not assemble its own "
            "trigger inventory; it asks storage.schema_triggers."
        )
        assert "C3_TRIGGER_NAMES" not in database, (
            "database/no-allowlist: an allowlist subtracted from the expected "
            "set lets a required C3 trigger go missing unnoticed."
        )
    else:
        assert "c3_pointer_update_trigger()" in database
    if "extra = sorted(set(actual_triggers) - set(expected_triggers))" in database:
        raise AssertionError(
            "database/extra-triggers: the strict A1 verifier still refuses the "
            "13 additive C3 triggers; startup would fail closed."
        )
    if DATABASE_UNIFIED_ANCHOR in database:
        pass  # nothing to assert: the single reviewed inventory is verified above
    else:
        if DATABASE_EXTRA_INSERTION in database:
            assert "C3_TRIGGER_NAMES" in database
        # EVERY trigger-inventory site must carry the C3 override; the duplicate
        # text anchor in the A1 baseline is exactly what this asserts against.
        parts = database.split(DATABASE_GUARD_ANCHOR)
        sites = len(parts) - 1
        overrides = sum(
            1 for part in parts[1:] if part.startswith(_DATABASE_INSERTION_TAIL)
        )
        assert sites > 0
        assert overrides == sites, (
            f"{overrides} C3 trigger overrides for {sites} trigger-inventory "
            "sites; every startup verifier must expect the C3 pointer trigger."
        )

    assert "integrate_c3_candidate" in main
    assert "integrate_c3_candidate(app, handler=term1_handler)" in main
    registered = main.index("register_document_routes(app, handler=document_handler)")
    composed = main.index("app.openapi = compose_openapi(contracts)")
    integrated = main.index("integrate_c3_candidate(app, handler=term1_handler)")
    assert registered < composed < integrated


def shared_baseline(root: Path) -> str:
    """Return ``P1`` for Arena 1's A1 head, otherwise ``P0``."""
    constants = (root / CONSTANTS_PATH).read_text(encoding="utf-8")
    return "P1" if A1_EVENT_LABEL in constants else "P0"


__all__ = [
    "A1_EVENT_CONSTANT",
    "A1_EVENT_LABEL",
    "C3_EVENT_TYPES",
    "C3_SUBJECT_TYPES",
    "PatchResult",
    "apply_shared_integration",
    "assert_shared_integration",
    "shared_baseline",
]
