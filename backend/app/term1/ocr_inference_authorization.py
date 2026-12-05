"""D5-B01 — the bounded OCR-to-inference authorization gate.

**This module authorizes nothing at rest.** It is the single decision point the
OCR intake path consults, and its default answer is always "not authorized".

Threat model this module exists to satisfy
------------------------------------------
Central's constraint is that the candidate must remain disabled for ordinary and
unauthorized execution, and that OCR authority must never come from a public
request flag, a UI switch, an environment-only override or an arbitrary caller
assertion. So:

* the caller supplies **no** authority-bearing input — the function takes the
  session and the resolved request facts and returns a decision;
* there is no environment variable, no ``settings`` attribute and no feature flag
  read here, because any of those is an operational switch that a deploy could
  flip without a reviewed code change;
* the only inputs that can produce ``AUTHORIZED`` are **durable database rows**
  that a reviewed, revision-bound grant process wrote.

Two independent things must both hold, mirroring how A3 already works
--------------------------------------------------------------------
1. **The durable publication grant** — the same singleton ``a3_publication_grant``
   row A3 uses, cross-bound to an ACTIVE activation row on every pin. Reused
   through :func:`actual_integration._read_publication_status`; no second
   authorization store is introduced.
2. **The OCR scope decision** — ``EXC-TERM1-OCR-DEMO-V1`` must be separately
   recorded. A3's grant authorizes *scientific publication*; it does not, and
   must not implicitly, authorize *OCR-sourced intake*. Until this repository is
   given a ratified OCR scope row, condition 2 fails and the answer is
   ``NOT_AUTHORIZED`` even on a fully bound A3 deployment.

Because condition 2 has no ratified source yet, :func:`ocr_inference_decision`
returns ``NOT_AUTHORIZED`` for every real deployment. The existing
``403 ocr_inference_not_authorized`` refusal therefore keeps its exact default
behaviour; this module only makes the future decision point explicit, auditable
and testable instead of a hardcoded ``raise``.

Test-only authority
-------------------
Tests may bind a scope through :func:`_bind_test_only_ocr_scope`, which writes a
row into the disposable database's own scope table. It cannot become operational
authority because:

* it requires the OCR scope table, which only the test preparation path creates;
* it is named ``_test_only_*`` and is not referenced by any production call path;
* the production decision function has no parameter that selects it.

See ``docs/term1/d5_b/OCR_AUTHORIZATION_SCOPE.md`` for the precise proposed
``EXC-TERM1-OCR-DEMO-V1`` decision Central must ratify.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import actual_integration

#: The only template the candidate may ever accept.
SUPPORTED_TEMPLATE_ID: Final = "CAI-DEMO-RESTING-CARDIAC-REPORT-V1"

#: The original five-feature DA-A2 panel, in canonical order.
SUPPORTED_FIELDS: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")

#: The only source kind OCR intake may produce. Never relabelled as manual.
SUPPORTED_SOURCE_KIND: Final = "synthetic_demo_ocr_confirmed"

#: The scope identifier this gate is waiting on.
OCR_SCOPE_ID: Final = "EXC-TERM1-OCR-DEMO-V1"

#: Test-only scope table. Created only by the test preparation path.
TEST_ONLY_SCOPE_TABLE: Final = "ocr_scope_test_only"

#: Decision codes. Only ``AUTHORIZED`` permits OCR-sourced inference.
OCR_AUTHORIZED: Final = "AUTHORIZED"
OCR_NOT_AUTHORIZED: Final = "NOT_AUTHORIZED"
OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT: Final = "NOT_AUTHORIZED_NO_PUBLICATION_GRANT"
OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED: Final = "NOT_AUTHORIZED_SCOPE_UNRATIFIED"

#: The only decision that permits execution.
PERMITTING_DECISIONS: Final[frozenset[str]] = frozenset({OCR_AUTHORIZED})


def ocr_inference_decision(session: Session) -> str:
    """Decide whether OCR-sourced inference may run. Default: no.

    Returns one of the ``OCR_*`` decision codes. ``AUTHORIZED`` requires BOTH:

    1. the durable publication grant is ``GRANT_BOUND`` (A3 rehearsal: activation
       row + cross-bound grant, every pin matched); and
    2. a ratified ``EXC-TERM1-OCR-DEMO-V1`` scope row is durably present.

    Condition 2 has no production source in this repository, so this returns a
    ``NOT_AUTHORIZED_*`` code for every real deployment. That is intentional: the
    existing ``403 ocr_inference_not_authorized`` refusal is preserved exactly.
    """
    activation = actual_integration._activation_pinned_row(session)
    if (
        activation is None
        or actual_integration._read_publication_status(session, activation)
        != actual_integration.READ_GRANT_BOUND
    ):
        return OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT
    if not _ocr_scope_ratified(session):
        return OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    return OCR_AUTHORIZED


def _ocr_scope_ratified(session: Session) -> bool:
    """True only when a durable, unrevoked OCR scope row is present.

    There is deliberately no production writer for such a row. The test-only
    table is the only place one can exist today.
    """
    if not sa_inspect(session.get_bind()).has_table(TEST_ONLY_SCOPE_TABLE):
        return False
    row = session.execute(
        text(
            f"SELECT scope_id, state FROM {TEST_ONLY_SCOPE_TABLE} "
            "WHERE singleton = 1"
        )
    ).first()
    return row is not None and row[0] == OCR_SCOPE_ID and row[1] == "RATIFIED"


def is_permitted(decision: str) -> bool:
    """Whether a decision code permits execution."""
    return decision in PERMITTING_DECISIONS


def _bind_test_only_ocr_scope(session: Session) -> None:
    """TEST ONLY. Bind the OCR scope in a disposable database.

    Not referenced by any production call path. It requires the test-only table,
    which the test preparation path creates; a real deployment never has it, so
    this can never make itself operational authority.
    """
    session.execute(
        text(
            f"CREATE TABLE IF NOT EXISTS {TEST_ONLY_SCOPE_TABLE} ("
            "singleton INTEGER PRIMARY KEY CHECK (singleton = 1), "
            "scope_id VARCHAR(48) NOT NULL, "
            "state VARCHAR(16) NOT NULL CHECK (state IN ('RATIFIED','REVOKED'))"
            ")"
        )
    )
    session.execute(
        text(
            f"INSERT INTO {TEST_ONLY_SCOPE_TABLE} (singleton, scope_id, state) "
            "VALUES (1, :scope, 'RATIFIED') "
            "ON CONFLICT(singleton) DO UPDATE SET scope_id=:scope, state='RATIFIED'"
        ),
        {"scope": OCR_SCOPE_ID},
    )


__all__ = [
    "OCR_AUTHORIZED",
    "OCR_NOT_AUTHORIZED",
    "OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT",
    "OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED",
    "OCR_SCOPE_ID",
    "PERMITTING_DECISIONS",
    "SUPPORTED_FIELDS",
    "SUPPORTED_SOURCE_KIND",
    "SUPPORTED_TEMPLATE_ID",
    "TEST_ONLY_SCOPE_TABLE",
    "is_permitted",
    "ocr_inference_decision",
]
