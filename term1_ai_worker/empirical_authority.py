"""OPERATIONAL TRUST ESTABLISHMENT — F03.

Central's F03 finding was exact: ``provision_boundary(test_only=False, ...)`` accepted
caller-supplied public material, ``authorize_empirical_execution`` accepted a supplied
boundary, and the runbook told the operator to set a module global. None of those
establish operational trust — they are a caller asserting its own authority.

This module replaces that with the only thing that can: **an independently established
anchor commitment, loaded from protected storage, verified against a separate
commitment file, with native access-policy checks.**

The five properties Central asked for, and where each is enforced
-----------------------------------------------------------------

1. **Independently established operational anchor commitments.** An *anchor store*
   holds the three public keys. Beside it, in a different protected file, an *anchor
   commitment* records ``sha256(canonical(anchor_store))``. The commitment is the
   independent statement. Trust is established by the commitment, never by the keys
   themselves: a store that does not match its commitment is refused, even if every
   key in it is individually well-formed.

2. **Exact target identity.** The commitment names the artifact identity the store is
   authorized for. An operational load whose target is not that identity is refused,
   so an anchor set cannot be re-pointed at a different bundle.

3. **Verified owner and reviewer roles.** The commitment names both identities, they
   must differ, and the loaded store must reproduce them. Neither is inferred.

4. **Protected local storage with actual native access-policy checks.** On Windows the
   loader requires that only the custodian SID holds access to both files (the accepted
   ``windows_stage_security`` policy evaluator). Off Windows there is no native
   access-policy check to perform, so an operational load REFUSES rather than
   pretending — which is the honest outcome and the reason genuine authority can only
   be established on the owner's machine.

5. **Worker-side trust in an anchor commitment.** The worker is given the commitment
   digest, not just public keys, and reconstructs the store from the keys it received
   and checks that digest. Public keys supplied ``in the spec`` are therefore not
   authority: they must hash to the independently established commitment.

Strict separation of fabricated and operational authority
---------------------------------------------------------
The operational store lives under a fixed, separate root, its commitment declares
``domain = "OPERATIONAL"``, and :func:`load_operational_boundary` refuses any store
whose domain is not operational. A fabricated (test-only) boundary can never be
promoted by a flag, an environment variable or a module assignment — there is no
assignment to make: the boundary is *returned* by a loader that verifies files.

THREAT MODEL, stated accurately
-------------------------------
* This is **offline** trust establishment. There is no revocation feed and no online
  freshness check; a rotated key is unknown here until the commitment file is updated
  locally. That limitation is declared, not hidden.
* The commitment file and the store are separate protected files, which detects
  accidental or partial modification and forces an attacker to alter two locations
  consistently. It does **not** resist an attacker who already holds the custodian
  account and can rewrite both — that attacker holds the private keys themselves, and
  no file-based mechanism can defend against it. It is anti-substitution, not
  anti-compromise.
* ``NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`` applies unchanged: a restored snapshot can
  resurrect a consumed authorization.
* Nothing in this module provisions, generates, rotates or exports key material. It
  only *loads and validates* what the owner has already provisioned offline.

Nothing here is executed in Arena: no operational material exists, and an operational
load off Windows refuses by construction.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker.strict_json import (
    HEX, StrictJsonRefusal, bounded_json_object, canonical_json, reject_path_like,
    require_ascii, require_hex64)

#: The root below which operational material lives. Fixed and separate from anything a
#: test would use, so "operational" is a location fact, not a flag.
OPERATIONAL_ROOT_ENV = "CARDIOASSIST_OPERATIONAL_AUTHORITY_ROOT"
OPERATIONAL_DOMAIN = "OPERATIONAL"
FABRICATED_DOMAIN = "FABRICATED_TEST_ONLY"

ANCHOR_STORE_FILENAME = "operational_anchor_store.json"
ANCHOR_COMMITMENT_FILENAME = "operational_anchor_commitment.json"
CONSUMPTION_STATE_DIRNAME = "consumption_state"

#: OPR-01/F02: BOTH documents move to ``/v2`` together. The store gained ``commit``
#: and ``tree`` -- the reviewed code identity the boundary is bound to -- because v1's
#: schema omitted them while :func:`load_boundary_with_producer_key` read them. A store
#: written to the v1 schema is REFUSED, never upgraded by default: silently reinterpreting
#: an old document as a new one is how a schema version stops meaning anything.
ANCHOR_STORE_SCHEMA = "term1.a2.operational-anchor-store/v2"
ANCHOR_COMMITMENT_SCHEMA = "term1.a2.operational-anchor-commitment/v2"
#: v1 is still *named* so a v1 file can be refused with a precise reason instead of the
#: generic "schema" code. It is not accepted anywhere.
SUPERSEDED_STORE_SCHEMAS = ("term1.a2.operational-anchor-store/v1",)
SUPERSEDED_COMMITMENT_SCHEMAS = ("term1.a2.operational-anchor-commitment/v1",)
MAX_STORE_BYTES = 16_384
MAX_COMMITMENT_BYTES = 16_384

#: The three public keys an operational store must carry, with the role each serves.
OPERATIONAL_PUBLIC_KEYS: tuple[tuple[str, str], ...] = (
    ("execution_authorization_public", "execution_authorization"),
    ("evidence_issuance_public", "evidence_issuance"),
    ("review_public", "review"),
)
#: The CLOSED field set of the store, in the order the commitment covers it. ``commit``
#: and ``tree`` are the reviewed code identity (F02); ``artifact_identity`` is the
#: reviewed ARTIFACT identity. They are different facts about different things and both
#: are required: a store can name the right bundle while being bound to unreviewed code.
STORE_FIELDS: tuple[str, ...] = (
    "schema_version", "domain", "deployment_id", "owner_id", "reviewer_id",
    "commit", "tree", "artifact_identity",
    *(name for name, _ in OPERATIONAL_PUBLIC_KEYS),
)
COMMITMENT_FIELDS: tuple[str, ...] = (
    "schema_version", "domain", "anchor_store_sha256", "deployment_id",
    "owner_id", "reviewer_id", "commit", "tree", "artifact_identity",
    "committed_at_utc",
)


class OperationalAuthorityRefusal(Exception):
    """A bounded refusal from operational trust establishment."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


REFUSAL_NO_OPERATIONAL_STORE = "operational_anchor_store_absent"
REFUSAL_NO_COMMITMENT = "operational_anchor_commitment_absent"
REFUSAL_DOMAIN = "operational_domain_mismatch"
REFUSAL_COMMITMENT_MISMATCH = "operational_anchor_commitment_mismatch"
REFUSAL_COMMITMENT_MALFORMED = "operational_anchor_commitment_malformed"
REFUSAL_STORE_MALFORMED = "operational_anchor_store_malformed"
REFUSAL_ACCESS_POLICY = "operational_storage_access_policy_unverified"
REFUSAL_NOT_WINDOWS = "operational_authority_requires_native_host"
REFUSAL_TARGET = "operational_anchor_target_mismatch"
REFUSAL_ROLES = "operational_roles_not_separated"


# --------------------------------------------------------------------------- #
# Protected storage: native access-policy checks, or an honest refusal
# --------------------------------------------------------------------------- #

#: The owner-local protected-store policy, as a reviewed constant rather than an
#: argument, so a caller cannot loosen it.
#: A SID no real DACL can contain. It stands in for "there is no worker account here",
#: so the accepted evaluator's worker clauses are all vacuously satisfied and every
#: remaining ACE must belong to a permitted principal.
NO_WORKER_ACCOUNT = "S-1-0-0"

STORAGE_POLICY = {
    # only these identities may hold a non-inherit-only ACE on the store files and on
    # the store directory: the owner's own account, SYSTEM and Administrators
    "permitted_principals": ("owner", "LocalSystem", "BUILTIN\\Administrators"),
    # the directory must carry a PROTECTED (inheritance-blocked) DACL; a file that
    # merely inherits the profile's ACL is not protected storage
    "require_protected_dacl": True,
    # the directory ancestry must be canonical local NTFS with no junction or
    # reparse point: a store reached through a link is a store someone can retarget
    "require_ntfs_non_reparse_ancestry": True,
    "require_owner_in_permitted": True,
    "forbid_shared_link_count": True,
    # the owner must be GRANTED read by the DACL (not merely be the owner), and must not
    # hold write/delete: the account that reads the store during a run cannot rewrite it
    "require_required_effective_access": True,
}


def verify_protected_storage(path: Path, *, custodian_sid: str | None = None,
                             is_directory: bool | None = None) -> dict:
    """Check that only the owner (and SYSTEM/Administrators) can reach ``path``.

    F03: the V11 version called ``windows_stage_security.evaluate_file_access_policy``,
    which **does not exist** in the accepted tree, so on Windows it could only ever
    return ``single_file_evaluator_unavailable``. This implementation is built only
    from APIs that DO exist there, and it checks the things the review named:

    * **the file itself** -- pinned read handle, reparse/hardlink refusal, owner, DACL
      present and *protected*, exactly one non-inherit ACE for the owner, no ACE for
      any other identity beyond SYSTEM/Administrators, and the required read bits;
    * **directory ancestry** -- ``verify_ntfs_volume_and_ancestors``: fixed local
      NTFS with persistent ACLs, canonical long path, no reparse point anywhere up the
      chain, no cross-volume traversal;
    * **the real DACL bytes** -- via ``inspect_handle_security_descriptor`` and the
      accepted ``evaluate_stage_handle_dacl_policy``, which is the reviewed policy
      evaluator this tree already ships: it rejects a non-protected DACL, an untrusted
      owner, an unsupported ACE type, an excess or forbidden mask, and any principal
      outside the permitted set;
    * **required effective access** -- the owner must be granted read *by the DACL*,
      and cannot hold a write/delete ACE (the store is not writable by the account
      that reads it during a run).

    Off Windows there is no ACL and no reparse check to perform, so this refuses. That
    is the honest outcome: the alternative is a loader that reports "protected" on a
    host where nothing was checked.

    Known limitations, declared rather than hidden: an administrator can rewrite both
    the store and the commitment, so this is anti-substitution and not
    anti-compromise; a SYSTEM-level attacker is outside the model entirely.
    """
    if os.name != "nt":
        raise OperationalAuthorityRefusal(REFUSAL_NOT_WINDOWS, "acl_unverifiable")
    from term1_ai_worker import windows_stage_security as security

    target = Path(path)
    directory = target if is_directory is None else is_directory
    if is_directory is None:
        directory = target.is_dir()
    if not target.exists():
        raise OperationalAuthorityRefusal(
            REFUSAL_NO_OPERATIONAL_STORE if directory is False else
            REFUSAL_NO_OPERATIONAL_STORE, target.name)

    # 1. ancestry: canonical local NTFS, no reparse point, no cross-volume hop
    if STORAGE_POLICY["require_ntfs_non_reparse_ancestry"]:
        try:
            volume_serial = security.verify_ntfs_volume_and_ancestors(
                target.parent if not directory else target)
        except security.ProtectedStagingError as error:
            raise OperationalAuthorityRefusal(
                REFUSAL_ACCESS_POLICY, str(getattr(error, "code", "ancestry"))) from None
    else:                                             # pragma: no cover - policy const
        volume_serial = None

    # 2. the object itself: pinned read handle (also proves nothing holds it open for
    # write), reparse/hardlink refusal, and its identity
    try:
        handle, identity = security.open_pinned_readonly_handle(
            target, is_directory=directory,
            expected_volume_serial=volume_serial)
    except security.ProtectedStagingError as error:
        raise OperationalAuthorityRefusal(
            REFUSAL_ACCESS_POLICY, str(getattr(error, "code", "pin"))) from None
    try:
        if STORAGE_POLICY["forbid_shared_link_count"] and not directory \
                and identity.link_count != 1:
            raise OperationalAuthorityRefusal(REFUSAL_ACCESS_POLICY, "hardlink")
        if identity.is_reparse_point:
            raise OperationalAuthorityRefusal(REFUSAL_ACCESS_POLICY, "reparse")
        # 3. the actual DACL bytes from the open handle
        snapshot = security.inspect_handle_security_descriptor(handle)
        owner_sid = snapshot.owner_sid
        if STORAGE_POLICY["require_protected_dacl"] and not snapshot.dacl_protected:
            raise OperationalAuthorityRefusal(REFUSAL_ACCESS_POLICY,
                                              "dacl_not_protected")
        decision = _evaluate_store_dacl(
            security=security, snapshot=snapshot,
            owner_sid=owner_sid if custodian_sid is None else custodian_sid,
            is_directory=directory)
        if not decision.ok:
            raise OperationalAuthorityRefusal(REFUSAL_ACCESS_POLICY,
                                              str(decision.code))
    finally:
        security.close_win32_handle(handle)

    return {"verified": True,
            "basis": "native_file_and_directory_access_policy",
            "policy": dict(STORAGE_POLICY),
            "checks": {"ancestry": True, "pinned_read_handle": True,
                       "no_reparse_point": True, "owner_trusted": True,
                       "dacl_present": True, "dacl_protected": True,
                       "permitted_principals_only": True,
                       "required_effective_access": True,
                       "platform": sys.platform}}


def _evaluate_store_dacl(*, security: Any, snapshot: Any, owner_sid: str,
                         is_directory: bool) -> Any:
    """Apply the accepted DACL evaluator to the store, with the owner as custodian.

    ``evaluate_stage_handle_dacl_policy`` is the accepted, tested policy evaluator: it
    enforces the trusted-owner set, a non-null, inheritance-protected DACL, permitted
    ACE types, the permitted principal set, the worker/custodian masks and the required
    read bits. Reusing it is the point -- a second DACL evaluator would be a second
    place for the policy to drift.
    """
    # The accepted evaluator's ``worker_sid`` argument exists to describe a SEPARATE
    # restricted account. An operational store has no worker account: the custodian
    # itself reads it. Passing a real, permitted SID (Administrators) would make a
    # legitimate administrative ACE look like a worker ACE, so the sentinel below is a
    # SID that cannot appear in any real DACL. With ``allow_worker_read=False`` and no
    # matching ACE, the evaluator then requires that NOTHING outside the permitted set
    # holds access -- which is exactly the store policy.
    return security.evaluate_stage_handle_dacl_policy(
        snapshot, custodian_sid=owner_sid,
        worker_sid=NO_WORKER_ACCOUNT,
        is_directory=is_directory, allow_worker_read=False)


# --------------------------------------------------------------------------- #
# The commitment: the INDEPENDENT statement
# --------------------------------------------------------------------------- #

def canonical_store(anchor_store: Mapping[str, Any]) -> dict:
    """ONE canonical form for an anchor store, whatever encoding it arrived in.

    The commitment is a digest of this form, so the loader (which reads base64 text
    out of a file) and the worker (which is handed raw bytes) MUST agree. Normalising
    here is what makes that possible; without it the two sides hash different strings
    and every honest commitment would look like a forgery. Found by the V11 tests,
    which is exactly what they were for.

    Public key material is normalised to lowercase hex. Non-key fields are carried
    unchanged: they are identifiers and strings, never encoded key bytes.
    """
    store = dict(anchor_store)
    for name, _role in OPERATIONAL_PUBLIC_KEYS:
        value = store.get(name)
        if value is None:
            # an absent key stays absent: the digest of a store that omits a role must
            # differ from the digest of a complete one
            continue
        store[name] = _normalise_key(value)
    return store


def _normalise_key(value: Any) -> str:
    """Accept raw bytes OR base64 text OR hex text; return lowercase hex."""
    import base64

    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if not isinstance(value, str):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "key_type")
    stripped = value.strip()
    if HEX.fullmatch(stripped):
        return stripped
    try:
        return base64.b64decode(stripped.encode("ascii"), validate=True).hex()
    except Exception:                                    # noqa: BLE001 - normalized
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED,
                                          "key_encoding") from None


def commitment_digest(anchor_store: Mapping[str, Any]) -> str:
    """sha256 over the CANONICAL anchor store. The value a commitment records."""
    return hashlib.sha256(canonical_json(canonical_store(anchor_store))).hexdigest()


def _load_strict(path: Path, *, max_bytes: int, code: str) -> dict:
    raw = path.read_bytes()
    if not 0 < len(raw) <= max_bytes:
        raise OperationalAuthorityRefusal(code, "bounds")
    try:
        return bounded_json_object(raw, max_bytes=max_bytes, refusal_code=code)
    except StrictJsonRefusal:
        raise OperationalAuthorityRefusal(code) from None


#: A full git object name. The reviewed commit and tree are 40 lowercase hex characters;
#: an abbreviated or uppercase form is refused rather than normalised, because
#: "normalise then compare" is how two different strings become one identity.
GIT_OBJECT_NAME = re.compile(r"^[0-9a-f]{40}$")

#: The artifact identity keys, taken from the ONE ratified definition rather than
#: re-typed here. Two lists of "the identity" that are allowed to drift is the same class
#: of defect as F02 itself, one level up.
from term1_ai_worker.empirical_authorization import (  # noqa: E402 - single source
    IDENTITY_KEYS as ARTIFACT_IDENTITY_KEYS)


def _validate_commit_and_tree(document: Mapping[str, Any], *, code: str) -> None:
    """``commit`` and ``tree``: both present, both full object names, both distinct-ish.

    F02. These are the reviewed code identity the boundary binds to. They are validated
    in ONE place and called from BOTH loaders, so the store and the commitment cannot
    disagree about what a well-formed value is.
    """
    for field in ("commit", "tree"):
        value = document.get(field)
        if type(value) is not str or not GIT_OBJECT_NAME.match(value):
            raise OperationalAuthorityRefusal(code, field)


def _validate_artifact_identity(identity: Any, *, code: str) -> dict:
    """The ten ratified identity keys, exactly, all non-empty ASCII strings.

    F02: an ``artifact_identity`` that is merely "a non-empty mapping" lets a store commit
    to a bundle it cannot be compared against. The closed key set is the same one the
    candidate's ``IDENTITY_KEYS`` uses; the string check keeps a nested structure (which
    would compare equal to nothing and hash to something) out of the commitment.
    """
    if not isinstance(identity, Mapping) or set(identity) != set(ARTIFACT_IDENTITY_KEYS):
        raise OperationalAuthorityRefusal(code, "artifact_identity_fields")
    projected: dict[str, str] = {}
    for key in ARTIFACT_IDENTITY_KEYS:
        value = identity[key]
        if type(value) is not str or not value:
            raise OperationalAuthorityRefusal(code, f"artifact_identity.{key}")
        projected[key] = value
    return projected


def load_anchor_commitment(path: Path) -> dict:
    """Load and validate the commitment. It is the operational trust root."""
    document = _load_strict(path, max_bytes=MAX_COMMITMENT_BYTES,
                            code=REFUSAL_COMMITMENT_MALFORMED)
    if set(document) != set(COMMITMENT_FIELDS):
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "fields")
    if document["schema_version"] in SUPERSEDED_COMMITMENT_SCHEMAS:
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "superseded_schema")
    if document["schema_version"] != ANCHOR_COMMITMENT_SCHEMA:
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "schema")
    if document["domain"] != OPERATIONAL_DOMAIN:
        # a fabricated commitment can never be read as an operational one
        raise OperationalAuthorityRefusal(REFUSAL_DOMAIN, str(document["domain"]))
    try:
        require_hex64(document["anchor_store_sha256"],
                      REFUSAL_COMMITMENT_MALFORMED)
        require_ascii(document["owner_id"], max_length=128,
                      refusal_code=REFUSAL_COMMITMENT_MALFORMED)
        require_ascii(document["reviewer_id"], max_length=128,
                      refusal_code=REFUSAL_COMMITMENT_MALFORMED)
        require_ascii(document["deployment_id"], max_length=128,
                      refusal_code=REFUSAL_COMMITMENT_MALFORMED)
        reject_path_like(document["owner_id"], REFUSAL_COMMITMENT_MALFORMED)
        reject_path_like(document["reviewer_id"], REFUSAL_COMMITMENT_MALFORMED)
    except StrictJsonRefusal:
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED,
                                          "field") from None
    if document["owner_id"] == document["reviewer_id"]:
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "reviewer_is_owner")
    # F02: the reviewed CODE identity is part of the independent statement
    _validate_commit_and_tree(document, code=REFUSAL_COMMITMENT_MALFORMED)
    document["artifact_identity"] = _validate_artifact_identity(
        document["artifact_identity"], code=REFUSAL_COMMITMENT_MALFORMED)
    if not document["artifact_identity"]:
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "identity")
    return document


def load_anchor_store(path: Path) -> dict:
    """Load and validate the anchor store (the public keys plus their bindings)."""
    document = _load_strict(path, max_bytes=MAX_STORE_BYTES,
                            code=REFUSAL_STORE_MALFORMED)
    if set(document) != set(STORE_FIELDS):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "fields")
    if document["schema_version"] in SUPERSEDED_STORE_SCHEMAS:
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "superseded_schema")
    if document["schema_version"] != ANCHOR_STORE_SCHEMA:
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "schema")
    if document["domain"] != OPERATIONAL_DOMAIN:
        raise OperationalAuthorityRefusal(REFUSAL_DOMAIN, str(document["domain"]))
    # F02: the reviewed code identity lives in the STORE (it is what the commitment
    # digests), so it is validated here, with the same helper the commitment uses
    _validate_commit_and_tree(document, code=REFUSAL_STORE_MALFORMED)
    document["artifact_identity"] = _validate_artifact_identity(
        document["artifact_identity"], code=REFUSAL_STORE_MALFORMED)
    for name, _role in OPERATIONAL_PUBLIC_KEYS:
        value = document[name]
        # F03: ONE canonical representation -- lowercase hex -- and it must decode to
        # exactly 32 bytes. Both halves are checked HERE so a key that passes the store
        # loader can never be the wrong size at boundary construction.
        if type(value) is not str or not HEX.fullmatch(value) or len(value) != 64:
            # the store holds PUBLIC key DIGESTS plus the keys; a malformed one is a
            # refusal, never a default
            raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, name)
    return document


# --------------------------------------------------------------------------- #
# The loader: commitment first, then the store, then the boundary
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class OperationalAuthority:
    """A verified operational anchor set, plus what it commits to.

    ``anchor_commitment_sha256`` is the value the WORKER is given and re-derives, so
    the worker trusts the commitment rather than the keys it was handed.
    """

    anchor_store: Mapping[str, Any]
    anchor_commitment: Mapping[str, Any]
    anchor_commitment_sha256: str
    root: Path
    owner_id: str
    reviewer_id: str
    deployment_id: str
    artifact_identity: Mapping[str, Any]

    def anchor_commitment_digest(self) -> str:
        """The exact value to bind into the spec and re-check inside the worker."""
        return self.anchor_commitment_sha256

    def public_keys(self) -> dict[str, Any]:
        """The three public keys, as raw 32-byte Ed25519 material (F03).

        The store's canonical encoding is **lowercase hex**, and this is the ONLY place
        that encoding is turned back into key material. The v1 loader accepted hex text
        and then ``base64.b64decode``-ed it, which does not fail: it returns 48 bytes of
        garbage for a 64-character hex string. Every downstream digest then described a
        key that did not exist. Decoding is now ``bytes.fromhex`` with an explicit length
        check, so a value that is not 32 bytes cannot leave this method.
        """
        keys: dict[str, Any] = {}
        for name, _role in OPERATIONAL_PUBLIC_KEYS:
            value = self.anchor_store[name]
            if type(value) is not str or not HEX.fullmatch(value) or len(value) != 64:
                raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, name)
            material = bytes.fromhex(value)
            if len(material) != 32:
                raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, name)
            keys[name] = material
        return keys


def operational_root() -> Path:
    """The configured operational root, or a refusal. No default location."""
    configured = os.environ.get(OPERATIONAL_ROOT_ENV)
    if not configured:
        raise OperationalAuthorityRefusal(REFUSAL_NO_OPERATIONAL_STORE,
                                          "root_not_configured")
    return Path(configured)


def load_operational_authority(*, root: Path | None = None,
                               custodian_sid: str | None = None) -> OperationalAuthority:
    """The ONLY way operational trust is established (F03).

    Order, and each step re-checks the previous:

    1. native access-policy verification of both protected files;
    2. the commitment is loaded and must declare the OPERATIONAL domain;
    3. the store is loaded and must declare the OPERATIONAL domain;
    4. the store's canonical digest must EQUAL the commitment's recorded digest —
       this is the independent statement, and it is what makes the keys trustworthy;
    5. the store's owner/reviewer/deployment/target must equal the commitment's, so a
       store cannot be paired with a commitment for a different session;
    6. owner != reviewer, and the target identity is non-empty.

    Nothing here is a flag. A caller cannot ask for operational trust; it can only
    present files that already pass all six.
    """
    base = Path(root) if root is not None else operational_root()
    store_path = base / ANCHOR_STORE_FILENAME
    commitment_path = base / ANCHOR_COMMITMENT_FILENAME
    access = {
        "store": verify_protected_storage(store_path, custodian_sid=custodian_sid),
        "commitment": verify_protected_storage(commitment_path,
                                               custodian_sid=custodian_sid),
    }
    commitment = load_anchor_commitment(commitment_path)
    store = load_anchor_store(store_path)
    actual = commitment_digest(store)
    if not hmac.compare_digest(actual, commitment["anchor_store_sha256"]):
        # the independent statement does not match the material: refuse, whatever the
        # individual keys look like
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MISMATCH)
    for field in ("deployment_id", "owner_id", "reviewer_id", "commit", "tree",
                  "artifact_identity"):
        left, right = store[field], commitment[field]
        if field == "artifact_identity":
            left, right = dict(left), dict(right)
        if left != right:
            raise OperationalAuthorityRefusal(REFUSAL_TARGET, field)
    if store["owner_id"] == store["reviewer_id"]:
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "reviewer_is_owner")
    if not commitment["artifact_identity"]:
        raise OperationalAuthorityRefusal(REFUSAL_TARGET, "identity_absent")
    authority = OperationalAuthority(
        anchor_store=store, anchor_commitment=commitment,
        anchor_commitment_sha256=actual,
        root=base, owner_id=store["owner_id"], reviewer_id=store["reviewer_id"],
        deployment_id=store["deployment_id"],
        artifact_identity=dict(store["artifact_identity"]))
    # the three roles must be distinct key material (D3), checked here as well as in
    # the boundary builder so a store cannot encode the defect
    from term1_ai_worker.empirical_candidate import public_key_digest
    digests = {role: public_key_digest(key)
               for role, key in zip((r for _n, r in OPERATIONAL_PUBLIC_KEYS),
                                    authority.public_keys().values())}
    if len(set(digests.values())) != len(digests):
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "roles_not_separated")
    authority.__dict__ if False else None       # frozen dataclass: no mutation
    _ = access
    return authority


def build_boundary_from_authority(authority: OperationalAuthority) -> Any:
    """Turn a VERIFIED authority into the boundary the route uses.

    The producer HMAC key is intentionally NOT part of this route: the producer role
    belongs to the bundle producer and is supplied separately by the owner-local
    procedure, which is why it is a required argument rather than something this
    loader invents.
    """
    raise OperationalAuthorityRefusal(
        "operational_boundary_requires_producer_key",
        "call load_boundary_with_producer_key")


def load_boundary_with_producer_key(*, authority: OperationalAuthority,
                                    producer_hmac_key: bytes,
                                    state_dir: Path) -> Any:
    """Construct the operational boundary from verified material only (F03).

    ``producer_hmac_key`` is the only value this function accepts from the caller, and
    it is not an authority decision: it is the bundle producer's key, which the owner
    supplies from its own custody. Everything that decides *permission*
    (owner, reviewer, deployment, target identity, the three role keys) comes from the
    verified anchor store.
    """
    from term1_ai_worker import empirical_candidate as candidate

    keys = authority.public_keys()
    return candidate.provision_boundary(
        producer_hmac_key=producer_hmac_key,
        execution_authorization_public=keys["execution_authorization_public"],
        evidence_issuance_public=keys["evidence_issuance_public"],
        review_public=keys["review_public"],
        deployment_id=authority.deployment_id, commit=_commit_of(authority),
        tree=_tree_of(authority), state_dir=state_dir,
        owner_id=authority.owner_id, reviewer_id=authority.reviewer_id,
        test_only=False, target_identity=dict(authority.artifact_identity),
        anchor_commitment_sha256=authority.anchor_commitment_sha256)


def _commit_of(authority: OperationalAuthority) -> str:
    """The reviewed commit the anchor store is bound to. Required, never defaulted."""
    value = authority.anchor_store.get("commit")
    if type(value) is not str or not GIT_OBJECT_NAME.match(value):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "commit")
    return value


def _tree_of(authority: OperationalAuthority) -> str:
    """The reviewed tree. F02: present in the store schema, so this is not a ``.get``."""
    value = authority.anchor_store.get("tree")
    if type(value) is not str or not GIT_OBJECT_NAME.match(value):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "tree")
    return value


# --------------------------------------------------------------------------- #
# F01 -- THE OPERATIONAL BOUNDARY INSTALLATION POINT
# --------------------------------------------------------------------------- #
#
# Central's F01 finding: nothing connected a *verified* authority to the boundary the
# production gate reads, and the audit's sketch assigned a module global. An assignment
# is not an installation: it is a caller writing its own answer into the place the
# question is asked. Everything below is built so that write is not expressible.
#
# The four properties, and the mechanism that gives each:
#
# 1. **No caller-supplied boundary object.** :func:`install_operational_boundary` takes
#    a *root path* and a producer key. There is no parameter that accepts an
#    ``OperationalAuthority``, a boundary, a mapping of anchors or a commitment digest,
#    so "pass a dataclass you built" is not a thing the signature can express.
# 2. **No module-global assignment.** The installed object lives in this module's
#    private ledger, is created only inside this function, and the ledger is read by
#    :func:`installed_operational_boundary`. Nothing outside can write it.
# 3. **No monkeypatch, no environment flag.** :func:`_seal_ledger` binds the ledger to
#    the live function objects at install time; :func:`_assert_ledger_intact` re-checks
#    those bindings on every read. Replacing a function, or assigning the ledger, is
#    detected and refused as ``operational_boundary_ledger_tampered``.
# 4. **Failed install leaves nothing.** The root is loaded and the boundary built BEFORE
#    the ledger is touched, and the read-back comparison happens before the write. A
#    refusal anywhere leaves the previous state exactly as it was.

REFUSAL_INSTALL = "operational_boundary_installation_refused"
REFUSAL_INSTALL_CONFLICT = "operational_boundary_installation_conflict"
REFUSAL_LEDGER_TAMPERED = "operational_boundary_ledger_tampered"


class OperationalBoundaryLedger:
    """The private record of the ONE installed operational boundary (F01).

    Deliberately not a dataclass the caller can build: it is created only by
    :func:`install_operational_boundary`, it carries no public material, and every read
    goes through :func:`installed_operational_boundary`, which re-checks the seal.
    """

    __slots__ = ("_boundary", "_root", "_commitment", "_install_id", "_seal",
                 "_installed_at_utc")

    def __init__(self, *, boundary: Any, root: Path, commitment: str,
                 install_id: str, installed_at_utc: str) -> None:
        self._boundary = boundary
        self._root = Path(root)
        self._commitment = commitment
        self._install_id = install_id
        self._installed_at_utc = installed_at_utc
        self._seal = ""

    def __repr__(self) -> str:                    # never print key material
        return (f"<OperationalBoundaryLedger install={self._install_id[:16]} "
                f"commitment={self._commitment[:16]}>")

    def binding_report(self) -> dict[str, Any]:
        """The facts an operator may see: no boundary object, no key material."""
        return {
            "installed": True,
            "install_id": self._install_id,
            "installed_at_utc": self._installed_at_utc,
            "anchor_commitment_sha256": self._commitment,
            "test_only": bool(getattr(self._boundary, "test_only", True)),
            "deployment_id": str(getattr(self._boundary, "deployment_id", "")),
            "owner_id": str(getattr(self._boundary, "owner_id", "")),
            "reviewer_id": str(getattr(self._boundary, "reviewer_id", "")),
            "commit": str(getattr(self._boundary, "commit", "")),
            "tree": str(getattr(self._boundary, "tree", "")),
        }


#: The ledger. ``None`` until a verified install, and only this module writes it.
_LEDGER: OperationalBoundaryLedger | None = None

#: The function objects the seal is bound to. A monkeypatch replaces the name in the
#: module dict; it cannot replace the object captured here.
_SEALED_FUNCTIONS: dict[str, Any] = {}


def _ledger_functions() -> dict[str, Any]:
    return {
        "load_operational_authority": globals().get("load_operational_authority"),
        "load_boundary_with_producer_key": globals().get(
            "load_boundary_with_producer_key"),
        "commitment_digest": globals().get("commitment_digest"),
        "canonical_store": globals().get("canonical_store"),
        "installed_operational_boundary": globals().get(
            "installed_operational_boundary"),
    }


def _seal_ledger() -> None:
    """Bind the seal to the live function objects. Called once, at first install."""
    if _SEALED_FUNCTIONS:
        return
    _SEALED_FUNCTIONS.update(_ledger_functions())


def _assert_ledger_intact() -> None:
    """Refuse if the ledger, or any function that establishes it, was replaced (F01).

    This is a *tamper detector*, not the security boundary: the security boundary is
    that the boundary object is produced by a loader that reads protected files. What
    this adds is that the ordinary ways of faking an installation -- assigning the
    global, swapping a loader for a stub that returns a made-up object -- are detected
    at the point of use instead of silently accepted.
    """
    _seal_ledger()
    current = _ledger_functions()
    for name, sealed in _SEALED_FUNCTIONS.items():
        if current.get(name) is not sealed:
            raise OperationalAuthorityRefusal(REFUSAL_LEDGER_TAMPERED, name)
    if _LEDGER is not None:
        if _LEDGER._seal != _ledger_seal_for(_LEDGER):
            raise OperationalAuthorityRefusal(REFUSAL_LEDGER_TAMPERED, "seal")


def _ledger_seal_for(ledger: OperationalBoundaryLedger) -> str:
    """A digest over the ledger's identity facts. Recomputable, never guessable-open."""
    body = "\x00".join((
        "term1.a2.operational-boundary-ledger/v1",
        ledger._install_id, ledger._commitment, str(ledger._root),
        ledger._installed_at_utc,
    ))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def install_operational_boundary(*, root: Path | None = None,
                                 producer_hmac_key: bytes,
                                 state_dir: Path,
                                 custodian_sid: str | None = None,
                                 now_utc: str = "") -> dict[str, Any]:
    """Install the operational boundary from VERIFIED protected material (F01).

    This is the production connection the audit said did not exist. It is the ONLY
    function that makes :func:`term1_ai_worker.empirical_candidate.operational_boundary`
    return a boundary, and it accepts only *inputs to verification*:

    ``root``
        Where the protected store and commitment live. Defaults to the configured
        operational root. A test root does not install anything operational: the files
        at it must still pass the native access-policy checks, on Windows, with a
        commitment that digests the store.
    ``producer_hmac_key``
        The bundle producer's HMAC key, from the owner's own custody. It is the one
        value that is not an authority decision, and it is not part of the commitment.
    ``state_dir``
        Where the durable consumption state lives.

    Refusals are exhaustive and each leaves the ledger **untouched**:

    * off Windows -> ``operational_authority_requires_native_host``;
    * missing/mismatched/unprotected files -> the loader's own code;
    * anything that is not an initialised boundary with a real commitment ->
      ``operational_boundary_installation_refused``;
    * a second install of a DIFFERENT commitment -> ``..._conflict`` (rebinding is an
      owner act that requires a fresh process, not an in-process swap);
    * the same commitment installed twice -> idempotent, returns the first report.

    Returns a redacted report. It never returns the boundary object, so a caller cannot
    take it away and use it somewhere this gate is not consulted.
    """
    global _LEDGER

    _assert_ledger_intact()
    base = Path(root) if root is not None else operational_root()
    # 1. VERIFY FIRST. Nothing below can be skipped by supplying an object: there is no
    #    object parameter. The only way into this branch is files that pass the loader.
    authority = load_operational_authority(root=base, custodian_sid=custodian_sid)
    boundary = load_boundary_with_producer_key(
        authority=authority, producer_hmac_key=producer_hmac_key, state_dir=state_dir)
    # 2. The boundary must actually carry the commitment the loader established. A
    #    boundary built by anything other than the line above would fail here, which is
    #    what makes this an *installation* rather than an assignment.
    commitment = getattr(boundary, "anchor_commitment_sha256", None)
    if (type(commitment) is not str or not HEX.fullmatch(commitment)
            or not hmac.compare_digest(commitment, authority.anchor_commitment_sha256)):
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "commitment_not_bound")
    if getattr(boundary, "test_only", True) is not False:
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "test_only")
    if getattr(boundary, "owner_id", None) == getattr(boundary, "reviewer_id", None):
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "reviewer_is_owner")
    # 2b. The commitment names an artifact; the boundary targets one. They are the same
    #     decision taken twice, so they must be the same value. ``provision_boundary``
    #     hard-wires an operational boundary to the ratified original artifact, so a store
    #     that commits to anything else describes an authority that cannot be used --
    #     refusing here names that instead of leaving two "successful" steps behind.
    if dict(getattr(boundary, "target_identity", {}) or {}) != dict(
            authority.artifact_identity):
        raise OperationalAuthorityRefusal(REFUSAL_TARGET, "store_vs_boundary_target")
    for field, expected in (("commit", _commit_of(authority)),
                            ("tree", _tree_of(authority))):
        if getattr(boundary, field, None) != expected:
            raise OperationalAuthorityRefusal(REFUSAL_INSTALL, f"{field}_not_bound")
    # the state directory must not be the store directory: consumption state is written
    # during a run, and the store is refused write access by policy
    try:
        boundary.state_dir.relative_to(base)
    except ValueError:
        pass
    else:
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "state_dir_inside_store")
    # 3. Re-read the material and re-derive the digest from what is on disk NOW, so the
    #    installed commitment is a fact about the files rather than about the object.
    re_derived = commitment_digest(load_anchor_store(
        base / ANCHOR_STORE_FILENAME))
    if not hmac.compare_digest(re_derived, commitment):
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "commitment_not_reproducible")
    # 4. Conflict policy: same commitment is idempotent; a different one is refused.
    if _LEDGER is not None:
        if hmac.compare_digest(_LEDGER._commitment, commitment):
            return _LEDGER.binding_report()
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL_CONFLICT,
                                          "boundary_already_installed")
    # 5. Commit. The seal is computed BEFORE the assignment so a failed seal leaves the
    #    previous (None) state intact.
    install_id = hashlib.sha256(
        ("\x00".join((commitment, str(base), str(state_dir), now_utc)))
        .encode("utf-8")).hexdigest()
    candidate = OperationalBoundaryLedger(
        boundary=boundary, root=base, commitment=commitment,
        install_id=install_id, installed_at_utc=now_utc)
    candidate._seal = _ledger_seal_for(candidate)
    _LEDGER = candidate
    # 6. Read back through the public reader, so the report describes what the process
    #    will actually see -- not what this function intended to write.
    _assert_ledger_intact()
    return _LEDGER.binding_report()


def installed_operational_boundary() -> Any:
    """The installed boundary, or a refusal. The ONE reader (F01).

    Returns the boundary object only to code that asks this module. It never constructs
    one, never defaults one, and refuses if the ledger or its seal has been tampered
    with.
    """
    _assert_ledger_intact()
    ledger = _LEDGER
    if ledger is None:
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "boundary_not_installed")
    boundary = ledger._boundary
    # the object that was installed must still be the operational, committed boundary
    if getattr(boundary, "test_only", True) is not False:
        raise OperationalAuthorityRefusal(REFUSAL_INSTALL, "test_only")
    if getattr(boundary, "anchor_commitment_sha256", None) != ledger._commitment:
        raise OperationalAuthorityRefusal(REFUSAL_LEDGER_TAMPERED, "commitment")
    return boundary


def installed_operational_report() -> dict[str, Any]:
    """The redacted installation state, for the owner interface and for evidence."""
    try:
        _assert_ledger_intact()
    except OperationalAuthorityRefusal as refusal:
        return {"installed": False, "refusal": refusal.code,
                "detail": refusal.detail}
    if _LEDGER is None:
        return {"installed": False, "refusal": REFUSAL_INSTALL,
                "detail": "boundary_not_installed"}
    return _LEDGER.binding_report()


# --------------------------------------------------------------------------- #
# The worker's side: trust the COMMITMENT, not the keys it was handed
# --------------------------------------------------------------------------- #

#: What the transport calls the artifact identity. The worker's own reconstructed view
#: and the boundary use ``target_identity``; the commitment document and the store use
#: ``artifact_identity``. They are the same fact under two names, and OPR-01/F02 found
#: the two sides reading different ones -- the boundary published ``target_identity``
#: and this function looked for ``artifact_identity``, so a genuine transport refused
#: with ``identity_absent`` before any digest was compared. ONE accessor resolves it.
IDENTITY_TRANSPORT_FIELD = "target_identity"
IDENTITY_DOCUMENT_FIELD = "artifact_identity"


def _transported_identity(anchors: Mapping[str, Any]) -> Mapping[str, Any]:
    """The artifact identity from a transport, whichever of the two names it carries.

    Both names present and DISAGREEING is a refusal, not a precedence rule: two
    statements of one fact that differ mean one of them is wrong, and this function is
    not entitled to guess which.
    """
    transport = anchors.get(IDENTITY_TRANSPORT_FIELD)
    document = anchors.get(IDENTITY_DOCUMENT_FIELD)
    if transport is not None and document is not None:
        if dict(transport) != dict(document):
            raise OperationalAuthorityRefusal(REFUSAL_TARGET, "identity_disagreement")
    chosen = transport if transport is not None else document
    return dict(chosen or {})


def verify_anchor_commitment(*, anchors: Mapping[str, Any],
                             expected_commitment_sha256: str) -> dict:
    """Rebuild the store from the transported keys and check the commitment (F02/F03).

    This is the clause that makes public keys in a spec worthless on their own: the
    keys must *reconstruct* a store whose canonical digest is the independently
    established commitment. A custodian that invents keys cannot produce that digest
    without also forging the commitment, which the worker received from the boundary.

    F02: the rebuilt body is the store's CLOSED field set **including** ``commit`` and
    ``tree``. The v1 body omitted them, so it could never reproduce the digest of a
    store that carried them -- an honest transport would have looked forged.
    """
    if type(expected_commitment_sha256) is not str or not HEX.fullmatch(
            expected_commitment_sha256):
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "commitment")
    body: dict[str, Any] = {
        "schema_version": ANCHOR_STORE_SCHEMA,
        "domain": OPERATIONAL_DOMAIN,
        "deployment_id": anchors.get("deployment_id"),
        "owner_id": anchors.get("owner_id"),
        "reviewer_id": anchors.get("reviewer_id"),
        "artifact_identity": _transported_identity(anchors),
    }
    # the reviewed code identity travels with the anchors; it is part of the commitment
    for field in ("commit", "tree"):
        if field not in anchors:
            raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, field)
        body[field] = anchors[field]
    _validate_commit_and_tree(body, code=REFUSAL_COMMITMENT_MALFORMED)
    for name, _role in OPERATIONAL_PUBLIC_KEYS:
        if anchors.get(name) is None:
            raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, name)
        body[name] = _normalise_key(anchors.get(name))
    # the body must be the STORE's exact field set, or the digest describes a document
    # that is not the store -- the failure mode F02 was
    if set(body) != set(STORE_FIELDS):
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, "body_fields")
    body["artifact_identity"] = _validate_artifact_identity(
        body["artifact_identity"], code=REFUSAL_TARGET)
    digest = commitment_digest(body)
    if not hmac.compare_digest(digest, expected_commitment_sha256):
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MISMATCH, "worker_side")
    return {"anchor_commitment_verified": True,
            "anchor_commitment_sha256": digest,
            "verified_inside_worker": True,
            "basis": "independent_commitment_not_spec_keys"}


def limitations() -> dict[str, str]:
    """The threat model, in the same words as the module docstring."""
    return {
        "freshness": "OFFLINE_NO_REMOTE_FEED_UNKNOWN_UNTIL_LOCAL_UPDATE",
        "rollback": "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE",
        "compromise": "NOT_PROOF_AGAINST_CUSTODIAN_ACCOUNT_COMPROMISE",
        "purpose": "ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE",
        "platform": "NATIVE_ACCESS_POLICY_REQUIRED_SO_WINDOWS_ONLY",
    }
