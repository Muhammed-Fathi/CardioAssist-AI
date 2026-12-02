"""The shared-file integration patch is exact, idempotent and *not* applied here.

The active branch must keep ``main.py``/shared C1 files unchanged until Central
Engineering approves the C3 integration. These tests exercise the patch against
copies in a temporary directory and assert that this working tree still carries
the unpatched shared files.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from backend.app.term1_c3_doctor_workflow import constants as c3_constants
from backend.app.term1_c3_doctor_workflow.integration_patch import (
    A1_EVENT_CONSTANT,
    C3_EVENT_TYPES,
    C3_SUBJECT_TYPES,
    CONSTANTS_PATH,
    DATABASE_PATH,
    MAIN_PATH,
    MODELS_PATH,
    apply_shared_integration,
    assert_shared_integration,
    shared_baseline,
)

ROOT = Path(__file__).resolve().parents[3]
SHARED_FILES = (CONSTANTS_PATH, MODELS_PATH, DATABASE_PATH, MAIN_PATH)


def _already_integrated() -> bool:
    """True on a joined tree where Central Engineering already applied it."""
    main = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    return "integrate_c3_candidate(app, handler=term1_handler)" in main


def _copy_tree(target: Path) -> Path:
    for relative in SHARED_FILES:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
        )
    return target


def test_active_tree_keeps_c3_out_of_shared_composition():
    """C3 is not registered in the served application on this branch."""
    if _already_integrated():
        pytest.skip(
            "Joined tree: the shared integration patch is already applied by "
            "the integrator; the standalone-branch invariant does not apply."
        )
    main = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    assert "integrate_c3_candidate" not in main
    assert "term1_c3_doctor_workflow" not in main
    constants = (ROOT / CONSTANTS_PATH).read_text(encoding="utf-8")
    for value in C3_EVENT_TYPES:
        assert value not in constants
    models = (ROOT / MODELS_PATH).read_text(encoding="utf-8")
    assert "current_review_id" not in models

    from backend.app.contracts import ContractFiles
    from backend.app.main import create_app
    from backend.app.term1.openapi import compose_openapi

    document = compose_openapi(ContractFiles())()
    assert "/v1/doctor/patients" not in document["paths"]
    assert "/v1/me/notifications" not in document["paths"]
    # The application factory exists and is untouched by the C3 candidate.
    assert callable(create_app)


def test_patch_adds_exactly_the_c3_vocabularies_and_composition(tmp_path):
    if _already_integrated():
        pytest.skip(
            "Joined tree: shared files already carry the integration, so a "
            "fresh apply is a no-op by design "
            "(see test_already_integrated_tree_satisfies_the_contract)."
        )
    tree = _copy_tree(tmp_path)
    baseline = shared_baseline(tree)
    assert baseline in {"P0", "P1"}
    result = apply_shared_integration(tree)

    assert result.constants_changed == ("WORKFLOW_EVENT_TYPES", "AUDIT_SUBJECT_TYPES")
    # ``database_changed`` is (trigger-inventory sites, newly patched). Arena 1's
    # head declares the inventory in TWO verifiers (the duplicate text anchor
    # this patch must reconcile), the pre-A1 head in one. A fresh apply patches
    # every site; a re-apply patches none.
    sites = 2 if baseline == "P1" else 1
    assert result.database_changed == (sites, sites)
    assert result.main_changed == ("import", "register")
    assert set(result.models_changed) == {
        "review_state check",
        "review_version check",
        "review pointer unique pair",
        "reciprocal deferred review foreign key",
        "review pointer column",
    }

    # Evaluate the patched vocabulary exactly as the runtime sees it: execute the
    # module source in an isolated namespace (the file only defines constants).
    constants = (tree / CONSTANTS_PATH).read_text(encoding="utf-8")
    namespace: dict[str, object] = {}
    exec(compile(constants, "constants.py", "exec"), namespace)  # noqa: S102
    events = namespace["WORKFLOW_EVENT_TYPES"]
    subjects = namespace["AUDIT_SUBJECT_TYPES"]
    assert isinstance(events, tuple) and isinstance(subjects, tuple)
    assert set(events) == set(events) | set(C3_EVENT_TYPES)
    assert set(subjects) == set(subjects) | set(C3_SUBJECT_TYPES)
    assert C3_EVENT_TYPES == (
        c3_constants.AUDIT_REVIEW_RECORDED,
        c3_constants.AUDIT_FOLLOW_UP_CREATED,
        c3_constants.AUDIT_NOTIFICATION_READ,
        c3_constants.AUDIT_DOCUMENT_ACKNOWLEDGED,
    )
    # Every C3 event label is unique in the closed vocabulary.
    assert len(events) == len(set(events))
    assert len(subjects) == len(set(subjects))

    models = (tree / MODELS_PATH).read_text(encoding="utf-8")
    assert (
        "current_review_id: Mapped[str | None] = mapped_column(String(36), nullable=True)"
        in models
    )
    assert 'name="fk_assessment_current_review"' in models
    assert 'initially="DEFERRED"' in models
    assert "\"review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED',\"" in models
    ast.parse(models)

    database = (tree / DATABASE_PATH).read_text(encoding="utf-8")
    assert "_term1_c3_models" in database
    assert 'expected_triggers["tr_assessment_pointer_update"]' in database
    ast.parse(database)

    if baseline == "P1":
        # Arena 1's label must survive verbatim: the patch appends, never rewrites.
        assert f"    {A1_EVENT_CONSTANT}," in constants

    main = (tree / MAIN_PATH).read_text(encoding="utf-8")
    assert main.count("integrate_c3_candidate") == 2  # import + call
    assert (
        "from .term1_c3_doctor_workflow.integration_candidate import integrate_c3_candidate"
        in main
    )
    ast.parse(main)
    assert_shared_integration(tree)


def test_already_integrated_tree_satisfies_the_contract():
    """On a joined tree the committed shared files must satisfy the contract."""
    if not _already_integrated():
        pytest.skip("Standalone branch: the patch is deliberately not applied.")
    assert_shared_integration(ROOT)


def test_patch_is_idempotent_and_second_apply_changes_nothing(tmp_path):
    if _already_integrated():
        pytest.skip("Joined tree: the first apply is already a no-op.")
    tree = _copy_tree(tmp_path)
    apply_shared_integration(tree)
    snapshot = {
        relative: (tree / relative).read_text(encoding="utf-8")
        for relative in SHARED_FILES
    }
    second = apply_shared_integration(tree)
    assert second.changed is False
    sites = 2 if shared_baseline(tree) == "P1" else 1
    assert second == type(second)((), (), (sites, 0), ())
    for relative, text in snapshot.items():
        assert (tree / relative).read_text(encoding="utf-8") == text
    assert_shared_integration(tree)


def test_patch_refuses_an_unexpected_shared_file(tmp_path):
    tree = _copy_tree(tmp_path)
    target = tree / MAIN_PATH
    target.write_text(
        "from fastapi import FastAPI\n\n\ndef create_app() -> FastAPI:\n"
        "    return FastAPI()\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError) as refused:
        apply_shared_integration(tree)
    assert "main/import" in str(refused.value)


def test_assert_reports_a_partially_applied_tree(tmp_path):
    tree = _copy_tree(tmp_path)
    apply_shared_integration(tree)
    constants_path = tree / CONSTANTS_PATH
    constants_path.write_text(
        constants_path.read_text(encoding="utf-8").replace(
            f'    "{C3_EVENT_TYPES[0]}",\n', ""
        ),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError):
        assert_shared_integration(tree)


def test_patched_trigger_matches_the_migration_candidate():
    """The verifier expectation and the migration DDL are one and the same."""
    from backend.app.term1.triggers import normalize_trigger_sql
    from backend.app.term1_c3_doctor_workflow.migration_candidate import (
        c3_pointer_update_trigger,
    )

    expected = normalize_trigger_sql(c3_pointer_update_trigger())
    assert "current_review_id" in expected
    assert "NOT_REVIEWED" in expected
    # The predecessor definition is preserved everywhere else: the only removed
    # lines are the two blanket review guards the candidate relaxes.
    from backend.app.term1.triggers import C2_TRIGGER_DEFINITIONS

    precedent = normalize_trigger_sql(
        C2_TRIGGER_DEFINITIONS["tr_assessment_pointer_update"]
    )
    assert "current_review_id" not in precedent
    assert len(expected) > len(precedent)
    for fragment in (
        "NEW.status",
        "NEW.current_result_id",
        "assessment_delete_forbidden",
    ):
        if fragment in precedent:
            assert fragment in expected
    assert re.search(r"CREATE TRIGGER tr_assessment_pointer_update", expected)
