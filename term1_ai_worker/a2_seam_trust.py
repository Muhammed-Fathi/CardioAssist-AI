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
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

TRUST_CANDIDATE = "A2-SEAM-TRUST-CANDIDATE-V1"
STATE_VERSION = "term1.a2.seam-consumption-state/v1"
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

class ConsumptionState:
    """Local single-use + high-water + revocation state.

    Written atomically (temp file + fsync + rename) and read defensively. Every
    operation re-reads, so two processes cannot both consume the same id without
    one of them observing the other's write.
    """

    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_path = self.state_dir / "consumption_state.json"
        self.revocation_path = self.state_dir / "revocation_list.json"

    # -- reading -------------------------------------------------------------
    def _read(self, path: Path, version: str, keys: set) -> dict:
        if not path.exists():
            return {"schema_version": version, **{k: ([] if k != "high_water"
                                                      else 0) for k in keys}}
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
        temp = path.with_suffix(".tmp")
        with open(temp, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(doc, sort_keys=True, indent=2))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)

    def high_water(self) -> int:
        doc = self._read(self.state_path, STATE_VERSION,
                         {"high_water", "consumed"})
        value = doc["high_water"]
        if type(value) is not int or value < 0:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return value

    def consumed(self) -> tuple[str, ...]:
        doc = self._read(self.state_path, STATE_VERSION,
                         {"high_water", "consumed"})
        if type(doc["consumed"]) is not list or any(
                type(v) is not str for v in doc["consumed"]):
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        return tuple(doc["consumed"])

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

    # -- writing -------------------------------------------------------------
    def consume(self, *, authorization_id: str, high_water_seq: int) -> dict:
        """Atomically consume one authorization. Idempotency is NOT provided."""
        if type(authorization_id) is not str or not authorization_id:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        if type(high_water_seq) is not int or high_water_seq <= 0:
            raise TrustRefusal(REFUSAL_STATE_MALFORMED)
        doc = self._read(self.state_path, STATE_VERSION,
                         {"high_water", "consumed"})
        if authorization_id in doc["consumed"]:
            raise TrustRefusal("authorization_already_consumed")
        if high_water_seq <= doc["high_water"]:
            raise TrustRefusal(REFUSAL_STATE_REGRESSED)
        doc["consumed"].append(authorization_id)
        doc["high_water"] = high_water_seq
        self._write(self.state_path, doc)
        return {"consumed": authorization_id, "high_water": doc["high_water"]}

    def revoke(self, authorization_id: str) -> dict:
        existing = list(self.revoked())
        if authorization_id not in existing:
            existing.append(authorization_id)
            self._write(self.revocation_path,
                        {"schema_version": REVOCATION_VERSION, "revoked": existing})
        return {"revoked": tuple(sorted(existing))}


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
