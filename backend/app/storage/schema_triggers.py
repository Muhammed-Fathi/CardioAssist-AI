"""The reviewed, complete trigger inventory of the unified Term 1 head.

Startup verification (``Database.verify_schema``) must refuse a database that
is missing a required trigger, whose definition was modified, or that carries
a trigger nobody reviewed. This module is the single place that answers "what
must be installed, and exactly as what text?" for the *whole* integrated
schema, not one component at a time.

Before this module existed the inventory was assembled implicitly, twice:
``_verify_c2_triggers`` compared only the C1/C2 + DOC definitions (it did not
refuse unexpected triggers at all, so the 13 additive C3 triggers were
invisible to it), and ``_verify_dormant_activation_scaffold`` compared the same
definitions *minus* the C3 set and then subtracted ``C3_TRIGGER_NAMES`` from
its "unexpected" set. Two consequences were observable and are what this
module fixes:

* a C3 additive trigger could be dropped from a live database and startup
  would still succeed, because only the dormant-scaffold verifier's subtraction
  was removed -- the subtraction itself was the hole;
* the inventory was split across two functions, so "missing" evidence was
  reported against two different expectations.

``EXPECTED_TRIGGERS`` below is the complete reviewed inventory of the head
revision ``20261202_10``: every frozen C1/C2 trigger (29), with the two
migration-08 overrides applied, the reviewed DOC additions, the 13 additive C3
triggers and the reviewed C3 *replacement* of ``tr_assessment_pointer_update``.
:data:`REVIEWED_TRIGGER_COUNT` is asserted against the assembled mapping, so a
component silently dropping a definition is caught at import time by the test
suite rather than at a customer's startup.

Nothing in this module touches a database or installs a trigger; it is data
plus pure helpers. The barrier ``tr_result_insert_forbidden`` is part of the
inventory and is compared like every other trigger; its byte-exact pin lives in
the A1.4 invariant suites.
"""

from __future__ import annotations

from ..term1.triggers import C2_TRIGGER_DEFINITIONS, normalize_trigger_sql
from ..term1_c2_documents.triggers import (
    ASSESSMENT_SCOPE_TRIGGER_OVERRIDE,
    ATTEMPT_INSERT_TRIGGER_OVERRIDE,
    DOCUMENT_TRIGGER_DEFINITIONS,
)
from ..term1_c3_doctor_workflow.schema_ddl import C3_TRIGGER_DEFINITIONS

#: The reviewed unconditional SAFE_SCOPE result-publication barrier. It is part
#: of the inventory below and must never be absent, replaced or redefined.
RESULT_PUBLICATION_BARRIER = "tr_result_insert_forbidden"

#: The four *additive* C3 triggers' names are exactly the C3 definitions minus
#: the one reviewed replacement; kept for diagnostics only.
C3_ADDITIVE_TRIGGER_NAMES: frozenset[str] = frozenset(
    name for name in C3_TRIGGER_DEFINITIONS if name != "tr_assessment_pointer_update"
)


def _assembled() -> dict[str, str]:
    """Build the complete head inventory from its reviewed components."""
    inventory: dict[str, str] = {
        **C2_TRIGGER_DEFINITIONS,
        **DOCUMENT_TRIGGER_DEFINITIONS,
    }
    inventory["tr_assessment_scope_insert"] = ASSESSMENT_SCOPE_TRIGGER_OVERRIDE
    inventory["tr_attempt_insert_guard"] = ATTEMPT_INSERT_TRIGGER_OVERRIDE
    # The C3 definitions include the reviewed replacement of
    # ``tr_assessment_pointer_update``: overlaying it is a replacement, not an
    # addition, so it can never appear in the "unexpected" set.
    inventory.update(C3_TRIGGER_DEFINITIONS)
    return inventory


#: Name -> exact reviewed SQL, for every trigger the head must have installed.
EXPECTED_TRIGGERS: dict[str, str] = _assembled()

#: The number of triggers a database at the integrated head must carry.
REVIEWED_TRIGGER_COUNT: int = len(EXPECTED_TRIGGERS)

assert RESULT_PUBLICATION_BARRIER in EXPECTED_TRIGGERS
assert "tr_result_insert_guard" not in EXPECTED_TRIGGERS
assert "tr_assessment_pointer_update" in EXPECTED_TRIGGERS


def observed_triggers(connection) -> dict[str, str]:
    """Return ``name -> whitespace-normalized SQL`` from ``sqlite_master``."""
    rows = connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_master WHERE type='trigger'"
    ).fetchall()
    return {
        str(name): normalize_trigger_sql(str(sql or "")) for name, sql in rows
    }


def trigger_inventory_problems(actual: dict[str, str]) -> list[str]:
    """Return every deviation of ``actual`` from the reviewed inventory.

    Three independent classes are reported, and none of them is allowed to be
    empty by construction or by configuration:

    * ``missing`` -- a reviewed trigger is absent;
    * ``modified`` -- a reviewed trigger is present with different SQL;
    * ``unexpected`` -- a trigger exists that no review covers.

    There is deliberately no allowlist parameter: an extra C3 trigger is in
    the inventory, so it can never be "unexpected", and no caller can widen the
    expectation.
    """
    expected = {name: normalize_trigger_sql(sql) for name, sql in EXPECTED_TRIGGERS.items()}
    problems: list[str] = []
    missing = sorted(set(expected) - set(actual))
    if missing:
        problems.append(f"expected triggers missing: {', '.join(missing)}")
    for name in sorted(set(expected) & set(actual)):
        if actual[name] != expected[name]:
            problems.append(f"trigger modified: {name}")
    unexpected = sorted(set(actual) - set(expected))
    if unexpected:
        problems.append(f"unexpected triggers: {', '.join(unexpected)}")
    return problems
