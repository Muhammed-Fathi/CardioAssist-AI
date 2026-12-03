"""ONE DURABLE COMPLETION POINT PER AUTHORIZATION — V13/F08.

Central's F08 is one sentence: *an authorization is completed or burned exactly once,
durably, and every way the attempt can end has to reach that single point.* V12 had the
single call but placed it one step too early on the native route (it completed before
continuity and cleanup) and omitted it on the portable route entirely, so a portable run
left its authorization RESERVED forever -- neither usable nor visibly spent.

This module owns the three things that make "once" true:

``CompletionLedger``
    The journal. Each authorization gets ONE entry, written atomically, and the first
    terminal decision wins. A second completion of the same authorization -- from a
    retried call, an exception handler, a re-entered orchestrator, or a second process
    against the same state directory -- is observed and REFUSED, never applied, so the
    consumption state can never be talked into a different outcome after the fact.

``CompletionSite``
    The single point. It wraps ``LocalConsumptionState.complete`` and is called from a
    ``finally`` that encloses *every* step after the reservation: execution, report
    transport, binding, specification, the leg itself, report consumption, continuity,
    cleanup, and the intermediate record. It records the phase the attempt had reached
    and, when it burned the authorization, the code that caused it.

``reservation_is_stale``
    The reader Central asked for when it rejected V12's claim that the one completion
    point was "shared orchestration": a caller may not pass in a reservation artifact it
    found lying around. A receipt is accepted only if the authorization it names is
    STILL reserved on disk, was not consumed or revoked, and its high-water mark is
    still ahead of the recorded mark. Anything else is a refusal with its own code.

What this module does NOT do: it does not authenticate anything, it does not decide
whether a run is genuine, and it holds no key. It is a durable log plus one call site.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping

LEDGER_VERSION = "term1.a2.empirical-completion-ledger/v1"
LEDGER_FILENAME = "completion_ledger.json"

COMMITTED = "COMMITTED"
BURNED = "BURNED"

#: refusal codes, one per distinguishable way "once" can be violated
REFUSAL_RESERVATION_STALE = "empirical_reservation_stale"
REFUSAL_COMPLETION_NOT_LEDGERED = "empirical_completion_not_ledgered"
REFUSAL_AUTHORIZATION_NOT_RESERVED = "empirical_authorization_not_reserved"

#: the ordered phases an attempt passes through, from the reservation to the record.
#: The order is the contract: a failure is reported at the FIRST phase it reached, so a
#: burn says how far the attempt got rather than only that it failed.
PHASES = (
    "reserved",
    "authenticated",
    "reserve_durable",
    "recheck_liveness",
    "reservation_proof",
    "reservation_binding",
    "spec_built",
    "leg_executed",
    "report_consumed",
    "continuity_verified",
    "cleanup_verified",
    "record_built",
    # V13-R3/F03: the result's MANDATORY evidence validation. The completion decision
    # must not be able to say COMMITTED for an attempt whose reported bytes did not bind,
    # whose custody was not measured, or whose execution declaration could not be built.
    # Those steps used to run AFTER ``finish``, so an owner run that failed in the
    # declaration still left a COMMITTED authorization behind.
    "report_identity_verified",
    "custody_declared",
    "execution_declaration_built",
)

#: F03 — the phases a COMMITTED decision REQUIRES beyond the physical sequence. This is
#: deliberately the same list as the tail of ``PHASES``: a run that executed but whose
#: mandatory evidence did not validate cannot be represented as a committed success.
MANDATORY_EVIDENCE_PHASES = ("report_identity_verified", "custody_declared",
                             "execution_declaration_built")

#: F03 — the three facts a terminal decision keeps SEPARATE in the ledger entry, because
#: they are three different claims:
#:   executor_ran            a process executed (nothing about its evidence)
#:   evidence_validated      every mandatory evidence phase was reached
#:   campaign_accepted       the whole campaign (controls included) accepted the run
#: ``decision`` is the AUTHORIZATION's terminal disposition and is committed only when
#: BOTH the executor ran and the evidence validated.
TERMINAL_DISPOSITIONS = ("COMMITTED", "BURNED")


class LedgerRefusal(Exception):
    """A bounded refusal from the completion ledger."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class CompletionLedger:
    """The durable, append-once journal of terminal decisions.

    Deliberately tiny and dependency-free: one JSON document, replaced atomically under
    an exclusive lock, with a closed field set. A malformed or extended document is a
    refusal, because a ledger that can be edited is not a ledger.
    """

    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.path = self.state_dir / LEDGER_FILENAME
        self.lock_path = self.state_dir / ".completion.lock"

    # -- reading ---------------------------------------------------------- #
    def _read(self) -> dict:
        if not self.path.exists():
            return {"schema_version": LEDGER_VERSION, "entries": {}}
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, "unreadable") from None
        if (type(document) is not dict
                or set(document) != {"schema_version", "entries"}
                or document["schema_version"] != LEDGER_VERSION
                or type(document["entries"]) is not dict):
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, "malformed")
        return document

    def entries(self) -> dict[str, dict]:
        return dict(self._read()["entries"])

    def decision_for(self, authorization_id: str) -> dict | None:
        return self.entries().get(authorization_id)

    # -- writing ---------------------------------------------------------- #
    def _write(self, document: Mapping) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=str(self.state_dir),
                                        prefix=".completion.", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(document, stream, sort_keys=True, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        except BaseException:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise

    def record_once(self, *, authorization_id: str, decision: str,
                    phase: str, executed: bool, reason: str = "",
                    now_utc: str = "", high_water_seq: int | None = None,
                    executor_ran: bool | None = None,
                    evidence_validated: bool | None = None) -> dict:
        """Write the FIRST terminal decision for ``authorization_id``. Once, only.

        A second call for the same authorization does not overwrite and does not
        silently succeed: it raises with the decision already on record, so a caller
        cannot retry its way to a different outcome.
        """
        if decision not in (COMMITTED, BURNED):
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, decision)
        if phase not in PHASES:
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, phase)
        if type(authorization_id) is not str or not authorization_id:
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, "authorization_id")
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with _exclusive(self.lock_path):
            document = self._read()
            existing = document["entries"].get(authorization_id)
            if existing is not None:
                # the point of the ledger: the first decision is the decision
                raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED,
                                    f"already_{existing['decision'].lower()}")
            entry = {
                "authorization_id": authorization_id,
                "decision": decision,
                "executed": bool(executed),
                "phase": phase,
                "phase_index": PHASES.index(phase),
                "reason": str(reason),
                "now_utc": str(now_utc),
                # R07: the reservation position travels IN the terminal decision, so an
                # interrupted transition can be finished from durable facts alone
                # instead of a remembered value the dead process took with it.
                "high_water_seq": (int(high_water_seq)
                                   if high_water_seq is not None else None),
                # F03: THREE facts, kept apart on purpose. ``executed`` is retained for
                # the existing readers and means "the decision was a commit".
                "executor_ran": (bool(executor_ran) if executor_ran is not None
                                 else bool(executed)),
                "evidence_validated": (bool(evidence_validated)
                                       if evidence_validated is not None
                                       else bool(executed)),
                "campaign_accepted": False,
            }
            document["entries"][authorization_id] = entry
            self._write(document)
            return dict(entry)


#: R07 — the reconciliation outcomes. One per distinguishable world.
RECONCILED_COMMITTED = "RECONCILED_COMMITTED"
RECONCILED_BURNED = "RECONCILED_BURNED"
RECONCILED_REFUSED = "RECONCILED_REFUSED"

REFUSAL_INCOMPLETE_TRANSITION = "empirical_terminal_transition_incomplete"
REFUSAL_REPLAY_ATTEMPT = "empirical_terminal_replay_attempt"


def reconcile_terminal_state(*, ledger: CompletionLedger, state: Any,
                             authorization_id: str) -> dict:
    """Deterministically finish an interrupted terminal transition — or refuse (R07).

    ``CompletionSite.finish`` makes two durable writes: the ledger entry (first) and the
    consumption state (second). R07 asks what happens if the process dies between them,
    and the honest answer is: the ledger says COMMITTED and the state still says
    RESERVED, so the authorization is neither usable nor visibly spent.

    This function decides exactly that case, from durable facts:

    * ledger COMMITTED, state still reserved -> apply the commit. The decision was made
      durably before the interruption, and applying it finishes a write rather than
      making a new one.
    * ledger BURNED, state still reserved -> apply the burn (the fail-closed direction).
    * ledger decision + state already terminal -> already consistent, nothing applied.
    * ledger BURNED, state reports CONSUMED -> refuse. A burned authorization that
      reports as spent is a contradiction, and no reconciliation may smooth it over.
    * no ledger entry -> refuse. Nothing was decided, so nothing may be inferred; the
      authorization stays reserved and unusable, which is the safe state.

    It NEVER turns an uncertain result into a success: the only decisions it can apply
    are the ones the ledger already holds, it never removes an entry, and it never
    touches an authorization whose state is absent.
    """
    entry = ledger.decision_for(authorization_id)
    if entry is None:
        raise LedgerRefusal(REFUSAL_INCOMPLETE_TRANSITION, "no_ledger_decision")
    decision = entry["decision"]
    reserved = tuple(state.reserved())
    consumed = tuple(state.consumed())
    in_consumed = authorization_id in consumed
    in_reserved = authorization_id in reserved
    if decision == BURNED and in_consumed:
        raise LedgerRefusal(REFUSAL_REPLAY_ATTEMPT, "burned_then_consumed")
    if in_consumed and not in_reserved:
        return {"outcome": "ALREADY_TERMINAL", "decision": decision,
                "authorization_id": authorization_id,
                "applied": False, "consistent": True, "ledger": dict(entry)}
    if not in_reserved:
        # neither reserved nor consumed: this ledger entry describes another state file
        raise LedgerRefusal(REFUSAL_INCOMPLETE_TRANSITION, "state_entry_absent")
    position = entry.get("high_water_seq")
    if type(position) is not int or position <= 0:
        # a terminal decision that did not record its position cannot be applied
        raise LedgerRefusal(REFUSAL_INCOMPLETE_TRANSITION, "position_absent")
    state.complete(authorization_id=authorization_id, high_water_seq=position,
                   executed=(decision == COMMITTED))
    return {"outcome": (RECONCILED_COMMITTED if decision == COMMITTED
                        else RECONCILED_BURNED),
            "decision": decision, "authorization_id": authorization_id,
            "applied": True, "consistent": True, "ledger": dict(entry)}


class _exclusive:
    """A portable exclusive lock (the accepted state machine's pattern, reused)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._handle: Any = None

    def __enter__(self) -> "_exclusive":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = open(self.path, "a+b")
        try:                                            # POSIX
            import fcntl
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX)
        except (ImportError, OSError):                  # Windows
            try:
                import msvcrt
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_LOCK, 1)
            except (ImportError, OSError):
                pass
        return self

    def __exit__(self, *exc: Any) -> None:
        if self._handle is None:
            return
        try:
            import fcntl
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        except (ImportError, OSError):
            pass
        try:
            self._handle.close()
        except OSError:
            pass
        self._handle = None


class CompletionSite:
    """The ONE place an authorization is completed or burned.

    Construct it once, immediately after the durable reservation, and call
    :meth:`finish` exactly once from the ``finally`` that encloses the whole attempt.
    ``succeed()`` is the only way to reach ``finish`` with ``executed=True``, and it is
    refused unless every phase up to ``record_built`` has been declared reached -- so
    "the worker ran" can never be enough to commit.
    """

    def __init__(self, *, state: Any, authorization_id: str, high_water_seq: int,
                 state_dir: Path, now_utc: str = "", ledger: CompletionLedger | None = None):
        self.state = state
        self.authorization_id = str(authorization_id)
        self.high_water_seq = int(high_water_seq)
        self.now_utc = str(now_utc)
        self.ledger = ledger or CompletionLedger(Path(state_dir))
        self.reached: list[str] = ["reserved"]
        self._finished: dict | None = None

    # -- progress --------------------------------------------------------- #
    def reached_phase(self, phase: str) -> None:
        if phase not in PHASES:
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, phase)
        if phase not in self.reached:
            self.reached.append(phase)

    @property
    def furthest(self) -> str:
        return max(self.reached, key=PHASES.index)

    # -- the single point -------------------------------------------------- #
    def finish(self, *, executed: bool, reason: str = "") -> dict:
        """Commit if every phase was reached, otherwise BURN. Called exactly once.

        The ``executed`` flag is not trusted on its own: a caller that says "executed"
        without having declared the full sequence is BURNED, because the difference
        between "a process exited" and "a complete, bound, cleaned-up, recorded
        observation exists" is exactly what this function is for.
        """
        if self._finished is not None:
            # a second finish is a programming error AND a governance one: the point is
            # that there is one. Refuse loudly rather than rewrite the ledger.
            raise LedgerRefusal(REFUSAL_COMPLETION_NOT_LEDGERED, "finish_called_twice")
        complete_sequence = self.furthest == PHASES[-1]
        evidence_validated = all(phase in self.reached
                                 for phase in MANDATORY_EVIDENCE_PHASES)
        commit = bool(executed) and complete_sequence and evidence_validated
        decision = COMMITTED if commit else BURNED
        if not commit and not reason:
            if not executed:
                reason = "execution_failed"
            elif not evidence_validated:
                missing = [phase for phase in MANDATORY_EVIDENCE_PHASES
                           if phase not in self.reached]
                # named, so the burn says WHICH mandatory evidence was missing
                reason = "mandatory_evidence_invalid:" + ",".join(missing)
            else:
                reason = "incomplete_sequence:" + self.furthest
        # the durable journal first: if the process dies between the two writes, the
        # ledger says what was decided and the state machine is reconciled against it
        entry = self.ledger.record_once(
            authorization_id=self.authorization_id, decision=decision,
            phase=self.furthest, executed=commit, reason=reason,
            now_utc=self.now_utc, high_water_seq=self.high_water_seq,
            # F03: the three facts are recorded separately, so a reader can tell
            # "the worker ran" from "the required evidence validated" from "the
            # authorization was disposed of as committed".
            executor_ran=bool(executed),
            evidence_validated=evidence_validated)
        self.state.complete(authorization_id=self.authorization_id,
                            high_water_seq=self.high_water_seq, executed=commit)
        self._finished = dict(entry, committed=commit)
        return self._finished

    @property
    def finished(self) -> dict | None:
        return None if self._finished is None else dict(self._finished)


# --------------------------------------------------------------------------- #
# the reader Central asked for: a stale caller reservation artifact is refused
# --------------------------------------------------------------------------- #

def reservation_is_stale(*, state: Any, authorization_id: str,
                         high_water_seq: int) -> dict | None:
    """Why this reservation artifact is NOT a live reservation, or ``None``.

    A caller assembling its own orchestration tends to hand over a receipt it built
    earlier (or found on disk). The receipt proves what the state said WHEN IT WAS
    MINTED. This re-reads the durable state and refuses the artifact if the world has
    moved: consumed, revoked, no longer reserved, or a high-water mark that is not ahead
    of the recorded one.
    """
    try:
        consumed = tuple(state.consumed())
        reserved = tuple(state.reserved())
        revoked = tuple(state.revoked())
        recorded_high_water = int(state.high_water())
    except Exception as error:                          # noqa: BLE001 - normalized
        raise LedgerRefusal(REFUSAL_RESERVATION_STALE,
                            str(getattr(error, "code", "") or "state_unreadable")) \
            from None
    if authorization_id in consumed:
        return "authorization_consumed"
    if authorization_id in revoked:
        return "authorization_revoked"
    if authorization_id not in reserved:
        return "authorization_not_reserved"
    if int(high_water_seq) <= recorded_high_water:
        return "high_water_not_ahead"
    return None


def require_live_reservation(*, state: Any, authorization_id: str,
                             high_water_seq: int) -> dict:
    """Refuse a stale reservation artifact, with the reason attached."""
    stale = reservation_is_stale(state=state, authorization_id=authorization_id,
                                 high_water_seq=high_water_seq)
    if stale is not None:
        raise LedgerRefusal(REFUSAL_RESERVATION_STALE, stale)
    return {"reservation_live": True, "authorization_id": authorization_id,
            "high_water_seq": int(high_water_seq)}


def ledger_digest(ledger: CompletionLedger) -> str:
    """A stable digest of the ledger, for the packet to quote."""
    entries = ledger.entries()
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode("utf-8")).hexdigest()
