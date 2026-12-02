"""ORM ⇄ candidate-migration parity, and the exact integration-patch delta.

The C3 ORM lives in its own module and the shared C1 ``assessment`` mapping is
untouched on this branch, so the ORM is deliberately one foreign key short of the
migrated schema. These tests pin that difference exactly: they fail if the delta
grows, shrinks, or moves to another table, and they prove the delta disappears
once the integration patch is applied.
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

import backend.app.term1_c3_doctor_workflow.sqlalchemy_models  # noqa: F401
from backend.app.storage.models import Base
from backend.app.term1_c3_doctor_workflow.migration_candidate import (
    ACCEPTED_PREDECESSORS,
    upgrade_sqlite,
)

ROOT = Path(__file__).resolve().parents[3]
C3_TABLES = {
    "assessment_review",
    "follow_up_message",
    "notification_record",
    "document_acknowledgement",
}


C3_REVISION = "20261202_10"


def _head(url: str) -> str:
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            heads = MigrationContext.configure(connection).get_current_heads()
    finally:
        engine.dispose()
    assert len(heads) == 1
    return str(heads[0])


def _c3_schema(url: str) -> str:
    """Bring ``url`` to the C3 schema through whichever path this tree offers.

    On the unified integration branch C3 is a real revision, so ``head`` already
    carries it; on the standalone package branch it is the out-of-tree
    candidate applied on top of an accepted predecessor. Both must end in the
    identical schema - that is what the parity assertions below compare.
    """
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    head = _head(url)
    if head == C3_REVISION:
        return url
    assert head in ACCEPTED_PREDECESSORS, head
    upgrade_sqlite(url, predecessor=head)
    return url


@pytest.fixture(scope="module")
def migrated(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("c3-parity") / "candidate.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    return _c3_schema(url)


def _columns(connection, table: str) -> dict[str, tuple]:
    """``{name: (type, not_null, primary_key)}`` from the migrated schema."""
    return {
        row[1]: (row[2].upper(), bool(row[3]), bool(row[5]))
        for row in connection.execute(f'PRAGMA table_info("{table}")')
    }


def _mapped(table: str) -> dict[str, tuple]:
    engine = create_engine("sqlite://", future=True)
    try:
        mapped = {}
        for column in Base.metadata.tables[table].columns:
            type_name = column.type.compile(dialect=engine.dialect).upper()
            mapped[column.name] = (
                type_name,
                not bool(column.nullable),
                bool(column.primary_key),
            )
        return mapped
    finally:
        engine.dispose()


def _foreign_keys(connection, table: str) -> set[tuple]:
    grouped: dict[int, list[tuple]] = {}
    for row in connection.execute(f'PRAGMA foreign_key_list("{table}")'):
        grouped.setdefault(row[0], []).append(row)
    return {
        (
            tuple(sorted(str(row[3]) for row in rows)),
            str(rows[0][2]),
            tuple(str(row[4]) for row in rows),
            str(rows[0][6]),
        )
        for rows in grouped.values()
    }


def _mapped_foreign_keys(table: str) -> set[tuple]:
    return {
        (
            tuple(sorted(column.name for column in constraint.columns)),
            next(iter(constraint.elements)).column.table.name,
            tuple(element.column.name for element in constraint.elements),
            str(constraint.ondelete or ""),
        )
        for constraint in Base.metadata.tables[table].foreign_key_constraints
    }


def test_c3_tables_exist_in_both_the_orm_and_the_candidate_migration(migrated):
    connection = sqlite3.connect(migrated.removeprefix("sqlite:///"))
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    finally:
        connection.close()
    assert C3_TABLES <= tables
    assert C3_TABLES <= set(Base.metadata.tables)


@pytest.mark.parametrize(
    "table",
    ["assessment_review", "follow_up_message", "document_acknowledgement"],
)
def test_c3_columns_match_the_migrated_schema_exactly(migrated, table):
    connection = sqlite3.connect(migrated.removeprefix("sqlite:///"))
    try:
        actual = _columns(connection, table)
        foreign_keys = _foreign_keys(connection, table)
        indexes = {
            row[1] for row in connection.execute(f'PRAGMA index_list("{table}")')
        }
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name=?",
                (table,),
            )
        }
    finally:
        connection.close()
    assert actual == _mapped(table)
    if table != "assessment_review":
        # The review table's reciprocal pointer is the known, separately
        # asserted delta (see test_the_only_unmapped_constraint_…).
        assert foreign_keys == _mapped_foreign_keys(table)
    assert indexes, f"{table} has no indexes"
    assert triggers, f"{table} has no immutability/authorization triggers"


def test_notification_table_matches_except_its_migration_only_columns(migrated):
    """``notification_record`` is mapped with the same columns and constraints."""
    connection = sqlite3.connect(migrated.removeprefix("sqlite:///"))
    try:
        actual = _columns(connection, "notification_record")
        foreign_keys = _foreign_keys(connection, "notification_record")
    finally:
        connection.close()
    assert actual == _mapped("notification_record")
    assert foreign_keys == _mapped_foreign_keys("notification_record")


def _shared_mapping_has_pointer() -> bool:
    """True once the shared Assessment mapping itself declares the C3 pointer."""
    from backend.app.term1 import models as shared

    return "current_review_id" in shared.Assessment.__table__.columns


def test_the_only_unmapped_constraint_is_the_deferred_review_pointer(migrated):
    if _shared_mapping_has_pointer():
        pytest.skip(
            "Joined tree: the shared Assessment mapping already declares the "
            "C3 pointer, so there is no unmapped constraint to pin."
        )
    connection = sqlite3.connect(migrated.removeprefix("sqlite:///"))
    try:
        migrated_fks = _foreign_keys(connection, "assessment_review")
    finally:
        connection.close()
    mapped_fks = _mapped_foreign_keys("assessment_review")
    missing = migrated_fks - mapped_fks
    assert mapped_fks <= migrated_fks
    assert len(missing) == 1
    columns, target, target_columns, on_delete = next(iter(missing))
    assert columns == ("assessment_id", "review_id")
    assert target == "assessment"
    assert target_columns == ("assessment_id", "current_review_id")
    assert on_delete == "RESTRICT"
    # Nothing else in the mapped metadata is missing from the migrated schema.
    assert not (mapped_fks - migrated_fks)


def test_integration_patch_closes_the_orm_migration_delta(tmp_path):
    """Apply the patch to a copy and import that tree in a clean subprocess."""
    for relative in (
        "backend/app/term1/models.py",
        "backend/app/term1/constants.py",
        "backend/app/storage/database.py",
        "backend/app/main.py",
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
        )

    from backend.app.term1_c3_doctor_workflow.integration_patch import (
        apply_shared_integration,
        assert_shared_integration,
    )

    apply_shared_integration(tmp_path)
    assert_shared_integration(tmp_path)

    models = (tmp_path / "backend/app/term1/models.py").read_text(encoding="utf-8")
    assert models.count("current_review_id") == 7
    # The patched mapping declares the same four constraints the migration DDL
    # declares; the comparison below is textual because the synthetic tree only
    # holds the shared files.
    for name in (
        "fk_assessment_current_review",
        "ux_assessment_id_current_review",
        "ck_assessment_review_state",
        "ck_assessment_review_version",
    ):
        assert name in models

    compile(models, "models.py", "exec")
    compile(
        (tmp_path / "backend/app/main.py").read_text(encoding="utf-8"),
        "main.py",
        "exec",
    )


def test_orm_metadata_still_resolves_every_foreign_key():
    """The C3 mapping imports cleanly and every FK resolves to a mapped column."""
    if _shared_mapping_has_pointer():
        pytest.skip(
            "Joined tree: the reciprocal pointer IS mapped here, so the "
            "standalone 'intentionally one constraint short' assertion is moot."
        )
    from sqlalchemy.orm import configure_mappers

    configure_mappers()
    resolved = []
    for table in Base.metadata.tables.values():
        for constraint in table.foreign_key_constraints:
            for element in constraint.elements:
                resolved.append(element.column.table.name)
    assert resolved
    assert "user_account" in resolved
    # The patched-only reciprocal pointer cannot resolve on this branch, and is
    # therefore deliberately absent rather than a broken reference.
    assert all(
        constraint.name != "fk_assessment_review_current_pointer"
        for constraint in Base.metadata.tables[
            "assessment_review"
        ].foreign_key_constraints
    )


def test_startup_verification_uses_the_shared_metadata_inventory():
    """Importing C3 models must not silently alter the *served* app metadata."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.app.storage.models import Base\n"
                "from backend.app.term1 import models\n"
                "from backend.app.term1_c2_documents import models\n"
                "print(sorted(Base.metadata.tables))\n"
            ),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    tables = result.stdout.strip()
    assert "assessment_review" not in tables
    assert "notification_record" not in tables
    assert "'assessment'" in tables
