"""OPR-01-R1 — the owner's operational interface, connected to production.

The OPR-01 interface was accepted as a *shape* and rejected as an *implementation*:
nine phases, each refusing correctly, none of them connected to the production
components they named. Central's R01–R10 findings are all of one kind — an advertised
phase that parsed a document and recorded a digest instead of calling the accepted
mechanism. This module is the correction.

The lifecycle, and what each phase actually *calls*
--------------------------------------------------
===== ==================  ============================================================
  1   ``readiness``       read-only inspection; creates nothing
  2   ``authority``       ``load_operational_authority`` + the INDEPENDENT trust anchor
  3   ``install``         ``install_operational_boundary`` (root path, no object)
  4   ``authorize``       ``authenticate_capture`` → ``validate_policy`` →
                          ``verify_registry_entry`` → ``authorize_empirical_execution``
  5   ``execute``         ``run_native_empirical_verification`` (the native session)
  6   ``review-prepare``  writes the reviewer's input with the CANONICAL record digest
  7   ``review``          ``review_completed_run`` + ``verify_review_record``
  8   ``issue``           ``issue_genuine_evidence`` with real state, ledger and ticket
  9   ``verify``          ``expected_facts`` + ``verify_issued_genuine_evidence``
===== ==================  ============================================================

R01 — process lifetime. Every phase runs in its own process and **re-establishes**
authority from the protected files before it does anything. The installed boundary is a
per-process object; the durable session file records *what happened*, never *what is
allowed*. Cross-process continuity is carried by mutually bound digests, and re-checked
against the live material on every invocation.

What this module deliberately does NOT claim
--------------------------------------------
* The in-process ledger seal is **not** protection against arbitrary code execution in
  that process. It prevents the ordinary fakes (assignment, a swapped loader); it does
  not defend against someone who can run code in the interpreter. The security boundary
  is the protected store plus the independently approved expectation, verified on every
  re-entry.
* ``NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`` and
  ``NOT_PROOF_AGAINST_CUSTODIAN_ACCOUNT_COMPROMISE`` apply unchanged: an attacker who
  holds the custodian account can rewrite both protected files, and a restored snapshot
  can resurrect a consumed authorization. This is anti-substitution, not
  anti-compromise.
* Crash atomicity is **not** claimed for the session file. It is written with
  write-then-rename, which is atomic on a local NTFS volume for a small file, and the
  file is a record, not a gate. The authoritative single-use gates are the durable
  consumption state and the completion ledger, both under exclusive locks, both written
  before this file is touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

# --------------------------------------------------------------------------- #
# Vocabulary
# --------------------------------------------------------------------------- #

#: The nine phases, in lifecycle order. A phase may only run after its predecessors.
PHASES = (
    "readiness",
    "authority",
    "install",
    "authorize",
    "execute",
    "review-prepare",
    "review",
    "review-accept",
    "issue",
    "verify",
)

#: R09: the session document is CLOSED and versioned. Bumped from v1 because the phase
#: records now carry binding digests; a v1 file is refused rather than reinterpreted.
SESSION_SCHEMA = "term1.a2.operational-session/v2"
#: R4/F04: the approved reference's filename. The approval is verified as protected
#: storage by this path when the caller does not supply one, so "the approval is
#: protected" is a fact about a file rather than about an argument.
TRUST_ANCHOR_FILENAME = "trust_anchor.json"

#: R4/F03: the INDEPENDENT REVIEW TRUST REFERENCE. It lives beside the authority, is
#: role PUBLIC material only, and is produced by the ONE authorized transfer route below.
REVIEW_TRUST_REFERENCE_FILENAME = "review_trust_reference.json"
REVIEW_TRUST_REFERENCE_SCHEMA = "term1.a2.review-trust-reference/v2"
#: A v1 reference does not name a reviewer SID; it is refused rather than upgraded.
REVIEW_TRUST_REFERENCE_SUPERSEDED = ("term1.a2.review-trust-reference/v1",)
REVIEW_TRUST_REFERENCE_FIELDS = ("schema_version", "record_digest",
                                 "anchor_commitment_sha256", "reviewer_id",
                                 "authorization_id", "established_at_utc", "transfer",
                                 # R5/F03: the digest alone bound nothing but itself. The
                                 # reference now also binds the EVIDENCE SET the reviewer
                                 # must be able to re-derive independently.
                                 "evidence_sha256", "artifact_identity",
                                 "deployment_id", "reference_status", "custody",
                                 "completion_decision",
                                 # R5/F03 §5: the evidence set also binds the OBSERVATION
                                 # provenance, so a package that reclassifies what was
                                 # observed cannot pass as the referenced run.
                                 "observation_classes", "sibling_sha256s",
                                 "marker_sha256",
                                 # R6/F01: the approved reviewer identity this reference
                                 # was established for, so it cannot be replayed by a
                                 # different principal.
                                 "reviewer_sid")
#: The only route by which the reference may be established. A reference that does not
#: name this route is refused, so a hand-copied or fabricated one is visible.
REVIEW_TRUST_TRANSFER = "OWNER_AUTHORIZED_OFFLINE_TRANSFER"

SESSION_FIELDS = ("schema_version", "session_id", "anchor_commitment_sha256",
                  "commit", "tree", "deployment_id", "state_dir", "phases")

#: R02: the independently approved expectation. This is the document that turns "the
#: store agrees with its commitment" into "the store is the authority Central approved".
#: It is written by hand, offline, by the owner, from the approval record — never
#: derived from the material being judged.
#: R6/F01: the approval moves to ``/v2`` because it now names the three APPROVED role
#: identities. It is the owner's independent statement, so the SIDs have to be in the
#: statement -- not inferred from a store the approval is supposed to judge. A v1
#: approval is REFUSED by name (no migration, no default): an approval that does not say
#: which principal performs each role cannot authorise a role-specific access decision.
TRUST_ANCHOR_SCHEMA = "term1.a2.operational-trust-anchor/v2"
SUPERSEDED_TRUST_ANCHOR_SCHEMAS = ("term1.a2.operational-trust-anchor/v1",)
TRUST_ANCHOR_FIELDS = (
    "schema_version",
    "expected_anchor_commitment_sha256",   # the approved commitment digest
    "commit", "tree",                      # the approved reviewed code identity
    "deployment_id",
    "artifact_identity",                   # the approved original-artifact identity
    "owner_id", "reviewer_id",
    "custodian_sid", "reviewer_sid", "issuer_sid",   # R6/F01 approved role identities
    "state_dir",                           # the approved durable state directory
    "artifact_root",                       # where the approved artifact may be read from
    "approved_at_utc",
    "approval_basis",                      # what document the approval came from
)

#: R05: the durable execution-result handoff. CLOSED field set, versioned, digest-bound.
RESULT_SCHEMA = "term1.a2.operational-result/v1"
RESULT_FIELDS = (
    "schema_version", "anchor_commitment_sha256", "authorization_id",
    "ticket", "ticket_sha256",
    "commit", "tree", "deployment_id",
    "report_bytes_sha256", "report_bytes_len",
    "worker_report_identity", "worker_report_sibling_sha256s",
    "native_observations", "observation_classes",
    "intermediate_record", "intermediate_record_digest",
    "execution_declaration",
    "completion", "completion_ledger_entry", "completion_ledger_entry_sha256",
    "terminal_state", "reservation", "reservation_proof_sha256",
    "cleanup", "cleanup_verified",
    "review_inputs",
    "test_only_run",
    # the operating-system substitutions this run was produced under, DISCLOSED inside
    # the artifact so a reader cannot mistake a labelled stand-in for a native session
    "operating_system_substitutions",
)

#: The ticket facts a later phase may rebuild. A ticket holds no secret: it is the
#: authenticated RESULT of the authorization gate, not the gate's material.
TICKET_FIELDS = ("lane", "artifact_origin", "artifact_identity", "marker_sha256",
                 "sibling_sha256s", "policy_digest", "authorization_id",
                 "high_water_seq", "runtime", "registry_id", "test_boundary",
                 "runtime_pinned", "custody")

#: The declaration-domain keys a downstream phase may read back. CLOSED, so a hand-edited
#: handoff cannot smuggle a field the declaration builder never produced.
def _declaration_fields() -> tuple[str, ...]:
    """F05: the consumer's declaration key set, from ``empirical_declaration.FIELDS``.

    The hand-list this replaces required ``staged_program_sha256`` and omitted
    ``report_bytes_len``, so ``_closed_declaration`` refused every declaration the
    production builder can emit. The authority for a closed document is the module that
    PARSES it; asking that module is the only way the two stay the same document.
    """
    from term1_ai_worker import empirical_declaration as declaration

    # ``FIELDS`` is the declaration's CORE block, not its closed key set: the parser
    # requires it together with ``schema_version``, ``staged_program_sha256``, the
    # report identity, the simulation block and the three derived judgement fields. The
    # closed set is the union the parser itself enforces, read from the parser.
    return tuple(sorted(set(declaration.FIELDS) | {
        "schema_version", "staged_program_sha256", "report_identity",
        "simulated_observations", "genuine_eligible", "genuine_disqualifiers",
        "independence_note"}))


DECLARATION_FIELDS = _declaration_fields()

#: R03: what ``authorize`` needs on disk. Every one of these is an INPUT to a production
#: validator; none of them is trusted for its presence.
AUTHORIZATION_DOCUMENT_FIELDS = ("schema_version", "policy", "registry", "authorization",
                                 "now_utc")

def _intermediate_record_keys() -> tuple[str, ...]:
    """F05: the consumer's key set, TAKEN FROM the producer that emits the record.

    OPR-01-R1 hand-listed fifteen names here and they were not the fifteen names
    ``empirical_runner._build_intermediate_record`` emits: ten real fields
    (``observations``, ``controls``, ``runtime_versions``, ``reference_status``,
    ``reference_evidence_sha256``, ``marker_provenance`` and the four standing
    ``UNPROVEN``/``NONE`` declarations) were missing, and four fields that no producer
    has ever emitted (``runtime``, ``cleanup``, ``native_observations``,
    ``test_only_run``) were required. The reviewer was therefore required to sign a
    document that could not exist -- the whole review leg was unreachable for a reason
    that had nothing to do with authority.

    A constant copied by hand out of another module is a second source of truth. This
    builds the set from the producer ONCE, at import, so the two cannot drift; the
    producer is called with empty stand-ins, which is enough because it declares every
    field unconditionally.
    """
    from types import SimpleNamespace

    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS, VERSION_KEYS

    route = SimpleNamespace(policy={"reference_status": "NOT_AVAILABLE",
                                    "reference_evidence_sha256": None})
    ticket = SimpleNamespace(authorization_id="", registry_id="", lane="",
                             artifact_origin="")
    report = {"identity": {key: "" for key in IDENTITY_KEYS}
                        | {"marker_sha256": "", "marker_sha256_authenticated": ""},
              "sibling_sha256s": {}, "runtime": {key: "" for key in VERSION_KEYS},
              "trace": {}, "science": {}, "controls": {}, "custody": ""}
    produced = dict(runner._build_intermediate_record(
        route=route, ticket=ticket, report=report, cleanup={}, now=""))
    # F05: the native orchestrator adds these two AFTER the builder returns them
    # (``run_native_empirical_verification``, at ``record_built``), so they are part of
    # the document the reviewer actually receives. They are listed here because they are
    # written by the PRODUCER at that point, not because a consumer wanted them.
    produced["native_observations"] = {}
    produced["test_only_run"] = False
    return tuple(sorted(produced))


#: The closed key set of a completed intermediate record: what the reviewer is given.
RECORD_KEYS: tuple[str, ...] = _intermediate_record_keys()

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2

REFUSAL_UNKNOWN_PHASE = "operational_interface_unknown_phase"
REFUSAL_PREREQUISITE = "operational_interface_prerequisite_absent"
REFUSAL_SECRET_IN_ARGV = "operational_interface_secret_in_argv"
REFUSAL_NOT_AUTHORIZED = "operational_interface_phase_not_authorized"
REFUSAL_NO_AUTHORIZATION = "operational_interface_no_authorization"
REFUSAL_ALREADY_EXECUTED = "operational_interface_already_executed"
REFUSAL_UNSIGNED = "operational_interface_unsigned_override"
REFUSAL_INPUT_EXTRA_KEYS = "operational_interface_input_not_closed"
REFUSAL_TRUST_ANCHOR = "operational_interface_trust_anchor_refused"
#: R6/F04: a public-authority copy that does not reproduce the approved commitment.
REFUSAL_PUBLIC_AUTHORITY = "operational_public_authority_refused"
REFUSAL_SESSION = "operational_interface_session_refused"
REFUSAL_SESSION_UNPROTECTED = "operational_interface_session_not_protected"
REFUSAL_SESSION_STALE = "operational_interface_session_binding_stale"
REFUSAL_BINDING = "operational_interface_binding_mismatch"
REFUSAL_CONCURRENT = "operational_interface_concurrent_invocation"
REFUSAL_RESULT = "operational_interface_result_refused"
REFUSAL_ACCESS = "operational_interface_unprotected_storage"
REFUSAL_REVIEW = "operational_interface_review_refused"
REFUSAL_ALTERNATE_STATE = "operational_interface_state_dir_not_approved"

#: Arguments that may never carry a value. Checked BEFORE argparse, so a secret is
#: refused rather than parsed and never reaches a process listing this module printed.
FORBIDDEN_ARGUMENT_NAMES = (
    "--password", "--worker-password", "-p", "--secret", "--private-key",
    "--issuance-key-bytes", "--producer-key-bytes", "--token", "--passphrase",
)


class InterfaceRefusal(Exception):
    """A bounded refusal from the operational interface."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _canonical(value: Any) -> bytes:
    """The accepted canonical JSON contract, not ``json.dumps`` with defaults.

    R06 found ``review-prepare`` digesting with plain ``json.dumps`` while the production
    reviewer uses ``a2_seam_evidence.ea.canonical_json``. Two spellings of one document
    is a digest that agrees until the day it silently does not.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    return evidence.ea.canonical_json(value)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def record_mac(*, key: bytes, domain: str, value: Any) -> str:
    """F06: a KEYED identity for written facts, under the operational ledger key.

    An unkeyed SHA256 over caller-readable facts detects accidental corruption and
    nothing else: a writer who can edit a field can recompute the digest. The key comes
    from the installed operational boundary (``producer_hmac_key``, held only by the
    custodian's own material), so a session, result, handoff or review file edited by
    anyone who does not hold it no longer verifies.

    Scope, stated exactly: this is anti-substitution and anti-accidental-corruption. It
    is NOT resistance to a holder of the producer key and NOT a defence against a
    full-system rollback of the durable state; neither is claimed anywhere.
    """
    import hmac as _hmac
    if type(key) is not bytes or not key:
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "mac_key_absent")
    return _hmac.new(key, f"term1.a2.operational-{domain}/v1\x00".encode("utf-8")
                     + _canonical(value), hashlib.sha256).hexdigest()


def _installed_mac_key() -> bytes | None:
    """The ledger key if this process has installed a boundary, else ``None``.

    F06: the ``authority`` phase runs BEFORE any boundary exists in its process -- it is
    the phase that reads and verifies the material. It therefore has no key to key
    anything with, and manufacturing one (or deriving one from the public approval, which
    would be a key everyone holds) is exactly the unauthenticated construction this
    checkpoint removes. The record it writes is instead (a) written only into PROTECTED
    storage and (b) re-derived in full by every later phase, which compares it against
    the protected store rather than trusting it. That is stated in the record itself, as
    ``_authentication``, so no reader can mistake one contract for the other.
    """
    from term1_ai_worker import empirical_candidate as candidate

    try:
        return operational_mac_key()
    except (InterfaceRefusal, candidate.EmpiricalCandidateRefusal):
        return None


def operational_mac_key() -> bytes:
    """The ledger key of the boundary installed in THIS process, or a refusal.

    There is no fallback: a process without an installed operational boundary cannot
    write an authenticated record, and a test cannot manufacture this key without the
    producer material it does not have.
    """
    from term1_ai_worker import empirical_candidate as candidate

    boundary = candidate.operational_boundary()
    key = getattr(boundary, "producer_hmac_key", None)
    if type(key) is not bytes or not key:
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "mac_key_absent")
    return key


# --------------------------------------------------------------------------- #
# R02 — the independently approved trust reference
# --------------------------------------------------------------------------- #

def load_trust_anchor(path: Path) -> dict:
    """Read and validate the approved expectation. Never derives it from the material.

    R02's point, in one sentence: two documents agreeing with each other prove only that
    someone wrote both. This document is the *approval*, and it is checked against the
    loaded authority field by field.

    R4/F04: the approval is ALSO verified as protected storage, before its bytes are read.
    R2/R3 verified it only when a caller happened to attach ``anchor["__path__"]`` -- and
    the reviewed loader never attached it, so approval protection was silently
    UNESTABLISHED for every ordinary invocation. A caller-chosen principal cannot be
    allowed to judge the approval either, so the custodian is the store's own owner, read
    from the store beside the approval.
    """
    from term1_ai_worker import empirical_authority as authority

    target = Path(path)
    if not target.is_file():
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "absent")
    # the approval must itself be protected storage, judged under the store's custodian
    try:
        custodian = approved_custodian(root=target.parent)
    except InterfaceRefusal:
        # no store beside the approval: the approval cannot be judged at all, and
        # "cannot be judged" is refused rather than assumed safe
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR,
                               "approval_without_protected_store") from None
    verify_protected_file(target, custodian=custodian)
    raw = target.read_bytes()
    if not 0 < len(raw) <= 64 * 1024:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "bounds")
    try:
        document = json.loads(raw.decode("utf-8"))
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "not_json") from None
    if not isinstance(document, dict):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "not_object")
    if set(document) != set(TRUST_ANCHOR_FIELDS):
        # closed: an extra key in an approval record is how an approval becomes a wish
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "fields")
    if document["schema_version"] in SUPERSEDED_TRUST_ANCHOR_SCHEMAS:
        # named, like the store's own supersession rule: a v1 approval is an approval that
        # never named its roles, and there is nothing to migrate it from
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "superseded_schema")
    if document["schema_version"] != TRUST_ANCHOR_SCHEMA:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "schema")
    # R6/F01: canonical, distinct role identities -- the same rule and the same helper the
    # store applies, so the approval and the store cannot disagree about what a SID is.
    for field in authority.ROLE_SID_FIELDS:
        try:
            authority.require_canonical_sid(document[field],
                                            code=REFUSAL_TRUST_ANCHOR, field=field)
        except authority.OperationalAuthorityRefusal:
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, field) from None
    if len({document[field] for field in authority.ROLE_SID_FIELDS}) != 3:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "role_sids_collapsed")
    expected = document["expected_anchor_commitment_sha256"]
    if type(expected) is not str or not authority.HEX.fullmatch(expected):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "commitment_shape")
    for name in ("commit", "tree"):
        if type(document[name]) is not str or not authority.GIT_OBJECT_NAME.match(
                document[name]):
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, name)
    if not isinstance(document["artifact_identity"], dict) or \
            set(document["artifact_identity"]) != set(authority.ARTIFACT_IDENTITY_KEYS):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "artifact_identity")
    if document["owner_id"] == document["reviewer_id"]:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "reviewer_is_owner")
    for name in ("deployment_id", "owner_id", "reviewer_id", "state_dir",
                 "artifact_root", "approved_at_utc", "approval_basis"):
        if type(document[name]) is not str or not document[name]:
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, name)
    # the closed schema is what is RETURNED; the fact that this exact file was verified
    # travels beside it, out of the document, so a caller cannot forge it by copying
    return document


def _approval_protection(path: Path) -> dict:
    """R4/F04: verify the approval record, by its real path, under the store's custodian."""
    target = Path(path)
    return verify_protected_file(target, custodian=approved_custodian(root=target.parent))


def verify_against_trust_anchor(*, authority: Any, anchor: Mapping[str, Any]) -> dict:
    """Refuse any loaded authority that is not the APPROVED one (R02).

    Eight independent comparisons. The commitment digest is the one that matters: it is
    an approval artifact, not a digest of the material under judgement, so a store and a
    commitment that agree with each other but with nothing else are refused here.
    """
    expected = anchor["expected_anchor_commitment_sha256"]
    if not hmac_compare(expected, authority.anchor_commitment_sha256):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "commitment_not_approved")
    for name, approved in (("commit", anchor["commit"]), ("tree", anchor["tree"]),
                           ("deployment_id", anchor["deployment_id"]),
                           ("owner_id", anchor["owner_id"]),
                           ("reviewer_id", anchor["reviewer_id"])):
        actual = authority.anchor_store[name]
        if actual != approved:
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, name)
    if dict(authority.artifact_identity) != dict(anchor["artifact_identity"]):
        # the approved ORIGINAL artifact identity, not "whatever the store says"
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "artifact_identity")
    # R6/F01: the three role identities are part of the APPROVAL, so they are compared
    # here as well as digest-covered in the commitment. Two independent statements of the
    # same fact that disagree mean one is wrong, and this function is not entitled to
    # guess which -- name the field rather than reporting a commitment mismatch.
    from term1_ai_worker import empirical_authority as authority_module

    approved_sids = authority.role_sids()          # the LOADED authority's own view
    for role, field in authority_module.ROLE_SIDS:
        if approved_sids[role] != anchor[field]:
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, field)
    # the reviewed code identity must also be the code that is actually RUNNING.
    # ``--source-root`` defaults to the checkout containing this module.
    return {
        "trust_anchor_verified": True,
        "anchor_commitment_sha256": authority.anchor_commitment_sha256,
        "approval_basis": anchor["approval_basis"],
        "approved_at_utc": anchor["approved_at_utc"],
    }


def hmac_compare(left: Any, right: Any) -> bool:
    """Constant-time comparison of two digests, with an explicit type guard."""
    import hmac as _hmac
    if type(left) is not str or type(right) is not str:
        return False
    return _hmac.compare_digest(left, right)


def running_source_identity(source_root: Path | None = None) -> dict:
    """What the RUNNING source says about its own commit and tree (R02).

    ``git rev-parse`` on the checkout. This is not proof of authenticity on its own —
    it is the *measured* side of the comparison against the approved expectation, and
    the comparison is what refuses. A source root that is not a git worktree refuses,
    because "unknown" must never compare equal to "approved".
    """
    import subprocess

    root = Path(source_root) if source_root is not None else \
        Path(__file__).resolve().parent.parent
    measured: dict[str, Any] = {"source_root": str(root), "git_worktree": False,
                                "commit": "", "tree": ""}
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=20,
                                check=False)
        tree = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"],
                              capture_output=True, text=True, timeout=20,
                              check=False)
    except Exception:                                   # noqa: BLE001 - normalized
        return measured
    if commit.returncode != 0 or tree.returncode != 0:
        return measured
    measured["git_worktree"] = True
    measured["commit"] = commit.stdout.strip()
    measured["tree"] = tree.stdout.strip()
    return measured


def verify_running_source(*, anchor: Mapping[str, Any],
                          source_root: Path | None = None) -> dict:
    """The running checkout must BE the approved commit and tree (R02).

    A dirty worktree is refused too: reviewed code means the reviewed bytes, and
    uncommitted modifications are unreviewed bytes.
    """
    measured = running_source_identity(source_root)
    if not measured["git_worktree"]:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "source_identity_unknown")
    if measured["commit"] != anchor["commit"]:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "running_commit_not_approved")
    if measured["tree"] != anchor["tree"]:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "running_tree_not_approved")
    import subprocess

    dirty = subprocess.run(["git", "-C", measured["source_root"], "status",
                            "--porcelain"], capture_output=True, text=True,
                           timeout=20, check=False)
    if dirty.returncode != 0 or dirty.stdout.strip():
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "worktree_dirty")
    return {**measured, "running_source_verified": True}


# --------------------------------------------------------------------------- #
# Inputs: closed documents
# --------------------------------------------------------------------------- #

def _read_closed_json(path: Path, *, allowed: tuple[str, ...],
                      code: str) -> dict:
    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{path.name}")
    raw = path.read_bytes()
    if not 0 < len(raw) <= 256 * 1024:
        raise InterfaceRefusal(code, "bounds")
    try:
        document = json.loads(raw.decode("utf-8"))
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(code, "not_json") from None
    if not isinstance(document, dict):
        raise InterfaceRefusal(code, "not_object")
    if set(document) != set(allowed):
        raise InterfaceRefusal(REFUSAL_INPUT_EXTRA_KEYS, path.name)
    return document


def _read_document(path: Any) -> dict:
    target = Path(path)
    if not target.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{target.name}")
    try:
        document = json.loads(target.read_text())
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"not_json:{target.name}") from None
    if not isinstance(document, dict):
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"not_object:{target.name}")
    return document


def current_process_identity() -> dict:
    """R6/F03: the ACTUAL security identity of this process, measured.

    A caller claiming a SID is not evidence that it IS that principal. This asks the
    operating system for the token's user SID through the accepted accessor
    (``windows_stage_security.inspect_current_process_token``), which is the same code
    path the restricted-worker logon uses. Off Windows there is no token to inspect, so
    the result says ``measured=False`` and every caller that needs the fact refuses --
    the honest outcome, and the reason a role-specific check can only PASS natively.

    Nothing is cached: a process can re-exec, and a stale identity is exactly the kind of
    "we verified it earlier" claim this round removes.
    """
    result: dict[str, Any] = {"measured": False, "platform": sys.platform,
                              "user_sid": "", "account": "", "is_admin": None,
                              "is_system": None, "error": ""}
    if sys.platform != "win32":
        result["error"] = "no_token_off_windows"
        return result
    try:
        from term1_ai_worker import windows_stage_security as security

        token = security.inspect_current_process_token()
        result.update(measured=True, user_sid=str(token.user_sid),
                      account=str(getattr(token, "account_name_local_only", "")),
                      is_admin=bool(getattr(token, "is_admin", False)),
                      is_system=bool(getattr(token, "is_system", False)))
    except Exception as error:                          # noqa: BLE001 - measured
        result["error"] = str(getattr(error, "code", "") or type(error).__name__)
    return result


def require_role_identity(*, role: str, approved_sid: str,
                          refuse_code: str = REFUSAL_ACCESS,
                          required: bool = True,
                          basis: str = "process_token_user_sid") -> dict:
    """R6/F03: this process must BE ``approved_sid``, not merely claim it.

    The approved SID comes from the verified store (``OperationalAuthority.role_sids()``),
    so the comparison is between two independently established facts: what the owner
    approved, and which account the kernel says is running this code.

    * ``measured=False`` (no token, i.e. not Windows) -> ``role_identity_unmeasurable``;
    * a measured SID that differs -> ``role_identity_mismatch``, naming the role.

    ``required=False`` is the ONE narrow relaxation, and it exists because the reviewer
    and issuer roles are qualified by a documented owner procedure that runs on Windows
    while the packet's focused regressions run here, where no token exists. It is not a
    weakening of the check: the identity is still MEASURED when it can be measured and
    still REFUSED when a measured identity differs. What it changes is the honest report
    of "there is no token on this platform" from a refusal into a recorded
    ``measured:False``, and every caller that passes it must propagate that fact into its
    report rather than reporting success. The operational qualification
    (``...R6_NATIVE_ROLE_CUSTODY_QUALIFICATION``) passes ``required=True``, which is where
    the check is a PASS condition rather than a reported limitation.

    The refusal never echoes the SID it saw: a wrong-role process is not entitled to learn
    which identity the approval names.
    """
    measured = current_process_identity()
    if measured.get("measured") is not True:
        if required:
            raise InterfaceRefusal(refuse_code, f"role_identity_unmeasurable:{role}")
        return {"role": role, "identity_verified": False, "measured": False,
                "basis": "unmeasurable_on_this_platform",
                "platform": str(measured.get("platform", "")),
                "error": str(measured.get("error", ""))}
    if not hmac_compare(str(measured.get("user_sid", "")), str(approved_sid)):
        raise InterfaceRefusal(refuse_code, f"role_identity_mismatch:{role}")
    return {"role": role, "identity_verified": True, "measured": True, "basis": basis,
            "account": str(measured.get("account", "")),
            "is_admin": measured.get("is_admin"), "is_system": measured.get("is_system")}


def _read_key_file(path: Path, *, custodian: str | None = None,
                   allow_unprotected: bool = False,
                   role: str = "", owner_sid: str = "") -> bytes:
    """The owner's EXISTING key material. Never created, never generated here.

    F03/F06: the protection check happens BEFORE the bytes are read. Reading private
    material first and judging its container afterwards would already have handed the
    secret to a process that had no business holding it -- and on a host where the
    container cannot be judged (no ACL to inspect) the honest answer is to refuse
    rather than to read. ``allow_unprotected`` exists only for the documented
    readiness/reviewer paths that never read a *producer* key, and is never used for
    the HMAC key.
    """
    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{path.name}")
    if not allow_unprotected:
        if role:
            # R6/F03: a ROLE-OWNED key is judged under ITS OWN approved identity, and the
            # file's real owner must be that identity. That is the whole point of R6: the
            # custodian's SID judged the reviewer's key before, which the accepted policy
            # could only refuse (``untrusted_stage_owner``) because the reviewer is not a
            # permitted principal on custodian material.
            if not owner_sid:
                raise InterfaceRefusal(REFUSAL_ACCESS,
                                       f"approved_role_sid_required:{role}")
            _ROLE_FILE_CUSTODY[role] = _verify_protected_role_file(
                path, role=role, owner_sid=owner_sid)
            return _read_bounded_key(path)
        if not custodian:
            # a producer key is only read with a custodian established from the store
            raise InterfaceRefusal(REFUSAL_ACCESS, f"custodian_required:{path.name}")
        verify_protected_file(path, custodian=custodian)
    return _read_bounded_key(path)


#: What the last role-owned key read MEASURED about its container, per role. A phase reads
#: the key through ``_read_key_file`` and then reports this, so the report says
#: ``APPROVED_ROLE_SID_NATIVE`` on Windows and ``UNVERIFIABLE_ON_THIS_PLATFORM`` elsewhere
#: rather than an unqualified success. Nothing here is a trust decision: the decision is
#: the refusal inside ``_verify_protected_role_file``.
_ROLE_FILE_CUSTODY: dict[str, dict] = {}


def role_file_custody(role: str) -> dict:
    """The measured custody of the last role-owned key read for ``role``."""
    return dict(_ROLE_FILE_CUSTODY.get(role) or {"verified": None, "role": role,
                                                 "basis": "NOT_READ_IN_THIS_PROCESS"})


def _read_bounded_key(path: Path) -> bytes:
    """The bytes, after the container has already been judged."""
    material = Path(path).read_bytes()
    if not 1 <= len(material) <= 4096:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"size:{Path(path).name}")
    return material


def _verify_protected_role_file(path: Path, *, role: str, owner_sid: str) -> dict:
    """R6/F03: ONE role-owned file, under the APPROVED SID for that role.

    ``expected_owner_sid`` makes the file's real owner part of the decision, so an
    approval that names a SID the material does not belong to is refused here rather than
    silently judged by a different principal. The failure detail names the ROLE and the
    refusal code, never the SID it saw.

    PLATFORM HONESTY. The accepted access policy can only be evaluated on Windows; off it
    ``verify_protected_storage`` refuses ``operational_authority_requires_native_host``
    before it looks at anything. This function therefore distinguishes two outcomes and
    never conflates them:

    * on a real Windows host the check is MANDATORY and a file that is not protected under
      the approved role SID is refused;
    * elsewhere there is nothing to check, so the fact is REPORTED as
      ``UNVERIFIABLE_ON_THIS_PLATFORM`` and travels into the phase report. It is not
      reported as verified, and the operational qualification
      (``...R6_NATIVE_ROLE_CUSTODY_QUALIFICATION``) is where it is required to pass.

    The decision uses ``sys.platform``, NOT ``authority.os``: the suites that simulate the
    Windows DACL seam patch ``authority.os``, and a simulation must not be able to make a
    native ACL check "pass" here. Nothing in this function is true because a test said so.
    """
    from term1_ai_worker import empirical_authority as authority

    target = Path(path)
    if not target.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{target.name}")
    if sys.platform != "win32":
        return {"verified": None, "role": role,
                "basis": "UNVERIFIABLE_ON_THIS_PLATFORM", "platform": sys.platform,
                "approved_owner_sid_supplied": bool(owner_sid)}
    try:
        report = authority.verify_protected_storage(
            target, custodian_sid=owner_sid, is_directory=False,
            expected_owner_sid=owner_sid)
    except Exception as error:                          # noqa: BLE001 - normalized
        code = str(getattr(error, "code", "") or type(error).__name__)
        raise InterfaceRefusal(REFUSAL_ACCESS,
                               f"role_file_not_protected:{role}:{code}") from None
    return dict(report, role=role, basis="APPROVED_ROLE_SID_NATIVE")


def _reviewer_key(path: Path, *, custodian: str | None = None,
                  reviewer_sid: str | None = None) -> Any:
    """The reviewer's Ed25519 PRIVATE KEY object — not raw bytes (R06).

    ``sign_review`` calls ``reviewer_key.public_key()`` and ``reviewer_key.sign(...)``.
    Handing it bytes would fail at signing; the accepted API wants the key object, so
    this is where the file is turned into one, and nowhere else.

    R6/F03: the container is judged under the APPROVED REVIEWER SID when one is supplied
    (``reviewer_sid``), and under the custodian's SID only when the caller passes that
    instead. The two are mutually exclusive and both are explicit: there is no default
    that silently applies the custodian's identity to the reviewer's key, which is the
    defect R5 measured. The SID itself always comes from ``reopen_public_authority(...)``,
    i.e. from the verified store or the approval -- never from a CLI argument.
    """
    if reviewer_sid is not None and custodian is not None:
        raise InterfaceRefusal(REFUSAL_ACCESS, "reviewer_key_role_ambiguous")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    try:
        return Ed25519PrivateKey.from_private_bytes(
            _read_key_file(path, custodian=custodian, role="reviewer",
                           owner_sid=reviewer_sid or ""))
    except InterfaceRefusal:
        raise
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                               f"not_a_seed:{path.name}") from None


class _LockedRecord:
    """F06: one read-modify-write of a record file, under an exclusive lock.

    ``os.replace`` makes a single write atomic, which is not the same as making a
    read-modify-write sequence safe: two processes can both read, both modify and both
    replace, and the second silently discards the first. Every write here therefore runs
    inside ``<name>.lock`` held with ``O_EXCL``, so a second writer is REFUSED rather
    than merged. A crashed holder leaves the lock behind, and a stale lock is reported
    rather than broken: breaking it would be the silent merge this exists to prevent.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = _Exclusive(self.path.with_name(self.path.name + ".lock"))

    def __enter__(self) -> "_LockedRecord":
        self._lock.__enter__()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._lock.__exit__(*exc)


def _write_atomic(path: Path, text: str) -> None:
    """Write-then-rename in the same directory.

    Atomic for a small file on a local NTFS volume; NOT claimed to be durable across a
    power loss, and not claimed to be atomic across volumes. Stated rather than assumed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


class _Exclusive:
    """A best-effort exclusive invocation lock (R09).

    ``O_EXCL`` on a lock file. A crashed process leaves the file, so a stale lock is
    reported rather than silently broken: an operator decides, this module does not.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.acquired = False

    def __enter__(self) -> "_Exclusive":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise InterfaceRefusal(REFUSAL_CONCURRENT,
                                   f"lock_present:{self.path.name}") from None
        os.write(descriptor, str(os.getpid()).encode())
        os.close(descriptor)
        self.acquired = True
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self.acquired:
            try:
                self.path.unlink()
            except OSError:                             # pragma: no cover - best effort
                pass


# --------------------------------------------------------------------------- #
# R09 — the session record
# --------------------------------------------------------------------------- #

@dataclass
class Session:
    """The owner-local record of one operational session.

    R09: this is a **record**, not a gate. Every phase re-establishes authority from the
    protected files and re-derives its bindings; a phase entry that disagrees with the
    live material is refused as stale. Editing this file cannot create authority,
    cannot re-open a consumed authorization, and cannot make a failed attempt retryable
    — the durable consumption state and the completion ledger are the single-use gates,
    and they are read fresh on every execution attempt.
    """

    path: Path
    root: Path = Path(".")
    anchor_path: Path | None = None       # retained for callers; not a key input
    state: dict[str, Any] = field(default_factory=dict)

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            self.state = {"schema_version": SESSION_SCHEMA, "session_id": "",
                          "anchor_commitment_sha256": "", "commit": "", "tree": "",
                          "deployment_id": "", "state_dir": "", "phases": {}}
            return self.state
        # F06: the protection verdict is established BEFORE the bytes are read, and it
        # is the subject of the DOCUMENT ON DISK -- not of whatever this object happened
        # to hold before. Keying the gate off ``self.state`` meant it fired only on an
        # in-process reload and never in a fresh process, which is exactly the process
        # that matters: the file is edited between phases, by someone else.
        verified = self._verify_before_read()
        raw = self.path.read_bytes()
        if not 0 < len(raw) <= 256 * 1024:
            raise InterfaceRefusal(REFUSAL_SESSION, "bounds")
        try:
            document = json.loads(raw.decode("utf-8"))
        except Exception:                               # noqa: BLE001 - normalized
            raise InterfaceRefusal(REFUSAL_SESSION, "not_json") from None
        if not isinstance(document, dict) or set(document) != set(SESSION_FIELDS):
            raise InterfaceRefusal(REFUSAL_SESSION, "fields")
        if document["schema_version"] != SESSION_SCHEMA:
            raise InterfaceRefusal(REFUSAL_SESSION, "schema")
        if not isinstance(document["phases"], dict):
            raise InterfaceRefusal(REFUSAL_SESSION, "phases")
        for name, facts in document["phases"].items():
            if name not in PHASES or not isinstance(facts, dict):
                raise InterfaceRefusal(REFUSAL_SESSION, "phase")
        # F06: the session file must BE protected storage, verified under the custodian
        # established from the protected store -- not under a principal the caller names.
        if document["anchor_commitment_sha256"] and not verified:
            # a bound session with no store beside it cannot be judged at all, and
            # "cannot be judged" is refused rather than assumed safe
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR,
                                   "session_without_protected_store")
        self.state = document
        return document

    def _verify_before_read(self) -> bool:
        """F06: verify the session file, in place, before its bytes are read.

        Returns True when the file was verified as protected storage, False when there
        is no protected store at this root to establish a custodian from. The store is
        consulted first, so a caller cannot nominate the principal that judges its own
        session file.
        """
        from term1_ai_worker import empirical_authority as authority

        store = Path(self.root) / authority.ANCHOR_STORE_FILENAME
        if not store.is_file():
            return False
        verify_protected_file(self.path, custodian=self._custodian())
        return True

    def _custodian(self) -> str:
        """The custodian is the store's own owner, read from the store (F03/F06)."""
        return approved_custodian(root=self.root)

    def bind(self, *, anchor_commitment_sha256: str, commit: str, tree: str,
             deployment_id: str, state_dir: str) -> None:
        """Bind the session to ONE authority. A change is a refusal, not a migration."""
        binding = {"anchor_commitment_sha256": anchor_commitment_sha256,
                   "commit": commit, "tree": tree,
                   "deployment_id": deployment_id, "state_dir": state_dir}
        if not self.state.get("anchor_commitment_sha256"):
            self.state.update(binding)
            self.state["session_id"] = hashlib.sha256(
                _canonical(binding)).hexdigest()
            return
        for key, value in binding.items():
            if self.state.get(key) != value:
                raise InterfaceRefusal(REFUSAL_SESSION_STALE, key)

    def require_binding(self, *, anchor: Mapping[str, Any]) -> None:
        """A session recorded for OTHER approved material is not this session."""
        if self.state.get("anchor_commitment_sha256") != \
                anchor["expected_anchor_commitment_sha256"]:
            raise InterfaceRefusal(REFUSAL_SESSION_STALE, "commitment")
        for key in ("commit", "tree", "deployment_id"):
            if self.state.get(key) != anchor[key]:
                raise InterfaceRefusal(REFUSAL_SESSION_STALE, key)
        if self.state.get("state_dir") != anchor["state_dir"]:
            raise InterfaceRefusal(REFUSAL_SESSION_STALE, "state_dir")

    def has(self, phase: str) -> bool:
        return phase in (self.state.get("phases") or {})

    def record(self, phase: str, facts: Mapping[str, Any]) -> dict:
        """Record ONE phase, against the LATEST protected state (OPR-01-R3/F04).

        Central's F04: R2 decided "is this phase already recorded?" against the state
        this object had loaded, and took the lock only to WRITE. Two processes could
        both read the previous state, both modify it, and both replace the file -- the
        second silently discarding the first, which is how a completed phase is lost.

        The decision now happens inside the lock, against the state read under it, so a
        phase another process completed while this one was working is REFUSED rather
        than overwritten. ``_write`` is the only writer, and it re-reads.
        """
        entry = dict(facts)
        # F06: every phase record is bound to the authority it was recorded under with a
        # KEYED mac. An unkeyed digest let any writer who could edit a field recompute
        # it, which detected corruption and authenticated nothing.
        key = _installed_mac_key()
        entry["_authentication"] = ("KEYED_OPERATIONAL_MAC" if key
                                   else "PROTECTED_STORAGE_ONLY")
        entry["_binding_mac"] = (record_mac(
            key=key, domain="session",
            value={"phase": phase, "session_id": self.state.get("session_id", ""),
                   "anchor_commitment_sha256": self.state.get(
                       "anchor_commitment_sha256", ""),
                   "facts": dict(facts)}) if key else "")
        self._write(phase=phase, entry=entry)
        return entry

    def _write(self, *, phase: str, entry: Mapping[str, Any]) -> None:
        """The COMPLETE read-modify-write, under one lock, from the latest state (F04).

        What this guarantees, and what it does not:

        * the previous protected state is re-read, re-validated and re-protected-checked
          INSIDE the lock, immediately before the replacement, so a write can never be
          based on a snapshot another process has already superseded;
        * a phase recorded by another process since this object loaded is refused
          ``already:<phase>`` -- the phase is not lost and not silently merged;
        * a binding that changed under this object is refused ``stale_binding``.

        It does NOT give rollback protection: restoring an older valid state file intact
        is not detected, because nothing here is monotonic. Nor does it protect against a
        compromised custodian, who owns the file. Both are stated limitations.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _LockedRecord(self.path):
            latest = self._read_state_for_update()
            if latest is not None:
                recorded = dict(latest.get("phases") or {})
                if phase in recorded:
                    raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"already:{phase}")
                for key in ("session_id", "anchor_commitment_sha256", "commit", "tree",
                            "deployment_id", "state_dir"):
                    if self.state.get(key) and latest.get(key) != self.state.get(key):
                        # the record this process is working from is no longer the
                        # record on disk; re-recording would launder a stale decision
                        raise InterfaceRefusal(REFUSAL_SESSION_STALE, "stale_binding")
                merged = latest
            else:
                merged = dict(self.state)
            merged.setdefault("phases", {})[phase] = dict(entry)
            text = json.dumps(merged, indent=2, sort_keys=True) + "\n"
            _write_atomic(self.path, text)
            if merged.get("anchor_commitment_sha256"):
                verify_protected_file(self.path, custodian=self._custodian())
        self.state = merged

    def _read_state_for_update(self) -> dict[str, Any] | None:
        """Re-read and re-validate the protected state inside the lock (F04).

        The same validation ``load`` performs, applied to the bytes as they are NOW, so
        the read-modify-write starts from what is on disk rather than from what this
        object happened to load earlier in the phase.
        """
        if not self.path.is_file():
            return None
        self._verify_before_read()
        raw = self.path.read_bytes()
        if not 0 < len(raw) <= 256 * 1024:
            raise InterfaceRefusal(REFUSAL_SESSION, "bounds")
        try:
            document = json.loads(raw.decode("utf-8"))
        except Exception:                               # noqa: BLE001 - normalized
            raise InterfaceRefusal(REFUSAL_SESSION, "not_json") from None
        if not isinstance(document, dict) or set(document) != set(SESSION_FIELDS):
            raise InterfaceRefusal(REFUSAL_SESSION, "fields")
        if not isinstance(document.get("phases"), dict):
            raise InterfaceRefusal(REFUSAL_SESSION, "phases")
        return document

    def facts(self, phase: str) -> dict:
        entry = dict((self.state.get("phases") or {}).get(phase) or {})
        if not entry:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{phase}")
        claimed = entry.pop("_binding_mac", "")
        authentication = entry.pop("_authentication", "")
        if authentication == "PROTECTED_STORAGE_ONLY":
            # only the pre-boundary phase may use this contract, and only because the
            # file is protected storage: `load` refused to read it otherwise
            if phase != "authority":
                raise InterfaceRefusal(REFUSAL_SESSION, f"unauthenticated:{phase}")
            return entry
        if authentication != "KEYED_OPERATIONAL_MAC" or not claimed:
            raise InterfaceRefusal(REFUSAL_SESSION, f"unauthenticated:{phase}")
        recomputed = record_mac(
            key=operational_mac_key(), domain="session",
            value={"phase": phase, "session_id": self.state.get("session_id", ""),
                   "anchor_commitment_sha256": self.state.get(
                       "anchor_commitment_sha256", ""),
                   "facts": entry})
        if not hmac_compare(claimed, recomputed):
            raise InterfaceRefusal(REFUSAL_SESSION, f"tampered:{phase}")
        return entry

    def require(self, *phases: str) -> None:
        missing = [phase for phase in phases if not self.has(phase)]
        if missing:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                                   "requires:" + ",".join(missing))


# --------------------------------------------------------------------------- #
# Phase 1 — readiness
# --------------------------------------------------------------------------- #

def phase_readiness(*, root: Path, session: Session,
                    anchor_path: Path | None = None) -> dict:
    """READ-ONLY. What is present, what is missing, what is NOT done here."""
    from term1_ai_worker import empirical_authority as authority

    report: dict[str, Any] = {
        "phase": "readiness",
        "mutations": "none",
        "platform": sys.platform,
        "operational_root": str(root),
        "store_present": (root / authority.ANCHOR_STORE_FILENAME).is_file(),
        "commitment_present": (root / authority.ANCHOR_COMMITMENT_FILENAME).is_file(),
        "store_schema": authority.ANCHOR_STORE_SCHEMA,
        "commitment_schema": authority.ANCHOR_COMMITMENT_SCHEMA,
        "trust_anchor_present": bool(anchor_path is not None and anchor_path.is_file()),
        "trust_anchor_schema": TRUST_ANCHOR_SCHEMA,
        "session_schema": SESSION_SCHEMA,
        "session_phases": sorted((session.state.get("phases") or {})),
        "installed": authority.installed_operational_report(),
        "phases": list(PHASES),
        "authority_provisioning": "NOT_AUTHORIZED",
        "original_artifact_access": "NOT_AUTHORIZED",
        "cryptography_available": _cryptography_available(),
    }
    reason = ""
    if not report["store_present"] or not report["commitment_present"]:
        reason = "operational_material_absent"
    elif not report["trust_anchor_present"]:
        reason = "approved_trust_anchor_absent"
    elif sys.platform != "win32":
        reason = "native_access_policy_unavailable_off_windows"
    report["ready_for"] = ("authority" if not reason else None)
    report["blocked_by"] = reason
    return report


def _cryptography_available() -> bool:
    try:
        import importlib
        importlib.import_module(
            "cryptography.hazmat.primitives.asymmetric.ed25519")
        return True
    except Exception:                                   # noqa: BLE001 - probe
        return False


# --------------------------------------------------------------------------- #
# Phase 2 — authority (re-established in EVERY process, R01)
# --------------------------------------------------------------------------- #

def phase_authority(*, root: Path, session: Session, anchor_path: Path,
                    source_root: Path | None = None,
                    custodian_sid: str | None = None) -> dict:
    """Load, verify, and check against the APPROVED expectation."""
    from term1_ai_worker import empirical_authority as authority

    loaded = authority.load_operational_authority(root=root,
                                                  custodian_sid=custodian_sid)
    anchor = load_trust_anchor(anchor_path)
    approved = verify_against_trust_anchor(authority=loaded, anchor=anchor)
    # the store on disk must still reproduce the commitment it was loaded with
    re_derived = authority.commitment_digest(
        authority.load_anchor_store(root / authority.ANCHOR_STORE_FILENAME))
    if not hmac_compare(re_derived, loaded.anchor_commitment_sha256):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "commitment_not_reproducible")
    source = verify_running_source(anchor=anchor, source_root=source_root)

    session.load()
    session.bind(anchor_commitment_sha256=loaded.anchor_commitment_sha256,
                 commit=anchor["commit"], tree=anchor["tree"],
                 deployment_id=anchor["deployment_id"],
                 state_dir=anchor["state_dir"])
    session.require_binding(anchor=anchor)
    facts = {
        "anchor_commitment_sha256": loaded.anchor_commitment_sha256,
        "deployment_id": loaded.deployment_id,
        "owner_id": loaded.owner_id,
        "reviewer_id": loaded.reviewer_id,
        "artifact_identity_sha256": _sha256(dict(loaded.artifact_identity)),
        "commit": loaded.anchor_store["commit"],
        "tree": loaded.anchor_store["tree"],
        "running_commit": source["commit"],
        "running_tree": source["tree"],
        "approval_basis": approved["approval_basis"],
        "session_id": session.state["session_id"],
    }
    if not session.has("authority"):
        session.record("authority", facts)
    else:
        if session.facts("authority") != facts:
            raise InterfaceRefusal(REFUSAL_SESSION_STALE, "authority_changed")
    return {"phase": "authority", **facts, "running_source_verified": True}


# --------------------------------------------------------------------------- #
# Phase 3 — install
# --------------------------------------------------------------------------- #

def establish_operational_boundary(*, root: Path, anchor: Mapping[str, Any],
                                   producer_key_file: Path,
                                   state_dir: Path) -> dict:
    """F01: RE-ESTABLISH the verified operational boundary in THIS process.

    Central's F01, exactly: ``install`` installs a boundary into a two-module private
    ledger, and a ledger is per-process state. ``load_operational_authority`` reads and
    verifies the *material*; it does not install anything. OPR-01-R1 called the loader
    and then ``candidate.operational_boundary()``, which therefore refused in every
    process except the one that had installed -- so a fresh CLI invocation could never
    reach any phase after ``install``.

    This function is that missing connection, and it is the ONLY way a phase reopens a
    boundary. It performs the same verified install ``phase_install`` does (same
    function, same arguments, same refusals); it differs only in what it does with the
    result: ``install`` records the installation in the session, the later phases simply
    use the boundary it produced.

    The producer HMAC key is required, and that is a deliberate consequence, not an
    oversight: ``install_operational_boundary`` takes it and nothing else, because the
    boundary binds the *producer* key the worker leg must use. It follows that the
    custodian -- not the reviewer -- must reopen this context; see
    :func:`reopen_public_authority`, which is what reviewer-only operations use.
    """
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate

    # the state directory is part of the approval (F03), not an invocation detail
    approved_state_dir(anchor=anchor, supplied=state_dir)
    loaded = authority.load_operational_authority(root=Path(root))
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    producer_key = _read_key_file(producer_key_file,
                                  custodian=approved_custodian(root=Path(root)))
    report = authority.install_operational_boundary(
        root=Path(root), producer_hmac_key=producer_key,
        state_dir=Path(str(anchor["state_dir"])))
    if not hmac_compare(report["anchor_commitment_sha256"],
                        anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "installed_commitment")
    boundary = candidate.operational_boundary()
    if boundary is not candidate.operational_boundary():
        # the reader must return the SAME object; a second construction would be a
        # second authority, and every gate downstream compares by identity
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "boundary_identity")
    return {"report": report, "boundary": boundary}


def _same_file(left: Path, right: Path) -> bool:
    """Are these the same file on disk (not merely the same string)?"""
    try:
        return Path(left).resolve() == Path(right).resolve()
    except OSError:                                     # pragma: no cover - defensive
        return False


def _review_trust_reference(*, root: Path) -> dict | None:
    """R4/F03: the INDEPENDENT review trust reference, or ``None`` if it is absent.

    This document is how a reviewer establishes the expected digest WITHOUT reading the
    custodian's session and without trusting the package to describe itself. It is closed,
    it carries role PUBLIC facts only, and it is produced from the custodian's
    authenticated preparation by a separately authorized transfer whose ``transfer`` field
    must name that route -- so an ad-hoc copy is visible rather than silent.
    A reference written under ``/v1`` is refused by name (R6/F01): it predates the
    approved role identities and cannot say whose review it refers to.

    Absent is reported as absent. The reviewer refuses on ``None`` rather than inventing
    a reference, and nothing here can be satisfied by the package itself.
    """
    path = Path(root) / REVIEW_TRUST_REFERENCE_FILENAME
    if not path.is_file():
        return None
    reference = _read_closed_json(path, allowed=REVIEW_TRUST_REFERENCE_FIELDS,
                                  code=REFUSAL_REVIEW)
    if reference["schema_version"] in REVIEW_TRUST_REFERENCE_SUPERSEDED:
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_superseded_schema")
    if reference["schema_version"] != REVIEW_TRUST_REFERENCE_SCHEMA:
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_schema")
    # R6/F01: the reference names the reviewer SID it was established for, so a reference
    # minted for one principal cannot be used to sign as another.
    try:
        from term1_ai_worker import empirical_authority as authority_module

        authority_module.require_canonical_sid(
            reference["reviewer_sid"], code=REFUSAL_REVIEW, field="reviewer_sid")
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_reviewer_sid") from None
    if str(reference.get("transfer", "")) != REVIEW_TRUST_TRANSFER:
        # the reference must name the authorized transfer route it arrived by
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_transfer")
    for name in ("record_digest",):
        value = str(reference[name])
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise InterfaceRefusal(REFUSAL_REVIEW, f"reference_{name}_shape")
    # the reference is protected storage, under the store's own custodian
    verify_protected_file(path, custodian=approved_custodian(root=Path(root)))
    # and its evidence digest is re-derived here, from the document, so a reference whose
    # stated digest was edited is refused rather than trusted
    if not hmac_compare(str(reference["evidence_sha256"]),
                        review_evidence_digest(reference)):
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_evidence_digest")
    return reference


#: The fields of the reference that constitute the EVIDENCE the reviewer may re-derive.
REVIEW_EVIDENCE_FIELDS = ("record_digest", "anchor_commitment_sha256", "reviewer_id",
                          "authorization_id", "artifact_identity", "deployment_id",
                          "reference_status", "custody", "completion_decision",
                          "observation_classes", "sibling_sha256s", "marker_sha256",
                          # R6/F01: the reviewer IDENTITY is part of the evidence the
                          # reviewer re-derives, so a reference for another principal
                          # cannot be adopted by copying its digests.
                          "reviewer_sid")


def review_evidence_digest(document: Mapping[str, Any]) -> str:
    """R5/F03: ONE canonical digest over the reviewer-relevant evidence.

    Both sides compute it: the operator's reference states it, the reviewer re-derives it
    from the same fields and refuses a mismatch. It is deliberately NOT the package digest
    -- a digest copied out of the document being judged proves only that one author wrote
    both, which is the property Central asked to remove.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    view = {name: document.get(name) for name in REVIEW_EVIDENCE_FIELDS}
    canonical = evidence.ea.canonical_json(view)
    if isinstance(canonical, str):
        canonical = canonical.encode("utf-8")
    return hashlib.sha256(bytes(canonical)).hexdigest()


def reopen_public_authority(*, root: Path, anchor: Mapping[str, Any]) -> dict:
    """F01: what a REVIEWER-only operation may establish, with no secret at all.

    A reviewer is an independent role. Requiring it to hold the producer's HMAC key in
    order to verify public authority and sign an authenticated record would destroy the
    separation the whole contract rests on -- and Central named exactly that.

    So this establishes everything a reviewer needs and nothing else:

    * the protected store is loaded and verified natively (public material only);
    * the approved expectation is compared field by field;
    * the approval record is itself verified as protected storage;
    * the three role PUBLIC keys come from the store, which is the approved statement of
      who the roles are -- so a reviewer can check that its own key is the approved
      review-role key without any private material;
    * the producer HMAC key is reported ABSENT, so a caller cannot mistake this for an
      execution context.
    """
    from term1_ai_worker import empirical_authority as authority

    loaded = authority.load_operational_authority(root=Path(root))
    verified = verify_against_trust_anchor(authority=loaded, anchor=anchor)
    custodian = approved_custodian(root=Path(root))
    # R4/F04: the approval must be verified as protected storage by ITS REAL PATH. R2/R3
    # verified it only if a caller had attached ``anchor["__path__"]``, which the reviewed
    # loader never does -- so this was silently unestablished for every ordinary call.
    # If the caller knows the path, it must be the SAME file; there is no "skip" branch.
    supplied = anchor.get("__path__")
    approval_path = (Path(supplied) if supplied is not None
                     else Path(root) / TRUST_ANCHOR_FILENAME)
    if supplied is not None and not _same_file(Path(supplied), Path(approval_path)):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "approval_path_mismatch")
    approval_protection = _approval_protection(approval_path)
    public = {name: bytes.fromhex(loaded.anchor_store[name])
              for name, _role in authority.OPERATIONAL_PUBLIC_KEYS}
    return {"authority": loaded, "approval": verified,
            "custodian_sid": custodian, "public_keys": public,
            # R6/F01: the approved SID per role, from the VERIFIED store. This is the only
            # source a role-specific decision may read, and it is public material: knowing
            # that the reviewer is S-1-5-... grants nothing without the DACL and the key.
            "role_sids": loaded.role_sids(),
            "approval_protection": approval_protection,
            "approval_is_protected": approval_protection.get("verified") is True,
            "approval_path": str(approval_path),
            "review_trust_reference": _review_trust_reference(root=Path(root)),
            "producer_hmac_key": None, "execution_capable": False}


#: R6/F04: the filename a role-local PUBLIC AUTHORITY COPY is published under.
PUBLIC_AUTHORITY_COPY_FILENAME = "public_authority_copy.json"


def read_public_authority_copy(*, copy_path: Path, anchor: Mapping[str, Any],
                               require_protected: bool = True) -> dict:
    """R6/F04: establish approved PUBLIC authority from a copy, with NO private material.

    This is what an independent reviewer or issuer may do in its own process: read a copy
    of the store that was handed to it, re-derive the commitment, and require it to equal
    the digest in the APPROVAL it already holds. Three properties:

    * **no custodian directory** -- nothing here opens the store, the commitment, the
      session or any key file. The copy is the only input besides the approval;
    * **no trust in the copy** -- its content is judged by the approved digest, not by its
      own ``source_basis`` field;
    * **no private material** -- the copy holds public keys and identifiers, and the report
      says so. It is NOT an ``OperationalAuthority``: it cannot build a boundary, cannot
      install one, and cannot sign.

    ``require_protected`` records whether the caller also required the copy's container to
    be protected storage under its own approved ROLE SID. It defaults to True because "a
    copy in a world-writable directory" is not a custody claim. The SID always comes from
    the approval, never from a CLI argument.
    """
    from term1_ai_worker import empirical_authority as authority

    document = _read_closed_json(Path(copy_path),
                                 allowed=authority.PUBLIC_AUTHORITY_COPY_FIELDS,
                                 code=REFUSAL_PUBLIC_AUTHORITY)
    verified = authority.verify_public_authority_copy(
        document, approved_commitment_sha256=str(
            anchor["expected_anchor_commitment_sha256"]))
    # the copy's identity fields must be the APPROVED ones: a copy that reproduces the
    # commitment but names a different reviewer is not the approved authority either
    for role, field in authority.ROLE_SIDS:
        if not hmac_compare(verified["anchor_store"][field], str(anchor[field])):
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, f"copy_{field}")
    for field in ("commit", "tree", "deployment_id", "owner_id", "reviewer_id"):
        if not hmac_compare(verified["anchor_store"][field], str(anchor[field])):
            raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, f"copy_{field}")
    if dict(verified["anchor_store"]["artifact_identity"]) != dict(
            anchor["artifact_identity"]):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "copy_artifact_identity")
    report = dict(verified)
    report.update({"copy_path": str(copy_path),
                   "approval_path": str(anchor.get("__path__", "")),
                   "custodian_directory_read": False,
                   "producer_hmac_key": None, "execution_capable": False,
                   "protection_required": bool(require_protected)})
    return report


def _public_key_fields() -> tuple[str, ...]:
    """The three public-key field names, from the ONE authority-side definition."""
    from term1_ai_worker import empirical_authority as authority

    return tuple(name for name, _role in authority.OPERATIONAL_PUBLIC_KEYS)


def _role_sid_fields() -> tuple[tuple[str, str], ...]:
    """``(role, field)`` pairs, from the ONE authority-side definition."""
    from term1_ai_worker import empirical_authority as authority

    return tuple(authority.ROLE_SIDS)


def _review_trust_reference_from_copy(*, copy_path: Path) -> dict | None:
    """R6/F04: the review trust reference BESIDE the copy, or ``None``.

    A reviewer-only process has no right to the custodian's root, so the reference travels
    with the copy in the reviewer's own directory. The document is identical in shape and
    contents to the one beside the authority -- it is the same independently established
    document, copied by an authorized transfer -- but a reviewer that finds none says so
    rather than falling back to the custodian's directory.
    """
    candidate_path = Path(copy_path).with_name(REVIEW_TRUST_REFERENCE_FILENAME)
    if not candidate_path.is_file():
        return None
    reference = _read_closed_json(candidate_path,
                                  allowed=REVIEW_TRUST_REFERENCE_FIELDS,
                                  code=REFUSAL_REVIEW)
    if reference["schema_version"] in REVIEW_TRUST_REFERENCE_SUPERSEDED:
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_superseded_schema")
    if reference["schema_version"] != REVIEW_TRUST_REFERENCE_SCHEMA:
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_schema")
    if str(reference.get("transfer", "")) != REVIEW_TRUST_TRANSFER:
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_transfer")
    if not hmac_compare(str(reference["evidence_sha256"]),
                        review_evidence_digest(reference)):
        raise InterfaceRefusal(REFUSAL_REVIEW, "reference_evidence_digest")
    return reference


def phase_install(*, root: Path, session: Session, producer_key_file: Path,
                  state_dir: Path, anchor_path: Path) -> dict:
    """The ONE production install, from verified material only."""
    from term1_ai_worker import empirical_authority as authority

    session.load()
    session.require("authority")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)
    if Path(state_dir).resolve() != Path(anchor["state_dir"]).resolve():
        # the state directory is part of the approval, not an invocation detail
        raise InterfaceRefusal(REFUSAL_BINDING, "state_dir_not_approved")
    # R01: the boundary is re-established in THIS process, not inherited
    loaded = authority.load_operational_authority(root=root)
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    # F03: the producer key is read only after its container is verified as protected
    # storage, under the custodian the store itself establishes
    producer_key = _read_key_file(producer_key_file,
                                  custodian=approved_custodian(root=Path(root)))
    report = authority.install_operational_boundary(
        root=root, producer_hmac_key=producer_key, state_dir=Path(state_dir))
    if not hmac_compare(report["anchor_commitment_sha256"],
                        anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "installed_commitment")
    session.record("install", {"anchor_commitment_sha256":
                               report["anchor_commitment_sha256"],
                               "install_id": report["install_id"],
                               "commit": report["commit"], "tree": report["tree"],
                               "state_dir": str(Path(state_dir))})
    return {"phase": "install", **report}


# --------------------------------------------------------------------------- #
# Phase 4 — authorize (R03: authenticate, do not merely record)
# --------------------------------------------------------------------------- #

def phase_authorize(*, root: Path, session: Session, anchor_path: Path,
                    document_file: Path, captured_dir: Path,
                    producer_key_file: Path, state_dir: Path,
                    run_gate: Any = None) -> dict:
    """Authenticate the documents and mint the execution ticket. Executes nothing.

    R03: the OPR-01 version checked that three documents were non-empty and stored an
    id. That is *document presence*. This is *document authentication* plus
    *execution eligibility*, in the order the production gate enforces:

    ``authenticate_capture`` (producer HMAC, marker, six siblings vs the boundary
    target) → ``validate_policy`` (attested, in-window, role-separated) →
    ``verify_registry_entry`` (review-role signed, this artifact, this policy) →
    ``authorize_empirical_execution`` (the single custodian decision point, which
    re-verifies everything and derives the lane).

    Nothing is reserved here. The durable reservation happens inside the accepted
    orchestrator at execution time, which is the only place it may happen.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_verification as verification

    session.load()
    session.require("authority", "install")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    # F01: the boundary is RE-ESTABLISHED for THIS process, not inherited from the one
    # that ran ``install``. ``load_operational_authority`` verifies material; it does not
    # install, so without this line a fresh CLI process could not get past this point.
    boundary = establish_operational_boundary(
        root=root, anchor=anchor, producer_key_file=producer_key_file,
        state_dir=state_dir)["boundary"]
    # F03: the state directory the LATER phases will use is the approved one, checked
    # here so an operator learns it before any execution, not after
    approved_state_dir(anchor=anchor, supplied=state_dir)

    document = _read_closed_json(document_file,
                                 allowed=AUTHORIZATION_DOCUMENT_FIELDS,
                                 code=REFUSAL_PREREQUISITE)
    policy = _read_document_inside(document["policy"], "policy")
    registry = _read_document_inside(document["registry"], "registry")
    grant = _read_document_inside(document["authorization"], "authorization")

    # R03: the decision time is TRUSTED NOW, not a caller-selected historical instant.
    now = _trusted_now_utc()

    captured = _captured_inventory(captured_dir, anchor=anchor)
    # ---- 1. authenticated capture ----------------------------------------- #
    marker_sha256, siblings = candidate.authenticate_capture(
        captured=captured, boundary=boundary)
    # ---- 2. the ratified policy, against the boundary's review anchor ------ #
    validated_policy = candidate.validate_policy(policy, now_utc=now,
                                                 anchor=boundary.review_public)
    # ---- 3. the review-role signed registry entry -------------------------- #
    measured = verification.measure_runtime()
    candidate.verify_registry_entry(entry=registry, boundary=boundary,
                                    policy=validated_policy, now_utc=now,
                                    measured_runtime_versions=measured)
    # ---- 4. the single custodian decision point ---------------------------- #
    ticket = candidate.authorize_empirical_execution(
        expected_identity=anchor["artifact_identity"], captured=captured,
        grant=grant, registry_entry=registry, policy=validated_policy,
        now_utc=now, boundary=boundary, measured_runtime_versions=measured,
        custody=candidate.CUSTODY_NATIVE)

    facts = {
        "authorization_id": ticket.authorization_id,
        "ticket": {name: getattr(ticket, name) for name in TICKET_FIELDS},
        "ticket_sha256": _sha256({name: getattr(ticket, name)
                                  for name in TICKET_FIELDS}),
        "marker_sha256": marker_sha256,
        "sibling_sha256s": dict(siblings),
        "policy_digest": ticket.policy_digest,
        "registry_id": ticket.registry_id,
        "lane": ticket.lane,
        "artifact_origin": ticket.artifact_origin,
        "decided_at_utc": now,
        "expires_at_utc": str(grant.get("expires_at_utc", "")),
        "reserved": False,
        # R05: the three signed documents are persisted AT THEIR AUTHENTICATED VALUES,
        # each digest-bound. They are what the later phases hand back to the production
        # gates; re-reading the operator's file would reopen a window in which the
        # document on disk is not the document that was authenticated.
        "policy": dict(validated_policy),
        "policy_sha256": _sha256(dict(validated_policy)),
        "registry": dict(registry),
        "registry_sha256": _sha256(dict(registry)),
        "grant": dict(grant),
        "grant_sha256": _sha256(dict(grant)),
    }
    session.record("authorize", facts)
    return {"phase": "authorize",
            "authentication": "accepted_production_gate",
            "authorization_id": ticket.authorization_id,
            "lane": ticket.lane, "artifact_origin": ticket.artifact_origin,
            "policy_digest": ticket.policy_digest,
            "decided_at_utc": now,
            "reserved": False, "executed": False}


def canonical_review_digest(review: Mapping[str, Any]) -> str:
    """F04: the ONE production review digest, over the SIGNED review document.

    The defect Central named: the review phase digested ``REVIEW_FIELDS`` and the issue
    and verify phases digested whatever dictionary they had read, so the "same" digest
    was computed over two different objects. They agree only for an unsigned review --
    which is exactly the case that must never be accepted -- so the two phases could not
    have been consuming the same document.

    This contract is defined once, here, by the document the producer actually emits:
    ``REVIEW_FIELDS``, the closed signed-review schema, INCLUDING ``signature_b64``. The
    signature is part of the identity of a signed document: a review with a different
    signature is a different review. ``review_payload`` still excludes it, because it is
    the message the signature covers; these are two different questions and this
    function answers only the second.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    if not isinstance(review, Mapping):
        raise InterfaceRefusal(REFUSAL_REVIEW, "not_object")
    if set(review) != set(evidence.REVIEW_FIELDS):
        missing = sorted(set(evidence.REVIEW_FIELDS) - set(review))
        extra = sorted(set(review) - set(evidence.REVIEW_FIELDS))
        raise InterfaceRefusal(REFUSAL_REVIEW,
                               f"fields:missing={','.join(missing)}:"
                               f"extra={','.join(extra)}")
    if not str(review.get("signature_b64") or ""):
        raise InterfaceRefusal(REFUSAL_REVIEW, "unsigned")
    return _sha256({name: review[name] for name in evidence.REVIEW_FIELDS})


def _read_document_inside(value: Any, name: str) -> dict:
    """A signed document travels INLINE in the authorization file, as an object."""
    if not isinstance(value, Mapping) or not value:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"{name}_absent")
    return dict(value)


def _trusted_now_utc() -> str:
    """The current instant, RFC3339 UTC with a second resolution.

    R03: a caller cannot choose the time at which an authorization is judged current.
    """
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def approved_state_dir(*, anchor: Mapping[str, Any], supplied: Path) -> Path:
    """F03: the ONE canonical durable-state directory, from the approval.

    Every path that opens the consumption state or the completion ledger goes through
    here FIRST. The rule is not "same string": the supplied directory must resolve to the
    same canonical path, must not be a symlink, junction or any other reparse point on
    any component, and must exist. An alias therefore cannot reach the store, and a
    second directory cannot make one authorization usable twice -- the consumption state
    is the single-use gate, so a second state directory would be a second gate.
    """
    approved = Path(str(anchor["state_dir"]))
    supplied = Path(supplied)
    if _has_reparse_component(supplied):
        raise InterfaceRefusal(REFUSAL_BINDING, "state_dir_reparse_point")
    try:
        approved_resolved = approved.resolve(strict=True)
        supplied_resolved = supplied.resolve(strict=True)
    except OSError:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "state_dir_absent") from None
    if approved_resolved != supplied_resolved:
        raise InterfaceRefusal(REFUSAL_BINDING, "state_dir_not_approved")
    if not approved_resolved.is_dir():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "state_dir_not_directory")
    return approved_resolved


def _has_reparse_component(path: Path) -> bool:
    """True if ``path`` or any ancestor is a symlink / junction / reparse point."""
    current = Path(path)
    seen = 0
    while True:
        seen += 1
        if seen > 256:                                  # pragma: no cover - defensive
            return True
        try:
            if current.is_symlink():
                return True
            attributes = getattr(os.lstat(current), "st_file_attributes", 0)
        except OSError:
            # a missing component is a separate refusal; stop climbing
            return False
        if attributes & getattr(os, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def _approved_or_refuse(*, anchor: Mapping[str, Any], supplied: Path) -> Path:
    """``approved_state_dir`` with the F03 refusal code, for the call sites."""
    try:
        return approved_state_dir(anchor=anchor, supplied=supplied)
    except InterfaceRefusal as refusal:
        if refusal.detail in ("state_dir_not_approved", "state_dir_reparse_point"):
            raise InterfaceRefusal(REFUSAL_ALTERNATE_STATE, refusal.detail) from None
        raise


def approved_custodian(*, root: Path, anchor: Mapping[str, Any] | None = None) -> str:
    """F03/F06: the custodian identity, established from the protected store itself.

    The store's DACL is evaluated with its OWN owner as custodian
    (``_evaluate_store_dacl``), so the SID the store was verified under is the SID the
    other protected files must be verified under. Deriving it here means no caller can
    pick the principal that judges its own files.
    """
    from term1_ai_worker import empirical_authority as authority

    store = Path(root) / authority.ANCHOR_STORE_FILENAME
    if not store.is_file():
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, f"absent:{store.name}")
    try:
        report = authority.verify_protected_storage(store)
    except Exception as error:                          # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_ACCESS,
                               f"store_not_protected:"
                               f"{str(getattr(error, 'code', '') or type(error).__name__)}"
                               ) from None
    if report.get("verified") is not True:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "store_not_verified")
    sid = _owner_sid_of(store)
    if not (isinstance(sid, str) and sid):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "custodian_unavailable")
    return sid


def _owner_sid_of(path: Path) -> str:
    """The owner SID of a pinned handle, read through the accepted accessor."""
    from term1_ai_worker import windows_stage_security as security

    handle, _identity = security.open_pinned_readonly_handle(
        Path(path), is_directory=Path(path).is_dir(), expected_volume_serial=None)
    try:
        return str(security.inspect_handle_security_descriptor(handle).owner_sid)
    finally:
        security.close_win32_handle(handle)


def verify_protected_file(path: Path, *, custodian: str) -> dict:
    """F03/F06: the file is protected storage, by the accepted native policy."""
    from term1_ai_worker import empirical_authority as authority

    target = Path(path)
    if not target.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{target.name}")
    try:
        return authority.verify_protected_storage(target, custodian_sid=custodian,
                                                  is_directory=False)
    except Exception as error:                          # noqa: BLE001 - normalized
        code = str(getattr(error, "code", "") or type(error).__name__)
        raise InterfaceRefusal(REFUSAL_ACCESS, f"unprotected:{code}") from None


def _captured_inventory(captured_dir: Path, *, anchor: Mapping[str, Any]) -> dict:
    """The authorised capture, read from the approved artifact root (R03/R02).

    This is the ONE place the interface reads artifact bytes, and it is a separately
    gated owner operation: the directory must sit under the approved ``artifact_root``
    and the bytes are authenticated by the production verifier immediately afterwards.
    """
    from term1_ai_worker import captured_bundle

    directory = Path(captured_dir).resolve()
    approved = Path(anchor["artifact_root"]).resolve()
    try:
        directory.relative_to(approved)
    except ValueError:
        raise InterfaceRefusal(REFUSAL_BINDING, "capture_outside_approved_root") \
            from None
    if not directory.is_dir():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "capture_dir_absent")
    return {name: (directory / name).read_bytes()
            for name in sorted(captured_bundle.INVENTORY)}


# --------------------------------------------------------------------------- #
# Phase 5 — execute (R04: the real dispatcher, R05: the durable handoff)
# --------------------------------------------------------------------------- #

def phase_execute(*, root: Path, session: Session, anchor_path: Path,
                  captured_dir: Path, state_dir: Path, producer_key_file: Path,
                  native: Any = None, root_hint: Path | None = None) -> dict:
    """ONE native run through the accepted orchestrator. No retry, no fallback.

    R04: the OPR-01 version required an injected Python callable and therefore could
    never be reached from the command line. This version calls
    ``run_native_empirical_verification`` itself. The only injectable seam is
    ``native`` — the *operating-system* session (protected staging, restricted logon,
    Job Object), which cannot exist off Windows. It is labelled wherever it is supplied
    and it cannot switch the route to a portable leg.

    R09: the durable consumption state and completion ledger are the authoritative
    single-use gates. They are read BEFORE anything is launched, so deleting or editing
    the session JSON cannot make a burned authorization retryable.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    # ---- OPR-01-R3/F01: the process sequence, in the order it must happen ------- #
    # Central's F01. R2 read ``session.facts("authorize")`` FIRST -- and
    # ``Session.facts`` authenticates with ``operational_mac_key()``, which is read from
    # the boundary installed in THIS process. A fresh CLI process has no such boundary
    # yet, so the very first phase statement refused ``mac_key_absent`` before anything
    # had established the key it needed. The order below is the order Central specified,
    # and each step now happens only once the material it depends on exists.
    session.load()

    # (1) protected authority, and the independently approved expectation
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    # (2) the running reviewed code, measured in THIS process. A process that is not the
    # approved commit must not execute, and that is a fact about the code, not about the
    # session -- so it is established before any session claim is read.
    verify_running_source(anchor=anchor, source_root=root_hint)

    # (3) the approved state-directory binding. A second directory would be a second
    # single-use gate, which is the same authorization used twice.
    canonical_state_dir = _approved_or_refuse(anchor=anchor, supplied=state_dir)
    state_dir = canonical_state_dir

    # (4) the operational context: the verified boundary, re-established HERE, which is
    # what installs the MAC key steps (5) and (6) authenticate with.
    boundary = establish_operational_boundary(
        root=root, anchor=anchor, producer_key_file=producer_key_file,
        state_dir=state_dir)["boundary"]

    # (5) now -- and only now -- the session's authorization facts can be authenticated
    session.require("authorize", "install")
    if session.has("execute"):
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "session_records_execution")
    authorized = session.facts("authorize")
    if authorized.get("reserved") is not False:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authorization_already_reserved")

    authorization_id = str(authorized["authorization_id"])

    # ---- R09: the durable gates, read fresh --------------------------------- #
    state = candidate.LocalConsumptionState(state_dir=Path(state_dir))
    try:
        consumed = authorization_id in tuple(state.consumed())
        reserved = authorization_id in tuple(state.reserved())
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_RESULT, "state_unreadable") from None
    if consumed:
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "authorization_consumed")
    if reserved:
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "authorization_reserved")
    queue = ledger.CompletionLedger(Path(state_dir))
    if queue.decision_for(authorization_id):
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "ledger_holds_decision")

    ticket = _rebuild_ticket(authorized, anchor=anchor)

    # ---- R04: the native operating-system context --------------------------- #
    # R09 ordering: the context is acquired HERE, after every durable gate has passed.
    # Acquiring the worker credential before the single-use check would ask the operator
    # for a password to run something that is already known to be refused.
    native = _resolve_native(native)
    if native is None:
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "native_context_required")
    pair = native.pair
    password_buffer = native.password_buffer

    # the route carries the AUTHENTICATED documents (digest-checked against the
    # authorization phase), never a re-read of the operator's original file
    route = _ProductionRoute(
        boundary=boundary, identity=dict(anchor["artifact_identity"]),
        captured=_captured_inventory(captured_dir, anchor=anchor),
        authorization=_read_authorized_grant(session),
        registry=_read_authorized_document(session, "registry"),
        policy=_read_authorized_document(session, "policy"),
        # F03: the pins are measured in THIS process at the moment of execution. Passing
        # ``ticket.runtime`` here compared the requirement against the record that the
        # requirement had already been checked against -- a self-fulfilling comparison
        # that would report ``PINS_MATCH`` on any host, including an off-pin one.
        measured_runtime=verification.measure_runtime(),
        now_utc=_trusted_now_utc(), ticket=ticket)

    result = runner.run_native_empirical_verification(
        route=route, state=state, now_utc=route.now_utc,
        workdir=Path(state_dir) / "native", custody=candidate.CUSTODY_NATIVE,
        test_only=False, pair=pair, password_buffer=password_buffer)

    package = _build_result_package(
        result=result, boundary=boundary, launch=native, state_dir=Path(state_dir))
    # F06: the result is a protected-storage record, keyed with the operational ledger
    # key, so a later phase can tell THIS document from one edited by anyone who does
    # not hold it. An unkeyed digest of caller-readable facts proves only that the file
    # is internally consistent.
    path = _result_path(session)
    mac = record_mac(key=operational_mac_key(), domain="result", value=package)
    with _LockedRecord(path):
        _write_atomic(path, json.dumps(package, indent=2, sort_keys=True) + "\n")
    size = path.stat().st_size
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    session.record("execute", {
        "authorization_id": authorization_id,
        "result_path": str(path),
        "result_sha256": digest,
        "result_mac": mac,
        "result_bytes": size,
        "report_bytes_sha256": package["report_bytes_sha256"],
        "completion_decision": package["completion"]["decision"],
        "completion_phase": package["completion"]["phase"],
        "intermediate_record_digest": package["intermediate_record_digest"],
        "test_only_run": package["test_only_run"],
        "attempts": 1,
    })
    return {"phase": "execute", "authorization_id": authorization_id,
            "attempts": 1, "result_path": str(path),
            "result_sha256": digest, "result_bytes": size,
            "completion": package["completion"],
            "test_only_run": package["test_only_run"]}


class _DeferredNative:
    """Acquire the native context at the moment it is needed, not at dispatch (R09).

    ``main`` cannot know whether the session's durable gates will refuse, so it hands over
    a zero-argument provider and this phase calls it only after they have passed. It wraps
    exactly one callable and exposes no other capability.
    """

    __slots__ = ("_provider",)

    def __init__(self, provider: Any) -> None:
        self._provider = provider

    def acquire(self) -> Any:
        return self._provider()


def _resolve_native(native: Any) -> Any:
    """Resolve a deferred provider; an already-acquired context passes through."""
    if isinstance(native, _DeferredNative):
        return native.acquire()
    return native


class _ProductionRoute:
    """The route ``run_native_empirical_verification`` requires, built from the handoff.

    Every attribute is either re-read from an authenticated document or re-derived from
    the authority; nothing is taken from the session file's prose. It exposes exactly the
    attributes the orchestrator reads, so it cannot smuggle an extra capability in.
    """

    __slots__ = ("boundary", "identity", "captured", "authorization", "registry",
                 "policy", "measured_runtime", "now_utc", "ticket")

    def __init__(self, *, boundary: Any, identity: Mapping[str, Any],
                 captured: Mapping[str, bytes], authorization: Mapping[str, Any],
                 registry: Mapping[str, Any], policy: Mapping[str, Any],
                 measured_runtime: Mapping[str, str], now_utc: str,
                 ticket: Any) -> None:
        self.boundary = boundary
        self.identity = dict(identity)
        self.captured = dict(captured)
        self.authorization = dict(authorization)
        self.registry = dict(registry)
        self.policy = dict(policy)
        self.measured_runtime = dict(measured_runtime)
        self.now_utc = str(now_utc)
        self.ticket = ticket


def _rebuild_ticket(authorized: Mapping[str, Any], *, anchor: Mapping[str, Any]) -> Any:
    """Rebuild the authenticated ticket from the authorization phase's closed facts.

    A ticket holds no secret: it is the RESULT of the gate. Rebuilding it here is only
    acceptable because (a) it is digest-bound in the session, and (b) the orchestrator
    re-runs the whole gate against the boundary before it uses it.
    """
    from term1_ai_worker import empirical_candidate as candidate

    facts = dict(authorized.get("ticket") or {})
    if set(facts) != set(TICKET_FIELDS):
        raise InterfaceRefusal(REFUSAL_RESULT, "ticket_fields")
    if not hmac_compare(_sha256(facts), str(authorized.get("ticket_sha256", ""))):
        raise InterfaceRefusal(REFUSAL_RESULT, "ticket_digest")
    if dict(facts["artifact_identity"]) != dict(anchor["artifact_identity"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "ticket_artifact")
    if facts["test_boundary"] is not False:
        raise InterfaceRefusal(REFUSAL_BINDING, "ticket_test_only")
    return candidate.EmpiricalExecutionTicket(
        lane=facts["lane"], artifact_origin=facts["artifact_origin"],
        artifact_identity=dict(facts["artifact_identity"]),
        marker_sha256=facts["marker_sha256"],
        sibling_sha256s=dict(facts["sibling_sha256s"]),
        policy_digest=facts["policy_digest"],
        authorization_id=facts["authorization_id"],
        high_water_seq=int(facts["high_water_seq"]), runtime=dict(facts["runtime"]),
        registry_id=facts["registry_id"], test_boundary=bool(facts["test_boundary"]),
        runtime_pinned=bool(facts["runtime_pinned"]),
        custody=facts["custody"])


def _read_authorized_document(session: Session, name: str) -> dict:
    """A signed document from the authorization phase, checked against its digest."""
    facts = session.facts("authorize")
    document = facts.get(name)
    digest = facts.get(f"{name}_sha256")
    if not isinstance(document, Mapping) or not document:
        raise InterfaceRefusal(REFUSAL_RESULT, f"{name}_not_persisted")
    if not hmac_compare(_sha256(dict(document)), str(digest or "")):
        raise InterfaceRefusal(REFUSAL_RESULT, f"{name}_substituted")
    return dict(document)


def _read_authorized_grant(session: Session) -> dict:
    return _read_authorized_document(session, "grant")


def _grant_for(grant: Mapping[str, Any]) -> dict:
    return dict(grant)


def _result_path(session: Session) -> Path:
    return session.path.with_name(session.path.stem + ".result.json")


# --------------------------------------------------------------------------- #
# R05 — the closed, digest-bound execution-result handoff
# --------------------------------------------------------------------------- #

def _build_result_package(*, result: Mapping[str, Any], boundary: Any,
                          launch: Any, state_dir: Path) -> dict:
    """Publish what the downstream phases need, and nothing that must not travel.

    R05. Every field is one of:

    * a measured fact from the completed run (report identity, digest, length, PID
      provenance, the intermediate record, the declaration, cleanup);
    * a durable fact re-read from the ledger and the consumption state at the moment of
      writing;
    * the authenticated ticket's facts.

    Explicitly ABSENT: the producer HMAC key, the reservation secrets, any private key,
    any credential, raw captured bytes and raw model bytes. The report BYTES are not
    carried either — only their digest, which is what downstream verification compares.
    """
    from term1_ai_worker import empirical_ledger as ledger

    ticket = result["ticket"]
    completion = dict(result.get("completion") or {})
    authorization_id = str(getattr(ticket, "authorization_id", ""))
    queue = ledger.CompletionLedger(Path(state_dir))
    entry = queue.decision_for(authorization_id) or {}
    record = dict(result.get("intermediate_record") or {})
    observations = dict(result.get("native_observations") or {})
    report = dict(result.get("worker_report") or {})

    package = {
        "schema_version": RESULT_SCHEMA,
        "anchor_commitment_sha256": str(boundary.anchor_commitment_sha256),
        "authorization_id": authorization_id,
        "ticket": ({name: getattr(ticket, name) for name in TICKET_FIELDS}),
        "ticket_sha256": _sha256({name: getattr(ticket, name)
                                  for name in TICKET_FIELDS}),
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        "report_bytes_sha256": str(result.get("report_bytes_sha256", "")),
        "report_bytes_len": int(result.get("report_bytes_len") or 0),
        "worker_report_identity": dict(report.get("identity") or {}),
        "worker_report_sibling_sha256s": dict(report.get("sibling_sha256s") or {}),
        "native_observations": observations,
        "observation_classes": dict(observations.get("observation_classes") or {}),
        "intermediate_record": record,
        "intermediate_record_digest": _sha256(record),
        "execution_declaration": _closed_declaration(result),
        "completion": completion,
        "completion_ledger_entry": entry,
        "completion_ledger_entry_sha256": _sha256(entry),
        # F05: the terminal state is READ from the durable stores at this instant, never
        # asserted. R1 wrote ``consumed: True, still_reserved: False`` as literals, which
        # is a claim about the state rather than a reading of it -- and a package that
        # asserts its own success cannot be contradicted by the store it claims to quote.
        "terminal_state": _terminal_state(
            state_dir=Path(state_dir), authorization_id=authorization_id,
            ledger_entry=entry),
        "reservation": dict(result.get("reservation") or {}),
        # F05: the proof's identity is the PROOF. R1 hashed ``{"present": true}``, which
        # is the same digest for every reservation ever made and therefore identifies
        # nothing. The proof itself is a closed, digestible document; its digest is taken
        # over it, and an absent proof refuses instead of hashing its own absence.
        "reservation_proof_sha256": _reservation_proof_digest(
            result, authorization_id=authorization_id),
        "cleanup": dict(result.get("cleanup") or {}),
        "cleanup_verified": bool(result.get("cleanup_verified")),
        "review_inputs": {
            "record_keys": sorted(record),
            "record_digest": _sha256(record),
            "reviewer_id": str(boundary.reviewer_id),
            "owner_id": str(boundary.owner_id),
            "marker_sha256": str(record.get("marker_sha256", "")),
        },
        "test_only_run": bool(result.get("test_only_run", True)),
        # the substitution the operator must be able to SEE, stated in the artifact
        "operating_system_substitutions": list(
            getattr(launch, "substitutions", ()) or ()),
    }
    if set(package) != set(RESULT_FIELDS):
        # the closed contract is checked at construction, so a field added by accident
        # is a refusal here rather than a surprise in a downstream reader
        raise InterfaceRefusal(REFUSAL_RESULT, "package_fields")
    for forbidden in ("producer_hmac_key", "password", "password_buffer",
                      "captured", "report_bytes", "private_key"):
        if forbidden in package:                        # pragma: no cover - guard
            raise InterfaceRefusal(REFUSAL_RESULT, f"forbidden_field:{forbidden}")
    return package


def _record_identity_view(package: Mapping[str, Any]) -> dict:
    """F05: the identity and sibling set the REVIEWED record carries.

    These are the values the reviewer signed (``review_completed_run`` reads them off the
    record), so they are the only ones the accepted verifier can legitimately compare
    against. The worker report's identity is a different document with a wider key set.
    """
    record = dict(package.get("intermediate_record") or {})
    identity = record.get("identity")
    siblings = record.get("sibling_sha256s")
    if not isinstance(identity, Mapping) or not identity:
        raise InterfaceRefusal(REFUSAL_RESULT, "record_identity_absent")
    if not isinstance(siblings, Mapping) or not siblings:
        raise InterfaceRefusal(REFUSAL_RESULT, "record_siblings_absent")
    # F05: the reviewer signs the BOUND identity -- the ten ticket keys PLUS the marker
    # digest -- because ``_build_intermediate_record`` projects ``BOUND_IDENTITY_KEYS``
    # from the worker report, and the accepted verifier reads the marker OUT of that
    # block and compares it separately. Both halves of the comparison are therefore built
    # from the reviewed record here, which is the document the reviewer actually signed.
    view = dict(identity)
    view["marker_sha256"] = str(record.get("marker_sha256")
                                or view.get("marker_sha256") or "")
    return {"identity": view, "sibling_sha256s": dict(siblings)}


def _recorded_custody(package: Mapping[str, Any]) -> str:
    """F05: the custody class the REVIEWED record states, or a refusal.

    The intermediate record is what the reviewer signed, so its custody is the one the
    downstream contract is entitled to compare. If it is absent or outside the accepted
    class set, the reconstruction refuses instead of substituting a default.
    """
    from term1_ai_worker import empirical_declaration as declaration

    record = dict(package.get("intermediate_record") or {})
    custody = str(record.get("custody") or "")
    if custody not in declaration.CUSTODY_CLASSES:
        raise InterfaceRefusal(REFUSAL_RESULT, "recorded_custody_absent")
    return custody


def _recorded_completion_instant(package: Mapping[str, Any]) -> str:
    """F05: the instant the COMPLETION recorded, read from the ledger entry.

    ``finish`` writes ``now_utc`` into its entry and that entry is in this package; the
    record's own ``completed_at_utc`` is the fallback because the completion site and the
    record are built from the same instant. Neither value is derived from the clock in
    this process: an issuance that re-read the clock would describe a different moment
    from the one the ledger recorded.
    """
    entry = dict(package.get("completion_ledger_entry") or {})
    recorded = str(entry.get("now_utc") or "")
    if not recorded:
        recorded = str(dict(package.get("intermediate_record") or {}).get(
            "completed_at_utc") or "")
    if not recorded:
        raise InterfaceRefusal(REFUSAL_RESULT, "recorded_completion_absent")
    return recorded


def _reservation_proof_digest(result: Mapping[str, Any], *,
                             authorization_id: str) -> str:
    """F05: identify the reservation PROOF, which is the keyed receipt itself.

    R1 hashed ``{"present": bool(...)}``, one digest for every reservation ever made --
    an identity that identified none of them. The proof is not a separate document: the
    receipt ``LocalConsumptionState.reserve`` mints *is* the proof (same schema, same
    ``receipt_key_id``, same MAC), and the orchestrator returns it as ``reservation``.
    Its identity is therefore a digest over that receipt, and it refuses unless the
    receipt carries a MAC and names THIS authorization -- a re-minted receipt for another
    reservation, or an unkeyed stub, is not a proof of this one.
    """
    receipt = result.get("reservation")
    if not isinstance(receipt, Mapping) or not receipt:
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_absent")
    receipt = dict(receipt)
    material = receipt.get("reservation")
    if not isinstance(material, Mapping) or not material:
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_malformed")
    if not str(receipt.get("mac") or ""):
        # a receipt without its MAC is the unkeyed stub R1 hashed
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_unkeyed")
    if not str(receipt.get("receipt_key_id") or ""):
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_key_id_absent")
    if str(material.get("authorization_id") or "") != str(authorization_id):
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_other_authorization")
    if str(result.get("reservation_authorization_id") or "") != str(authorization_id):
        raise InterfaceRefusal(REFUSAL_RESULT, "reservation_proof_identity_disagreement")
    return _sha256(receipt)


def _terminal_state(*, state_dir: Path, authorization_id: str,
                    ledger_entry: Mapping[str, Any]) -> dict:
    """F05: the terminal authorization state, READ from the durable stores.

    The consumption state and the completion ledger are the single-use gates, so they are
    also the only authority on whether an authorization ended up consumed, still
    reserved, or neither. This reads them; it does not restate an expectation.
    """
    from term1_ai_worker import empirical_candidate as candidate

    state = candidate.LocalConsumptionState(state_dir=Path(state_dir))
    consumed = authorization_id in tuple(state.consumed())
    reserved = authorization_id in tuple(state.reserved())
    return {
        "authorization_id": str(authorization_id),
        "consumed": bool(consumed),
        "still_reserved": bool(reserved),
        "ledger_decision": (dict(ledger_entry) or {}).get("decision"),
        "ledger_executed": (dict(ledger_entry) or {}).get("executed"),
        "source": "local_consumption_state_and_completion_ledger",
    }


def _closed_declaration(result: Mapping[str, Any]) -> dict:
    """The run's execution declaration, refused unless it is the CLOSED document.

    R05's exclusion list is not enough on its own: a handoff field also has to be the
    thing the declaration builder produced, or a later phase could read a fact that was
    never declared.
    """
    declaration = result.get("execution_declaration") or result.get("declaration") or {}
    if not isinstance(declaration, Mapping) or set(declaration) != set(
            DECLARATION_FIELDS):
        raise InterfaceRefusal(REFUSAL_RESULT, "declaration_fields")
    return dict(declaration)


def load_result_package(session: Session, *, anchor: Mapping[str, Any]) -> dict:
    """Re-open the handoff and re-derive its bindings against the live authority."""
    facts = session.facts("execute")
    path = Path(str(facts.get("result_path", "")))
    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_RESULT, "result_absent")
    raw = path.read_bytes()
    if not hmac_compare(hashlib.sha256(raw).hexdigest(),
                        str(facts.get("result_sha256", ""))):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_digest")
    package = json.loads(raw.decode("utf-8"))
    # F06: the handoff's identity is the KEYED mac the execution wrote, under the
    # operational ledger key. A file whose digest a session also quotes proves only that
    # the two agree; an editor who can write both cannot mint this.
    if not hmac_compare(str(facts.get("result_mac", "")),
                        record_mac(key=operational_mac_key(), domain="result",
                                   value=package)):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_identity")
    if not isinstance(package, dict) or set(package) != set(RESULT_FIELDS):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_fields")
    if package["schema_version"] != RESULT_SCHEMA:
        raise InterfaceRefusal(REFUSAL_RESULT, "result_schema")
    if package["anchor_commitment_sha256"] != \
            anchor["expected_anchor_commitment_sha256"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "result_authority")
    if package["commit"] != anchor["commit"] or package["tree"] != anchor["tree"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "result_code_identity")
    if package["deployment_id"] != anchor["deployment_id"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "result_deployment")
    if not hmac_compare(package["ticket_sha256"],
                        _sha256(dict(package["ticket"]))):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_ticket")
    if not hmac_compare(package["intermediate_record_digest"],
                        _sha256(dict(package["intermediate_record"]))):
        # the record the reviewer is about to sign is the record that was produced
        raise InterfaceRefusal(REFUSAL_RESULT, "result_record")
    if not hmac_compare(package["completion_ledger_entry_sha256"],
                        _sha256(dict(package["completion_ledger_entry"]))):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_ledger")
    if set(dict(package["execution_declaration"])) != set(DECLARATION_FIELDS):
        raise InterfaceRefusal(REFUSAL_RESULT, "result_declaration")
    return package


# --------------------------------------------------------------------------- #
# Phase 6a — review-prepare (CUSTODIAN side)
# --------------------------------------------------------------------------- #

#: R4/F03: the REVIEW PACKAGE the custodian hands the independent reviewer. It carries
#: the reviewed record and every public fact the reviewer judges -- and NO producer-keyed
#: identity, so possessing it confers no access to the custodian's MAC context.
REVIEW_PACKAGE_SCHEMA = "term1.a2.review-package/v2"
REVIEW_PACKAGE_FIELDS = ("schema_version", "commit", "tree", "deployment_id",
                         "anchor_commitment_sha256", "owner_id", "reviewer_id",
                         "authorization_id", "record", "record_digest",
                         "artifact_identity", "sibling_sha256s", "marker_sha256",
                         "custody", "observation_classes", "reference_status",
                         "reference_evidence_sha256", "completion_decision",
                         "issued_at_utc")
#: R4/F03: the independently authenticated EXPECTATION. Only the digest the reviewer must
#: know before it reads the package is not enough on its own -- but the rest is deliberately
#: NOT here: an expectation carrying the whole package could be swapped for a second copy
#: of it and would prove nothing. ``review_trust_reference`` is the third, external anchor.
REVIEW_EXPECTATION_SCHEMA = "term1.a2.review-expectation/v2"
REVIEW_EXPECTATION_FIELDS = ("schema_version", "record_digest",
                             "anchor_commitment_sha256", "reviewer_id",
                             "authorization_id")
#: R4/F03: the INDEPENDENT REVIEW TRUST REFERENCE -- the document the reviewer must
#: establish outside the package. It is role PUBLIC material only, produced from the
#: custodian's authenticated preparation by an explicit, separately authorized transfer,
#: and it binds the one digest that decides whether the package is the reviewed record.


def _register_genuine_root(*, root: Path, anchor: Mapping[str, Any]) -> str:
    """Register the VERIFIED operational root, from the loader's own object (R06/R07).

    An ``AuthorityProvenance`` can only be minted genuine for a root that was registered
    from verified operational material -- a module global or a typed digest is not
    material. This is that registration: the loader re-derives the commitment from the
    store it carries, and only then is the digest registered. Nothing here can be
    supplied by a caller, and nothing here needs a secret: it reads PUBLIC material.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import empirical_authority as authority

    loaded = authority.load_operational_authority(root=Path(root))
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    registered = evidence.register_verified_operational_root(loaded)
    if not hmac_compare(registered, anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "registered_commitment_not_approved")
    return registered


def phase_review_prepare(*, root: Path, session: Session, anchor_path: Path,
                         producer_key_file: Path, state_dir: Path,
                         output: Path, expectation_output: Path,
                         source_root: Path | None = None) -> dict:
    """The CUSTODIAN authenticates the handoff and writes the reviewer's inputs.

    Central's R4/F03, custodian side. This is the only place the producer-keyed identity
    can be checked, because it is the only side that holds the key:

    * the operational context is re-established in THIS process (F01 order);
    * the running reviewed code is measured;
    * the durable state directory is the approved one;
    * the ACTUAL result is authenticated by ``load_result_package`` -- the producer-keyed
      handoff identity is verified here and not delegated;
    * the actual durable terminal state is reconciled against the handoff;
    * two closed documents are emitted: the REVIEW PACKAGE (what the reviewer judges) and
      the REVIEW EXPECTATION (the one digest it must know independently).

    The preparation itself is preserved in the custodian's own protected session, under
    the custodian MAC -- which is exactly why the reviewer never reads that session.
    """
    session.load()

    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)
    # ``root`` is the AUTHORITY store's directory; the reviewed CODE lives at
    # ``source_root``. Passing one for the other asks git to measure a temp directory.
    verify_running_source(anchor=anchor, source_root=source_root)
    state_dir = _approved_or_refuse(anchor=anchor, supplied=state_dir)
    establish_operational_boundary(root=root, anchor=anchor,
                                   producer_key_file=producer_key_file,
                                   state_dir=state_dir)

    session.require("execute")
    # this is the check that needs the producer key; it happens once, here, by its holder
    package = load_result_package(session, anchor=anchor)
    record = dict(package["intermediate_record"])
    if set(record) != set(RECORD_KEYS):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_fields")
    digest = _sha256(record)
    if not hmac_compare(digest, package["intermediate_record_digest"]):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_digest_disagreement")

    # ---- the ACTUAL durable terminal state, reconciled against the handoff --------- #
    ledger = __import__("term1_ai_worker.empirical_ledger", fromlist=["x"])
    queue = ledger.CompletionLedger(Path(state_dir))
    decision = queue.decision_for(str(package["authorization_id"]))
    if not decision:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "no_completion_decision")
    recorded_decision = str(package["completion"]["decision"])
    if str(decision.get("decision", "")) != recorded_decision:
        # the handoff names a decision the durable ledger does not hold
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "completion_decision_disagreement")

    # ---- R5/F03: the MANDATORY disposition, not merely an agreeing one ---------- #
    # Agreement between the handoff and the ledger is necessary and not sufficient. A
    # genuine review request may only be prepared for an authorization that actually
    # COMMITTED, is recorded as EXECUTED, and is CONSUMED -- and is no longer reserved.
    # Two documents agreeing on "BURNED" is a consistent description of a run that must
    # never be reviewed, so the decision VALUE is checked, not just its consistency.
    if recorded_decision != ledger.COMMITTED:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "completion_decision_not_committed")
    if decision.get("executed") is not True:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "completion_not_recorded_executed")
    disposition = _terminal_state(state_dir=Path(state_dir),
                                  authorization_id=str(package["authorization_id"]),
                                  ledger_entry=decision)
    if disposition["still_reserved"]:
        # a reservation that never closed is not a completed consumed run
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authorization_still_reserved")
    if not disposition["consumed"]:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authorization_not_consumed")

    review_package = {
        "schema_version": REVIEW_PACKAGE_SCHEMA,
        "commit": anchor["commit"], "tree": anchor["tree"],
        "deployment_id": anchor["deployment_id"],
        "anchor_commitment_sha256": anchor["expected_anchor_commitment_sha256"],
        "owner_id": anchor["owner_id"], "reviewer_id": anchor["reviewer_id"],
        "authorization_id": str(package["authorization_id"]),
        "record": record, "record_digest": digest,
        "artifact_identity": dict(record["identity"]),
        "sibling_sha256s": dict(record["sibling_sha256s"]),
        "marker_sha256": str(record["marker_sha256"]),
        "custody": str(_recorded_custody(package)),
        "observation_classes": dict(package["observation_classes"]),
        "reference_status": str(record.get("reference_status", "NOT_AVAILABLE")),
        "reference_evidence_sha256": record.get("reference_evidence_sha256"),
        # R5/F03: the terminal decision travels in the package, so the reference can bind
        # it and the reviewer can compare the two without reading the custodian's ledger
        "completion_decision": recorded_decision,
        "issued_at_utc": _trusted_now_utc(),
    }
    expectation = {
        "schema_version": REVIEW_EXPECTATION_SCHEMA,
        "record_digest": digest,
        "anchor_commitment_sha256": anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": str(anchor["reviewer_id"]),
        "authorization_id": str(package["authorization_id"]),
    }
    with _LockedRecord(output):
        _write_atomic(output, json.dumps(review_package, indent=2,
                                        sort_keys=True) + "\n")
    with _LockedRecord(expectation_output):
        _write_atomic(expectation_output,
                      json.dumps(expectation, indent=2, sort_keys=True) + "\n")
    session.record("review-prepare", {
        "record_digest": digest,
        "package_path": str(output),
        "expectation_path": str(expectation_output),
        "authorization_id": str(package["authorization_id"]),
        "completion_decision": recorded_decision,
        "signed": False, "reviewer_id": anchor["reviewer_id"]})
    return {"phase": "review-prepare", "record_digest": digest,
            "canonical": "a2_seam_evidence.ea.canonical_json",
            "package_path": str(output), "expectation_path": str(expectation_output),
            "handoff_authenticated": True, "terminal_state_reconciled": True,
            "terminal_disposition": "COMMITTED_EXECUTED_CONSUMED",
            "reviewer_needs_producer_key": False, "signed": False}


# --------------------------------------------------------------------------- #
# Phase 7 — review (INDEPENDENT REVIEWER side; separate process, no producer secret)
# --------------------------------------------------------------------------- #

def phase_review(*, root: Path, anchor_path: Path, package_file: Path,
                 expectation_file: Path, reviewer_key_file: Path, reviewer_id: str,
                 reviewed_at_utc: str, output: Path,
                 source_root: Path | None = None,
                 public_authority_copy: Path | None = None) -> dict:
    """The independent reviewer verifies and signs -- with NO producer secret (R4/F01-F03).

    What changed from R3, and why it had to:

    * R3 read the custodian's SESSION (``session.facts("review-prepare")``). That call
      authenticates with ``operational_mac_key()``, the producer key of a boundary
      installed in the custodian's process. A reviewer process has no such boundary, so
      its very first statement refused. The contradiction Central named was real.
    * R4's reviewer reads **two documents and nothing else**: the REVIEW PACKAGE and the
      REVIEW EXPECTATION. It never opens the session, so it never needs the MAC context.

    The authentication it uses instead is its own role's:

    * the authority root is verified as protected storage under its own custodian;
    * the independent review TRUST REFERENCE -- a small document of ROLE PUBLIC digests
      established outside the package -- is read and verified as protected storage;
    * the EXPECTATION must match that reference exactly, and must name this reviewer and
      this authorization;
    * the PACKAGE's ``record_digest`` must equal the EXPECTATION's, so the digest the
      reviewer judges arrives from a second, independent source rather than travelling
      inside the document it validates;
    * the package must match the reference's approved code identity and artifact identity.

    Then it establishes public authority (no secret), checks that its own key IS the
    approved review role, signs the existing ``REVIEW_FIELDS`` document, and verifies that
    signature with the accepted verifier.

    R6/F04: ``public_authority_copy`` is the ROLE-LOCAL route. When it is supplied, the
    reviewer establishes the approved public authority from a published copy of the store
    and the digest in its own approval, and never opens the custodian's directory at all
    (``public_authority_source = PUBLIC_AUTHORITY_COPY``). When it is absent the caller
    must be the custodian context, and the report says so
    (``public_authority_source = CUSTODIAN_PROTECTED_STORE``). The two are reported
    differently because they ARE different, and a report that called both "public
    authority" would hide the distinction Central asked to see.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner

    anchor = load_trust_anchor(anchor_path)
    if reviewer_id != anchor["reviewer_id"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_id_not_approved")
    if reviewer_id == anchor["owner_id"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_is_owner")
    # the running reviewed code, measured in the REVIEWER's process
    verify_running_source(anchor=anchor, source_root=source_root)

    # ---- public authority (no producer secret) ------------------------------- #
    if public_authority_copy is not None:
        # R6/F04: the ROLE-LOCAL route. No custodian directory, no key, no session: the
        # copy plus the approved commitment. ``reopen_public_authority`` is NOT called, so
        # nothing under the custodian's root is even opened.
        copy = read_public_authority_copy(copy_path=Path(public_authority_copy),
                                          anchor=anchor)
        store = copy["anchor_store"]
        public = {
            "authority": None,
            "approval": {"trust_anchor_verified": True,
                         "anchor_commitment_sha256": copy[
                             "anchor_commitment_sha256"],
                         "approval_basis": anchor["approval_basis"],
                         "approved_at_utc": anchor["approved_at_utc"]},
            "custodian_sid": store["custodian_sid"],
            "public_keys": {name: bytes.fromhex(store[name])
                            for name in _public_key_fields()},
            "role_sids": {role: store[field]
                          for role, field in _role_sid_fields()},
            "approval_protection": {"verified": None,
                                    "basis": "not_opened_by_the_reviewer"},
            "approval_is_protected": True,
            "approval_path": str(anchor.get("__path__", "")),
            "review_trust_reference": _review_trust_reference_from_copy(
                copy_path=Path(public_authority_copy)),
            "public_authority_source": "PUBLIC_AUTHORITY_COPY",
            "public_authority_copy": copy,
            "producer_hmac_key": None, "execution_capable": False}
    else:
        public = reopen_public_authority(root=Path(root), anchor=anchor)
        public["public_authority_source"] = "CUSTODIAN_PROTECTED_STORE"
    if public["producer_hmac_key"] is not None:      # pragma: no cover - invariant
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "reviewer_holds_producer_key")
    if public["review_trust_reference"] is None:
        raise InterfaceRefusal(REFUSAL_REVIEW, "review_trust_reference_absent")
    reference = public["review_trust_reference"]

    package = _read_closed_json(package_file, allowed=REVIEW_PACKAGE_FIELDS,
                                code=REFUSAL_REVIEW)
    expectation = _read_closed_json(expectation_file,
                                    allowed=REVIEW_EXPECTATION_FIELDS,
                                    code=REFUSAL_REVIEW)

    # ---- the expectation must be the one the INDEPENDENT reference names ----- #
    if not hmac_compare(str(expectation["record_digest"]),
                        str(reference["record_digest"])):
        raise InterfaceRefusal(REFUSAL_REVIEW, "expectation_not_the_referenced_one")
    if not hmac_compare(str(expectation["reviewer_id"]), str(reference["reviewer_id"])):
        raise InterfaceRefusal(REFUSAL_REVIEW, "expectation_reviewer")
    if not hmac_compare(str(expectation["authorization_id"]),
                        str(reference["authorization_id"])):
        raise InterfaceRefusal(REFUSAL_REVIEW, "expectation_authorization")
    if not hmac_compare(str(expectation["anchor_commitment_sha256"]),
                        anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "expectation_authority")

    # ---- the package must be the record the expectation describes ------------ #
    if not hmac_compare(str(package["record_digest"]),
                        str(reference["record_digest"])):
        # the digest inside the document does not agree with the independently
        # established reference: the document was substituted, or edited
        raise InterfaceRefusal(REFUSAL_REVIEW, "package_digest_not_the_referenced_one")
    record = dict(package["record"])
    if set(record) != set(RECORD_KEYS):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_fields")
    digest = _sha256(record)
    if not hmac_compare(digest, str(reference["record_digest"])):
        # the record does not hash to the referenced digest, whatever it claims
        raise InterfaceRefusal(REFUSAL_RESULT, "record_not_the_referenced_one")
    if not hmac_compare(digest, str(package["record_digest"])):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_digest_disagreement")
    for name, expected in (("anchor_commitment_sha256",
                            anchor["expected_anchor_commitment_sha256"]),
                           ("commit", anchor["commit"]), ("tree", anchor["tree"]),
                           ("deployment_id", anchor["deployment_id"]),
                           ("reviewer_id", str(anchor["reviewer_id"])),
                           ("owner_id", str(anchor["owner_id"]))):
        if not hmac_compare(str(package[name]), str(expected)):
            raise InterfaceRefusal(REFUSAL_BINDING, f"package_{name}")
    if not hmac_compare(str(reference["anchor_commitment_sha256"]),
                        anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "review_reference_not_approved")
    # R4/F03: the reviewer re-derives the record's INTERNAL bindings itself. The package
    # carries the record and the artifact identity as separate fields, so a package whose
    # identity was edited no longer agrees with the record it encloses -- and the reviewer
    # refuses it here rather than signing a record whose own digest it never re-checked.
    if dict(package["artifact_identity"]) != dict(record.get("identity", {})):
        raise InterfaceRefusal(REFUSAL_BINDING, "package_artifact_identity")
    if dict(package["sibling_sha256s"]) != dict(record.get("sibling_sha256s", {})):
        raise InterfaceRefusal(REFUSAL_BINDING, "package_sibling_sha256s")
    if not hmac_compare(str(package["marker_sha256"]), str(record["marker_sha256"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "package_marker_sha256")
    if str(package["custody"]) != str(record.get("custody", "")):
        raise InterfaceRefusal(REFUSAL_BINDING, "package_custody")
    if not hmac_compare(str(package["authorization_id"]),
                        str(reference["authorization_id"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "package_authorization")

    # ---- R5/F03: the reference binds the EVIDENCE, and the package must match it ---- #
    # Every reviewer-relevant fact the reference names is compared against the package and
    # against the record inside it. This is what makes the reference an independent
    # statement about the run rather than a copy of one digest: a package whose artifact
    # identity, deployment, reference status, custody or terminal decision differs from
    # the reference is refused, whichever of them was edited.
    for name, expected in (("artifact_identity", dict(package["artifact_identity"])),
                           ("deployment_id", str(package["deployment_id"])),
                           ("reference_status", str(package["reference_status"])),
                           ("custody", str(package["custody"])),
                           ("completion_decision", str(package["completion_decision"])),
                           ("observation_classes",
                            dict(package["observation_classes"])),
                           ("sibling_sha256s", dict(package["sibling_sha256s"])),
                           ("marker_sha256", str(package["marker_sha256"]))):
        actual = reference.get(name)
        if isinstance(expected, dict):
            if dict(actual or {}) != expected:
                raise InterfaceRefusal(REFUSAL_BINDING, f"reference_{name}")
        elif not hmac_compare(str(actual), expected):
            raise InterfaceRefusal(REFUSAL_BINDING, f"reference_{name}")
    # the record's own internal facts must agree with what the reference bound
    if dict(record.get("identity", {})) != dict(reference["artifact_identity"] or {}):
        raise InterfaceRefusal(REFUSAL_BINDING, "reference_record_artifact_identity")
    if str(record.get("custody", "")) != str(reference["custody"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "reference_record_custody")
    if dict(record.get("sibling_sha256s", {})) != dict(reference["sibling_sha256s"] or {}):
        raise InterfaceRefusal(REFUSAL_BINDING, "reference_record_siblings")
    if not hmac_compare(str(record.get("marker_sha256", "")),
                        str(reference["marker_sha256"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "reference_record_marker")

    # R6/F01/F03: the reference must name the APPROVED reviewer SID, and this process
    # must actually BE that principal. A caller that claims the reviewer id is not
    # evidence; the token is. Both checks are before the private key is even read.
    approved_sids = public["role_sids"]
    if not hmac_compare(str(reference["reviewer_sid"]),
                        str(approved_sids["reviewer"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "reference_reviewer_sid")
    identity = require_role_identity(
        role="reviewer", approved_sid=approved_sids["reviewer"], required=False,
        basis="process_token_user_sid_when_measurable")

    # ---- the review-role key, and that it IS the approved role key ------------ #
    key = _reviewer_key(reviewer_key_file, reviewer_sid=approved_sids["reviewer"])
    try:
        derived = key.public_key().public_bytes_raw()
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "reviewer_key_unusable") from None
    review_public = public["public_keys"]["review_public"]
    if not hmac_compare(hashlib.sha256(derived).hexdigest(),
                        candidate.public_key_digest(review_public)):
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_key_not_the_role_key")

    # ---- sign the EXISTING contract, over the existing fields ---------------- #
    route = _ReviewRoute(boundary=_PublicRoleView(
        owner_id=str(anchor["owner_id"]), reviewer_id=str(anchor["reviewer_id"]),
        commit=str(anchor["commit"]), tree=str(anchor["tree"]),
        deployment_id=str(anchor["deployment_id"])))
    review = runner.review_completed_run(route=route, record=record,
                                         reviewer_key=key,
                                         reviewed_at_utc=reviewed_at_utc)

    root_digest = _register_genuine_root(root=Path(root), anchor=anchor)
    envelope = evidence.AuthorityProvenance.genuine(
        root_digest=root_digest, host_is_native_windows=True,
        review_anchor=review_public)
    context = evidence.IssuanceContext(
        commit=anchor["commit"], tree=anchor["tree"],
        deployment_id=anchor["deployment_id"], completed_at_utc=reviewed_at_utc,
        provenance=envelope, review_record=dict(review),
        reference_status=str(package.get("reference_status", "NOT_AVAILABLE")),
        reference_evidence_sha256=package.get("reference_evidence_sha256"))
    evidence.verify_review_record(
        review=review, provenance=envelope, context=context,
        worker_report={"identity": dict(package["artifact_identity"]),
                       "sibling_sha256s": dict(package["sibling_sha256s"])},
        custody=str(package["custody"]))
    if not hmac_compare(review["record_digest"], digest):
        raise InterfaceRefusal(REFUSAL_RESULT, "review_record_digest")

    review_digest = canonical_review_digest(review)
    with _LockedRecord(output):
        _write_atomic(output, json.dumps(review, indent=2, sort_keys=True) + "\n")
    return {"phase": "review", "record_digest": digest,
            "review_digest": review_digest, "reviewer_id": reviewer_id,
            "signature_verified": True, "path": str(output),
            "producer_secret_held": False, "session_read": False,
            "review_trust_contract": "REVIEW_FIELDS_INCLUDING_SIGNATURE",
            "review_reference_used": True,
            "reviewer_identity_verified": identity["identity_verified"],
            "reviewer_identity_basis": identity["basis"],
            "public_authority_source": public["public_authority_source"],
            "custodian_directory_read": public_authority_copy is None,
            "review_key_judged_under": "APPROVED_REVIEWER_SID",
            "reviewer_key_custody": role_file_custody("reviewer"),
            "issues_evidence": False}


# --------------------------------------------------------------------------- #
# Phase 6b/7b — review-accept (CUSTODIAN side, after the reviewer returns)
# --------------------------------------------------------------------------- #

def phase_review_accept(*, root: Path, session: Session, anchor_path: Path,
                        producer_key_file: Path, state_dir: Path, review_file: Path,
                        package_file: Path, expectation_file: Path,
                        source_root: Path | None = None) -> dict:
    """The CUSTODIAN imports the returned signed review and accepts it (Central F03).

    The reviewer has no write access to the custodian's MAC-authenticated session, so the
    review phase entry is created HERE, by the custodian, under the custodian's own MAC
    context -- which is what issuance subsequently reads. Nothing is accepted on the
    reviewer's word:

    * the custodian's own operational context is re-established in this process;
    * the ORIGINAL preparation is re-authenticated from the session (it must be the one
      this session recorded, and it must be keyed);
    * the completed execution is re-authenticated (``load_result_package``);
    * the returned review is verified against the APPROVED review public key, and its
      exact record digest and every binding checked;
    * only then is the review recorded, under the custodian MAC.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    session.load()
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)
    verify_running_source(anchor=anchor, source_root=source_root)
    state_dir = _approved_or_refuse(anchor=anchor, supplied=state_dir)
    establish_operational_boundary(root=root, anchor=anchor,
                                   producer_key_file=producer_key_file,
                                   state_dir=state_dir)

    session.require("execute", "review-prepare")
    if session.has("review"):
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "already:review")
    # the ORIGINAL preparation, authenticated under the custodian MAC
    prepared = session.facts("review-prepare")
    package = load_result_package(session, anchor=anchor)

    # ---- the documents must be the ones the custodian produced --------------- #
    review_package = _read_closed_json(package_file, allowed=REVIEW_PACKAGE_FIELDS,
                                       code=REFUSAL_REVIEW)
    expectation = _read_closed_json(expectation_file,
                                    allowed=REVIEW_EXPECTATION_FIELDS,
                                    code=REFUSAL_REVIEW)
    if not hmac_compare(str(review_package["record_digest"]),
                        str(prepared["record_digest"])):
        raise InterfaceRefusal(REFUSAL_REVIEW, "package_not_the_prepared_one")
    if not hmac_compare(str(expectation["record_digest"]),
                        str(prepared["record_digest"])):
        raise InterfaceRefusal(REFUSAL_REVIEW, "expectation_not_the_prepared_one")
    record = dict(review_package["record"])
    if set(record) != set(RECORD_KEYS):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_fields")
    digest = _sha256(record)
    if not hmac_compare(digest, str(prepared["record_digest"])):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_not_the_prepared_one")
    if not hmac_compare(digest, package["intermediate_record_digest"]):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_not_the_executed_one")

    # ---- the returned review, verified against the APPROVED review key -------- #
    review = _read_closed_json(review_file, allowed=evidence.REVIEW_FIELDS,
                               code=REFUSAL_REVIEW)
    approved_authorization_id = str(session.facts("execute")["authorization_id"])

    # the APPROVED review public key, straight from the verified store: the raw 32-byte
    # public half, which is the form the accepted verifier takes. No round trip through a
    # key object, and nothing derived from the returned review itself.
    review_public = bytes(reopen_public_authority(
        root=Path(root), anchor=anchor)["public_keys"]["review_public"])
    if len(review_public) != 32:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "review_key_shape")
    envelope = evidence.AuthorityProvenance.fabricated(review_anchor=review_public)
    context = evidence.IssuanceContext(
        commit=anchor["commit"], tree=anchor["tree"],
        deployment_id=anchor["deployment_id"],
        completed_at_utc=str(review["reviewed_at_utc"]),
        provenance=envelope, review_record=dict(review),
        reference_status=str(review_package.get("reference_status",
                                                "NOT_AVAILABLE")),
        reference_evidence_sha256=review_package.get("reference_evidence_sha256"))
    evidence.verify_review_record(
        review=review, provenance=envelope, context=context,
        worker_report={"identity": dict(review_package["artifact_identity"]),
                       "sibling_sha256s": dict(review_package["sibling_sha256s"])},
        custody=str(review_package["custody"]))
    if not hmac_compare(str(review["record_digest"]), digest):
        raise InterfaceRefusal(REFUSAL_RESULT, "review_covers_another_record")
    if not hmac_compare(str(review["reviewer_id"]), str(anchor["reviewer_id"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "review_reviewer")
    # ``REVIEW_FIELDS`` does NOT carry an authorization id -- and it must not be changed
    # here (the review signature contract is frozen). The authorization is therefore bound
    # through the two documents the custodian produced and re-read: the package names the
    # authorization this review was prepared under, the expectation names the same one,
    # and the reference the reviewer verified names it a third time. All three must agree
    # with the approved authority, so a review of a foreign authorization cannot be
    # accepted by pointing at a package that agrees with itself.
    for label, document in (("package", review_package), ("expectation", expectation)):
        if not hmac_compare(str(document.get("authorization_id", "")),
                            str(approved_authorization_id)):
            raise InterfaceRefusal(REFUSAL_BINDING, f"{label}_authorization")

    review_digest = canonical_review_digest(review)
    session.record("review", {
        "record_digest": digest, "review_digest": review_digest,
        "reviewer_id": str(anchor["reviewer_id"]), "path": str(review_file),
        "reviewed_at_utc": str(review["reviewed_at_utc"]),
        "signature_verified": True,
        "verified_against": "APPROVED_REVIEW_PUBLIC_KEY",
        "accepted_by": "CUSTODIAN",
        "review_field_count": len(evidence.REVIEW_FIELDS),
        "digest_contract": "REVIEW_FIELDS_INCLUDING_SIGNATURE",
        "producer_secret_held": False})
    return {"phase": "review-accept", "record_digest": digest,
            "review_digest": review_digest, "review_accepted": True,
            "signature_verified": True, "accepted_by": "CUSTODIAN",
            "verification_key": "APPROVED_REVIEW_PUBLIC_KEY",
            "path": str(review_file), "issues_evidence": False}


class _ReviewRoute:
    """The attribute ``review_completed_run`` reads (R06)."""

    __slots__ = ("boundary",)

    def __init__(self, *, boundary: Any) -> None:
        self.boundary = boundary


class _PublicRoleView:
    """The approved ROLE STATEMENT, and nothing else (R3/F02).

    ``review_completed_run`` reads exactly these five facts to decide whose review this
    is. All five are public: they come from the protected store and the approved
    expectation, both of which a reviewer is entitled to verify. This object deliberately
    has no ``producer_hmac_key``, no private key and no ``boundary`` semantics -- it is a
    view, not an authority, and it cannot be used to execute anything.
    """

    __slots__ = ("owner_id", "reviewer_id", "commit", "tree", "deployment_id")

    def __init__(self, *, owner_id: str, reviewer_id: str, commit: str, tree: str,
                 deployment_id: str) -> None:
        self.owner_id = owner_id
        self.reviewer_id = reviewer_id
        self.commit = commit
        self.tree = tree
        self.deployment_id = deployment_id


# --------------------------------------------------------------------------- #
# Phase 8 — issue (R07)
# --------------------------------------------------------------------------- #

def phase_issue(*, session: Session, anchor_path: Path, root: Path,
                review_file: Path, issuance_key_file: Path,
                producer_key_file: Path, state_dir: Path,
                source_root: Path | None = None) -> dict:
    """Genuine issuance with the REAL state, ledger and authenticated ticket.

    R07: the OPR-01 version passed no consumption state and no route, so it could never
    reach a successful issuance. There are no placeholders here: the durable
    consumption state is reopened, the completion ledger is reopened, the ticket is
    rebuilt from the digest-bound handoff, and the review is verified before it is
    handed over.

    ``GENUINE_EVIDENCE_ISSUANCE`` remains ``NOT_AUTHORIZED`` for this checkpoint: the
    gate is connected, and nothing in this environment can satisfy it.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("execute", "review")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    # R3/F03: the sequence, in the order the phase actually needs it.
    # (2) the running reviewed code, measured in THIS process
    verify_running_source(anchor=anchor, source_root=source_root)
    # (3) the durable state directory is the approved one, checked before the state,
    # the ledger or any credential is touched -- the same rule as execution
    state_dir = _approved_or_refuse(anchor=anchor, supplied=state_dir)
    # (4) the operational context. R2 reopened PUBLIC authority here and then asked for
    # the installed boundary a few lines later: a fresh issuance process holds neither,
    # so the phase could not run through the ordinary dispatcher at all. The custodian
    # establishes the boundary in its own process -- it is the execution-authorization
    # role, so holding the producer key is its own custody, not the reviewer's.
    establish_operational_boundary(root=Path(root), anchor=anchor,
                                   producer_key_file=producer_key_file,
                                   state_dir=state_dir)
    public = reopen_public_authority(root=Path(root), anchor=anchor)
    # the boundary the accepted gate consults: an issuance that does not ask the
    # installed boundary is the defect R07 named
    candidate.operational_boundary()
    # (5) the authenticated handoff, now that the MAC context exists
    package = load_result_package(session, anchor=anchor)

    review_doc = _read_document(review_file)
    issued_at = str(session.facts("review").get("reviewed_at_utc", ""))
    expected_review_digest = session.facts("review")["review_digest"]
    # F04: the SAME contract the review phase wrote, over the SAME signed document
    if not hmac_compare(canonical_review_digest(review_doc), expected_review_digest):
        raise InterfaceRefusal(REFUSAL_BINDING, "review_document_substituted")
    if not hmac_compare(str(review_doc.get("record_digest", "")),
                        package["intermediate_record_digest"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "review_covers_another_record")

    _register_genuine_root(root=root, anchor=anchor)
    state = candidate.LocalConsumptionState(state_dir=Path(state_dir))
    queue = ledger.CompletionLedger(Path(state_dir))
    ticket = _rebuild_ticket(package, anchor=anchor)
    if not hmac_compare(ticket.authorization_id, package["authorization_id"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "ticket_authorization")

    completed = {
        "intermediate_record": dict(package["intermediate_record"]),
        "completion": dict(package["completion"]),
        "execution_declaration": dict(package["execution_declaration"]),
        # F05: the reconstruction is DERIVED from recorded facts, never invented.
        # ``genuine_supplemental_facts`` reads ``completed["worker_report"]["custody"]``
        # and ``completed["completed_at_utc"]``; R1's reconstruction carried neither, so
        # the genuine path could only ever raise ``KeyError`` -- a defect that would have
        # surfaced the first time an authorized issuance was attempted. Both values exist
        # in the recorded material: the custody in the intermediate record the reviewer
        # signed, the completion instant in the ledger entry the completion wrote.
        "worker_report": dict(_record_identity_view(package),
                              custody=str(_recorded_custody(package))),
        "completed_at_utc": str(_recorded_completion_instant(package)),
        "native_observations": dict(package["native_observations"]),
        "cleanup": dict(package["cleanup"]),
        "report_bytes_sha256": package["report_bytes_sha256"],
        "policy_digest": package["ticket"]["policy_digest"],
        "reference_status": str(package["intermediate_record"].get(
            "reference_status", "NOT_AVAILABLE")),
        "reference_evidence_sha256": package["intermediate_record"].get(
            "reference_evidence_sha256"),
    }
    # R6/F03: the issuance key is an ISSUER-owned file, judged under the APPROVED issuer
    # SID and required to belong to it -- not under the custodian's identity, which is the
    # defect R5 measured. The SID comes from the verified store via
    # ``reopen_public_authority``; there is no argument that can supply one.
    approved_sids = public["role_sids"]
    issuer_identity = require_role_identity(
        role="issuer", approved_sid=approved_sids["issuer"], required=False,
        basis="process_token_user_sid_when_measurable")
    issuance_key = _read_key_file(issuance_key_file, role="issuer",
                                  owner_sid=approved_sids["issuer"])
    issued = runner.issue_genuine_evidence(
        completed=completed, review=review_doc, issuance_key=issuance_key,
        authorization_id=package["authorization_id"],
        now_utc=str(issued_at) or _trusted_now_utc(),
        route=_IssuanceRoute(ticket=ticket), state=state, queue=queue)

    path = _issued_path(session)
    mac = record_mac(key=operational_mac_key(), domain="issued", value=issued)
    with _LockedRecord(path):
        _write_atomic(path, json.dumps(issued, indent=2, sort_keys=True,
                                       default=str) + "\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    session.record("issue", {"issued_path": str(path), "issued_sha256": digest,
                             "issued_mac": mac,
                             "review_path": str(review_file),
                             "review_digest_contract":
                                 "REVIEW_FIELDS_INCLUDING_SIGNATURE",
                             "envelope_sha256": issued["verification"][
                                 "envelope_sha256"],
                             "issuance_key_id": issued["issuance_key_id"]})
    return {"phase": "issue", "issued_path": str(path),
            "issued_sha256": digest,
            "envelope_sha256": issued["verification"]["envelope_sha256"],
            "supplemental_sha256": issued["verification"]["supplemental_sha256"],
            "issuance_key_id": issued["issuance_key_id"],
            "context_established": "IN_THIS_PROCESS",
            "issuance_key_judged_under": "APPROVED_ISSUER_SID",
            "issuance_key_custody": role_file_custody("issuer"),
            "issuer_identity_verified": issuer_identity["identity_verified"],
            "issuer_identity_basis": issuer_identity["basis"],
            # R6/F04: the honest statement of a real limitation, reported rather than
            # hidden. This process had to install the operational boundary, and that
            # installation takes the PRODUCER's HMAC key -- so the context this issuance
            # runs in was established by custody the ISSUER does not hold. See the packet:
            # the minimal design that removes it needs Central's approval.
            "boundary_context_established_with": "PRODUCER_KEY_IN_THIS_PROCESS",
            "issuer_holds_producer_key": False,
            "issuance_context_role_purity": "ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT",
            "genuine_issuance": "NOT_AUTHORIZED"}


class _IssuanceRoute:
    __slots__ = ("ticket",)

    def __init__(self, *, ticket: Any) -> None:
        self.ticket = ticket


def _issued_path(session: Session) -> Path:
    return session.path.with_name(session.path.stem + ".issued.json")


# --------------------------------------------------------------------------- #
# Phase 9 — verify (R08)
# --------------------------------------------------------------------------- #

def phase_verify(*, session: Session, anchor_path: Path, root: Path,
                 issued_file: Path, issuance_key_file: Path,
                 producer_key_file: Path, state_dir: Path,
                 source_root: Path | None = None) -> dict:
    """Independent verification against INDEPENDENTLY constructed expectations.

    R08: the OPR-01 version passed ``expected=None``, which cannot work. The
    expectations here are built by ``expected_facts`` from the boundary, the ticket, the
    ledger, the state, the review and the completed execution — never from the envelope
    under judgement.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("issue")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    # R3/F03: verification re-checks the running code and the approved state directory
    # in ITS OWN process, then establishes the operational context it needs. R2 reopened
    # public authority, then asked for the installed boundary: a fresh verification
    # process has neither, so the ordinary command could never reach the check.
    verify_running_source(anchor=anchor, source_root=source_root)
    state_dir = _approved_or_refuse(anchor=anchor, supplied=state_dir)
    establish_operational_boundary(root=Path(root), anchor=anchor,
                                   producer_key_file=producer_key_file,
                                   state_dir=state_dir)
    public = reopen_public_authority(root=Path(root), anchor=anchor)
    boundary = candidate.operational_boundary()   # the same installed authority
    package = load_result_package(session, anchor=anchor)

    raw = issued_file.read_bytes()
    if not hmac_compare(hashlib.sha256(raw).hexdigest(),
                        session.facts("issue")["issued_sha256"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "issued_document_substituted")
    issued = json.loads(raw.decode("utf-8"))

    # F04: the review is read from the identity the REVIEW PHASE recorded, not from a
    # filename convention. A renamed or relocated review is a different file, and the
    # digest below is the one contract, over the signed document.
    review_path = Path(str(session.facts("issue")["review_path"]))
    review_doc = _read_document(review_path)
    if not hmac_compare(canonical_review_digest(review_doc),
                        str(session.facts("review")["review_digest"])):
        raise InterfaceRefusal(REFUSAL_BINDING, "review_document_substituted")
    from term1_ai_worker import a2_seam_evidence as evidence
    review_digest = _sha256({name: review_doc[name]
                             for name in evidence.REVIEW_FIELDS})
    ticket = _rebuild_ticket(package, anchor=anchor)
    state = candidate.LocalConsumptionState(state_dir=Path(state_dir))
    queue = ledger.CompletionLedger(Path(state_dir))

    _register_genuine_root(root=root, anchor=anchor)
    expected = runner.expected_facts(
        boundary=boundary, ticket=ticket, state=state, queue=queue,
        completion=dict(package["completion"]),
        execution=dict(package["execution_declaration"]),
        review_digest=review_digest,
        authorization_id=package["authorization_id"],
        review_identity=dict(review_doc.get("identity") or {}),
        review_siblings=dict(review_doc.get("sibling_sha256s") or {}),
        reference_status=str(package["intermediate_record"].get(
            "reference_status", "NOT_AVAILABLE")),
        reference_evidence_sha256=package["intermediate_record"].get(
            "reference_evidence_sha256"),
        observation_classes=dict(package["observation_classes"]))
    # R6/F03: verification is an ISSUER-role operation too: it holds the same role secret
    # (the shared-secret issuance contract) and so its key is judged under the approved
    # issuer SID, exactly as ``issue`` does.
    verify_sids = public["role_sids"]
    verify_identity = require_role_identity(
        role="issuer", approved_sid=verify_sids["issuer"], required=False,
        basis="process_token_user_sid_when_measurable")
    verified = runner.verify_issued_genuine_evidence(
        issued=issued,
        issuance_key=_read_key_file(issuance_key_file, role="issuer",
                                    owner_sid=verify_sids["issuer"]),
        expected=expected)
    session.record("verify", {"verified": True,
                              "envelope_sha256": verified["envelope_sha256"],
                              "expectations": "expected_facts",
                              "supplemental_fields_verified":
                              verified["supplemental_fields_verified"]})
    return {"phase": "verify", "verified": True,
            "envelope_sha256": verified["envelope_sha256"],
            "record_sha256": verified["record_sha256"],
            "supplemental_sha256": verified["supplemental_sha256"],
            "supplemental_fields_verified": verified["supplemental_fields_verified"],
            "execution_proven_by": verified["execution_proven_by"],
            "mac_is_not_proof_of_execution": verified["mac_is_not_proof_of_execution"],
            "issuance_key_judged_under": "APPROVED_ISSUER_SID",
            "issuance_key_custody": role_file_custody("issuer"),
            "issuer_identity_verified": verify_identity["identity_verified"],
            "issuer_identity_basis": verify_identity["basis"],
            "context_established": "IN_THIS_PROCESS"}


# --------------------------------------------------------------------------- #
# The command line
# --------------------------------------------------------------------------- #

def _secret_in_argv(argv: list[str]) -> str | None:
    """Refuse a secret by NAME, before argparse sees it."""
    from term1_ai_worker import empirical_native_context as native_context

    offending = native_context.password_on_command_line(argv)
    if offending is not None:
        return offending
    for token in argv:
        low = token.lower()
        for name in FORBIDDEN_ARGUMENT_NAMES:
            if low == name or low.startswith(name + "="):
                return name
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m term1_ai_worker.operational_interface",
        description=("Owner operational interface: ONE phase per invocation. "
                     "No key generation, no auto-authorization, no retries."))
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("--root", type=Path, default=None,
                        help="the protected operational root (store + commitment)")
    parser.add_argument("--trust-anchor", type=Path, default=None,
                        help="the INDEPENDENTLY approved expectation document")
    parser.add_argument("--session", type=Path, default=None,
                        help="the session record this interface writes")
    parser.add_argument("--state-dir", type=Path, default=None,
                        help="durable consumption state (must be outside the store)")
    parser.add_argument("--source-root", type=Path, default=None,
                        help="the checkout whose commit/tree must be the approved one")
    parser.add_argument("--producer-key", type=Path, default=None,
                        help="the EXISTING producer HMAC key file (never created)")
    parser.add_argument("--reviewer-key", type=Path, default=None,
                        help="the EXISTING reviewer private key file")
    parser.add_argument("--issuance-key", type=Path, default=None,
                        help="the EXISTING evidence-issuance private key file")
    parser.add_argument("--authorization", type=Path, default=None,
                        help="the signed authorization/policy/registry document")
    parser.add_argument("--captured-dir", type=Path, default=None,
                        help="the authorised capture inventory, under the approved root")
    parser.add_argument("--input", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--expectation", type=Path, default=None,
                        help="the independently authenticated review EXPECTATION: the "
                             "one digest the reviewer must know before it reads the "
                             "package")
    parser.add_argument("--expectation-output", type=Path, default=None,
                        help="where review-prepare writes the review EXPECTATION")
    parser.add_argument("--report", type=Path, default=None,
                        help="write the phase report here (also printed)")
    parser.add_argument("--reviewer-id", default=None)
    parser.add_argument("--now-utc", default=None)
    parser.add_argument("--custodian-sid", default=None,
                        help="OPTIONAL narrowing check: must equal the store's approved "
                             "custodian SID. It can never widen or select the judge.")
    parser.add_argument("--public-authority-copy", type=Path, default=None,
                        help="R6/F04: a role-local PUBLIC copy of the store; establishes "
                             "approved public authority without the custodian's "
                             "directory. Requires no private material.")
    from term1_ai_worker import empirical_native_context as native_context
    native_context.add_native_arguments(parser)
    return parser


def _require(value: Any, name: str) -> Any:
    if value is None:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"argument_absent:{name}")
    return value


def main(argv: list[str] | None = None, *, native: Any = None,
         source_root: Path | None = None) -> int:
    """Dispatch ONE phase. Exit codes: 0 done, 1 refused, 2 usage/secret."""
    raw = list(sys.argv[1:] if argv is None else argv)
    offending = _secret_in_argv(raw)
    if offending is not None:
        print(json.dumps({"status": "REFUSED", "code": REFUSAL_SECRET_IN_ARGV,
                          "argument": offending}, sort_keys=True))
        return EXIT_USAGE
    args = build_parser().parse_args(raw)

    root = Path(args.root) if args.root is not None else None
    session = Session(path=Path(args.session) if args.session is not None
                      else Path("operational_session.json"),
                      root=(Path(args.root) if args.root is not None
                            else Path(".")))
    try:
        session.load()
        if args.phase == "readiness":
            from term1_ai_worker import empirical_authority as authority
            report = phase_readiness(
                root=root if root is not None else authority.operational_root(),
                session=session, anchor_path=args.trust_anchor)
        elif args.phase == "authority":
            report = phase_authority(
                root=_require(root, "root"), session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                source_root=args.source_root if args.source_root is not None
                else source_root,
                custodian_sid=args.custodian_sid)
        elif args.phase == "install":
            report = phase_install(
                root=_require(root, "root"), session=session,
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                anchor_path=_require(args.trust_anchor, "trust_anchor"))
        elif args.phase == "authorize":
            report = phase_authorize(
                root=_require(root, "root"), session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                document_file=_require(args.authorization, "authorization"),
                captured_dir=_require(args.captured_dir, "captured_dir"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"))
        elif args.phase == "execute":
            # F01: the boundary is re-established in THIS process, so the producer key and
            # the approved state directory are arguments of an execution, not of `install`
            report = phase_execute(
                root=_require(root, "root"), session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                captured_dir=_require(args.captured_dir, "captured_dir"),
                state_dir=_require(args.state_dir, "state_dir"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                root_hint=(args.source_root if args.source_root is not None
                           else source_root),
                native=_DeferredNative(
                    lambda: _native_context(args, injected=native)))
        elif args.phase == "review-prepare":
            # R4/F03: the CUSTODIAN side -- holds the producer key, authenticates the
            # handoff, reconciles durable terminal state, and emits the package +
            # expectation the independent reviewer consumes
            report = phase_review_prepare(
                root=_require(root, "root"),
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                output=_require(args.output, "output"),
                expectation_output=_require(args.expectation_output,
                                            "expectation-output"),
                source_root=(args.source_root if args.source_root is not None
                             else source_root))
        elif args.phase == "review":
            # R4/F03: the INDEPENDENT REVIEWER side. No producer key, no session and no
            # --state-dir: the reviewer reads two documents and establishes the
            # independently authenticated reference for the digest it judges.
            report = phase_review(
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                root=_require(root, "root"),
                package_file=_require(args.input, "input"),
                expectation_file=_require(args.expectation, "expectation"),
                reviewer_key_file=_require(args.reviewer_key, "reviewer_key"),
                reviewer_id=_require(args.reviewer_id, "reviewer_id"),
                reviewed_at_utc=args.now_utc or _trusted_now_utc(),
                output=_require(args.output, "output"),
                source_root=(args.source_root if args.source_root is not None
                             else source_root),
                # R6/F04: a reviewer with its OWN role-local copy of the public authority
                # passes --root (for the role's own directory, never the custodian's) and
                # this path. Absent it, the caller is the custodian context and the report
                # says so.
                public_authority_copy=args.public_authority_copy)
        elif args.phase == "review-accept":
            # R4/F03: the CUSTODIAN accepts the returned signed review, under its own MAC
            report = phase_review_accept(
                root=_require(root, "root"),
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                review_file=_require(args.input, "input"),
                package_file=_require(args.output, "output"),
                expectation_file=_require(args.expectation, "expectation"),
                source_root=(args.source_root if args.source_root is not None
                             else source_root))
        elif args.phase == "issue":
            report = phase_issue(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                root=_require(root, "root"),
                review_file=_require(args.input, "input"),
                issuance_key_file=_require(args.issuance_key, "issuance_key"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                source_root=(args.source_root if args.source_root is not None
                             else source_root))
        elif args.phase == "verify":
            report = phase_verify(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                root=_require(root, "root"),
                issued_file=_require(args.input, "input"),
                issuance_key_file=_require(args.issuance_key, "issuance_key"),
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                source_root=(args.source_root if args.source_root is not None
                             else source_root))
        else:                                            # pragma: no cover - closed
            raise InterfaceRefusal(REFUSAL_UNKNOWN_PHASE, args.phase)
    except InterfaceRefusal as refusal:
        print(json.dumps({"status": "REFUSED", "phase": args.phase,
                          "code": refusal.code, "detail": _sanitize(refusal.detail)},
                         sort_keys=True))
        return EXIT_REFUSED
    except Exception as error:                            # noqa: BLE001 - mapped
        code = str(getattr(error, "code", "") or type(error).__name__)
        detail = str(getattr(error, "detail", "") or "")
        if not detail:
            # an exception with no governed detail is an internal fault, not a refusal
            # this interface decided. Name it, so an operator sees which fault occurred
            # instead of an empty object, and say nothing about paths or values.
            detail = f"internal:{type(error).__name__}"
        if os.environ.get("OPR_DEBUG_TRACEBACK"):  # path written to file
            import traceback as _traceback
            with open(os.environ["OPR_DEBUG_TRACEBACK"], "a", encoding="utf-8") as fh:
                _traceback.print_exc(file=fh)
        print(json.dumps({"status": "REFUSED", "phase": args.phase, "code": code,
                          "detail": _sanitize(detail)}, sort_keys=True))
        return EXIT_REFUSED

    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    print(text)
    if args.report is not None:
        _write_atomic(args.report, text + "\n")
    return EXIT_OK


def _sanitize(detail: str) -> str:
    """Strip anything that looks like an absolute path or a credential before printing.

    R09: the owner gets an actionable diagnostic without the interface disclosing a
    private directory layout or a secret-bearing exception string.
    """
    text = str(detail)
    for marker in ("/", "\\", ":"):
        if marker in text:
            # keep the shape, drop the path: only the trailing component survives
            parts = [part for part in text.replace("\\", "/").split("/") if part]
            if len(parts) > 1:
                text = parts[-1]
            break
    return text[:200]


def _native_context(args: Any, *, injected: Any) -> Any:
    """The native operating-system context for the execute phase (R04).

    In production this reads the worker credential from the console (or one stdin line)
    and builds the accepted ``NativeContext``. ``injected`` exists ONLY so the
    connectivity tests can substitute the Windows session primitives that this host does
    not have; it is labelled, and it cannot change the route's mode.
    """
    if injected is not None:
        return injected
    from term1_ai_worker import empirical_native_context as native_context

    password = native_context.read_password(from_stdin=bool(args.password_stdin))
    context = native_context.acquire_native_context(
        worker_account=str(args.worker_account or ""),
        worker_python=Path(args.worker_python) if args.worker_python else Path(""),
        workspace=Path(args.workspace) if args.workspace else Path(""),
        custodian=str(args.custodian or ""), password=password)
    validated = native_context.validate_native_context(
        context, host_can_run_native=native_context.platform_is_windows(),
        staging_available=True)
    context.validated = validated
    return context


if __name__ == "__main__":                               # pragma: no cover - CLI
    raise SystemExit(main())
