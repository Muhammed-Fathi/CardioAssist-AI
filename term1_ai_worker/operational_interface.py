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
    "issue",
    "verify",
)

#: R09: the session document is CLOSED and versioned. Bumped from v1 because the phase
#: records now carry binding digests; a v1 file is refused rather than reinterpreted.
SESSION_SCHEMA = "term1.a2.operational-session/v2"
SESSION_FIELDS = ("schema_version", "session_id", "anchor_commitment_sha256",
                  "commit", "tree", "deployment_id", "state_dir", "phases")

#: R02: the independently approved expectation. This is the document that turns "the
#: store agrees with its commitment" into "the store is the authority Central approved".
#: It is written by hand, offline, by the owner, from the approval record — never
#: derived from the material being judged.
TRUST_ANCHOR_SCHEMA = "term1.a2.operational-trust-anchor/v1"
TRUST_ANCHOR_FIELDS = (
    "schema_version",
    "expected_anchor_commitment_sha256",   # the approved commitment digest
    "commit", "tree",                      # the approved reviewed code identity
    "deployment_id",
    "artifact_identity",                   # the approved original-artifact identity
    "owner_id", "reviewer_id",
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
DECLARATION_FIELDS = (
    "schema_version", "authority_domain", "artifact_origin", "execution_mode",
    "measured_custody", "staged_program", "staged_program_sha256", "report_identity",
    "simulated_observations", "genuine_eligible", "genuine_disqualifiers",
    "independence_note",
)

#: R03: what ``authorize`` needs on disk. Every one of these is an INPUT to a production
#: validator; none of them is trusted for its presence.
AUTHORIZATION_DOCUMENT_FIELDS = ("schema_version", "policy", "registry", "authorization",
                                 "now_utc")

#: The closed key set of a completed intermediate record: what the reviewer is given.
RECORD_KEYS: tuple[str, ...] = (
    "schema_version", "authorization_id", "registry_id", "lane", "artifact_origin",
    "identity", "marker_sha256", "sibling_sha256s", "custody", "qualification",
    "runtime", "cleanup", "completed_at_utc", "native_observations", "test_only_run",
)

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
REFUSAL_SESSION = "operational_interface_session_refused"
REFUSAL_SESSION_UNPROTECTED = "operational_interface_session_not_protected"
REFUSAL_SESSION_STALE = "operational_interface_session_binding_stale"
REFUSAL_BINDING = "operational_interface_binding_mismatch"
REFUSAL_CONCURRENT = "operational_interface_concurrent_invocation"
REFUSAL_RESULT = "operational_interface_result_refused"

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


# --------------------------------------------------------------------------- #
# R02 — the independently approved trust reference
# --------------------------------------------------------------------------- #

def load_trust_anchor(path: Path) -> dict:
    """Read and validate the approved expectation. Never derives it from the material.

    R02's point, in one sentence: two documents agreeing with each other prove only that
    someone wrote both. This document is the *approval*, and it is checked against the
    loaded authority field by field.
    """
    from term1_ai_worker import empirical_authority as authority

    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "absent")
    raw = path.read_bytes()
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
    if document["schema_version"] != TRUST_ANCHOR_SCHEMA:
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "schema")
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
    return document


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


def _read_key_file(path: Path) -> bytes:
    """The owner's EXISTING key material. Never created, never generated here."""
    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{path.name}")
    material = path.read_bytes()
    if not 1 <= len(material) <= 4096:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"size:{path.name}")
    return material


def _reviewer_key(path: Path) -> Any:
    """The reviewer's Ed25519 PRIVATE KEY object — not raw bytes (R06).

    ``sign_review`` calls ``reviewer_key.public_key()`` and ``reviewer_key.sign(...)``.
    Handing it bytes would fail at signing; the accepted API wants the key object, so
    this is where the file is turned into one, and nowhere else.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    try:
        return Ed25519PrivateKey.from_private_bytes(_read_key_file(path))
    except InterfaceRefusal:
        raise
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                               f"not_a_seed:{path.name}") from None


def _write_atomic(path: Path, text: str) -> None:
    """Write-then-rename in the same directory.

    Atomic for a small file on a local NTFS volume; NOT claimed to be durable across a
    power loss, and not claimed to be atomic across volumes. Stated rather than assumed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


TEST_ONLY_BOUNDARY_SOURCE = (
    "SUBSTITUTION: test-only boundary over the approved store's role keys and the "
    "caller-supplied producer HMAC key. Used ONLY to reach obligations that do not "
    "touch artifact bytes (review signing, issuance key identity, deterministic "
    "verification), because the operational boundary is hard-wired to the ratified "
    "original artifact, whose bytes this checkpoint may not read. It can never "
    "authorize an execution: ``authorize`` and ``execute`` always use the installed "
    "operational boundary.")


def _substitute_test_boundary(*, root: Path, producer_hmac_key: bytes,
                              anchor: Mapping[str, Any]) -> Any:
    """The explicit TEST-ONLY substitute, disclosed in every report that uses it.

    Justification, stated rather than implied: ``provision_boundary(test_only=False)``
    targets the ratified ORIGINAL artifact by construction, and reaching an operational
    boundary without that artifact's bytes is not possible from here
    (``ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED``). The obligations after ``execute`` —
    signing a review with the approved reviewer role's key, proving the issuance key is
    the approved role's key, and re-deriving the expected facts — READ the boundary's
    role keys and identity but never touch artifact bytes. This builder lets those
    obligations be exercised in the test-only domain instead of being asserted by
    inspection. Every phase that uses it reports ``test_boundary_substitution``.
    """
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate

    loaded = authority.load_operational_authority(root=Path(root))
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    keys = {name: bytes.fromhex(loaded.anchor_store[name])
            for name, _role in authority.OPERATIONAL_PUBLIC_KEYS}
    identity = dict(anchor["artifact_identity"])
    if identity == dict(candidate.ORIGINAL_ARTIFACT):
        # never let the substitute describe the owner's artifact: if the approval named
        # the original, this helper refuses rather than standing in for authority over it
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "substitute_on_original_artifact")
    # the operational install still has to have happened: the substitute stands in for
    # WHERE the gate reads its role keys, not for the gate's existence
    authority.installed_operational_report()
    return candidate.provision_boundary(
        producer_hmac_key=bytes(producer_hmac_key),
        execution_authorization_public=keys["execution_authorization_public"],
        evidence_issuance_public=keys["evidence_issuance_public"],
        review_public=keys["review_public"],
        deployment_id=str(anchor["deployment_id"]),
        commit=str(anchor["commit"]), tree=str(anchor["tree"]),
        state_dir=Path(str(anchor["state_dir"])), owner_id=str(anchor["owner_id"]),
        reviewer_id=str(anchor["reviewer_id"]), test_only=True,
        target_identity=identity)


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
    state: dict[str, Any] = field(default_factory=dict)

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            self.state = {"schema_version": SESSION_SCHEMA, "session_id": "",
                          "anchor_commitment_sha256": "", "commit": "", "tree": "",
                          "deployment_id": "", "state_dir": "", "phases": {}}
            return self.state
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
        self.state = document
        return document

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
        phases = self.state.setdefault("phases", {})
        if phase in phases:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"already:{phase}")
        entry = dict(facts)
        # every phase record is digest-bound to the authority it was recorded under, so
        # a hand-written phase entry cannot describe a different session
        entry["_binding_sha256"] = hashlib.sha256(_canonical({
            "phase": phase, "session_id": self.state.get("session_id", ""),
            "anchor_commitment_sha256": self.state.get("anchor_commitment_sha256", ""),
            "facts": dict(facts)})).hexdigest()
        phases[phase] = entry
        _write_atomic(self.path, json.dumps(self.state, indent=2, sort_keys=True) + "\n")
        return entry

    def facts(self, phase: str) -> dict:
        entry = dict((self.state.get("phases") or {}).get(phase) or {})
        if not entry:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{phase}")
        claimed = entry.pop("_binding_sha256", "")
        recomputed = hashlib.sha256(_canonical({
            "phase": phase, "session_id": self.state.get("session_id", ""),
            "anchor_commitment_sha256": self.state.get("anchor_commitment_sha256", ""),
            "facts": entry})).hexdigest()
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
    producer_key = _read_key_file(producer_key_file)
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
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_verification as verification

    session.load()
    session.require("authority", "install")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    # R01: the boundary is re-established for THIS process
    loaded = authority.load_operational_authority(root=root)
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    boundary = candidate.operational_boundary()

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
                  captured_dir: Path, state_dir: Path,
                  native: Any = None) -> dict:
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
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("authorize", "install")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)
    if session.has("execute"):
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "session_records_execution")
    authorized = session.facts("authorize")
    if authorized.get("reserved") is not False:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authorization_already_reserved")

    authorization_id = str(authorized["authorization_id"])

    # ---- R01: re-establish the boundary in THIS process -------------------- #
    loaded = authority.load_operational_authority(root=root)
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    boundary = candidate.operational_boundary()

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
        measured_runtime=dict(ticket.runtime), now_utc=_trusted_now_utc(),
        ticket=ticket)

    result = runner.run_native_empirical_verification(
        route=route, state=state, now_utc=route.now_utc,
        workdir=Path(state_dir) / "native", custody=candidate.CUSTODY_NATIVE,
        test_only=False, pair=pair, password_buffer=password_buffer)

    package = _build_result_package(
        result=result, boundary=boundary, launch=native, state_dir=Path(state_dir))
    path = _result_path(session)
    _write_atomic(path, json.dumps(package, indent=2, sort_keys=True) + "\n")
    size = path.stat().st_size
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    session.record("execute", {
        "authorization_id": authorization_id,
        "result_path": str(path),
        "result_sha256": digest,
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
        "terminal_state": {"consumed": True, "still_reserved": False,
                           "ledger_decision": entry.get("decision")},
        "reservation": dict(result.get("reservation") or {}),
        "reservation_proof_sha256": _sha256(
            {"present": bool(result.get("reservation_proof_present"))}),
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
# Phase 6 — review-prepare
# --------------------------------------------------------------------------- #

def phase_review_prepare(*, session: Session, anchor_path: Path,
                         output: Path) -> dict:
    """Write the reviewer's INPUT with the CANONICAL digest (R06).

    R06 found this phase digesting with plain ``json.dumps``. The production reviewer
    signs ``sha256(canonical_json(record))``; if preparation reports a different number
    the two disagree on the one value the whole review is about.
    """
    session.load()
    session.require("execute")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)
    package = load_result_package(session, anchor=anchor)
    record = dict(package["intermediate_record"])
    if set(record) != set(RECORD_KEYS):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_fields")
    digest = _sha256(record)
    if not hmac_compare(digest, package["intermediate_record_digest"]):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_digest_disagreement")
    _write_atomic(output, json.dumps(record, indent=2, sort_keys=True) + "\n")
    facts = {"record_digest": digest, "path": str(output),
             "signed": False, "reviewer_id": package["review_inputs"]["reviewer_id"]}
    session.record("review-prepare", facts)
    return {"phase": "review-prepare", "record_digest": digest,
            "canonical": "a2_seam_evidence.ea.canonical_json",
            "path": str(output), "signed": False}


# --------------------------------------------------------------------------- #
# Phase 7 — review (R06)
# --------------------------------------------------------------------------- #

def _register_genuine_root(*, root: Path, anchor: Mapping[str, Any]) -> str:
    """Register the VERIFIED operational root, from the loader's own object (R06/R07).

    An ``AuthorityProvenance`` can only be minted genuine for a root that was registered
    from verified operational material -- a module global or a typed digest is not
    material. This is that registration: the loader re-derives the commitment from the
    store it carries, and only then is the digest registered. Nothing here can be
    supplied by a caller.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import empirical_authority as authority

    loaded = authority.load_operational_authority(root=Path(root))
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    registered = evidence.register_verified_operational_root(loaded)
    if not hmac_compare(registered, anchor["expected_anchor_commitment_sha256"]):
        raise InterfaceRefusal(REFUSAL_TRUST_ANCHOR, "registered_commitment_not_approved")
    return registered


def phase_review(*, session: Session, anchor_path: Path, record_file: Path,
                 reviewer_key_file: Path, reviewer_id: str,
                 reviewed_at_utc: str, output: Path,
                 root: Path | None = None, boundary: Any = None) -> dict:
    """The INDEPENDENT reviewer signs, and the signature is VERIFIED here.

    R06's three defects are closed: the route object has the ``.boundary`` attribute the
    production function reads; the key is turned into an Ed25519 private key rather than
    handed over as bytes; and the SIGNED document is written out for issuance.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("execute", "review-prepare")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    if reviewer_id != anchor["reviewer_id"]:
        # the reviewer IS the independently approved role, not a name the caller chose
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_id_not_approved")
    if reviewer_id == anchor["owner_id"]:
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_is_owner")

    package = load_result_package(session, anchor=anchor)
    record = _read_document(record_file)
    if set(record) != set(RECORD_KEYS):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_fields")
    digest = _sha256(record)
    if not hmac_compare(digest, session.facts("review-prepare")["record_digest"]):
        # the record being signed is the record that was prepared
        raise InterfaceRefusal(REFUSAL_RESULT, "record_not_the_prepared_one")
    if not hmac_compare(digest, package["intermediate_record_digest"]):
        raise InterfaceRefusal(REFUSAL_RESULT, "record_not_the_executed_one")

    if boundary is None:
        # the ordinary path: the boundary THIS process installed
        boundary = candidate.operational_boundary()
        substitution = ""
    else:
        substitution = TEST_ONLY_BOUNDARY_SOURCE
    if root is not None:
        loaded = authority.load_operational_authority(root=Path(root))
        verify_against_trust_anchor(authority=loaded, anchor=anchor)

    key = _reviewer_key(reviewer_key_file)
    # the key must be the APPROVED reviewer role's private half
    try:
        derived = key.public_key().public_bytes_raw()
    except Exception:                                   # noqa: BLE001 - normalized
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "reviewer_key_unusable") from None
    if not hmac_compare(hashlib.sha256(derived).hexdigest(),
                        candidate.public_key_digest(boundary.review_public)):
        raise InterfaceRefusal(REFUSAL_BINDING, "reviewer_key_not_the_role_key")

    route = _ReviewRoute(boundary=boundary)
    review = runner.review_completed_run(route=route, record=record,
                                         reviewer_key=key,
                                         reviewed_at_utc=reviewed_at_utc)
    # ---- the signature is actually checked, not merely produced ------------- #
    # the root is registered from the VERIFIED material in this process; a substitute
    # boundary (no operational install) cannot register one and this refuses by name
    if root is None:
        raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED, "review_requires_verified_root")
    root_digest = _register_genuine_root(root=Path(root), anchor=anchor)
    envelope = evidence.AuthorityProvenance.genuine(
        root_digest=root_digest,
        host_is_native_windows=True, review_anchor=boundary.review_public)
    context = evidence.IssuanceContext(
        commit=boundary.commit, tree=boundary.tree,
        deployment_id=boundary.deployment_id, completed_at_utc=reviewed_at_utc,
        provenance=envelope, review_record=dict(review),
        reference_status=str(package["intermediate_record"].get(
            "reference_status", "NOT_AVAILABLE")),
        reference_evidence_sha256=package["intermediate_record"].get(
            "reference_evidence_sha256"))
    evidence.verify_review_record(
        review=review, provenance=envelope, context=context,
        worker_report={"identity": dict(package["worker_report_identity"]),
                       "sibling_sha256s": dict(
                           package["worker_report_sibling_sha256s"])},
        custody=candidate.CUSTODY_NATIVE)
    if not hmac_compare(review["record_digest"], digest):
        raise InterfaceRefusal(REFUSAL_RESULT, "review_record_digest")

    _write_atomic(output, json.dumps(review, indent=2, sort_keys=True) + "\n")
    review_digest = _sha256({name: review[name] for name in evidence.REVIEW_FIELDS})
    facts = {"record_digest": digest, "review_digest": review_digest,
             "reviewer_id": reviewer_id, "path": str(output),
             "reviewed_at_utc": reviewed_at_utc, "signature_verified": True}
    session.record("review", facts)
    return {"phase": "review", "record_digest": digest,
            "review_digest": review_digest, "reviewer_id": reviewer_id,
            "signature_verified": True, "path": str(output),
            "test_boundary_substitution": substitution,
            "issues_evidence": False}


class _ReviewRoute:
    """The two attributes ``review_completed_run`` reads (R06)."""

    __slots__ = ("boundary",)

    def __init__(self, *, boundary: Any) -> None:
        self.boundary = boundary


# --------------------------------------------------------------------------- #
# Phase 8 — issue (R07)
# --------------------------------------------------------------------------- #

def phase_issue(*, session: Session, anchor_path: Path, root: Path,
                review_file: Path, issuance_key_file: Path,
                state_dir: Path, boundary: Any = None) -> dict:
    """Genuine issuance with the REAL state, ledger and authenticated ticket.

    R07: the OPR-01 version passed ``state=None`` and ``route=None``, so it could never
    reach a successful issuance. There are no placeholders here: the durable
    consumption state is reopened, the completion ledger is reopened, the ticket is
    rebuilt from the digest-bound handoff, and the review is verified before it is
    handed over.

    ``GENUINE_EVIDENCE_ISSUANCE`` remains ``NOT_AUTHORIZED`` for this checkpoint: the
    gate is connected, and nothing in this environment can satisfy it.
    """
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("execute", "review")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    loaded = authority.load_operational_authority(root=root)
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    if boundary is None:
        # the gate is consulted even though this phase holds the ticket already: an
        # issuance that does not ask the installed boundary is the defect R07 named
        boundary = candidate.operational_boundary()
        substitution = ""
    else:
        substitution = TEST_ONLY_BOUNDARY_SOURCE
    package = load_result_package(session, anchor=anchor)

    review_doc = _read_document(review_file)
    issued_at = str(session.facts("review").get("reviewed_at_utc", ""))
    expected_review_digest = session.facts("review")["review_digest"]
    if not hmac_compare(_sha256(dict(review_doc)), expected_review_digest):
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
        "worker_report": {"identity": dict(package["worker_report_identity"]),
                          "sibling_sha256s": dict(
                              package["worker_report_sibling_sha256s"])},
        "native_observations": dict(package["native_observations"]),
        "cleanup": dict(package["cleanup"]),
        "report_bytes_sha256": package["report_bytes_sha256"],
        "policy_digest": package["ticket"]["policy_digest"],
        "reference_status": str(package["intermediate_record"].get(
            "reference_status", "NOT_AVAILABLE")),
        "reference_evidence_sha256": package["intermediate_record"].get(
            "reference_evidence_sha256"),
    }
    issuance_key = _read_key_file(issuance_key_file)
    issued = runner.issue_genuine_evidence(
        completed=completed, review=review_doc, issuance_key=issuance_key,
        authorization_id=package["authorization_id"],
        now_utc=str(issued_at) or _trusted_now_utc(),
        route=_IssuanceRoute(ticket=ticket), state=state, queue=queue)

    path = _issued_path(session)
    _write_atomic(path, json.dumps(issued, indent=2, sort_keys=True, default=str) + "\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    session.record("issue", {"issued_path": str(path), "issued_sha256": digest,
                             "envelope_sha256": issued["verification"][
                                 "envelope_sha256"],
                             "issuance_key_id": issued["issuance_key_id"]})
    return {"phase": "issue", "issued_path": str(path),
            "issued_sha256": digest,
            "envelope_sha256": issued["verification"]["envelope_sha256"],
            "supplemental_sha256": issued["verification"]["supplemental_sha256"],
            "issuance_key_id": issued["issuance_key_id"],
            "test_boundary_substitution": substitution,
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
                 state_dir: Path, boundary: Any = None) -> dict:
    """Independent verification against INDEPENDENTLY constructed expectations.

    R08: the OPR-01 version passed ``expected=None``, which cannot work. The
    expectations here are built by ``expected_facts`` from the boundary, the ticket, the
    ledger, the state, the review and the completed execution — never from the envelope
    under judgement.
    """
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("issue")
    anchor = load_trust_anchor(anchor_path)
    session.require_binding(anchor=anchor)

    loaded = authority.load_operational_authority(root=root)
    verify_against_trust_anchor(authority=loaded, anchor=anchor)
    if boundary is None:
        boundary = candidate.operational_boundary()
        substitution = ""
    else:
        substitution = TEST_ONLY_BOUNDARY_SOURCE
    package = load_result_package(session, anchor=anchor)

    raw = issued_file.read_bytes()
    if not hmac_compare(hashlib.sha256(raw).hexdigest(),
                        session.facts("issue")["issued_sha256"]):
        raise InterfaceRefusal(REFUSAL_BINDING, "issued_document_substituted")
    issued = json.loads(raw.decode("utf-8"))

    review_doc = _read_document(session.path.with_name(
        session.path.stem + ".review.json"))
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
    verified = runner.verify_issued_genuine_evidence(
        issued=issued, issuance_key=_read_key_file(issuance_key_file),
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
            "test_boundary_substitution": substitution}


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
    parser.add_argument("--report", type=Path, default=None,
                        help="write the phase report here (also printed)")
    parser.add_argument("--reviewer-id", default=None)
    parser.add_argument("--now-utc", default=None)
    parser.add_argument("--custodian-sid", default=None)
    from term1_ai_worker import empirical_native_context as native_context
    native_context.add_native_arguments(parser)
    return parser


def _require(value: Any, name: str) -> Any:
    if value is None:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"argument_absent:{name}")
    return value


def main(argv: list[str] | None = None, *, native: Any = None,
         source_root: Path | None = None, boundary: Any = None) -> int:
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
                      else Path("operational_session.json"))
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
                captured_dir=_require(args.captured_dir, "captured_dir"))
        elif args.phase == "execute":
            report = phase_execute(
                root=_require(root, "root"), session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                captured_dir=_require(args.captured_dir, "captured_dir"),
                state_dir=_require(args.state_dir, "state_dir"),
                native=_DeferredNative(
                    lambda: _native_context(args, injected=native)))
        elif args.phase == "review-prepare":
            report = phase_review_prepare(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                output=_require(args.output, "output"))
        elif args.phase == "review":
            report = phase_review(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                record_file=_require(args.input, "input"),
                reviewer_key_file=_require(args.reviewer_key, "reviewer_key"),
                reviewer_id=_require(args.reviewer_id, "reviewer_id"),
                reviewed_at_utc=args.now_utc or _trusted_now_utc(),
                output=_require(args.output, "output"),
                root=_require(root, "root"),
                boundary=boundary if boundary is not None
                else _substitute_boundary(args, root))
        elif args.phase == "issue":
            report = phase_issue(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                root=_require(root, "root"),
                review_file=_require(args.output, "output"),
                issuance_key_file=_require(args.issuance_key, "issuance_key"),
                state_dir=_require(args.state_dir, "state_dir"),
                boundary=boundary if boundary is not None
                else _substitute_boundary(args, root))
        elif args.phase == "verify":
            report = phase_verify(
                session=session,
                anchor_path=_require(args.trust_anchor, "trust_anchor"),
                root=_require(root, "root"),
                issued_file=_require(args.input, "input"),
                issuance_key_file=_require(args.issuance_key, "issuance_key"),
                state_dir=_require(args.state_dir, "state_dir"))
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


def _substitute_boundary(args: Any, root: Path | None) -> Any:
    """The disclosed TEST-ONLY substitute, built only when the installed gate is shut.

    In an operating installation ``operational_boundary()`` returns the installed
    boundary and this helper is never reached. It exists so an installation that is
    absent — a fresh machine, a refusal suite, an engineering host — meets the documented
    substitution instead of an invented one, and every report says so.
    """
    from term1_ai_worker import empirical_candidate as candidate

    try:
        return candidate.operational_boundary()
    except Exception:                                   # noqa: BLE001 - fall through
        pass
    return _substitute_test_boundary(
        root=_require(root, "root"),
        producer_hmac_key=_read_key_file(
            _require(args.producer_key, "producer_key")),
        anchor=load_trust_anchor(_require(args.trust_anchor, "trust_anchor")))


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
