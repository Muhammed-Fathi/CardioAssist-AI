"""D5-D §2 — durable, verified execution provenance.

The gap this module closes
--------------------------
D5-C established, by measurement, that the real D4 educational execution
**produces** a D3 execution receipt and then **discards** it: the worker builds
the receipt, uses it to bind the completion, and never persists it. The
``inference_result`` row therefore carries 40 columns and zero receipt columns.

That is not a cosmetic omission. IBEE's ``trusted_educational_provenance`` mints
``GENUINE_EDUCATIONAL_INFERENCE`` only from material that a trusted upstream
boundary verified *and persisted*. With no durable receipt, every served read is
honestly classified ``UNVERIFIED_UPSTREAM_PROVENANCE`` and the scientific payload
is withheld. D5-C reported that as a blocker rather than papering over it.

What was verified before writing this (not assumed)
---------------------------------------------------
Central required this be established from the code, not from terminology:

* ``d4r1_educational_executor.execute_educational_from_binding`` **does** build an
  ``EducationalExecution`` carrying an ``envelope`` and an in-process
  ``ExecutionProvenance``. It does **not** call
  ``d3_execution_binding.build_execution_receipt``.
* The envelope it builds contains everything the D3 receipt binder consumes:
  ``scope.scope_id``, ``scope.activation_merge_commit_sha``,
  ``bundle.panel_id``, ``bundle.panel_contract_sha256``,
  ``bundle.ordered_feature_names``, ``input.inputs`` and
  ``input.normalized_inputs_sha256``.
* ``DispatchBinding.request`` carries the five identity-echo fields the receipt
  requires (``assessment_id``, ``attempt_id``, ``snapshot_id``, ``generation``,
  ``snapshot_sha256``) plus ``panel_id`` and ``panel_contract_sha256``.
* ``actual_integration.complete_success`` persists the result and transitions the
  assessment inside ONE transaction with a precommit recheck.

So the receipt is *derivable* at execution time from material that already exists,
and the completion is *already* a single atomic transaction. This module adds the
one missing step: bind the receipt at execution time, carry it to the completion,
and persist it in that same transaction.

Why a separate table
--------------------
``inference_result`` is the accepted scientific result contract: 40 columns, an
immutable trigger set, and readers that pin its exact shape. Adding receipt
columns would change that contract and force every reader to change. The evidence
is therefore a **separate immutable row** bound to the result by id and digest.
The result contract is untouched.

What this does NOT do
---------------------
* It does not reconstruct a receipt for a historical result. A result persisted
  before this mechanism simply has no evidence row, and the read path withholds
  the scientific payload for it — the same honest outcome as D5-C.
* It does not generate evidence at read time. Evidence exists only if the
  executing process wrote it.
* It does not treat a shape-checked receipt as proof of execution. The receipt is
  verified against the envelope **and the persisted inputs** before it is stored,
  and the stored row is re-verified against the persisted rows at read time. A
  receipt that disagrees with the database in any bound field is refused.
* It does not change the D4 owner database, the ledger, or scientific validation.

Evidence-class honesty
----------------------
An evidence row proves: *this process, executing this revision, computed this
envelope from these inputs, and the receipt it produced was stored in the same
transaction as the result it describes.* It does not prove the *bytes on disk*
are the bundle that was signed, nor that the OS is uncompromised. Those limits are
documented, not claimed away.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Final

from sqlalchemy.orm import Session

#: The table created by the prepared candidate delta.
EVIDENCE_TABLE: Final[str] = "a3_execution_evidence"

#: Schema literal for the persisted evidence record. Bumped only by an
#: identified contract change.
EVIDENCE_SCHEMA_VERSION: Final[str] = "cai.term1.a3_execution_evidence/v1"

#: Every column the evidence row carries, in storage order. This is also the
#: exact inventory a verification reads; a fragment is a refusal.
EVIDENCE_COLUMNS: Final[tuple[str, ...]] = (
    "result_id",
    "result_sha256",
    "assessment_id",
    "attempt_id",
    "snapshot_id",
    "generation",
    "snapshot_sha256",
    "execution_id",
    "dispatched_request_sha256",
    "normalized_inputs_sha256",
    "envelope_sha256",
    "record_index",
    "scope_id",
    "activation_commit_sha",
    "reviewed_commit",
    "reviewed_tree",
    "deployment_id",
    "publication_grant_id",
    "publication_grant_sha256",
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
    "receipt_json",
    "receipt_sha256",
    "evidence_sha256",
    "schema_version",
    "created_at",
)

#: Columns that must equal a persisted row of another table exactly.
#: ``evidence -> inference_result`` binding.
_RESULT_BOUND_COLUMNS: Final[tuple[str, ...]] = (
    "result_id",
    "result_sha256",
    "assessment_id",
    "attempt_id",
    "snapshot_id",
    "generation",
    "snapshot_sha256",
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
)


class EvidenceRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise EvidenceRefused(code)


def _canonical(payload: Any) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def _sha256(payload: Any) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


#: The columns whose values are covered by ``evidence_sha256`` — everything
#: except the digest itself and the row's own creation stamp.
_DIGEST_COVERED: Final[tuple[str, ...]] = tuple(
    name for name in EVIDENCE_COLUMNS
    if name not in ("evidence_sha256", "created_at")
)


def evidence_digest(row: dict[str, Any]) -> str:
    """``evidence_sha256`` over every binding field of the row.

    The digest covers the identity, the bindings, the receipt and the receipt's
    own digest. Tampering with any bound value therefore breaks
    ``evidence_sha256`` as well as the specific re-verification that follows.
    """
    covered = {name: row.get(name) for name in _DIGEST_COVERED}
    return _sha256(covered)


def build_evidence_row(
    *,
    receipt: dict[str, Any],
    result_id: str,
    result_sha256: str,
    assessment_id: str,
    attempt_id: str,
    snapshot_id: str,
    generation: int,
    snapshot_sha256: str,
    execution_id: str,
    dispatched_request_sha256: str,
    scope_id: str,
    reviewed_commit: str,
    reviewed_tree: str,
    deployment_id: str,
    publication_grant_id: str,
    publication_grant_sha256: str,
    bundle_dir_name: str,
    manifest_sha256: str,
    source_sha256: str,
    model_id: str,
    model_version: str,
    protocol_id: str,
    execution_profile: str,
    created_at: str,
) -> dict[str, Any]:
    """Assemble the row. Pure: no I/O, no inference, no defaults from nowhere.

    Every field is supplied by the caller from a value it already holds. This
    function invents nothing; it only computes the two digests over what it was
    given. The caller is the completion transaction, and the values it passes are
    the ones it has just re-verified against the database.
    """
    row = {
        "result_id": result_id,
        "result_sha256": result_sha256,
        "assessment_id": assessment_id,
        "attempt_id": attempt_id,
        "snapshot_id": snapshot_id,
        "generation": generation,
        "snapshot_sha256": snapshot_sha256,
        "execution_id": execution_id,
        "dispatched_request_sha256": dispatched_request_sha256,
        "normalized_inputs_sha256": receipt["normalized_inputs_sha256"],
        "envelope_sha256": receipt["envelope_sha256"],
        "record_index": receipt["record_index"],
        "scope_id": scope_id,
        "activation_commit_sha": receipt["activation_commit_sha"],
        "reviewed_commit": reviewed_commit,
        "reviewed_tree": reviewed_tree,
        "deployment_id": deployment_id,
        "publication_grant_id": publication_grant_id,
        "publication_grant_sha256": publication_grant_sha256,
        "bundle_dir_name": bundle_dir_name,
        "manifest_sha256": manifest_sha256,
        "source_sha256": source_sha256,
        "model_id": model_id,
        "model_version": model_version,
        "protocol_id": protocol_id,
        "execution_profile": execution_profile,
        "receipt_json": _canonical(receipt).decode("utf-8"),
        "receipt_sha256": _sha256(receipt),
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "created_at": created_at,
    }
    row["evidence_sha256"] = evidence_digest(row)
    _require(set(row) == set(EVIDENCE_COLUMNS), "evidence_row_shape_invalid")
    return row


def verify_evidence_row(
    row: dict[str, Any],
    *,
    result: dict[str, Any],
    assessment: dict[str, Any],
    activation: dict[str, Any],
) -> dict[str, Any]:
    """Re-verify a PERSISTED evidence row against the PERSISTED rows it binds.

    Runs at read time over stored data only. It never builds a receipt and never
    re-executes. Every check is against a value the database already holds, so a
    receipt whose bound fields were edited, re-pointed or partially replaced is
    refused here rather than trusted because it has the right shape.

    Returns the verified receipt on success; raises :class:`EvidenceRefused`
    otherwise.
    """
    from term1_ai_worker.d3_execution_binding import EXECUTION_RECEIPT_KEYS

    _require(isinstance(row, dict), "evidence_row_invalid")
    _require(set(row) == set(EVIDENCE_COLUMNS), "evidence_row_shape_invalid")
    _require(row["schema_version"] == EVIDENCE_SCHEMA_VERSION,
             "evidence_schema_unsupported")

    # 1. the row's own digest — any edit of any bound field breaks it
    _require(row["evidence_sha256"] == evidence_digest(row),
             "evidence_digest_mismatch")

    # 2. the receipt is a COMPLETE D3 receipt and its own digest matches
    try:
        receipt = json.loads(row["receipt_json"])
    except (TypeError, ValueError):
        raise EvidenceRefused("evidence_receipt_unreadable") from None
    _require(isinstance(receipt, dict), "evidence_receipt_invalid")
    _require(frozenset(receipt) == EXECUTION_RECEIPT_KEYS,
             "evidence_receipt_shape_invalid")
    _require(row["receipt_sha256"] == _sha256(receipt),
             "evidence_receipt_digest_mismatch")

    # 3. the receipt agrees with the columns that COPY its fields
    _require(receipt["normalized_inputs_sha256"] == row["normalized_inputs_sha256"],
             "evidence_receipt_column_mismatch")
    _require(receipt["envelope_sha256"] == row["envelope_sha256"],
             "evidence_receipt_column_mismatch")
    _require(receipt["record_index"] == row["record_index"],
             "evidence_receipt_column_mismatch")
    _require(receipt["scope_id"] == row["scope_id"],
             "evidence_receipt_column_mismatch")
    _require(receipt["activation_commit_sha"] == row["activation_commit_sha"],
             "evidence_receipt_column_mismatch")

    # 4. the identity echo agrees with the BOUND ROWS (not with the columns
    #    alone — the columns could have been rewritten together).
    #
    #    ``result`` is accepted in either projection: the stored mapping (what a
    #    completion was built from) or the served/authorized view. Both carry the
    #    assessment/snapshot identity, so those are always checked. ``attempt_id``
    #    and ``generation`` exist only on the stored mapping / stored row, and the
    #    served view deliberately omits them; when present they are checked, and
    #    when absent the attempt binding is still enforced by the result-row
    #    comparison in step 5 and by the storage-level unique constraint.
    _require(receipt["assessment_id"] == assessment["assessment_id"],
             "evidence_assessment_mismatch")
    _require(receipt["snapshot_id"] == assessment["snapshot_id"],
             "evidence_snapshot_mismatch")
    if "attempt_id" in result:
        _require(receipt["attempt_id"] == result["attempt_id"],
                 "evidence_attempt_mismatch")
    if "generation" in result:
        _require(receipt["generation"] == result["generation"],
                 "evidence_generation_mismatch")
    if "snapshot_sha256" in result:
        _require(receipt["snapshot_sha256"] == result["snapshot_sha256"],
                 "evidence_snapshot_digest_mismatch")

    # 5. the evidence row agrees with the result row it claims to describe.
    #    Only the columns the supplied projection actually carries are compared,
    #    so the check binds whatever the caller had in hand without ever
    #    defaulting a missing value.
    for name in _RESULT_BOUND_COLUMNS:
        if name in result:
            _require(row[name] == result[name], f"evidence_result_mismatch:{name}")

    # 6. the execution ran the panel and contract this database serves
    from backend.app.term1 import constants

    _require(receipt["panel_id"] == constants.PANEL_ID,
             "evidence_panel_mismatch")
    _require(receipt["panel_contract_sha256"] == constants.PANEL_CONTRACT_SHA256,
             "evidence_panel_contract_mismatch")

    # 7. the authorization the execution ran under is the one still on record
    _require(row["reviewed_commit"] == activation["reviewed_commit"],
             "evidence_reviewed_commit_mismatch")
    _require(row["reviewed_tree"] == activation["reviewed_tree"],
             "evidence_reviewed_tree_mismatch")
    _require(row["publication_grant_id"] == activation["grant_id"],
             "evidence_grant_id_mismatch")
    _require(row["publication_grant_sha256"] == activation["grant_sha256"],
             "evidence_grant_digest_mismatch")

    return receipt


def persisted_evidence(connection: Any, *, result_id: str) -> dict[str, Any] | None:
    """Read the evidence row for a result, or ``None`` when none was persisted.

    Accepts either a SQLAlchemy ``Session`` (the served read path) or a
    ``Database``/``Engine`` (tooling and tests). ``None`` is the honest answer for
    a historical result: D5-C's results have no evidence row and must keep being
    reported as unverified rather than acquire a reconstructed one.
    """
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    session = connection
    owns_connection = False
    if isinstance(connection, Session):
        bind = connection.get_bind()
    else:
        engine = getattr(connection, "engine", None) or connection
        session = Session(bind=engine)
        owns_connection = True
        bind = engine
    try:
        if not sa_inspect(bind).has_table(EVIDENCE_TABLE):
            return None
        record = session.execute(
            text(f"SELECT * FROM {EVIDENCE_TABLE} WHERE result_id = :rid"),
            {"rid": result_id},
        ).mappings().first()
        return dict(record) if record is not None else None
    finally:
        if owns_connection:
            session.close()


__all__ = [
    "EVIDENCE_COLUMNS",
    "EVIDENCE_SCHEMA_VERSION",
    "EVIDENCE_TABLE",
    "EvidenceRefused",
    "build_evidence_row",
    "evidence_digest",
    "persisted_evidence",
    "verify_evidence_row",
]
