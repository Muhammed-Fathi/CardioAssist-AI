"""D5-D §5 — the Patient Display B scope: grant procedure + exact-bound capability.

Why this module exists
----------------------
D5-C and D5-D each carried a *provisional* patient projection
(``patient_b_candidate.py``, then ``patient_b_projection.py``). Both emitted a
hand-assembled document from a schema IBEE never ratified
(``..._patient_b_proposed/v1``) and neither could ever be reached from a served
route. Central's §3 ruling retired them: the authoritative renderer is IBEE-R2's
``term1_explanations.patient_b.build_patient_b_presentation`` against
``cardioassist.term1.explanation_patient_b/v2``.

That retired the *rendering*, not the *authorization*. IBEE-R2 deliberately ships no
capability: its ``PatientBAuthorization`` protocol says Arena 2 owns issuance, expiry,
assignment/consent checks and the operational decision. This module is that owner.

Two things live here
--------------------
1. **The operator grant procedure** (:func:`grant_readiness`, :func:`apply_grant`,
   :func:`revoke_grant`). Unchanged in behaviour from D5-D: one prepared-stage
   table, one operator-written row, cross-bound to the activation on every pin, plus
   the running revision. It is *relocated*, not redesigned.

2. **The capability** (:func:`issue_patient_b_capability`), which mints the
   exact-binding assertion IBEE-R2 calls. It cannot be constructed by a caller and
   cannot be obtained from a request.

Default is denial, everywhere
-----------------------------
On every ordinary database ``a3_patient_b_grant`` does not exist, so
:func:`issue_patient_b_capability` returns ``None``, ``build_patient_b_presentation``
is never called, and the served patient read is the IBEE status-only presentation.
A user request cannot enable B: the route has no parameter that reaches this module.

What this module does NOT do
----------------------------
It writes no medical text, computes no attribution, ranks nothing and assembles no
patient document. Rendering is IBEE-R2's exclusively.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Final

#: The prepared-stage table the operator procedure writes. Applied by the candidate
#: delta, never by a request path.
SCOPE_TABLE: Final[str] = "a3_patient_b_grant"

#: The one authorization scope this mechanism can express.
SCOPE_ID: Final[str] = "EXC-TERM1-PATIENT-B-DISPLAY-V1"

READY: Final[str] = "READY"
TABLE_ABSENT: Final[str] = "TABLE_ABSENT"
ACTIVATION_NOT_PINNED: Final[str] = "ACTIVATION_NOT_PINNED"
ALREADY_GRANTED: Final[str] = "ALREADY_GRANTED"
REVISION_UNAVAILABLE: Final[str] = "REVISION_UNAVAILABLE"

#: The refusal IBEE-R2 turns into ``patient_display_b_not_authorized``.
REFUSED: Final[str] = "patient_b_scope_not_bound"


class PatientBGrantRefused(Exception):
    """Fail-closed refusal with a stable code (operator procedure)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class PatientBScopeRefused(Exception):
    """Fail-closed refusal with a stable code (served read boundary)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise PatientBGrantRefused(code)


# --------------------------------------------------------------------------- #
# 1. The operator grant procedure
# --------------------------------------------------------------------------- #


def grant_readiness(session: Any) -> str:
    """Read-only: is this database in a state where a grant could be written?"""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    from backend.app.term1 import actual_integration

    if not sa_inspect(session.get_bind()).has_table(SCOPE_TABLE):
        return TABLE_ABSENT
    if actual_integration._activation_pinned_row(session) is None:
        return ACTIVATION_NOT_PINNED
    existing = session.execute(
        text(f"SELECT state FROM {SCOPE_TABLE} WHERE singleton = 1")
    ).first()
    if existing is not None and existing[0] == "GRANTED":
        return ALREADY_GRANTED
    return READY


def apply_grant(
    session: Any, *, clock: Any, audit_path: Path | None = None
) -> dict[str, Any]:
    """Write the Patient Display B grant for THIS checkout.

    Must run inside the caller's write transaction. Refuses unless the table
    exists, the activation is fully pinned, and the reviewed revision named by the
    grant is the revision actually checked out.
    """
    from sqlalchemy import text

    from backend.app.term1 import actual_integration, running_revision

    status = grant_readiness(session)
    _require(status == READY, status)
    activation = actual_integration._activation_pinned_row(session)
    _require(activation is not None, ACTIVATION_NOT_PINNED)
    identity = running_revision.resolve_running_identity()
    _require(identity is not None, REVISION_UNAVAILABLE)
    commit, tree = identity
    _require(
        commit == activation.reviewed_commit and tree == activation.reviewed_tree,
        REVISION_UNAVAILABLE,
    )

    now = clock.now_iso()
    session.execute(
        text(
            f"INSERT INTO {SCOPE_TABLE} (singleton, scope_id, state, grant_id, "
            "grant_sha256, reviewed_commit, reviewed_tree, deployment_id, "
            "revocation_epoch, created_at, revoked_at) VALUES (1, :scope_id, "
            "'GRANTED', :grant_id, :grant_sha256, :commit, :tree, :deployment, "
            ":epoch, :created_at, NULL)"
        ),
        {
            "scope_id": SCOPE_ID,
            "grant_id": activation.grant_id,
            "grant_sha256": activation.grant_sha256,
            "commit": commit,
            "tree": tree,
            "deployment": activation.deployment_id,
            "epoch": activation.revocation_epoch,
            "created_at": now,
        },
    )
    record = {
        "action": "patient_b_granted",
        "scope_id": SCOPE_ID,
        "reviewed_commit": commit,
        "reviewed_tree": tree,
        "deployment_id": activation.deployment_id,
        "grant_sha256": activation.grant_sha256,
        "revocation_epoch": activation.revocation_epoch,
        "created_at": now,
    }
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def revoke_grant(
    session: Any, *, clock: Any, audit_path: Path | None = None
) -> dict[str, Any]:
    """Revoke Patient Display B. Effective at the next read; no restart needed."""
    from sqlalchemy import text

    _require(
        session.execute(text(f"SELECT COUNT(*) FROM {SCOPE_TABLE}")).scalar_one() != 0,
        "no_grant_to_revoke",
    )
    now = clock.now_iso()
    session.execute(
        text(
            f"UPDATE {SCOPE_TABLE} SET state='REVOKED', revoked_at=:now "
            "WHERE singleton = 1"
        ),
        {"now": now},
    )
    record = {"action": "patient_b_revoked", "scope_id": SCOPE_ID, "revoked_at": now}
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def _append_audit(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


# --------------------------------------------------------------------------- #
# 2. The exact-bound capability
# --------------------------------------------------------------------------- #


class _Seal:
    """The capability's private constructor token."""

    __slots__ = ()


_SEAL: Final = _Seal()


class PatientBScopeCapability:
    """The exact-binding assertion IBEE-R2 calls, for ONE assessment binding.

    Satisfies IBEE-R2's :class:`term1_explanations.patient_b.PatientBAuthorization`
    protocol structurally: ``@runtime_checkable`` only needs
    ``assert_patient_b_scope``, and the method is void-returning and refuses by
    raising, exactly as R2 documents.

    Three properties make it a capability rather than a claim:

    * **Unforgeable.** Construction requires the module-private seal; there is no
      ``from_dict``, no deserializer and no public factory.
    * **Bound, not blanket.** Stock issuance records the exact
      ``(assessment_id, snapshot_id, result_id)`` triple it was issued for, and the
      assertion refuses any other triple. A capability for patient A's assessment
      cannot be replayed for patient B's — even inside the same process.
    * **Not request-reachable.** The only mint is
      :func:`issue_patient_b_capability`, which reads durable grant rows; it takes
      no request object, no role and no boolean.
    """

    __slots__ = ("_binding", "_seal", "scope_id")

    def __init__(self, seal: object, *, scope_id: str, binding: tuple[str, str, str]) -> None:
        if seal is not _SEAL:
            raise TypeError("PatientBScopeCapability cannot be constructed directly")
        self._seal = seal
        self.scope_id = scope_id
        self._binding = binding

    def assert_patient_b_scope(
        self, *, assessment_id: str, snapshot_id: str, result_id: str
    ) -> None:
        """Return ``None`` for the bound triple; raise for anything else."""
        if (assessment_id, snapshot_id, result_id) != self._binding:
            raise PatientBScopeRefused(REFUSED)

    def __repr__(self) -> str:
        return f"PatientBScopeCapability(scope_id={self.scope_id!r})"


def _grant_row_is_live(session: Any) -> tuple[bool, Any]:
    """Is there a live, fully cross-bound, revision-bound GRANTED row?

    Every link is checked. A non-null ``grant_id`` alone is never sufficient:
    the row must agree with the activation on all five pins, be unrevoked, at the
    authorized epoch, name this scope, and the running checkout must BE the revision
    the grant names.
    """
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    from backend.app.term1 import actual_integration, running_revision

    if not sa_inspect(session.get_bind()).has_table(SCOPE_TABLE):
        return False, None
    row = session.execute(
        text(
            "SELECT scope_id, state, grant_id, grant_sha256, reviewed_commit, "
            "reviewed_tree, deployment_id, revocation_epoch, revoked_at "
            f"FROM {SCOPE_TABLE} WHERE singleton = 1"
        )
    ).first()
    if row is None:
        return False, None
    scope_id, state, grant_id, grant_sha, commit, tree, deployment, epoch, revoked = row
    if state != "GRANTED" or revoked is not None or scope_id != SCOPE_ID:
        return False, None
    activation = actual_integration._activation_pinned_row(session)
    if activation is None:
        return False, None
    if (
        grant_id != activation.grant_id
        or grant_sha != activation.grant_sha256
        or commit != activation.reviewed_commit
        or tree != activation.reviewed_tree
        or deployment != activation.deployment_id
        or epoch != activation.revocation_epoch
    ):
        return False, None
    if running_revision.running_revision_status(session) != running_revision.REVISION_BOUND:
        return False, None
    return True, row


def issue_patient_b_capability(
    session: Any, *, assessment_id: str, snapshot_id: str, result_id: str
) -> PatientBScopeCapability | None:
    """Mint the capability for THIS exact binding, or ``None``.

    Call this only from inside the trusted backend read boundary, after the caller
    has already authenticated the owning patient and re-sampled live
    assignment/consent. It answers the narrower question: *has an operator granted
    Patient Display B on this deployment for this exact result?*

    Returns ``None`` on every ordinary database, which is why the served patient read
    is status-only by default.
    """
    live, _row = _grant_row_is_live(session)
    if not live:
        return None
    return PatientBScopeCapability(
        _SEAL,
        scope_id=SCOPE_ID,
        binding=(str(assessment_id), str(snapshot_id), str(result_id)),
    )


def binding_fingerprint(assessment_id: str, snapshot_id: str, result_id: str) -> str:
    """The audit fingerprint of a binding, for logging an issuance decision.

    Never contains medical content, and is not an authorization token.
    """
    return hashlib.sha256(
        json.dumps(
            {
                "assessment_id": str(assessment_id),
                "snapshot_id": str(snapshot_id),
                "result_id": str(result_id),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


__all__ = [
    "ACTIVATION_NOT_PINNED",
    "ALREADY_GRANTED",
    "READY",
    "REFUSED",
    "REVISION_UNAVAILABLE",
    "SCOPE_ID",
    "SCOPE_TABLE",
    "TABLE_ABSENT",
    "PatientBGrantRefused",
    "PatientBScopeCapability",
    "PatientBScopeRefused",
    "apply_grant",
    "binding_fingerprint",
    "grant_readiness",
    "issue_patient_b_capability",
    "revoke_grant",
]
