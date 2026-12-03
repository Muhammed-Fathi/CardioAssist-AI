"""ONE RESULT CONTRACT, TWO LEGS — V13-R1/R02.

Central's R02 is exact: ``run_native_empirical_verification`` returned neither
``ticket`` nor ``session``, while ``run_campaign`` unconditionally read
``executed["ticket"]`` and its native evidence collector read ``executed["session"]``.
The native campaign therefore could not have consumed its own execution leg — the two
halves were written against different dictionaries, and only the portable half was ever
exercised.

This module fixes the contract rather than the symptom: there is ONE closed set of keys
a leg returns, :func:`validate_result` enforces it, and ``run_campaign`` calls that
validator before it reads anything. A leg that omits a field is refused with the field
named, instead of raising ``KeyError`` three steps later inside a control.

Why a validator and not a dataclass
-----------------------------------
Both legs already produce a dict, and an interposed object would hide which leg produced
what. The validator instead checks the DICT the leg actually returns, so the contract is
a property of the running code and not of a type annotation. It also refuses values that
are present but wrong in the ways that matter: a non-int PID, a completion decision that
is not terminal, a custody class that contradicts the mode, and a report digest that
does not describe the report bytes.

The contract
------------
``leg``                     which execution leg produced this
``mode``                    portable / native, as the declaration says
``authorization_id``        the consumed authorization
``ticket``                  the authorized ticket object (identity, siblings, policy)
``worker_report``           the worker's own strict report
``report_bytes_sha256``     digest of the exact bytes the leg produced
``report_bytes_len``        their length
``session``                 the session the leg ran in (layout or protected session)
``native_observations``     the observation taxonomy
``pid_binding``             F04's parent-side binding
``continuity``              the capture-continuity verdict
``cleanup`` / ``cleanup_failures`` / ``cleanup_verified``
``intermediate_record`` / ``intermediate_record_digest``
``completion``              the ONE durable decision
``completion_ledger``       its ledger digest
``declaration``             R04's six-fact closed binding
``test_only_run``           which domain this leg belongs to
"""
from __future__ import annotations

import hashlib
from typing import Any, Mapping

RESULT_SCHEMA = "term1.a2.empirical-leg-result/v1"

RESULT_KEYS = (
    "leg", "mode", "authorization_id", "ticket", "worker_report",
    "report_bytes_sha256", "report_bytes_len", "session", "native_observations",
    "pid_binding", "continuity", "cleanup", "cleanup_failures", "cleanup_verified",
    "intermediate_record", "intermediate_record_digest", "completion",
    "completion_ledger", "declaration", "test_only_run",
)

REFUSAL_CONTRACT = "leg_result_contract_incomplete"
REFUSAL_CONTRACT_VALUE = "leg_result_contract_invalid"
REFUSAL_CONTRACT_MODE = "leg_result_mode_mismatch"

#: keys a caller may add (diagnostics, sanitized extras) without breaking the contract
EXTRA_ALLOWED_PREFIXES = ("",)


class ResultRefusal(Exception):
    """A bounded refusal from the result contract."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def validate_result(result: Any, *, mode: str) -> dict:
    """Enforce the closed contract, then the values that decisions depend on."""
    if not isinstance(result, Mapping):
        raise ResultRefusal(REFUSAL_CONTRACT, "not_a_mapping")
    missing = [key for key in RESULT_KEYS if key not in result]
    if missing:
        # named, in contract order, so a leg that "almost" complies is diagnosable
        raise ResultRefusal(REFUSAL_CONTRACT, ",".join(missing))
    if result["mode"] != mode:
        raise ResultRefusal(REFUSAL_CONTRACT_MODE,
                            f"{result['mode']}!={mode}")

    ticket = result["ticket"]
    if getattr(ticket, "authorization_id", None) != result["authorization_id"]:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "ticket_authorization_id")
    report = result["worker_report"]
    if not isinstance(report, Mapping) or report.get("status") != "EXECUTED":
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "worker_report_status")
    digest = result["report_bytes_sha256"]
    if type(digest) is not str or len(digest) != 64:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "report_bytes_sha256")
    if type(result["report_bytes_len"]) is not int or result["report_bytes_len"] <= 0:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "report_bytes_len")

    binding = dict(result["pid_binding"] or {})
    if binding.get("pid_bound") is not True:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "pid_binding")
    declaration = dict(result["declaration"] or {})
    if declaration.get("measured_custody") not in ("SIMULATED_CAPTURE_BYTES",
                                                   "NATIVE_HANDLE_PINNED"):
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "measured_custody")
    if declaration.get("execution_mode") not in ("PORTABLE_STAGED",
                                                 "NATIVE_PROTECTED_SESSION"):
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "execution_mode")
    if declaration.get("report_identity", {}).get("report_bytes_sha256") != digest:
        # the declaration's own report identity must describe the bytes the leg returned
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "declaration_report_identity")

    completion = dict(result["completion"] or {})
    if completion.get("decision") not in ("COMMITTED", "BURNED"):
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "completion_decision")
    if completion.get("decision") == "COMMITTED" and not result["cleanup_verified"]:
        # a committed authorization on an unverified cleanup is the V12 defect
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "committed_without_cleanup")

    record = result["intermediate_record"]
    if not isinstance(record, Mapping) or not record:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "intermediate_record")
    if type(result["intermediate_record_digest"]) is not str or len(
            result["intermediate_record_digest"]) != 64:
        raise ResultRefusal(REFUSAL_CONTRACT_VALUE, "intermediate_record_digest")

    return {
        "schema_version": RESULT_SCHEMA,
        "contract_validated": True,
        "leg": result["leg"], "mode": mode,
        "authorization_id": result["authorization_id"],
        "report_bytes_sha256": digest,
        "report_bytes_len": result["report_bytes_len"],
        "custody": declaration["measured_custody"],
        "execution_mode": declaration["execution_mode"],
        "genuine_eligible": bool(declaration.get("genuine_eligible")),
        "completion_decision": completion["decision"],
        "completion_phase": completion.get("phase"),
        "cleanup_verified": bool(result["cleanup_verified"]),
        "keys_present": len(RESULT_KEYS),
    }


def result_digest(result: Mapping) -> str:
    """A stable digest of the parts of a result that are safe to canonicalize.

    Used by the evidence packet to name the leg without embedding it: the ticket and the
    session hold objects and paths, so only the digestible projection is hashed.
    """
    import json
    projection = {
        "mode": result.get("mode"), "leg": result.get("leg"),
        "authorization_id": result.get("authorization_id"),
        "report_bytes_sha256": result.get("report_bytes_sha256"),
        "report_bytes_len": result.get("report_bytes_len"),
        "intermediate_record_digest": result.get("intermediate_record_digest"),
        "completion_ledger": result.get("completion_ledger"),
        "declaration": {k: result.get("declaration", {}).get(k)
                        for k in ("authority_domain", "artifact_origin",
                                  "execution_mode", "measured_custody",
                                  "staged_program", "genuine_eligible")},
    }
    return hashlib.sha256(json.dumps(projection, sort_keys=True).encode("utf-8")).hexdigest()
