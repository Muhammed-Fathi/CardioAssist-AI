"""Exact, read-only verification of the prepared A3 integration stage.

Entry point: :func:`detect_stage`, which either returns ``None`` (the database is
the accepted head or something else, and the original head verifier runs
unchanged) or :data:`PREPARED_A3_STAGE`, in which case the prepared stage is
verified exactly and the head verifier's barrier requirement is replaced by the
guard requirement — nothing else.

Every function here is read-only. Nothing is repaired, nothing is stamped,
nothing is enabled by configuration: the stage is a structural fact about the
database, verified against literal pins in
:mod:`backend.app.storage.integration_stage`.
"""

from __future__ import annotations

from typing import Any, Final

from .integration_stage import (
    ACTIVATION_TABLE,
    GRANT_TABLE,
    GRANT_TABLE_CHECKS,
    GRANT_TABLE_COLUMNS,
    GUARD_SQL,
    HEAD_BARRIER,
    STAGE_ACTIVATION_STATES,
    STAGE_GRANT_STATES,
    PREPARED_STAGE_TRIGGERS,
    STAGE_GUARD,
)

#: The stage identity returned to the caller (and reported at startup).
PREPARED_A3_STAGE: Final[str] = "PREPARED_A3_ACTUAL_INTEGRATION"


def _names(connection) -> tuple[set[str], set[str]]:
    rows = connection.exec_driver_sql(
        "SELECT name, type FROM sqlite_master"
    ).fetchall()
    tables = {str(n) for n, t in rows if str(t) == "table"}
    triggers = {str(n) for n, t in rows if str(t) == "trigger"}
    return tables, triggers


def _activation_objects(connection) -> list[tuple[str, str]]:
    rows = connection.exec_driver_sql(
        "SELECT name, type, COALESCE(tbl_name, '') FROM sqlite_master"
    ).fetchall()
    return sorted(
        (str(name), str(type_))
        for name, type_, tbl in rows
        if "a3_activation" in str(name) or "a3_activation" in str(tbl)
    )


def detect_stage(connection) -> str | None:
    """Return the prepared stage identity, or ``None`` for anything else.

    The detection is deliberately strict and narrow. The prepared stage exists
    exactly when the grant table is present AND the head barrier has been
    replaced. Any other combination — including a grant table alongside the
    head barrier, or a barrier replacement with no grant table — is NOT the
    prepared stage: detection returns ``None`` and the original head verifier
    reports it, with its original wording.
    """
    tables, triggers = _names(connection)
    if GRANT_TABLE not in tables:
        return None
    if HEAD_BARRIER in triggers:
        return None
    if STAGE_GUARD not in triggers:
        return None
    return PREPARED_A3_STAGE


def stage_problems(connection, *, head_trigger_problems: list[str]) -> list[str]:
    """Every deviation of the prepared stage from its literal pins.

    ``head_trigger_problems`` is what the reviewed trigger inventory said about
    this database. At the prepared stage exactly two of those complaints are
    expected — the barrier is gone and the guard is new — and they are consumed
    here. Every OTHER complaint (a reviewed trigger missing or modified, or any
    other unexpected trigger) is carried through unchanged and refuses.
    """
    problems: list[str] = []
    tables, triggers = _names(connection)

    # --- exactly one extra table ---------------------------------------------
    problems.extend(_grant_table_problems(connection))

    # --- the barrier is gone, the guard is exactly the reviewed guard --------
    if HEAD_BARRIER in triggers:
        problems.append(f"head barrier {HEAD_BARRIER} is still installed")
    guard_sql = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
        (STAGE_GUARD,),
    ).scalar_one_or_none()
    if guard_sql is None:
        problems.append(f"prepared guard {STAGE_GUARD} is missing")
    else:
        from ..term1.triggers import normalize_trigger_sql

        if normalize_trigger_sql(str(guard_sql)) != normalize_trigger_sql(GUARD_SQL):
            problems.append(f"prepared guard {STAGE_GUARD} is modified")

    # --- carry through every trigger complaint that is NOT the stage delta ---
    #
    # The stage's own delta is: the head barrier is gone (replaced by the guard)
    # and the delta's triggers are new. D5-D added three evidence guards, so the
    # tolerated set is enumerated from the reviewed stage inventory rather than
    # restated here — an unlisted trigger still refuses.
    expected_delta = {
        f"expected triggers missing: {HEAD_BARRIER}",
        f"unexpected triggers: {STAGE_GUARD}",
    } | {
        f"unexpected triggers: {name}" for name in PREPARED_STAGE_TRIGGERS
    }
    # The verifier reports the two classes as COMMA-JOINED lists, and the stage
    # legitimately accounts for some but not all members of a list. So a raw
    # joined line can never be compared against expected_delta directly: it must
    # be split first, and each fragment judged on its own. Dropping the fragments
    # of a line that is partly legitimate would be the opposite error, so any
    # unexpected fragment keeps the line.
    combined: set[str] = set()
    for problem in head_trigger_problems:
        fragments = _split_trigger_problem(problem)
        if not fragments:
            # Not a list-shaped line: judged whole, as before.
            if problem not in expected_delta:
                combined.add(problem)
            continue
        for fragment in fragments:
            if fragment and fragment not in expected_delta:
                combined.add(fragment)
    for problem in sorted(combined):
        problems.append(f"trigger inventory: {problem}")

    # --- the activation table keeps its reviewed structure -------------------
    problems.extend(_activation_stage_problems(connection))

    # --- the grant table carries at most one consistent row ------------------
    if GRANT_TABLE in tables:
        problems.extend(_grant_row_problems(connection))

    return problems


def _split_trigger_problem(problem: str) -> list[str]:
    """Split the inventory verifier's comma-joined lines into named items."""
    prefixes = (
        "expected triggers missing: ",
        "unexpected triggers: ",
        "trigger modified: ",
    )
    for prefix in prefixes:
        if problem.startswith(prefix):
            items = [item.strip() for item in problem[len(prefix):].split(",")]
            return [f"{prefix}{item}" for item in items if item]
    return [problem]


def _grant_table_problems(connection) -> list[str]:
    problems: list[str] = []
    columns = [
        tuple(row)
        for row in connection.exec_driver_sql(
            f"PRAGMA table_info({GRANT_TABLE})"
        ).fetchall()
    ]
    if columns != list(GRANT_TABLE_COLUMNS):
        problems.append(
            f"{GRANT_TABLE} column inventory is not the reviewed one "
            f"(found {[c[1] for c in columns]})"
        )
    # exact CHECK inventory by name (corroborated by the literal table SQL below)
    table_sql = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
        (GRANT_TABLE,),
    ).scalar_one_or_none()
    if table_sql is None:
        problems.append(f"{GRANT_TABLE} missing")
        return problems
    stored = str(table_sql)
    present = {
        name for name in GRANT_TABLE_CHECKS if f"CONSTRAINT {name}" in stored
    }
    if present != GRANT_TABLE_CHECKS:
        problems.append(
            f"{GRANT_TABLE} CHECK inventory is not the reviewed one "
            f"(missing {sorted(GRANT_TABLE_CHECKS - present)})"
        )
    # no unexpected child objects, indexes or foreign keys
    children = [
        (str(name), str(type_))
        for name, type_, tbl in connection.exec_driver_sql(
            "SELECT name, type, COALESCE(tbl_name,'') FROM sqlite_master"
        ).fetchall()
        if str(tbl) == GRANT_TABLE and str(name) != GRANT_TABLE
    ]
    if children:
        problems.append(f"unexpected child objects on {GRANT_TABLE}: {children}")
    indexes = connection.exec_driver_sql(
        f"PRAGMA index_list({GRANT_TABLE})"
    ).fetchall()
    non_pk = [row for row in indexes if not str(row[1]).startswith("sqlite_autoindex")]
    if non_pk:
        problems.append(f"unexpected indexes on {GRANT_TABLE}")
    foreign_keys = connection.exec_driver_sql(f"PRAGMA foreign_key_list({GRANT_TABLE})").fetchall()
    if foreign_keys:
        problems.append(f"unexpected foreign keys on {GRANT_TABLE}")
    return problems


def _activation_stage_problems(connection) -> list[str]:
    """The activation table structure and its one legitimate row shape."""
    problems: list[str] = []
    if _activation_objects(connection) != [(ACTIVATION_TABLE, "table")]:
        problems.append(
            "activation objects are not exactly "
            f"[{ACTIVATION_TABLE}/table]: {_activation_objects(connection)}"
        )
        return problems

    rows = connection.exec_driver_sql(
        "SELECT singleton, state, grant_id, grant_sha256, revocation_epoch, "
        "reviewed_commit, reviewed_tree, deployment_id FROM " + ACTIVATION_TABLE
    ).fetchall()
    if len(rows) != 1:
        problems.append(f"{ACTIVATION_TABLE} is not a singleton")
        return problems
    (
        singleton, state, grant_id, grant_sha256, epoch,
        commit, tree, deployment,
    ) = tuple(rows[0])
    if singleton != 1:
        problems.append(f"{ACTIVATION_TABLE} singleton key is not 1")
    if state not in STAGE_ACTIVATION_STATES:
        problems.append(f"activation state {state!r} is not a stage state")
        return problems
    if state == "DISABLED":
        if any(v is not None for v in (grant_id, grant_sha256, commit, tree, deployment)):
            problems.append("DISABLED activation row is not unpinned")
        if int(epoch) != 0:
            problems.append("DISABLED activation row has a non-zero epoch")
    else:  # ACTIVE
        if not all(
            isinstance(v, str) and v
            for v in (grant_id, grant_sha256, commit, tree, deployment)
        ):
            problems.append("ACTIVE activation row is not fully pinned")
        if int(epoch) < 1:
            problems.append("ACTIVE activation row has an epoch below 1")
    return problems


def _grant_row_problems(connection) -> list[str]:
    problems: list[str] = []
    rows = connection.exec_driver_sql(
        "SELECT singleton, state, grant_id, grant_sha256, deployment_id, "
        "reviewed_commit, reviewed_tree, epoch, revoked_at FROM " + GRANT_TABLE
    ).fetchall()
    if len(rows) > 1:
        problems.append(f"{GRANT_TABLE} carries more than one row")
        return problems
    if not rows:
        return problems  # empty means refuse-at-insert; a legitimate stage state
    (
        singleton, state, grant_id, grant_sha256, deployment, commit, tree,
        epoch, revoked_at,
    ) = tuple(rows[0])
    if singleton != 1:
        problems.append(f"{GRANT_TABLE} singleton key is not 1")
    if state not in STAGE_GRANT_STATES:
        problems.append(f"grant state {state!r} is not a stage state")
    consistency = (state == "GRANTED" and revoked_at is None) or (
        state == "REVOKED" and revoked_at is not None
    )
    if not consistency:
        problems.append("grant state and revoked_at disagree")
    if int(epoch) < 1:
        problems.append("grant epoch is below 1")
    # binding is checked exactly as the guard checks it
    activation = connection.exec_driver_sql(
        "SELECT grant_id, grant_sha256, deployment_id, reviewed_commit, "
        "reviewed_tree, revocation_epoch FROM " + ACTIVATION_TABLE
    ).fetchone()
    if activation is not None:
        bound = (
            tuple(activation)
            == (grant_id, grant_sha256, deployment, commit, tree, epoch)
        )
        if not bound:
            problems.append("grant is not bound to the activation row")
    return problems


def report(connection) -> dict[str, Any]:
    """A read-only summary for startup logging (no secrets, no row content)."""
    tables, triggers = _names(connection)
    return {
        "stage": detect_stage(connection),
        "grant_table": GRANT_TABLE in tables,
        "head_barrier": HEAD_BARRIER in triggers,
        "prepared_guard": STAGE_GUARD in triggers,
    }


__all__ = [
    "PREPARED_A3_STAGE",
    "detect_stage",
    "report",
    "stage_problems",
]
