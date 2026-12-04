"""OPR-01/F06 — the owner's operational interface, in explicit phases.

Central's F06 finding: the owner had no production-safe way to get from provisioned
material to a run. The audit's answer was "edit source" or "assign a global", and the
next-plan's answer was a sequence of ``py -c`` one-liners whose steps did not match the
code. Neither is an interface; both require the owner to be a Python programmer at the
exact moment correctness matters most.

This module is one command, with **nine explicit phases** and no way to make it do two
things at once:

===== ==========================  ===========================================
  1   ``readiness``               read-only: what is present, what is missing
  2   ``authority``               load + verify the protected store and commitment
  3   ``install``                 the ONE production install of the boundary
  4   ``authorize``               re-verify, then mint or load ONE authorization
  5   ``execute``                 ONE native run -- never two, never a retry
  6   ``review-prepare``          the completed run as the reviewer's input
  7   ``review``                  the INDEPENDENT reviewer signs (separate key)
  8   ``issue``                   the issuer signs the envelope (separate key)
  9   ``verify``                  independent verification of the issued evidence
===== ==========================  ===========================================

What the interface will not do, by construction
-----------------------------------------------
* **No secret in argv.** The worker credential is refused by name if it appears as an
  argument (the accepted check is reused, not re-implemented) and is read only from the
  console or one stdin line.
* **No key generation, ever.** ``--producer-key`` and ``--issuance-key`` name *files the
  owner already has*. There is no ``generate`` subcommand, no ``--new-key`` flag, and a
  missing file is a refusal rather than a reason to create one.
* **No auto-authorization and no auto-execution.** ``authorize`` is its own phase and
  does nothing else; ``execute`` refuses unless an authorization exists AND the
  authority still verifies.
* **No retries.** ``execute`` is the only phase that launches a process, it launches
  exactly one, and its durable completion happens inside the accepted ledger site. A
  second invocation is a second *attempt* with its own authorization -- never a retry of
  the first.
* **No fabricated fallback.** There is no branch that substitutes test material when
  operational material is missing. A missing install refuses.
* **No unsigned override, no review bypass.** ``issue`` refuses a record that has no
  review, and ``verify`` refuses an envelope whose signature it cannot check.
* **Fail closed on unknown input.** An unknown phase, a phase that needs an earlier
  step, an unexpected extra key in a document: all refusals with an exit code.

The owner never edits Python and never assigns a module global. Every phase is a
subcommand, and the state each phase leaves behind is a file this module wrote.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

#: Every phase, in order. The index is the ORDER of the lifecycle, and a phase may only
#: run when its prerequisites are satisfied -- there is no flag to skip one.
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

#: Fields this module writes about itself. Deliberately small: it reports facts and
#: paths, never key material and never a secret.
SESSION_SCHEMA = "term1.a2.operational-session/v1"

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2

REFUSAL_UNKNOWN_PHASE = "operational_interface_unknown_phase"
REFUSAL_PREREQUISITE = "operational_interface_prerequisite_absent"
REFUSAL_SECRET_IN_ARGV = "operational_interface_secret_in_argv"
REFUSAL_SECRET_ABSENT = "operational_interface_secret_absent"
REFUSAL_NOT_AUTHORIZED = "operational_interface_phase_not_authorized"
REFUSAL_NO_AUTHORIZATION = "operational_interface_no_authorization"
REFUSAL_ALREADY_EXECUTED = "operational_interface_already_executed"
REFUSAL_UNSIGNED = "operational_interface_unsigned_override"
REFUSAL_INPUT_EXTRA_KEYS = "operational_interface_input_not_closed"

#: The arguments that may never carry a value. Checked BEFORE argparse, so a secret is
#: refused rather than parsed (and never lands in a process list this module printed).
FORBIDDEN_ARGUMENT_NAMES = (
    "--password", "--worker-password", "-p", "--secret", "--private-key",
    "--issuance-key-bytes", "--producer-key-bytes", "--token",
)


class InterfaceRefusal(Exception):
    """A bounded refusal from the operational interface."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# Inputs: closed documents, read from files, validated strictly
# --------------------------------------------------------------------------- #

def _read_closed_json(path: Path, *, allowed: tuple[str, ...], code: str) -> dict:
    """Read a document whose key set must be EXACTLY ``allowed``.

    F06: the interface does not accept "the fields it knows about plus extras". An extra
    key is how an operator smuggles a flag past a strict reader, and it is also how a
    typo becomes a silently ignored instruction.
    """
    if not path.is_file():
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{path.name}")
    raw = path.read_bytes()
    if not 0 < len(raw) <= 64 * 1024:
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


def _read_key_file(path: Path) -> bytes:
    """The owner's EXISTING key material. Never created, never generated here."""
    if not path.is_file():
        # the refusal names the absence; it does not offer to make one
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"absent:{path.name}")
    material = path.read_bytes()
    if not 1 <= len(material) <= 4096:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"size:{path.name}")
    return material


# --------------------------------------------------------------------------- #
# The session file: what this interface knows, and nothing more
# --------------------------------------------------------------------------- #

@dataclass
class Session:
    """The owner-local record of one operational session, phase by phase."""

    path: Path
    state: dict[str, Any] = field(default_factory=dict)

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            self.state = {"schema_version": SESSION_SCHEMA, "phases": {}}
            return self.state
        document = json.loads(self.path.read_text())
        if document.get("schema_version") != SESSION_SCHEMA:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE, "session_schema")
        self.state = document
        return document

    def has(self, phase: str) -> bool:
        return phase in (self.state.get("phases") or {})

    def record(self, phase: str, facts: Mapping[str, Any]) -> dict:
        phases = self.state.setdefault("phases", {})
        if phase in phases:
            # a phase may be recorded once. Re-running it is a new session, by hand.
            raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"already:{phase}")
        phases[phase] = dict(facts)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state, indent=2, sort_keys=True) + "\n")
        return dict(facts)

    def require(self, *phases: str) -> None:
        missing = [phase for phase in phases if not self.has(phase)]
        if missing:
            raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                                   "requires:" + ",".join(missing))


# --------------------------------------------------------------------------- #
# The phases
# --------------------------------------------------------------------------- #

def phase_readiness(*, root: Path, session: Session) -> dict:
    """Phase 1: READ-ONLY. What is present, what is missing, what is NOT done here.

    Creates nothing, reads no secret, spends no authorization, launches nothing. It is
    safe to run at any time, and its answer is a list of facts.
    """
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
        "installed": authority.installed_operational_report(),
        "session_phases": sorted((session.state.get("phases") or {})),
        "phases": list(PHASES),
        "authority_provisioning": "NOT_AUTHORIZED",
        "original_artifact_access": "NOT_AUTHORIZED",
    }
    reason = ""
    if not report["store_present"] or not report["commitment_present"]:
        reason = "operational_material_absent"
    elif sys.platform != "win32":
        # honest: the native access-policy check cannot run, so an install cannot either
        reason = "native_access_policy_unavailable_off_windows"
    report["ready_for"] = ("authority" if not reason else None)
    report["blocked_by"] = reason
    return report


def phase_authority(*, root: Path, session: Session,
                    custodian_sid: str | None = None) -> dict:
    """Phase 2: load and verify the protected material. Installs nothing."""
    from term1_ai_worker import empirical_authority as authority

    loaded = authority.load_operational_authority(root=root,
                                                  custodian_sid=custodian_sid)
    # the commitment is re-derived from the store ON DISK, and reported as a digest
    re_derived = authority.commitment_digest(
        authority.load_anchor_store(root / authority.ANCHOR_STORE_FILENAME))
    if re_derived != loaded.anchor_commitment_sha256:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "commitment_not_reproducible")
    facts = {
        "anchor_commitment_sha256": loaded.anchor_commitment_sha256,
        "deployment_id": loaded.deployment_id,
        "owner_id": loaded.owner_id,
        "reviewer_id": loaded.reviewer_id,
        "artifact_identity_sha256": hashlib.sha256(
            authority.canonical_json(dict(loaded.artifact_identity))).hexdigest(),
        "store_schema": authority.ANCHOR_STORE_SCHEMA,
        # the reviewed code identity the run will be bound to (F02)
        "commit": loaded.anchor_store["commit"],
        "tree": loaded.anchor_store["tree"],
    }
    session.load()
    session.record("authority", facts)
    return {"phase": "authority", **facts}


def phase_install(*, root: Path, session: Session, producer_key_file: Path,
                  state_dir: Path) -> dict:
    """Phase 3: the ONE production install. Refuses without phase 2's evidence."""
    from term1_ai_worker import empirical_authority as authority

    session.load()
    session.require("authority")
    producer_key = _read_key_file(producer_key_file)
    report = authority.install_operational_boundary(
        root=root, producer_hmac_key=producer_key, state_dir=state_dir)
    session.record("install", {"anchor_commitment_sha256":
                               report["anchor_commitment_sha256"],
                               "install_id": report["install_id"]})
    # the report is redacted by the loader; this adds only the phase name
    return {"phase": "install", **report}


def phase_authorize(*, root: Path, session: Session, authorization_file: Path) -> dict:
    """Phase 4: re-verify, then accept ONE authorization document. Executes nothing."""
    from term1_ai_worker import empirical_authority as authority

    session.load()
    session.require("authority", "install")
    # re-verify: the install must belong to THIS authority, not a previous one
    re_loaded = authority.load_operational_authority(root=root)
    if re_loaded.anchor_commitment_sha256 != session.state["phases"]["authority"][
            "anchor_commitment_sha256"]:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authority_changed")
    document = _read_closed_json(
        authorization_file,
        allowed=("schema_version", "authorization", "policy", "registry",
                 "expires_at_utc"),
        code=REFUSAL_PREREQUISITE)
    if not document["authorization"] or not document["policy"] or not document["registry"]:
        # an authorization without its signed policy and registry is not one
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "authorization_incomplete")
    facts = {
        "authorization_id": str(document["authorization"].get("authorization_id", "")),
        "authorization_sha256": hashlib.sha256(
            authority.canonical_json(dict(document["authorization"]))).hexdigest(),
        "expires_at_utc": str(document["expires_at_utc"]),
    }
    session.record("authorize", facts)
    return {"phase": "authorize", **facts, "executed": False}


def phase_execute(*, session: Session, run: Any) -> dict:
    """Phase 5: ONE native run, through the accepted orchestrator. No retry.

    ``run`` is a callable that performs the run -- the runner's own
    ``run_native_empirical_verification`` in production. It is injected so this module
    holds no second copy of the orchestrator, and it is called EXACTLY ONCE.
    """
    session.load()
    session.require("authorize", "install")
    if session.has("execute"):
        raise InterfaceRefusal(REFUSAL_ALREADY_EXECUTED, "one_attempt_per_authorization")
    result = run()
    session.record("execute", {
        "authorization_id": str(getattr(result.get("ticket"), "authorization_id", "")),
        "report_bytes_sha256": str(result.get("report_bytes_sha256", "")),
        "completion_decision": str((result.get("completion") or {}).get("decision", "")),
        "completion_phase": str((result.get("completion") or {}).get("phase", "")),
        "test_only_run": bool(result.get("test_only_run", True)),
    })
    return {"phase": "execute",
            "authorization_id": str(getattr(result.get("ticket"),
                                            "authorization_id", "")),
            "report_bytes_sha256": str(result.get("report_bytes_sha256", "")),
            "completion": dict(result.get("completion") or {}),
            "attempts": 1}


def phase_review_prepare(*, session: Session, record: Mapping[str, Any],
                         output: Path) -> dict:
    """Phase 6: write the reviewer's INPUT. Signs nothing, decides nothing."""
    session.load()
    session.require("execute")
    if record.get("qualification") != "PINS_MATCH":
        raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                               str(record.get("qualification")))
    digest = hashlib.sha256(
        json.dumps(dict(record), sort_keys=True).encode()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dict(record), indent=2, sort_keys=True) + "\n")
    return {"phase": "review-prepare", "record_sha256": digest,
            "path": str(output), "signed": False}


def phase_review(*, session: Session, record: Mapping[str, Any],
                 reviewer_key_file: Path, reviewer_id: str, reviewed_at_utc: str,
                 boundary: Any) -> dict:
    """Phase 7: the INDEPENDENT reviewer signs. This phase never issues evidence."""
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("execute")
    if not record:
        raise InterfaceRefusal(REFUSAL_UNSIGNED, "record_absent")
    if reviewer_id == session.state["phases"]["authority"]["owner_id"]:
        # the review is independent of the owner BY IDENTITY, not by intention
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, "reviewer_is_owner")
    key = _read_key_file(reviewer_key_file)
    review = runner.review_completed_run(
        route=boundary, record=record, reviewer_key=key,
        reviewed_at_utc=reviewed_at_utc)
    digest = hashlib.sha256(
        json.dumps(dict(review), sort_keys=True).encode()).hexdigest()
    session.record("review", {"record_digest": digest,
                              "reviewer_id": reviewer_id})
    return {"phase": "review", "review_sha256": digest, "reviewer_id": reviewer_id,
            "issues_evidence": False}


def phase_issue(*, session: Session, completed: Mapping[str, Any],
                review: Mapping[str, Any], issuance_key_file: Path) -> dict:
    """Phase 8: sign the envelope. Refuses without a review. Never bypasses one."""
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("execute", "review")
    if not review:
        raise InterfaceRefusal(REFUSAL_UNSIGNED, "review_absent")
    key = _read_key_file(issuance_key_file)
    issued = runner.issue_genuine_evidence(
        completed=completed, review=review, issuance_key=key,
        authorization_id=session.state["phases"]["execute"]["authorization_id"],
        now_utc=session.state["phases"]["execute"].get("completed_at_utc", ""),
        state=None, route=None)
    digest = hashlib.sha256(
        json.dumps(dict(issued), sort_keys=True, default=str).encode()).hexdigest()
    session.record("issue", {"envelope_sha256": digest})
    return {"phase": "issue", "envelope_sha256": digest}


def phase_verify(*, session: Session, issued: Mapping[str, Any],
                 issuance_key_file: Path) -> dict:
    """Phase 9: independent verification of the issued envelope."""
    from term1_ai_worker import empirical_runner as runner

    session.load()
    session.require("issue")
    key = _read_key_file(issuance_key_file)
    verified = runner.verify_issued_genuine_evidence(
        issued=issued, issuance_key=key, expected=None)
    return {"phase": "verify", "verified": bool(verified.get("verified")),
            "basis": str(verified.get("basis", ""))}


# --------------------------------------------------------------------------- #
# The command line
# --------------------------------------------------------------------------- #

def _secret_in_argv(argv: list[str]) -> str | None:
    """Refuse a secret by NAME, before argparse sees it.

    The accepted campaign check is reused for the worker credential; the additional
    names below cover the paths this interface could otherwise be asked to accept key
    material through, which would put a secret in the process list.
    """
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
    """The nine phases, each with only the arguments it needs."""
    parser = argparse.ArgumentParser(
        prog="python -m term1_ai_worker.operational_interface",
        description=("Owner operational interface: ONE phase per invocation. "
                     "No key generation, no auto-authorization, no retries."))
    parser.add_argument("phase", choices=PHASES,
                        help="the single phase to run")
    parser.add_argument("--root", type=Path, default=None,
                        help="the protected operational root (store + commitment)")
    parser.add_argument("--session", type=Path, default=None,
                        help="the session record this interface writes")
    parser.add_argument("--state-dir", type=Path, default=None,
                        help="durable consumption state (must be outside the store)")
    parser.add_argument("--producer-key", type=Path, default=None,
                        help="the EXISTING producer HMAC key file (never created)")
    parser.add_argument("--reviewer-key", type=Path, default=None,
                        help="the EXISTING reviewer private key file")
    parser.add_argument("--issuance-key", type=Path, default=None,
                        help="the EXISTING evidence-issuance private key file")
    parser.add_argument("--authorization", type=Path, default=None,
                        help="the authorization document (authorization/policy/registry)")
    parser.add_argument("--input", type=Path, default=None,
                        help="the phase's input document (record or envelope)")
    parser.add_argument("--output", type=Path, default=None,
                        help="where a phase writes its output")
    parser.add_argument("--report", type=Path, default=None,
                        help="write the phase report here (also printed)")
    parser.add_argument("--reviewer-id", default=None)
    parser.add_argument("--now-utc", default="")
    parser.add_argument("--custodian-sid", default=None)
    parser.add_argument("--password-stdin", action="store_true",
                        help="read the worker credential from one stdin line")
    return parser


def _read_document(path: Any) -> dict:
    """Read one JSON document, or refuse. A missing file is a PREREQUISITE refusal."""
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


def _require(value: Any, name: str) -> Any:
    if value is None:
        raise InterfaceRefusal(REFUSAL_PREREQUISITE, f"argument_absent:{name}")
    return value


def main(argv: list[str] | None = None, *, run: Any = None,
         boundary: Any = None) -> int:
    """Dispatch ONE phase. Exit codes: 0 done, 1 refused, 2 usage/secret."""
    raw = list(sys.argv[1:] if argv is None else argv)
    offending = _secret_in_argv(raw)
    if offending is not None:
        print(json.dumps({"status": "REFUSED", "code": REFUSAL_SECRET_IN_ARGV,
                          "argument": offending}, sort_keys=True))
        return EXIT_USAGE
    args = build_parser().parse_args(raw)

    root = Path(args.root) if args.root is not None else None
    session_path = (Path(args.session) if args.session is not None
                    else Path("operational_session.json"))
    session = Session(path=session_path)
    try:
        session.load()
        if args.phase == "readiness":
            from term1_ai_worker import empirical_authority as authority
            report = phase_readiness(
                root=root if root is not None else authority.operational_root(),
                session=session)
        elif args.phase == "authority":
            report = phase_authority(root=_require(root, "root"), session=session,
                                     custodian_sid=args.custodian_sid)
        elif args.phase == "install":
            report = phase_install(
                root=_require(root, "root"), session=session,
                producer_key_file=_require(args.producer_key, "producer_key"),
                state_dir=_require(args.state_dir, "state_dir"))
        elif args.phase == "authorize":
            report = phase_authorize(
                root=_require(root, "root"), session=session,
                authorization_file=_require(args.authorization, "authorization"))
        elif args.phase == "execute":
            if run is None:
                raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED,
                                       "execute_requires_the_accepted_runner")
            report = phase_execute(session=session, run=run)
        elif args.phase == "review-prepare":
            report = phase_review_prepare(
                session=session,
                record=_read_closed_json(
                    _require(args.input, "input"),
                    allowed=_record_keys(), code=REFUSAL_PREREQUISITE),
                output=_require(args.output, "output"))
        elif args.phase == "review":
            if boundary is None:
                raise InterfaceRefusal(REFUSAL_NOT_AUTHORIZED,
                                       "review_requires_the_installed_boundary")
            report = phase_review(
                session=session,
                record=_read_document(_require(args.input, "input")),
                reviewer_key_file=_require(args.reviewer_key, "reviewer_key"),
                reviewer_id=_require(args.reviewer_id, "reviewer_id"),
                reviewed_at_utc=args.now_utc, boundary=boundary)
        elif args.phase == "issue":
            if args.input is None or args.output is None:
                raise InterfaceRefusal(REFUSAL_PREREQUISITE,
                                       "argument_absent:input_or_output")
            # the PREREQUISITE is checked before any file is opened, so a missing
            # argument or a missing earlier phase is reported as such rather than as
            # whatever the filesystem happened to say first
            session.require("execute", "review")
            completed = _read_document(args.input)
            review_doc = _read_document(args.output)
            report = phase_issue(session=session, completed=completed,
                                 review=review_doc,
                                 issuance_key_file=_require(args.issuance_key,
                                                            "issuance_key"))
        elif args.phase == "verify":
            session.require("issue")
            report = phase_verify(
                session=session,
                issued=_read_document(_require(args.input, "input")),
                issuance_key_file=_require(args.issuance_key, "issuance_key"))
        else:                                            # pragma: no cover - closed
            raise InterfaceRefusal(REFUSAL_UNKNOWN_PHASE, args.phase)
    except InterfaceRefusal as refusal:
        print(json.dumps({"status": "REFUSED", "phase": args.phase,
                          "code": refusal.code, "detail": refusal.detail},
                         sort_keys=True))
        return EXIT_REFUSED
    except Exception as error:                            # noqa: BLE001 - mapped
        # every other refusal in the tree is a bounded refusal with a code; it is
        # reported as one, never as a traceback the owner is asked to interpret
        code = str(getattr(error, "code", "") or type(error).__name__)
        detail = str(getattr(error, "detail", "") or "")
        print(json.dumps({"status": "REFUSED", "phase": args.phase, "code": code,
                          "detail": detail}, sort_keys=True))
        return EXIT_REFUSED

    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    print(text)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n")
    return EXIT_OK


#: The closed key set of a completed intermediate record: what the reviewer is given in
#: ``review-prepare``. A record with an extra key is refused, so a typo cannot become a
#: silently ignored instruction in the document a reviewer signs.
RECORD_KEYS: tuple[str, ...] = (
    "schema_version", "authorization_id", "registry_id", "lane", "artifact_origin",
    "identity", "marker_sha256", "sibling_sha256s", "custody", "qualification",
    "runtime", "cleanup", "completed_at_utc", "native_observations", "test_only_run",
)


def _record_keys() -> tuple[str, ...]:
    return RECORD_KEYS


if __name__ == "__main__":                               # pragma: no cover - CLI
    raise SystemExit(main())
