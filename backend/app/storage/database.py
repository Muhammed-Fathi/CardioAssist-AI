"""SQLAlchemy database configuration and transaction boundary.

SQLite is the default local store. The URL is configurable so the same
repository boundary can be exercised with another SQLAlchemy dialect later;
this slice has only been tested with SQLite.
"""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL_ENV = "CARDIOASSIST_DATABASE_URL"
DEFAULT_DATABASE_URL = "sqlite:///./var/cardioassist.sqlite3"


def configured_database_url(override: str | None = None) -> str:
    """Return an explicit URL, environment URL, or relative local default."""
    return override or os.environ.get(DATABASE_URL_ENV, DEFAULT_DATABASE_URL)


def build_engine(database_url: str, *, poolclass: type | None = None) -> Engine:
    """Build an engine with SQLite integrity/concurrency settings when needed."""
    url = make_url(database_url)
    connect_args: dict[str, object] = {}
    if url.get_backend_name() == "sqlite":
        connect_args = {"check_same_thread": False, "timeout": 10}
        database_name = url.database
        if database_name and database_name != ":memory:" and not database_name.startswith("file:"):
            Path(database_name).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    engine_options: dict[str, object] = {
        "future": True,
        "pool_pre_ping": True,
        "connect_args": connect_args,
    }
    if poolclass is not None:
        engine_options["poolclass"] = poolclass
    engine = create_engine(database_url, **engine_options)

    if url.get_backend_name() == "sqlite":
        database_name = url.database

        @event.listens_for(engine, "connect")
        def _configure_sqlite(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=10000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            if database_name and database_name != ":memory:" and not database_name.startswith("file:"):
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


def _expected_migration_heads() -> tuple[str, ...]:
    """Load the migration graph's expected heads without touching a database."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config_path = Path(__file__).resolve().parents[3] / "alembic.ini"
    if not config_path.is_file():
        raise RuntimeError(f"Alembic configuration was not found at {config_path}.")
    heads = tuple(sorted(ScriptDirectory.from_config(Config(str(config_path))).get_heads()))
    if not heads:
        raise RuntimeError(f"No Alembic migration heads are configured in {config_path}.")
    return heads


def _schema_change_label(change: tuple[object, ...]) -> str:
    """Describe a metadata difference compactly for startup diagnostics."""
    operation = str(change[0]) if change else "unknown schema change"
    try:
        if operation == "add_column":
            return f"add_column {change[2]}.{change[3].name}"
        if operation == "remove_column":
            return f"remove_column {change[1]}.{change[2].name}"
        if operation in {
            "modify_type",
            "modify_nullable",
            "modify_default",
            "modify_comment",
            "modify_name",
        }:
            return f"{operation} {change[2]}.{change[3]}"
        if operation in {"add_index", "remove_index"}:
            return f"{operation} {change[1].name}"
        if operation in {"add_constraint", "remove_constraint"}:
            constraint = change[1]
            return f"{operation} {constraint.name or type(constraint).__name__}"
        if operation in {"add_fk", "remove_fk"}:
            constraint = change[1]
            return f"{operation} {constraint.table.name}"
        if operation in {"add_table", "remove_table"}:
            return f"{operation} {change[1].name}"
    except (AttributeError, IndexError, TypeError):
        pass
    return operation


# Reviewed, exact structure of the dormant scaffold (migration 20261201_09).
# This is the independent source of truth for the verifier and is deliberately
# NOT derived from SQLAlchemy metadata: metadata comparison cannot express
# CHECK-expression or server-default equivalence for SQLite.
_DORMANT_SCAFFOLD_EXACT_COLUMNS = [
    (0, 'singleton', 'INTEGER', 1, None, 1),
    (1, 'state', 'VARCHAR(8)', 1, None, 0),
    (2, 'grant_id', 'VARCHAR(36)', 0, None, 0),
    (3, 'grant_sha256', 'VARCHAR(64)', 0, None, 0),
    (4, 'revocation_epoch', 'INTEGER', 1, "'0'", 0),
    (5, 'reviewed_commit', 'VARCHAR(40)', 0, None, 0),
    (6, 'reviewed_tree', 'VARCHAR(40)', 0, None, 0),
    (7, 'deployment_id', 'VARCHAR(36)', 0, None, 0),
    (8, 'created_at', 'VARCHAR(32)', 1, None, 0),
    (9, 'updated_at', 'VARCHAR(32)', 1, None, 0),
]

# Reviewed CHECK expressions, whitespace-normalized (single spaces). Comparison
# is exact and case-sensitive; these strings are the migration's reviewed text.
_DORMANT_SCAFFOLD_EXACT_CHECKS = {
    'ck_a3_activation_state_singleton': "singleton = 1",
    'ck_a3_activation_state_state': "state IN ('DISABLED','ACTIVE','REVOKED')",
    'ck_a3_activation_state_epoch': "revocation_epoch >= 0",
    'ck_a3_activation_state_consistency': (
        "(state = 'DISABLED' AND grant_id IS NULL AND grant_sha256 IS NULL "
        "AND reviewed_commit IS NULL AND reviewed_tree IS NULL "
        "AND deployment_id IS NULL AND revocation_epoch = 0) "
        "OR "
        "(state IN ('ACTIVE','REVOKED') AND grant_id IS NOT NULL "
        "AND grant_sha256 IS NOT NULL AND reviewed_commit IS NOT NULL "
        "AND reviewed_tree IS NOT NULL AND deployment_id IS NOT NULL)"),
}


# Reviewed complete stored CREATE TABLE definition, captured verbatim from a
# database migrated by the reviewed migration 20261201_09 (SQLAlchemy-rendered,
# as stored in sqlite_master.sql). This is the pinned baseline for the A14-R2-01
# exact whole-definition comparison. It is deliberately NOT derived from the
# migration source, SQLAlchemy metadata or any parser: it is the reviewed text
# of what SQLite actually stores. Whitespace runs outside quoted literals are
# normalized on both sides before comparison; quoted literals are compared
# byte-exact. Any deviation — a collation, a conflict clause, a table option,
# a generated/hidden column, a comment or any other DDL variation — refuses
# startup. Nothing repairs and nothing modifies the database.
_DORMANT_SCAFFOLD_EXACT_TABLE_SQL = """CREATE TABLE a3_activation_state (
\tsingleton INTEGER NOT NULL,
\tstate VARCHAR(8) NOT NULL,
\tgrant_id VARCHAR(36),
\tgrant_sha256 VARCHAR(64),
\trevocation_epoch INTEGER DEFAULT '0' NOT NULL,
\treviewed_commit VARCHAR(40),
\treviewed_tree VARCHAR(40),
\tdeployment_id VARCHAR(36),
\tcreated_at VARCHAR(32) NOT NULL,
\tupdated_at VARCHAR(32) NOT NULL,
\tPRIMARY KEY (singleton),
\tCONSTRAINT ck_a3_activation_state_singleton CHECK (singleton = 1),
\tCONSTRAINT ck_a3_activation_state_state CHECK (state IN ('DISABLED','ACTIVE','REVOKED')),
\tCONSTRAINT ck_a3_activation_state_epoch CHECK (revocation_epoch >= 0),
\tCONSTRAINT ck_a3_activation_state_consistency CHECK ((state = 'DISABLED' AND grant_id IS NULL AND grant_sha256 IS NULL  AND reviewed_commit IS NULL AND reviewed_tree IS NULL  AND deployment_id IS NULL AND revocation_epoch = 0) OR (state IN ('ACTIVE','REVOKED') AND grant_id IS NOT NULL  AND grant_sha256 IS NOT NULL AND reviewed_commit IS NOT NULL  AND reviewed_tree IS NOT NULL AND deployment_id IS NOT NULL))
)"""

_LITERAL_RE = re.compile(r"'(?:[^']|'')*'")


def _normalize_ddl_preserving_literals(text: str) -> str:
    """Canonicalize DDL for exact comparison without touching literals.

    Single-quoted string literals (with doubled-quote escapes) are preserved
    byte-exactly; every run of whitespace outside literals collapses to one
    space; leading/trailing whitespace is dropped. Case is preserved. This is
    deliberately not a SQL parser and does not reorder tokens: it exists only
    to make the reviewed stored form robust to line-ending differences while
    still refusing every unreviewed variation.
    """
    parts = _LITERAL_RE.split(text)
    literals = _LITERAL_RE.findall(text)
    normalized = [' '.join(parts[0].split())]
    for literal, part in zip(literals, parts[1:]):
        normalized.append(literal)
        normalized.append(' '.join(part.split()))
    return ' '.join(segment for segment in normalized if segment).strip()


def _collapse_ws(text: str) -> str:
    return ' '.join(text.split())


def _extract_balanced(ddl: str, start_token: str):
    """Return the balanced-paren body following start_token, or None."""
    idx = ddl.find(start_token)
    if idx < 0:
        return None
    depth = 1
    i = idx + len(start_token)
    start = i
    while i < len(ddl) and depth:
        char = ddl[i]
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return ddl[start:i]
        i += 1
    return None


def _dormant_scaffold_table_problems(connection, table_sql: str) -> list[str]:
    """Exact structural verification of the scaffold table (read-only).

    The primary gate pins the complete reviewed stored definition
    (``_DORMANT_SCAFFOLD_EXACT_TABLE_SQL``) via a literal-preserving
    whitespace comparison. The remaining checks are corroboration, kept
    deliberately independent so a defect in any single comparison cannot
    admit an unreviewed shape: column/default/nullability/pk tuples, index
    and foreign-key absence, and the complete named CHECK inventory with
    balanced-paren exact expressions.
    """
    problems: list[str] = []

    # A14-R2-01: exact whole-definition comparison against the pinned reviewed
    # DDL baseline. sqlite_master stores the statement text as received; any
    # unreviewed variation — collations, conflict clauses, table options,
    # generated/hidden columns, comments — refuses here, regardless of what
    # PRAGMA-visible metadata would say (e.g. COLLATE NOCASE is invisible to
    # table_info but accepted by the stored definition).
    if _normalize_ddl_preserving_literals(table_sql) != \
            _normalize_ddl_preserving_literals(_DORMANT_SCAFFOLD_EXACT_TABLE_SQL):
        problems.append(
            'table definition is not the reviewed DDL '
            '(literal-preserving exact comparison refused)')

    # Exact column inventory in ordinal order: name, type, nullability,
    # default and primary key, compared as exact tuples.
    actual_columns = [
        (int(row[0]), str(row[1]), str(row[2]), int(row[3]),
         None if row[4] is None else str(row[4]), int(row[5]))
        for row in connection.exec_driver_sql(
            "PRAGMA table_info('a3_activation_state')").fetchall()
    ]
    if actual_columns != _DORMANT_SCAFFOLD_EXACT_COLUMNS:
        problems.append(
            'column inventory/default/nullability/pk mismatch '
            f'(expected {_DORMANT_SCAFFOLD_EXACT_COLUMNS}, got {actual_columns})')

    # No user index on the scaffold table (the singleton INTEGER PRIMARY KEY
    # is a rowid alias and creates none).
    indexes = connection.exec_driver_sql(
        "PRAGMA index_list('a3_activation_state')").fetchall()
    if indexes:
        problems.append(f'unexpected indexes: {[str(r[1]) for r in indexes]}')
    foreign_keys = connection.exec_driver_sql(
        "PRAGMA foreign_key_list('a3_activation_state')").fetchall()
    if foreign_keys:
        problems.append('unexpected foreign keys on the scaffold table')

    # Complete CHECK inventory: exactly the four reviewed names, each with the
    # exact reviewed expression. Unnamed or extra checks refuse.
    check_occurrences = list(re.finditer(r"CHECK\s*\(", table_sql, re.IGNORECASE))
    if len(check_occurrences) != len(_DORMANT_SCAFFOLD_EXACT_CHECKS):
        problems.append(
            f'expected exactly {len(_DORMANT_SCAFFOLD_EXACT_CHECKS)} CHECK constraints, '
            f'found {len(check_occurrences)}')
    found_names = set(re.findall(r"CONSTRAINT\s+([A-Za-z0-9_]+)\s+CHECK\s*\(",
                                 table_sql, re.IGNORECASE))
    unnamed = len(check_occurrences) - len(list(re.finditer(
        r"CONSTRAINT\s+[A-Za-z0-9_]+\s+CHECK\s*\(", table_sql, re.IGNORECASE)))
    if unnamed:
        problems.append(f'{unnamed} unnamed CHECK constraint(s) present')
    if found_names != set(_DORMANT_SCAFFOLD_EXACT_CHECKS):
        problems.append(
            f'CHECK name inventory mismatch: expected {sorted(_DORMANT_SCAFFOLD_EXACT_CHECKS)}, '
            f'found {sorted(found_names)}')
    for name, expected_expression in _DORMANT_SCAFFOLD_EXACT_CHECKS.items():
        body = _extract_balanced(table_sql, f'{name} CHECK (')
        if body is None:
            # Tolerate spacing variations in the stored rendering.
            body = _extract_balanced(table_sql, f'{name} CHECK(')
        if body is None:
            problems.append(f'{name} CHECK expression not found')
            continue
        if _collapse_ws(body) != _collapse_ws(expected_expression):
            problems.append(f'{name} CHECK expression modified')
    return problems


class Database:
    """Owns an engine and short, explicit SQLAlchemy transaction scopes."""

    def __init__(self, database_url: str | None = None) -> None:
        self.url = configured_database_url(database_url)
        self.engine = build_engine(self.url)
        self._sessions = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            future=True,
        )

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Commit on normal exit and roll back every failure before re-raising."""
        session = self._sessions()
        try:
            with session.begin():
                yield session
        except BaseException:
            # Session.begin() already rolls back; this makes the boundary
            # explicit for callers and also covers failures during commit.
            session.rollback()
            raise
        finally:
            session.close()

    def verify_schema(self, *, allow_prepared_stage: bool = False) -> None:
        """Fail closed unless the database matches the current migration head.

        This is a read-only startup check. Migrations and repairs remain
        explicit operator actions; this method never creates or upgrades schema.

        ``allow_prepared_stage`` defaults to ``False``, so every ordinary caller
        — application startup above all — accepts the reviewed head only. The
        prepared A3 integration stage exists for one bounded, local, explicitly
        selected procedure; passing ``True`` is that selection and nothing more.
        """
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        from sqlalchemy import String, inspect

        from .models import Base
        from ..term1 import models as _term1_models  # noqa: F401  (register shared metadata)
        from ..term1_c2_documents import models as _term1_c2_document_models  # noqa: F401
        from ..term1_c3_doctor_workflow import (  # noqa: F401
            sqlalchemy_models as _term1_c3_models,
        )

        expected_heads = _expected_migration_heads()
        with self.engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            required = set(Base.metadata.tables)
            missing = required - tables
            if "alembic_version" not in tables or missing:
                details = sorted(missing)
                if "alembic_version" not in tables:
                    details.append("alembic_version")
                raise RuntimeError(
                    "Database schema is missing required tables (missing: "
                    f"{', '.join(details)}). Run `python -m alembic upgrade head` "
                    "explicitly; application startup never upgrades the database."
                )

            version_columns = inspector.get_columns("alembic_version")
            if (
                len(version_columns) != 1
                or version_columns[0]["name"] != "version_num"
                or version_columns[0]["nullable"]
                or not version_columns[0]["primary_key"]
                or not isinstance(version_columns[0]["type"], String)
                or version_columns[0]["type"].length != 32
            ):
                raise RuntimeError(
                    "The alembic_version table has an incompatible structure; "
                    "restore a known-good schema or repair it with an explicit, "
                    "operator-reviewed migration. Startup does not repair schema."
                )

            actual_heads = tuple(
                sorted(
                    str(head)
                    for head in MigrationContext.configure(connection).get_current_heads()
                )
            )
            if actual_heads != expected_heads:
                expected = ", ".join(expected_heads)
                found = ", ".join(actual_heads) or "<none>"
                raise RuntimeError(
                    "Database Alembic revision mismatch "
                    f"(expected head(s): {expected}; found: {found}). No migration "
                    "was run. Review the revision history and explicitly migrate "
                    "a known older revision or restore a verified backup."
                )

            # Alembic autogenerate compares columns, indexes, unique constraints
            # and foreign keys, but does not report primary-key changes. Check
            # those explicitly so a database cannot pass with its row identity
            # constraints removed or altered.
            summaries: list[str] = []
            for table in Base.metadata.sorted_tables:
                expected_primary_key = list(table.primary_key.columns.keys())
                actual_primary_key = inspector.get_pk_constraint(table.name).get(
                    "constrained_columns", []
                )
                if actual_primary_key != expected_primary_key:
                    summaries.append(
                        f"primary_key {table.name} "
                        f"(expected {expected_primary_key}; found {actual_primary_key})"
                    )

            from .integration_stage import (
                PREPARED_STAGE_TABLES,
                PREPARED_STAGE_TRIGGERS,
            )
            from .integration_stage_verification import detect_stage

            stage = detect_stage(connection) if connection.dialect.name == "sqlite" else None
            # D4-R2 F03: the prepared integration stage is a bounded LOCAL
            # procedure, never a general production deployment, so it is
            # SELECTED explicitly by the caller. A detected-but-unselected
            # prepared database is refused outright rather than silently
            # accepted, and ordinary application startup (no opt-in) keeps the
            # strict head-only contract. This adds no new authority: the stage's
            # literal triggers, grant table and activation pins are still
            # verified exactly by the unchanged verifiers below.
            if stage is not None and not allow_prepared_stage:
                raise RuntimeError(
                    "Database is at the prepared A3 actual-integration stage. That "
                    "stage is only valid under the bounded local integration "
                    "procedure and is never selected by ordinary application "
                    "startup; refusing to start. Restore the reviewed head "
                    "barrier or run the owner-local procedure explicitly."
                )
            differences = compare_metadata(
                MigrationContext.configure(connection, opts={"compare_type": True}),
                Base.metadata,
            )
            for change in differences:
                # The prepared integration stage adds exactly the reviewed set of
                # stage tables; every other difference still refuses below. The
                # set is enumerated exhaustively (not "any remove_table"), so
                # tolerating the stage cannot open a hole for an unlisted table
                # appearing or disappearing.
                if (
                    stage is not None
                    and change
                    and str(change[0]) == "remove_table"
                    and getattr(change[1], "name", None) in PREPARED_STAGE_TABLES
                ):
                    continue
                summaries.append(_schema_change_label(change))
            if summaries:
                details = ", ".join(summaries[:10])
                if len(summaries) > 10:
                    details += f", and {len(summaries) - 10} more"
                raise RuntimeError(
                    "Database schema is incompatible with the current Alembic "
                    f"head (differences: {details}). Restore a verified backup or "
                    "repair it with an explicit, operator-reviewed migration; "
                    "startup never changes the schema."
                )

            if connection.dialect.name == "sqlite":
                foreign_keys_enabled = connection.exec_driver_sql(
                    "PRAGMA foreign_keys"
                ).scalar_one()
                if foreign_keys_enabled != 1:
                    raise RuntimeError(
                        "SQLite foreign-key enforcement is disabled for this "
                        "connection; database startup verification failed."
                    )

                integrity_result = connection.exec_driver_sql(
                    "PRAGMA integrity_check"
                ).scalar_one()
                if integrity_result != "ok":
                    raise RuntimeError(
                        f"SQLite integrity_check failed: {integrity_result}"
                    )

                foreign_key_violation = connection.exec_driver_sql(
                    "PRAGMA foreign_key_check"
                ).first()
                if foreign_key_violation is not None:
                    raise RuntimeError(
                        "SQLite foreign-key integrity check failed "
                        f"(first violation: {tuple(foreign_key_violation)})."
                    )

                self._verify_trigger_inventory(connection, stage=stage)
                self._verify_dormant_activation_scaffold(connection, stage=stage)

    @staticmethod
    def _verify_trigger_inventory(connection, *, stage: str | None = None) -> None:
        """Fail closed unless the database carries exactly the reviewed triggers.

        The expected inventory is ONE reviewed mapping,
        ``storage.schema_triggers.EXPECTED_TRIGGERS``, for the whole head --
        the frozen C1/C2 set with the two migration-08 overrides, the reviewed
        DOC additions, the 13 additive C3 triggers and the reviewed C3
        replacement of ``tr_assessment_pointer_update``. It is not assembled
        here and there is no allowlist argument: a caller cannot widen the
        expectation, and no reviewed trigger can be excluded from it.

        Three deviation classes are refused, none of them optionally:

        * a reviewed trigger is **missing** (including any of the 13 additive
          C3 triggers and the unconditional SAFE_SCOPE barrier
          ``tr_result_insert_forbidden``);
        * a reviewed trigger is **modified** (whitespace-normalized SQL
          inequality against the reviewed text);
        * a trigger exists that no review covers (**unexpected**).

        Comparison is whitespace-normalized because stored ``sqlite_master.sql``
        carries driver formatting; the barrier's byte-exact pin lives in the
        A1.4 invariant suites. Refusal never repairs, stamps or alters anything.
        """
        from .schema_triggers import observed_triggers, trigger_inventory_problems

        problems = trigger_inventory_problems(observed_triggers(connection))
        if stage is not None:
            from .integration_stage_verification import stage_problems

            problems = stage_problems(
                connection, head_trigger_problems=list(problems)
            )
        if problems:
            details = ", ".join(problems)
            raise RuntimeError(
                "Database trigger verification failed "
                f"({details}). Restore a verified backup or repair the schema "
                "with an explicit, operator-reviewed migration; startup never "
                "changes the schema."
            )

    @staticmethod
    def _verify_dormant_activation_scaffold(connection, *, stage: str | None = None) -> None:
        """Fail closed unless the dormant A1 scaffold is exactly as seeded.

        Runs only for sqlite. This is a bounded, exact verification of the
        reviewed dormant scaffold; it never repairs or modifies the database.
        It checks, independently of any other verifier:

        * the exact activation-object inventory — precisely one object whose
          name touches the activation vocabulary (``a3_activation_state``, a
          table) and nothing else on or under it (no extra index, view,
          trigger or table);
        * the exact complete stored CREATE TABLE definition — a
          literal-preserving exact comparison against the pinned reviewed
          baseline captured from the reviewed migration (A14-R2-01);
        * the exact column inventory in ordinal order — names, stored
          declared types, nullability, defaults and the primary key — via
          ``PRAGMA table_info`` compared as exact tuples, plus absence of any
          user index or foreign key on the table;
        * the complete CHECK inventory — exactly the four named constraints,
          no unnamed checks, no extras. Every named check's expression is
          extracted by balanced-paren scan and compared (whitespace-normalized,
          case- and literal-exact) with the reviewed expression, so the same
          name with a modified expression refuses, exactly as a removed or
          extra check does. This is deliberately not substring matching on
          constraint names and is independent of any SQLAlchemy rendering;
        * the exact untampered seeded DISABLED singleton row;
        * the same exact trigger inventory ``_verify_trigger_inventory``
          uses — ``storage.schema_triggers.EXPECTED_TRIGGERS``, the 42
          reviewed triggers of the integrated head (29 frozen C1/C2 with the
          two migration-08 overrides, the reviewed DOC additions, the 13
          additive C3 triggers and the reviewed C3 replacement of
          ``tr_assessment_pointer_update``). Comparison is whitespace-
          normalized SQL equality (single-spaced): missing, modified and
          unexpected triggers all refuse, and there is no subtraction or
          allowlist on this path either. The barrier
          ``tr_result_insert_forbidden`` is in addition pinned byte-exactly in
          the A1.4 invariant suites (``test_a1_4_revision08_invariants`` and
          ``test_a1_4_dormant_scaffold``) and must remain so downstream of any
          head.

        Reachability semantics (A14-R1-02): this verifier does NOT and cannot
        make ACTIVE/REVOKED-shaped rows structurally impossible — the reviewed
        DDL admits exactly the structural vocabulary (state set, per-state
        nullability/epoch rule). The enforcement at this checkpoint is (a) no
        application code path reads or writes ``a3_activation_state`` (search:
        no readers or mutators exist in the repository outside the migration,
        this verifier and the ORM mirror), (b) this fail-closed refusal of any
        row other than the seeded DISABLED singleton, and (c) no activation
        endpoint, startup logic or environment switch of any kind. ACTIVE or
        REVOKED are therefore not reachable through any reviewed path; they
        are not structurally unrepresentable, and nothing here may be read as
        a database-level impossibility claim.

        Refuses without repair: any deviation raises RuntimeError listing the
        problems. Startup never changes the schema; nothing is activated.
        """
        problems: list[str] = []

        # --- exact activation-object inventory -------------------------------
        sqlite_master = [
            (str(row[0]), str(row[1]), str(row[2]))
            for row in connection.exec_driver_sql(
                "SELECT name, type, COALESCE(tbl_name, '') FROM sqlite_master"
            ).fetchall()
        ]
        activation_objects = sorted(
            (name, type_) for name, type_, tbl in sqlite_master
            if 'a3_activation' in name or 'a3_activation' in tbl
        )
        if activation_objects != [('a3_activation_state', 'table')]:
            problems.append(
                f"activation objects are not exactly [a3_activation_state/table]: "
                f"{', '.join(f'{n}/{t}' for n, t in activation_objects) or '<none>'}"
            )
        scaffold_children = sorted(
            (name, type_) for name, type_, tbl in sqlite_master
            if tbl == 'a3_activation_state' and not (name == 'a3_activation_state' and type_ == 'table')
        )
        if scaffold_children:
            problems.append(
                "unexpected child objects on a3_activation_state: "
                + ', '.join(f'{n}/{t}' for n, t in scaffold_children)
            )

        table_sql = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='a3_activation_state'"
        ).scalar_one_or_none()
        if table_sql is not None:
            problems.extend(
                f"table structure deviation: {problem}"
                for problem in _dormant_scaffold_table_problems(connection, str(table_sql))
            )
        else:
            problems.append("a3_activation_state missing")

        # --- exact seeded singleton -----------------------------------------
        row = []
        if table_sql is not None and not problems:
            row = connection.exec_driver_sql(
                "SELECT singleton, state, grant_id, grant_sha256, revocation_epoch, "
                "reviewed_commit, reviewed_tree, deployment_id, created_at, updated_at "
                "FROM a3_activation_state"
            ).fetchall()
            if (len(row) != 1 or tuple(row[0]) != (
                    1, 'DISABLED', None, None, 0, None, None, None,
                    '1970-01-01T00:00:00Z', '1970-01-01T00:00:00Z')):
                problems.append(
                    "activation scaffold row is not the untampered seeded DISABLED row")

        # --- exact trigger inventory -----------------------------------------
        # The same single reviewed inventory the trigger verifier uses: no
        # subtraction, no per-verifier expectation, no allowlist.
        from .schema_triggers import observed_triggers, trigger_inventory_problems

        if stage is not None:
            from .integration_stage_verification import stage_problems

            problems = stage_problems(
                connection,
                head_trigger_problems=trigger_inventory_problems(
                    observed_triggers(connection)
                ),
            )
        else:
            problems.extend(trigger_inventory_problems(observed_triggers(connection)))

        if problems:
            details = '; '.join(problems)
            raise RuntimeError(
                "Database A1 dormant-scaffold verification failed "
                f"({details}). Restore a verified backup or repair the schema "
                "with an explicit, operator-reviewed migration; startup never "
                "changes the schema and nothing is activated."
            )


    def dispose(self) -> None:
        self.engine.dispose()
