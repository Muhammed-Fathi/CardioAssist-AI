"""A2 SEAM TRUST — the reviewed local trust boundary (candidate; D1–D5, D7).

Owns everything an execution authorization must be checked against, and states its
own limits honestly:

* **Trust anchors are configured here, not passed per run.** The producer HMAC key
  (artifact authentication), the execution-authorization Ed25519 public key, the
  evidence-issuance HMAC key and the review trust anchor are four *separate*
  entries. They are loaded once from a configured boundary; a caller cannot supply
  a substitute anchor to a run (R01/R04).
* **Durable single-use consumption.** Grant ids and high-water marks are recorded in
  a local state file, written with an exclusive-create + fsync + atomic rename
  pattern. Consumption is therefore atomic *for this file*. **It is not proof
  against a full-system restore**: an ordinary restorable local file cannot prevent
  an attacker who can roll the whole host back. The rollback assumption is declared
  in :data:`ROLLBACK_TRUST_ASSUMPTIONS` and repeated in every record; it is a real
  limitation, not a formality (D2).
* **Revocation is local and immediate.** A revoked authorization id refuses before
  execution and before issuance. Offline revocations are unknown until materialized
  here (D4).
* **The marker digest is bound here** (D7): the unsigned acceptance marker's digest
  is pinned as part of the configured identity for a bundle, alongside the manifest
  and source digests, rather than being taken from the artifact under admission.

This module is a candidate. It provisions no real key and issues no authorization.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import re
import secrets
import time
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping

TRUST_CANDIDATE = "A2-SEAM-TRUST-CANDIDATE-V1"
STATE_VERSION = "term1.a2.seam-consumption-state/v1"
RESERVATION_RECEIPT_VERSION = "term1.a2.reservation-receipt/v2"
RESERVATION_RECEIPT_DOMAIN = b"cardioassist.term1.a2.reservation-receipt/v2\x00"
REVOCATION_VERSION = "term1.a2.seam-revocation-list/v1"

ROLE_PRODUCER_HMAC = "producer_hmac"
ROLE_EXECUTION_AUTHORIZATION = "execution_authorization"
ROLE_EVIDENCE_ISSUANCE = "evidence_issuance"
ROLE_REVIEW = "review"

#: The four roles that must be separate. Collapsing any two is refused at load.
REQUIRED_ROLES = (ROLE_PRODUCER_HMAC, ROLE_EXECUTION_AUTHORIZATION,
                  ROLE_EVIDENCE_ISSUANCE, ROLE_REVIEW)

#: Declared, explicit trust assumptions for the local consumption state (D2).
ROLLBACK_TRUST_ASSUMPTIONS = MappingProxyType({
    "prevents": "REPLAY_WITHIN_THIS_STATE_FILE",
    "atomicity": "EXCLUSIVE_CREATE_FSYNC_RENAME",
    "limits": "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE",
    "operator_requirement": "STATE_FILE_CUSTODY_AND_BACKUP_EXCLUSION",
    "offline_revocation": "UNKNOWN_UNTIL_MATERIALIZED_LOCALLY",
})

REFUSAL_ANCHORS_MALFORMED = "trust_anchors_malformed"
REFUSAL_ANCHORS_NOT_SEPARATED = "trust_anchors_not_separated"
REFUSAL_STATE_MALFORMED = "consumption_state_malformed"
REFUSAL_STATE_REGRESSED = "consumption_state_regressed"
REFUSAL_REVOCATION_MALFORMED = "revocation_list_malformed"


class TrustRefusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


@dataclass(frozen=True, slots=True)
class TrustAnchors:
    """The independently configured boundary. Immutable once built."""

    producer_hmac_key: bytes
    execution_authorization_public_key: Any
    evidence_issuance_key: bytes
    review_anchor: bytes
    deployment_id: str
    commit: str
    tree: str
    state_dir: Path
    excluded_owner_ids: tuple[str, ...] = ()

    def role_digests(self) -> dict:
        """A digest per role, so separation can be asserted without exposing keys."""
        def digest(value):
            raw = value if isinstance(value, (bytes, bytearray)) else (
                value.public_bytes_raw()
                if hasattr(value, "public_bytes_raw") else repr(value).encode())
            return hashlib.sha256(bytes(raw)).hexdigest()
        return {ROLE_PRODUCER_HMAC: digest(self.producer_hmac_key),
                ROLE_EXECUTION_AUTHORIZATION: digest(
                    self.execution_authorization_public_key),
                ROLE_EVIDENCE_ISSUANCE: digest(self.evidence_issuance_key),
                ROLE_REVIEW: digest(self.review_anchor)}

    def worker_anchors(self, *, scratch_root: Path) -> dict:
        """What may cross into the worker: the PUBLIC key only (R05).

        The producer HMAC key, the evidence-issuance key and the review anchor
        deliberately DO NOT cross this boundary.
        """
        # Plain data only: the boundary is a process boundary, so the public key
        # crosses as raw bytes and the worker rebuilds the verifier itself. The
        # producer HMAC key, evidence key and review anchor never cross (R05).
        public = self.execution_authorization_public_key
        raw = (public.public_bytes_raw() if hasattr(public, "public_bytes_raw")
               else bytes(public))
        return {"execution_authorization": raw,
                "scratch_root": str(scratch_root)}

    def boundary(self) -> dict:
        """The values a worker's authorization check is bound to."""
        return {"commit": self.commit, "tree": self.tree,
                "deployment_id": self.deployment_id,
                "excluded_owner_ids": tuple(self.excluded_owner_ids)}


def build_trust_anchors(*, producer_hmac_key: bytes,
                        execution_authorization_public_key: Any,
                        evidence_issuance_key: bytes, review_anchor: bytes,
                        deployment_id: str, commit: str, tree: str,
                        state_dir: Path,
                        excluded_owner_ids: tuple[str, ...] = ()) -> TrustAnchors:
    """Validate and freeze the boundary. Separation is enforced here (D3)."""
    if not all(isinstance(v, (bytes, bytearray)) and 32 <= len(v) <= 4096
               for v in (producer_hmac_key, evidence_issuance_key, review_anchor)):
        raise TrustRefusal(REFUSAL_ANCHORS_MALFORMED)
    if execution_authorization_public_key is None:
        raise TrustRefusal(REFUSAL_ANCHORS_MALFORMED)
    if not (isinstance(commit, str) and len(commit) == 40
            and isinstance(tree, str) and len(tree) == 40
            and isinstance(deployment_id, str) and deployment_id):
        raise TrustRefusal(REFUSAL_ANCHORS_MALFORMED)
    anchors = TrustAnchors(
        producer_hmac_key=bytes(producer_hmac_key),
        execution_authorization_public_key=execution_authorization_public_key,
        evidence_issuance_key=bytes(evidence_issuance_key),
        review_anchor=bytes(review_anchor), deployment_id=deployment_id,
        commit=commit, tree=tree, state_dir=Path(state_dir),
        excluded_owner_ids=tuple(excluded_owner_ids))
    digests = anchors.role_digests()
    if len(set(digests.values())) != len(digests):
        # Two roles sharing one key material is exactly the failure D3 forbids.
        raise TrustRefusal(REFUSAL_ANCHORS_NOT_SEPARATED)
    return anchors


# --------------------------------------------------------------------------- #
# D2/D4: durable consumption state, atomic single-use, local revocation
# --------------------------------------------------------------------------- #

class ReservationLock:
    """Exclusive inter-process lock around a read-modify-write (C01).

    Atomic *replacement* makes a single write all-or-nothing; it does NOT make a
    read-modify-write atomic. Two processes that read the same state and then each
    write would both succeed, so the operation is serialized with an exclusive
    lock file that is created with ``O_CREAT|O_EXCL`` and released in ``finally``.
    """

    def __init__(self, path: Path, *, timeout: float = 30.0):
        self.path = Path(path)
        self.timeout = timeout
        self._handle = None

    def _owner_is_dead(self) -> bool:
        try:
            raw = self.path.read_text(encoding="utf-8").strip()
            pid = int(raw)
        except (OSError, ValueError):
            return False                      # unknown owner: assume alive
        if pid <= 0 or pid == os.getpid():
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except (PermissionError, OSError):
            return False                      # exists but not ours: assume alive
        return False

    def __enter__(self) -> "ReservationLock":
        self.reclaimed = False
        deadline = time.monotonic() + self.timeout
        self.path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                self._handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
                os.write(self._handle, f"{os.getpid()}".encode())
                os.fsync(self._handle)
                return self
            except FileExistsError:
                # A lock is NEVER removed merely because it is old: its owner may
                # still be alive and merely slow. It is only reclaimed when the
                # recorded owner pid is provably gone, and even then the reclaim is
                # recorded so the caller can see it happened.
                if self._owner_is_dead():
                    try:
                        self.path.unlink()
                        self.reclaimed = True
                    except OSError:
                        pass
                    continue
                if time.monotonic() > deadline:
                    raise TrustRefusal("consumption_lock_timeout") from None
                time.sleep(0.005 + 0.01 * random.random())

    def __exit__(self, *_):
        if self._handle is not None:
            try:
                os.close(self._handle)
            finally:
                self._handle = None
        try:
            self.path.unlink()
        except OSError:
            pass


class ConsumptionState:
    """Local, exclusively-locked, durable single-use consumption state (C01).

    * every read-modify-write happens under :class:`ReservationLock`, so two
      concurrent processes serialize instead of both succeeding;
    * ``reserve`` is separate from ``commit``: a grant is RESERVED durably *before*
      deserialization, and a crash leaves it reserved (never silently reusable);
    * a reserved-then-failed authorization is recorded as ``burned`` and refuses
      reuse, so a failed execution cannot restore an already-used grant;
    * revocation is re-read at both the execution and the issuance boundary.

    Declared limit, unchanged and not overstated: an ordinary restorable local file
    cannot defeat a full-system rollback.
    """

    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_path = self.state_dir / "consumption_state.json"
        self.revocation_path = self.state_dir / "revocation_list.json"
        self.lock_path = self.state_dir / ".consumption.lock"

    def _lock(self) -> ReservationLock:
        return ReservationLock(self.lock_path)

    # -- reading -------------------------------------------------------------
    def _read(self, path: Path, version: str, keys: set) -> dict:
        if not path.exists():
            return {"schema_version": version,
                    **{k: ([] if k != "high_water" else 0) for k in keys}}
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            raise TrustRefusal(REFUSAL_STATE_MALFORMED) from None
        if type(doc) is not dict or doc.get("schema_version") != version:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        if set(doc) != {"schema_version", *keys}:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return doc

    def _write(self, path: Path, doc: Mapping) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        # Create the temp file 0600 BEFORE writing content, so the custodian-only
        # authority is never briefly group/world readable, and so no reader ever
        # observes a partially written state through the published path.
        fd = os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(doc, sort_keys=True, indent=2))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        # The state file carries the custodian-only reservation authority, so it is
        # never group/world readable -- and the mode is re-applied on every write
        # because os.replace() brings the temp file's mode with it.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        try:
            handle_dir = os.open(self.state_dir, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(handle_dir)
        except OSError:
            pass
        finally:
            os.close(handle_dir)

    def _state_keys(self) -> set:
        return {"high_water", "consumed", "reserved", "reservation_authority_hex"}

    def high_water(self) -> int:
        doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
        value = doc["high_water"]
        if type(value) is not int or value < 0:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return value

    def consumed(self) -> tuple[str, ...]:
        doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
        if type(doc["consumed"]) is not list or any(
                type(v) is not str for v in doc["consumed"]):
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return tuple(doc["consumed"])

    def reserved(self) -> tuple[str, ...]:
        doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
        if type(doc["reserved"]) is not list or any(
                type(v) is not str for v in doc["reserved"]):
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return tuple(doc["reserved"])

    def revoked(self) -> tuple[str, ...]:
        if not self.revocation_path.exists():
            return ()
        try:
            doc = json.loads(self.revocation_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            raise TrustRefusal(REFUSAL_REVOCATION_MALFORMED) from None
        if (type(doc) is not dict or doc.get("schema_version") != REVOCATION_VERSION
                or set(doc) != {"schema_version", "revoked"}
                or type(doc["revoked"]) is not list
                or any(type(v) is not str for v in doc["revoked"])):
            raise TrustRefusal(REFUSAL_REVOCATION_MALFORMED)
        return tuple(doc["revoked"])

    # -- the atomic reservation ----------------------------------------------
    def reserve(self, *, authorization_id: str, high_water_seq: int,
                now_utc: str | None = None) -> dict:
        """Durably RESERVE one authorization. Exclusive across processes (C01).

        Called *before* deserialization. On success the id is recorded in
        ``reserved``; it is never handed out again, even if execution then fails.
        """
        if type(authorization_id) is not str or not authorization_id:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        if type(high_water_seq) is not int or high_water_seq <= 0:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        authority = self.authority_key()     # outside the lock: may create state
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            if authorization_id in doc["consumed"]:
                raise TrustRefusal("authorization_already_consumed")
            if authorization_id in doc["reserved"]:
                raise TrustRefusal("authorization_already_consumed")
            if authorization_id in self.revoked():
                raise TrustRefusal("authorization_revoked")
            if high_water_seq <= doc["high_water"]:
                raise TrustRefusal(REFUSAL_STATE_REGRESSED)
            doc["reserved"].append(authorization_id)
            self._write(self.state_path, doc)
            return self._receipt(authorization_id=authorization_id,
                                 high_water_seq=high_water_seq,
                                 doc=doc, authority=authority)

    def authority_key(self) -> bytes:
        """The custodian-only reservation authority, created once on first use.

        It lives in the custodian state file and never travels: not into a worker
        spec, not into an envelope, not into any transport. The unprivileged worker
        only ever sees receipts, which it can check but not mint.
        """
        if self.state_path.exists():
            raw = self._read(self.state_path, STATE_VERSION,
                             self._state_keys()).get("reservation_authority_hex")
            if type(raw) is str and len(raw) == 64:
                return bytes.fromhex(raw)
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            raw = doc.get("reservation_authority_hex")
            if type(raw) is str and len(raw) == 64:
                return bytes.fromhex(raw)
            authority = secrets.token_bytes(32)
            self.state_dir.mkdir(parents=True, exist_ok=True)
            doc["reservation_authority_hex"] = authority.hex()
            self._write(self.state_path, doc)
            return authority

    def _receipt(self, *, authorization_id: str, high_water_seq: int,
                 doc: Mapping, authority: bytes) -> dict:
        material = {
            "schema_version": RESERVATION_RECEIPT_VERSION,
            "authorization_id": authorization_id,
            "high_water_seq": high_water_seq,
            "state_version": STATE_VERSION,
            "state_high_water": doc["high_water"],
            "reserved": sorted(doc["reserved"]),
            "consumed": sorted(doc["consumed"]),
        }
        if authorization_id not in material["reserved"]:
            # Never mint a receipt for a reservation that is not durable on disk.
            raise TrustRefusal("reservation_not_durable")
        return {"reservation": material,
                "receipt_key_id": hashlib.sha256(authority).hexdigest()[:16],
                "mac": hmac.new(authority,
                                RESERVATION_RECEIPT_DOMAIN + _canonical(material),
                                hashlib.sha256).hexdigest()}

    def reservation_proof(self, *, authorization_id: str,
                          high_water_seq: int) -> dict:
        """A KEYED, state-bound receipt for one durable reservation (B03).

        The previous revision returned an unkeyed digest over fields the caller
        already knew, so any caller could mint one; it proved nothing. This receipt

        * is bound to the exact reservation (id + sequence);
        * is bound to the DURABLE STATE it came from -- the recorded high-water mark
          and the exact ``reserved``/``consumed`` lists on disk -- so it cannot be
          replayed against a different state file or another deployment;
        * is keyed with HMAC-SHA256 under the custodian-only authority, so an
          unprivileged worker or any other caller cannot forge or recompute it;

        and it is only minted for a reservation that is on disk right now.
        """
        authority = self.authority_key()
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            return self._receipt(authorization_id=authorization_id,
                                 high_water_seq=high_water_seq,
                                 doc=doc, authority=authority)

    @staticmethod
    def verify_reservation_proof(proof: Mapping | None, *,
                                 authorization_id: str,
                                 high_water_seq: int,
                                 authority_key: bytes | None) -> dict:
        """Verify a receipt WITHOUT the authority. Custodian and worker share this.

        ``authority_key`` is the custodian's key. The unprivileged worker calls this
        with ``authority_key=None``, which verifies everything a receipt can prove
        without the secret -- the exact reservation, the recorded durable state and
        the key identity -- and refuses anything else. Only the custodian can prove
        the MAC, and it does so before it issues evidence.
        """
        if not isinstance(proof, Mapping) or set(proof) != {
                "reservation", "receipt_key_id", "mac"}:
            raise TrustRefusal("reservation_proof_missing")
        material = proof["reservation"]
        if type(material) is not dict or set(material) != {
                "schema_version", "authorization_id", "high_water_seq",
                "state_version", "state_high_water", "reserved", "consumed"}:
            raise TrustRefusal("reservation_proof_malformed")
        if material["schema_version"] != RESERVATION_RECEIPT_VERSION:
            raise TrustRefusal("reservation_proof_malformed")
        if (material["authorization_id"] != authorization_id
                or material["high_water_seq"] != high_water_seq
                or material["state_version"] != STATE_VERSION):
            raise TrustRefusal("reservation_proof_mismatch")
        if (type(material["state_high_water"]) is not int
                or material["state_high_water"] < 0
                or high_water_seq <= material["state_high_water"]
                or type(material["reserved"]) is not list
                or type(material["consumed"]) is not list
                or authorization_id not in material["reserved"]
                or authorization_id in material["consumed"]):
            raise TrustRefusal("reservation_proof_mismatch")
        if type(proof["receipt_key_id"]) is not str or len(proof["receipt_key_id"]) != 16 \
                or type(proof["mac"]) is not str or len(proof["mac"]) != 64:
            raise TrustRefusal("reservation_proof_malformed")
        if authority_key is not None:
            if not hmac.compare_digest(
                    hashlib.sha256(authority_key).hexdigest()[:16],
                    proof["receipt_key_id"]):
                raise TrustRefusal("reservation_proof_wrong_authority")
            expected = hmac.new(
                authority_key,
                RESERVATION_RECEIPT_DOMAIN + _canonical(material),
                hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, proof["mac"]):
                raise TrustRefusal("reservation_proof_mismatch")
        return {"reservation_verified": True,
                "receipt_authenticated": authority_key is not None,
                "authorization_id": authorization_id,
                "high_water_seq": high_water_seq}

    def reservation_binding(self, *, proof: Mapping,
                            authorization_id: str,
                            high_water_seq: int) -> dict:
        """T03: the commitment to a reservation the CUSTODIAN has authenticated.

        Called only after :meth:`verify_reservation_proof` with this state's authority
        key returned ``receipt_authenticated``. The result is plain data that travels
        in the protected spec: it names the receipt by MAC digest and binds the exact
        durable-state material, so a worker can re-derive and compare every field
        without ever holding the authority.
        """
        return {
            "authorization_id": authorization_id,
            "high_water_seq": high_water_seq,
            "receipt_mac_sha256": hashlib.sha256(
                str(proof["mac"]).encode("ascii")).hexdigest(),
            "receipt_key_id": proof["receipt_key_id"],
            "reservation_sha256": hashlib.sha256(
                _canonical(proof["reservation"])).hexdigest(),
            "custodian_verified_mac": True,
            "custodian_verified_live": True,
            "state_version": proof["reservation"]["state_version"],
        }

    def assert_not_revoked(self, *, authorization_id: str) -> None:
        """Re-read the revocation list from disk, immediately before acting (B03).

        Used at BOTH boundaries. It is deliberately narrower than
        ``assert_live``: by issuance time the grant has already been committed, so
        "consumed" is the expected state and only revocation can still forbid it.
        """
        if authorization_id in self.revoked():
            raise TrustRefusal("authorization_revoked")

    def assert_live(self, *, authorization_id: str) -> None:
        """Not revoked and not already spent. The gate BEFORE execution (B03)."""
        self.assert_not_revoked(authorization_id=authorization_id)
        if authorization_id in self.consumed():
            raise TrustRefusal("authorization_already_consumed")

    def complete(self, *, authorization_id: str, high_water_seq: int,
                 executed: bool, reason: str = "execution_failed") -> dict:
        """The ONE completion point: commit on success, burn on failure (B03)."""
        if executed:
            return self.commit(authorization_id=authorization_id,
                               high_water_seq=high_water_seq)
        return self.burn(authorization_id=authorization_id, reason=reason)

    def commit(self, *, authorization_id: str, high_water_seq: int) -> dict:
        """Promote a reservation to consumed and advance the high-water mark."""
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            if authorization_id in doc["consumed"]:
                raise TrustRefusal("authorization_already_consumed")
            if authorization_id not in doc["reserved"]:
                # A commit without a prior reservation is a bypass attempt.
                raise TrustRefusal("authorization_not_reserved")
            if high_water_seq <= doc["high_water"]:
                raise TrustRefusal(REFUSAL_STATE_REGRESSED)
            doc["reserved"] = [r for r in doc["reserved"] if r != authorization_id]
            doc["consumed"].append(authorization_id)
            doc["high_water"] = high_water_seq
            self._write(self.state_path, doc)
            return {"consumed": authorization_id, "high_water": doc["high_water"]}

    def burn(self, *, authorization_id: str, reason: str = "execution_failed") -> dict:
        """A reserved grant whose execution failed is spent, never restored."""
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            if authorization_id in doc["reserved"]:
                doc["reserved"] = [r for r in doc["reserved"]
                                   if r != authorization_id]
            if authorization_id not in doc["consumed"]:
                doc["consumed"].append(authorization_id)
            self._write(self.state_path, doc)
            return {"burned": authorization_id, "reason": reason}

    def revoke(self, authorization_id: str) -> dict:
        with self._lock():
            existing = list(self.revoked())
            if authorization_id not in existing:
                existing.append(authorization_id)
                self._write(self.revocation_path,
                            {"schema_version": REVOCATION_VERSION,
                             "revoked": existing})
        return {"revoked": tuple(sorted(existing))}

    # -- compatibility: consume() is reserve+commit in one atomic critical section
    def consume(self, *, authorization_id: str, high_water_seq: int) -> dict:
        with self._lock():
            doc = self._read(self.state_path, STATE_VERSION, self._state_keys())
            if authorization_id in doc["consumed"]:
                raise TrustRefusal("authorization_already_consumed")
            if high_water_seq <= doc["high_water"]:
                raise TrustRefusal(REFUSAL_STATE_REGRESSED)
            doc["consumed"].append(authorization_id)
            doc["high_water"] = high_water_seq
            self._write(self.state_path, doc)
            return {"consumed": authorization_id, "high_water": doc["high_water"]}


# --------------------------------------------------------------------------- #
# C01: strict UTC parsing and a trusted measured clock
# --------------------------------------------------------------------------- #

RFC3339_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")


def parse_utc(value: str, *, code: str = "trusted_time_malformed") -> datetime:
    """Parse an RFC 3339 UTC timestamp strictly (no naive or offset forms)."""
    if type(value) is not str or not RFC3339_UTC.match(value):
        raise TrustRefusal(code)
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
    except ValueError:
        raise TrustRefusal(code) from None


def format_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def trusted_now(*, clock: "Callable[[], datetime] | None" = None,
                not_before: str | None = None) -> str:
    """The trusted measured clock. A caller-supplied 'now' cannot authorize.

    ``clock`` is the configured boundary's clock (e.g. a monotonic-corrected
    source on the owner host); ``not_before`` is the last value this boundary
    issued, so time cannot appear to move backwards (clock rollback).
    """
    moment = (clock or (lambda: datetime.now(timezone.utc)))()
    if not isinstance(moment, datetime) or moment.tzinfo is None:
        raise TrustRefusal("trusted_time_malformed")
    text = format_utc(moment)
    if not_before is not None and text < not_before:
        raise TrustRefusal("trusted_time_regressed")
    return text


# --------------------------------------------------------------------------- #
# D7: the pinned identity a capture must match, configured outside the artifact
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class PinnedArtifactIdentity:
    """Independently pinned expectations for one artifact (D5, D7).

    These are supplied by the operator from the reviewed records — **not** read
    from the artifact being admitted. ``marker_sha256`` binds the unsigned
    acceptance marker independently (D7).
    """

    bundle_dir_name: str
    manifest_sha256: str
    source_sha256: str
    marker_sha256: str
    panel_contract_sha256: str

    def check(self, *, manifest_sha256: str, source_sha256: str,
              marker_sha256: str, panel_contract_sha256: str,
              bundle_dir_name: str) -> dict:
        mismatches = []
        for label, want, got in (
                ("bundle_dir_name", self.bundle_dir_name, bundle_dir_name),
                ("manifest_sha256", self.manifest_sha256, manifest_sha256),
                ("source_sha256", self.source_sha256, source_sha256),
                ("marker_sha256", self.marker_sha256, marker_sha256),
                ("panel_contract_sha256", self.panel_contract_sha256,
                 panel_contract_sha256)):
            if not isinstance(want, str) or not want or want != got:
                mismatches.append(label)
        if mismatches:
            raise TrustRefusal("pinned_identity_mismatch")
        return {"pinned_identity_verified": True, "fields": 5}


def require_hex64(value: str, code: str = REFUSAL_ANCHORS_MALFORMED) -> str:
    if (type(value) is not str or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)):
        raise TrustRefusal(code)
    return value


def key_id_of(key: bytes) -> str:
    return hashlib.sha256(key).hexdigest()[:16]


def constant_time_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode(), right.encode())
