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

D5-C: the scope is a durable, prepared-stage grant — never a test table
-----------------------------------------------------------------------
D5-B read the scope out of ``ocr_scope_test_only``, and the same production
module also shipped a writer able to create and ratify that table. Central
correctly refused that: a production authorization function must never grant
authority because a table named ``ocr_scope_test_only`` happens to exist, and the
module must not carry the means to create its own authority.

The scope is now a **prepared-stage** durable row, ``a3_ocr_scope_grant``, created
only by the unapplied candidate migration ``20261202_11`` exactly as
``a3_publication_grant`` is. Consequences:

* on every ordinary SAFE_SCOPE database the table does not exist, so the answer
  is ``SCOPE_UNRATIFIED`` and the served refusal is unchanged;
* no environment flag, public API or caller assertion creates or flips it;
* the module contains **no writer at all** — not even a test-only one. Test
  support lives in ``tests/backend/c3/ocr_scope_support.py`` and builds a
  disposable database in the *candidate* shape.

The row must cross-bind to the activation on the SAME pins the publication grant
uses (grant id/digest, reviewed commit/tree, deployment, epoch) AND carry the
exact bounded scope (template, five-feature panel, synthetic-only). See
``docs/term1/d5_c/OCR_SCOPE_GRANT.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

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

#: The prepared-stage durable scope grant table. Created ONLY by the out-of-graph
#: candidate migration ``20261202_11``; absent on every operative database.
SCOPE_GRANT_TABLE: Final = "a3_ocr_scope_grant"

#: The exact citation backing this scope. It must appear in the durable row, so a
#: grant made under some other citation cannot silently satisfy this gate.
OCR_EXCEPTION_CITATION: Final = "EXC-TERM1-OCR-DEMO-V1"

#: The only panel this scope may back (the original five-feature DA-A2 panel).
SUPPORTED_PANEL_ID: Final = "da_a2_resting_v1"
SUPPORTED_PANEL_VERSION: Final = "1.0.0"

#: Decision codes. Only ``AUTHORIZED`` permits OCR-sourced inference.
OCR_AUTHORIZED: Final = "AUTHORIZED"
OCR_NOT_AUTHORIZED: Final = "NOT_AUTHORIZED"
OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT: Final = "NOT_AUTHORIZED_NO_PUBLICATION_GRANT"
OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED: Final = "NOT_AUTHORIZED_SCOPE_UNRATIFIED"
OCR_NOT_AUTHORIZED_SCOPE_MISMATCH: Final = "NOT_AUTHORIZED_SCOPE_MISMATCH"

#: The only decision that permits execution.
PERMITTING_DECISIONS: Final[frozenset[str]] = frozenset({OCR_AUTHORIZED})


def ocr_inference_decision(
    session: Session,
    *,
    document_id: str | None = None,
    extraction_id: str | None = None,
    extraction_version: int | None = None,
) -> str:
    """Decide whether OCR-sourced inference may run. Default: no.

    Returns one of the ``OCR_*`` decision codes. ``AUTHORIZED`` requires ALL of:

    1. a durable, fully pinned ACTIVE activation row;
    2. a publication grant cross-bound to that activation (A3);
    3. a durable ``EXC-TERM1-OCR-DEMO-V1`` scope row cross-bound to the SAME
       activation pins and carrying the exact bounded scope; and
    4. when the request named a document/extraction, that the request agrees with
       the scope's declared template. Requirement 4 is a *narrowing* check only:
       it can turn a permitting decision into a refusal, never the reverse.

    The optional arguments are the request's declared OCR binding. They are not
    authority: nothing a caller supplies can make a non-permitting decision
    permitting, which is why the function still has no ``force``/``override``
    parameter and reads no environment or settings value.
    """
    activation = actual_integration._activation_pinned_row(session)
    if (
        activation is None
        or actual_integration._read_publication_status(session, activation)
        != actual_integration.READ_GRANT_BOUND
    ):
        return OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT
    scope = _durable_ocr_scope(session, activation)
    if scope is None:
        return OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    # Narrowing: the scope names one template; a request naming another is refused.
    if document_id is not None and not _scope_admits_request(
        scope, extraction_id=extraction_id, extraction_version=extraction_version
    ):
        return OCR_NOT_AUTHORIZED_SCOPE_MISMATCH
    return OCR_AUTHORIZED


def _durable_ocr_scope(
    session: Session, activation: actual_integration.A3ActivationState
) -> dict[str, Any] | None:
    """The scope row ONLY when it is durable and bound to this activation.

    Returns ``None`` when the table is absent (every operative database), when the
    row is absent or revoked, or when ANY pin disagrees with the activation. A new
    running revision that writes a new activation must therefore write a NEW scope
    grant: an old revision-bound grant cannot bind a new activation.
    """
    if not sa_inspect(session.get_bind()).has_table(SCOPE_GRANT_TABLE):
        return None
    row = session.execute(
        text(
            "SELECT scope_id, state, grant_id, grant_sha256, reviewed_commit, "
            "reviewed_tree, deployment_id, revocation_epoch, template_id, "
            f"panel_id, panel_version, source_kind FROM {SCOPE_GRANT_TABLE} "
            "WHERE singleton = 1"
        )
    ).first()
    if row is None:
        return None
    scope = {
        "scope_id": row[0],
        "state": row[1],
        "grant_id": row[2],
        "grant_sha256": row[3],
        "reviewed_commit": row[4],
        "reviewed_tree": row[5],
        "deployment_id": row[6],
        "revocation_epoch": row[7],
        "template_id": row[8],
        "panel_id": row[9],
        "panel_version": row[10],
        "source_kind": row[11],
    }
    if scope["state"] != "GRANTED" or scope["scope_id"] != OCR_EXCEPTION_CITATION:
        return None
    # Exact bounded scope: one template, one panel, synthetic-only.
    if (
        scope["template_id"] != SUPPORTED_TEMPLATE_ID
        or scope["panel_id"] != SUPPORTED_PANEL_ID
        or scope["panel_version"] != SUPPORTED_PANEL_VERSION
        or scope["source_kind"] != SUPPORTED_SOURCE_KIND
    ):
        return None
    # Cross-bind EVERY pin to the activation row, exactly as A3 does.
    if (
        scope["grant_id"] != activation.grant_id
        or scope["grant_sha256"] != activation.grant_sha256
        or scope["reviewed_commit"] != activation.reviewed_commit
        or scope["reviewed_tree"] != activation.reviewed_tree
        or scope["deployment_id"] != activation.deployment_id
        or scope["revocation_epoch"] != activation.revocation_epoch
    ):
        return None
    return scope


def _scope_admits_request(
    scope: Mapping[str, Any],
    *,
    extraction_id: str | None,
    extraction_version: int | None,
) -> bool:
    """Whether the request's declared OCR binding is inside the granted scope.

    Deliberately narrow: the scope names an approved template, and the request must
    name an extraction identity/version. ``None`` extraction identity means the
    caller declared no binding, which the intake path then resolves itself; it is
    not a mismatch.
    """
    if extraction_id is None:
        return True
    if not isinstance(extraction_version, int) or extraction_version < 1:
        return False
    return scope["template_id"] == SUPPORTED_TEMPLATE_ID


def is_permitted(decision: str) -> bool:
    """Whether a decision code permits execution."""
    return decision in PERMITTING_DECISIONS


__all__ = [
    "OCR_AUTHORIZED",
    "OCR_EXCEPTION_CITATION",
    "OCR_NOT_AUTHORIZED",
    "OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT",
    "OCR_NOT_AUTHORIZED_SCOPE_MISMATCH",
    "OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED",
    "OCR_SCOPE_ID",
    "PERMITTING_DECISIONS",
    "SCOPE_GRANT_TABLE",
    "SUPPORTED_FIELDS",
    "SUPPORTED_PANEL_ID",
    "SUPPORTED_PANEL_VERSION",
    "SUPPORTED_SOURCE_KIND",
    "SUPPORTED_TEMPLATE_ID",
    "is_permitted",
    "ocr_inference_decision",
]
