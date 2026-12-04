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
#:
#: OPR-01-R6/F01 APPROVED SCHEMA CORRECTION: both documents move to ``/v3`` and gain the
#: three approved ROLE SIDs (``custodian_sid``, ``reviewer_sid``, ``issuer_sid``). The
#: reason is not convenience: the accepted access policy refuses any principal it was not
#: handed, so a role-owned key can only be judged if the APPROVED authority states which
#: principal owns it. Until v3 there was nowhere to record that, which is exactly what R5
#: measured (`untrusted_stage_owner` for a correctly-owned reviewer key). v2 is therefore
#: REFUSED by name, like v1: a v2 store describes an authority that does not name its
#: roles, and reading it as a v3 store would silently invent three SIDs that Central never
#: approved. There is no migration path in this module, by design.
ANCHOR_STORE_SCHEMA = "term1.a2.operational-anchor-store/v3"
ANCHOR_COMMITMENT_SCHEMA = "term1.a2.operational-anchor-commitment/v3"
#: Superseded versions are still *named* so they can be refused with a precise reason
#: instead of the generic "schema" code. They are not accepted anywhere.
SUPERSEDED_STORE_SCHEMAS = ("term1.a2.operational-anchor-store/v1",
                            "term1.a2.operational-anchor-store/v2")
SUPERSEDED_COMMITMENT_SCHEMAS = ("term1.a2.operational-anchor-commitment/v1",
                                 "term1.a2.operational-anchor-commitment/v2")
MAX_STORE_BYTES = 16_384
MAX_COMMITMENT_BYTES = 16_384

#: The three public keys an operational store must carry, with the role each serves.
OPERATIONAL_PUBLIC_KEYS: tuple[tuple[str, str], ...] = (
    ("execution_authorization_public", "execution_authorization"),
    ("evidence_issuance_public", "evidence_issuance"),
    ("review_public", "review"),
)
#: OPR-01-R6/F01: the three APPROVED ROLE identities, in role order. Each is a Windows
#: security identifier in canonical ``S-1-5-21-...`` form, recorded by the approval and
#: covered by the commitment.
#:
#: The names are deliberately neutral. ``a2_seam_native_runner`` refuses any transported
#: field whose lowered name contains a secret marker (``private``, ``secret``, ``hmac_key``,
#: ``signing_key``, ``producer_hmac``, ``password``, ``key_bytes``); a SID is an identity,
#: not a capability, and naming it e.g. ``*_secret_sid`` would make an honest transport
#: look like a key leak.
ROLE_SID_FIELDS: tuple[str, ...] = ("custodian_sid", "reviewer_sid", "issuer_sid")

#: The roles a SID may be recorded for, paired with the document field that carries it.
ROLE_SIDS: tuple[tuple[str, str], ...] = (
    ("custodian", "custodian_sid"),
    ("reviewer", "reviewer_sid"),
    ("issuer", "issuer_sid"),
)

#: The CLOSED field set of the store, in the order the commitment covers it. ``commit``
#: and ``tree`` are the reviewed code identity (F02); ``artifact_identity`` is the
#: reviewed ARTIFACT identity. They are different facts about different things and both
#: are required: a store can name the right bundle while being bound to unreviewed code.
#:
#: R6/F01: the three role SIDs are part of the CLOSED set, so the commitment covers them
#: by the same digest as everything else. A store that omits one is not an old store that
#: needs upgrading -- it is a document that does not say who its roles are.
STORE_FIELDS: tuple[str, ...] = (
    "schema_version", "domain", "deployment_id", "owner_id", "reviewer_id",
    "commit", "tree", "artifact_identity",
    *ROLE_SID_FIELDS,
    *(name for name, _ in OPERATIONAL_PUBLIC_KEYS),
)
COMMITMENT_FIELDS: tuple[str, ...] = (
    "schema_version", "domain", "anchor_store_sha256", "deployment_id",
    "owner_id", "reviewer_id", "commit", "tree", "artifact_identity",
    *ROLE_SID_FIELDS,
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
#: R6/F01: distinct code so "the store does not say who its roles are" is never reported
#: as "two roles were collapsed".
REFUSAL_ROLE_SIDS = "operational_role_sids_invalid"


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
                             is_directory: bool | None = None,
                             expected_owner_sid: str | None = None) -> dict:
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

    ``custodian_sid`` is the principal the accepted evaluator JUDGES the DACL against: it
    is the identity a file must belong to, and the one that must be the only non-system
    principal on it. It is deliberately not the same thing as the file's actual owner:
    R5 measured that a correctly reviewer-owned key is refused ``untrusted_stage_owner``
    when judged with the custodian's SID, which is the defect R6/F01 fixes by recording
    an approved SID per role.

    ``expected_owner_sid`` is a SEPARATE, independent check (R6/F01): the object's real
    owner, read from the pinned handle, must be exactly this SID. The store loader passes
    the approved ``custodian_sid`` here, so "the custodian SID this store is judged under"
    is a fact re-derived from the filesystem rather than a claim taken from the document
    being judged. A caller-supplied SID that merely names a permitted principal is not
    enough: the bytes on disk have to agree.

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
        # R6/F01: the APPROVED identity, when one was supplied, is the judge -- and the
        # object's real owner must be that identity. Without an approved SID the object's
        # own owner is the best available statement, which is what the pre-R6 loader used.
        judge_sid = owner_sid if custodian_sid is None else custodian_sid
        if expected_owner_sid is not None and owner_sid != expected_owner_sid:
            # the approved authority names a SID that does not own the material: refuse,
            # whatever the DACL says, because the two statements disagree
            raise OperationalAuthorityRefusal(REFUSAL_ACCESS_POLICY,
                                              "owner_not_the_approved_role")
        decision = _evaluate_store_dacl(
            security=security, snapshot=snapshot, owner_sid=judge_sid,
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
                       "platform": sys.platform},
            # R6/F01: a SEPARATE block, because these are facts about WHICH principal the
            # policy was applied to rather than measurements of the object. Keeping them
            # out of ``checks`` keeps that field's documented nine-check contract intact.
            "role_policy": {
                "judged_under": ("object_owner" if custodian_sid is None
                                 else "supplied_role_sid"),
                "approved_owner_required": expected_owner_sid is not None,
                "owner_is_approved_role": expected_owner_sid is None
                or owner_sid == expected_owner_sid}}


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


#: R6/F01: a CANONICAL Windows SID, exactly as the owner's approval records it.
#:
#: ``S-1-`` + authority + at least one sub-authority, every component a decimal integer
#: without a leading zero (except ``0`` itself). Anchored, so a value that merely CONTAINS
#: a SID -- an SDDL string, a message, a path -- is refused rather than mined.
#:
#: The length bound is deliberate: the longest realistic local SID is a domain-qualified
#: ``S-1-5-21-a-b-c-rid`` at roughly 60 characters, and a SID cannot exceed 68.
#:
#: NO NORMALISATION, ever. ``S-1-05-18`` is not ``S-1-5-18``; upper/lower case is not a
#: spelling difference for a value that decides a filesystem policy; whitespace is not
#: trimmed. This is the same rule the loader already applies to ``commit``/``tree``: two
#: strings that a comparison would treat as one identity must be refused, not repaired.
CANONICAL_SID = re.compile(r"^S-1-[0-9]+(?:-[0-9]+){1,14}$")
MAX_SID_LENGTH = 68


def require_canonical_sid(value: Any, *, code: str, field: str) -> str:
    """``value`` is a canonical SID string, or a refusal naming ``field``."""
    if type(value) is not str or not 1 <= len(value) <= MAX_SID_LENGTH:
        raise OperationalAuthorityRefusal(code, field)
    if not CANONICAL_SID.match(value):
        raise OperationalAuthorityRefusal(code, field)
    # leading zeros make two spellings of one SID; the canonical form has none
    for component in value.split("-")[2:]:
        if len(component) > 1 and component.startswith("0"):
            raise OperationalAuthorityRefusal(code, field)
    return value


def _validate_role_sids(document: Mapping[str, Any], *, code: str) -> dict[str, str]:
    """The three approved role SIDs: present, canonical, and all DISTINCT.

    F01's requirement is that the approved authority says which principal performs each
    role. Three checks make that a statement rather than a formality:

    1. each SID is canonical (see :data:`CANONICAL_SID`) -- never normalised;
    2. the three are pairwise distinct. One SID standing for two roles is precisely the
       identity collapse the whole contract forbids, and ``provision_boundary`` already
       refuses a boundary whose roles share KEY material;
    3. the file's own owner is validated against ``custodian_sid`` elsewhere (the loader
       does it, from the real handle), because a document cannot prove who owns it.
    """
    sids: dict[str, str] = {}
    for _role, field in ROLE_SIDS:
        sids[field] = require_canonical_sid(document.get(field), code=code, field=field)
    if len(set(sids.values())) != len(sids):
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "role_sids_collapsed")
    return sids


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
    # R6/F01: the APPROVED role identities are part of the independent statement, so the
    # commitment names them exactly as the store must. The commitment is what the owner
    # approved; the store is what is installed. Both carry the same three SIDs.
    _validate_role_sids(document, code=REFUSAL_COMMITMENT_MALFORMED)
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
    return validate_anchor_store_document(document)


def validate_anchor_store_document(document: Any) -> dict:
    """The store's CLOSED schema, applied to a document already in memory.

    ONE validator, two callers: :func:`load_anchor_store` (the protected file the loader
    reads) and :func:`publish_public_authority` (R6/F04's independently verified
    public-material copy, which is read by a reviewer who does not hold the store's
    private directory). A second, "slightly different" validator for the copy is the same
    class of defect as a second commitment encoding: the copy would be judged by weaker
    rules than the original and nothing would say so.

    The document is projected, never mutated: the caller's mapping keeps whatever else it
    carried, so a caller cannot use this function to rewrite a store in place.
    """
    if not isinstance(document, Mapping):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "not_object")
    document = dict(document)
    if set(document) != set(STORE_FIELDS):
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "fields")
    if document["schema_version"] in SUPERSEDED_STORE_SCHEMAS:
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "superseded_schema")
    if document["schema_version"] != ANCHOR_STORE_SCHEMA:
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "schema")
    if document["domain"] != OPERATIONAL_DOMAIN:
        raise OperationalAuthorityRefusal(REFUSAL_DOMAIN, str(document["domain"]))
    # R6/F01: the three approved role SIDs. Canonical, closed, distinct -- and checked
    # HERE as well as in the commitment, so a store that is well-formed on its own but
    # disagrees with its approval is caught by the field-by-field comparison in
    # :func:`load_operational_authority`, not by a digest mismatch masking the reason.
    _validate_role_sids(document, code=REFUSAL_STORE_MALFORMED)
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
    #: R6/F01: the three APPROVED role identities. They are the approved authority's own
    #: statement of WHICH principal performs each role, so nothing downstream has to infer
    #: it from a filename, an argument, or the identity of whoever happens to be running.
    #: No defaults: an authority object that does not carry them cannot be constructed.
    custodian_sid: str
    reviewer_sid: str
    issuer_sid: str

    def anchor_commitment_digest(self) -> str:
        """The exact value to bind into the spec and re-check inside the worker."""
        return self.anchor_commitment_sha256

    def role_sids(self) -> dict[str, str]:
        """The approved SID per role, by ROLE name (R6/F01).

        One accessor, so a caller asks "who is the reviewer" instead of reaching into the
        store with a field name of its choosing. The values are re-checked here, not
        merely returned: a value that was mutated into something non-canonical after the
        load cannot be handed to the access policy.
        """
        sids = {role: require_canonical_sid(getattr(self, field),
                                            code=REFUSAL_ROLE_SIDS, field=field)
                for role, field in ROLE_SIDS}
        if len(set(sids.values())) != len(sids):
            raise OperationalAuthorityRefusal(REFUSAL_ROLES, "role_sids_collapsed")
        return sids

    def sid_for(self, role: str) -> str:
        """The approved SID for ONE role, by name. An unknown role is a refusal."""
        sids = self.role_sids()
        if role not in sids:
            raise OperationalAuthorityRefusal(REFUSAL_ROLE_SIDS, f"unknown_role:{role}")
        return sids[role]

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


def _declared_custodian_sid(store_path: Path) -> str | None:
    """The ``custodian_sid`` the store DOCUMENT declares, or ``None`` if unreadable.

    Reading one field of a document is not trusting the document: the value returned here
    is used only as the PRINCIPAL THE POLICY IS APPLIED UNDER, and the policy then has to
    agree that this principal owns the file, is the only non-system principal on it, and
    holds the required access. A forged SID in a forged store therefore judges the forged
    store and fails on its own DACL; a forged SID over honest material fails the owner
    check. ``None`` means "the file could not be parsed at all", in which case the loader
    falls back to the pre-R6 behaviour and the parse refusal is raised by the real loaders
    moments later with the precise code.
    """
    try:
        raw = store_path.read_bytes()
        if not 0 < len(raw) <= MAX_STORE_BYTES:
            return None
        document = bounded_json_object(raw, max_bytes=MAX_STORE_BYTES,
                                       refusal_code=REFUSAL_STORE_MALFORMED)
    except Exception:                                    # noqa: BLE001 - normalized
        return None
    value = document.get("custodian_sid") if isinstance(document, Mapping) else None
    return value if type(value) is str else None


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
    # R6/F01: WHEN THE STORE NAMES ITS CUSTODIAN, THAT SID IS THE JUDGE.
    #
    # Before R6 the caller's optional ``custodian_sid`` (or, absent it, each file's own
    # owner) decided which principal the policy applied -- so "the store belongs to the
    # custodian" was a claim, not a fact. Now the store is read FIRST (still within the
    # loader, before anything is trusted), its approved ``custodian_sid`` is what judges
    # the access policy, and `expected_owner_sid` additionally requires the file's REAL
    # owner to be that SID. A caller-supplied value can therefore only ever narrow the
    # judgment: it is refused if it is not the approved one.
    declared = _declared_custodian_sid(store_path)
    if custodian_sid is not None and declared != custodian_sid:
        raise OperationalAuthorityRefusal(REFUSAL_ROLE_SIDS,
                                          "caller_sid_is_not_the_approved_custodian")
    judge = declared if declared is not None else custodian_sid
    access = {
        "store": verify_protected_storage(store_path, custodian_sid=judge,
                                          expected_owner_sid=declared),
        "commitment": verify_protected_storage(
            commitment_path, custodian_sid=judge, expected_owner_sid=declared),
    }
    commitment = load_anchor_commitment(commitment_path)
    store = load_anchor_store(store_path)
    actual = commitment_digest(store)
    if not hmac.compare_digest(actual, commitment["anchor_store_sha256"]):
        # the independent statement does not match the material: refuse, whatever the
        # individual keys look like
        raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MISMATCH)
    for field in ("deployment_id", "owner_id", "reviewer_id", "commit", "tree",
                  "artifact_identity", *ROLE_SID_FIELDS):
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
        artifact_identity=dict(store["artifact_identity"]),
        custodian_sid=store["custodian_sid"], reviewer_sid=store["reviewer_sid"],
        issuer_sid=store["issuer_sid"])
    # the three role SIDs must be distinct, and -- F01's decisive clause -- the store's
    # declared custodian must be the identity the material was REALLY verified under.
    # The second half is not taken on trust here: it is read back out of the access
    # reports, which recorded what the platform said about each object's owner.
    authority.role_sids()
    if declared is not None:
        for label in ("store", "commitment"):
            report = access[label]
            if report.get("role_policy", {}).get("owner_is_approved_role") is not True:
                raise OperationalAuthorityRefusal(REFUSAL_ROLE_SIDS,
                                                  f"{label}_owner_not_verified")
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
        anchor_commitment_sha256=authority.anchor_commitment_sha256,
        # R6/F02: taken from the VERIFIED authority, never from a caller argument. This
        # is the producer side of the same fact the worker re-derives from the transport.
        custodian_sid=authority.custodian_sid,
        reviewer_sid=authority.reviewer_sid,
        issuer_sid=authority.issuer_sid)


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

    R6/F02: the body also carries the three role SIDs, for exactly the same reason and
    with exactly the same closed-set rule. Each one is read from the transport by name,
    validated as a canonical SID, and placed in the body; an OMITTED SID is a refusal
    naming the field (not a body that silently hashes to something else), an ALTERED SID
    hashes to a different store and fails ``operational_anchor_commitment_mismatch``, and
    a SUBSTITUTED one either fails the same comparison or is refused as non-canonical. The
    three must also remain distinct, so a transport cannot collapse two roles into one.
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
    # R6/F02: the approved role SIDs are part of the store, so they are part of the body.
    # An absent field is refused by NAME rather than left out of the digest: a body that
    # merely omits it would describe a different document, and the resulting mismatch
    # would point at the commitment instead of at the transport that lost the field.
    for _role, field in ROLE_SIDS:
        if field not in anchors:
            raise OperationalAuthorityRefusal(REFUSAL_COMMITMENT_MALFORMED, field)
        body[field] = require_canonical_sid(anchors.get(field),
                                            code=REFUSAL_COMMITMENT_MALFORMED,
                                            field=field)
    if len({body[field] for _role, field in ROLE_SIDS}) != len(ROLE_SIDS):
        raise OperationalAuthorityRefusal(REFUSAL_ROLES, "role_sids_collapsed")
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


# --------------------------------------------------------------------------- #
# R6/F04 -- the PUBLIC AUTHORITY COPY a reviewer can independently verify
# --------------------------------------------------------------------------- #
#
# The problem Central named: the independent reviewer must be able to establish the
# approved public authority WITHOUT the custodian's private directory. R5 measured why
# that is not a copy: the store's DACL policy refuses any principal outside
# {owner, SYSTEM, Administrators} (``unauthorized_stage_principal``), so a second role
# cannot read the store file itself -- and even if it could, reading the custodian's
# directory would make "independent" false.
#
# The mechanism is therefore TWO documents and NO new privilege:
#
#   1. a PUBLIC AUTHORITY COPY: the store document itself, byte for byte, published to a
#      role-local directory. It contains public keys and identifiers only -- no private
#      key, no HMAC secret, no producer key -- so publishing it grants no capability.
#   2. the reviewer's own APPROVED COMMITMENT: the digest from the approval, which the
#      reviewer holds independently of the copy.
#
# The reviewer re-derives ``sha256(canonical(copy))`` and requires it to equal the
# approved commitment. A copy that was altered in transit, truncated, or minted from a
# different store fails that comparison -- which is the ONLY thing that makes the copy
# trustworthy. The copy is never "the authority"; it is a candidate document that the
# independent digest either admits or refuses.

PUBLIC_AUTHORITY_COPY_SCHEMA = "term1.a2.public-authority-copy/v1"
PUBLIC_AUTHORITY_COPY_FIELDS: tuple[str, ...] = (
    "schema_version",
    "anchor_store",          # the store document, byte-for-byte as published
    "source_basis",          # what the copy was taken from -- a claim, checked below
    "published_at_utc",
)
#: The only route by which a copy may be established. Same discipline as the review trust
#: reference: a document that does not name its transfer route is refused, so a hand-made
#: copy is visible rather than silent.
PUBLIC_AUTHORITY_TRANSFER = "OWNER_AUTHORIZED_OFFLINE_TRANSFER"


class PublicAuthorityCopyRefusal(OperationalAuthorityRefusal):
    """A copy that does not reproduce the approved commitment, or is not a copy."""


def public_authority_copy_document(*, anchor_store: Mapping[str, Any],
                                   published_at_utc: str,
                                   source_basis: str = "protected_anchor_store"
                                   ) -> dict:
    """Build the PUBLIC COPY of an already-verified store (custodian side)."""
    store = validate_anchor_store_document(dict(anchor_store))
    if type(published_at_utc) is not str or not published_at_utc:
        raise OperationalAuthorityRefusal(REFUSAL_STORE_MALFORMED, "published_at_utc")
    return {"schema_version": PUBLIC_AUTHORITY_COPY_SCHEMA,
            "anchor_store": store,
            "source_basis": str(source_basis),
            "published_at_utc": published_at_utc}


def verify_public_authority_copy(document: Any, *,
                                 approved_commitment_sha256: str) -> dict:
    """R6/F04: does this copy reproduce the INDEPENDENTLY approved commitment?

    Deliberately the same closure and the same store validator as the protected loader,
    plus the one comparison that matters. Nothing here reads the custodian's directory,
    nothing here trusts the copy's own fields, and nothing here needs a private key.
    """
    if not isinstance(document, Mapping) or set(document) != set(
            PUBLIC_AUTHORITY_COPY_FIELDS):
        raise PublicAuthorityCopyRefusal(REFUSAL_STORE_MALFORMED, "copy_fields")
    if document["schema_version"] != PUBLIC_AUTHORITY_COPY_SCHEMA:
        raise PublicAuthorityCopyRefusal(REFUSAL_STORE_MALFORMED, "copy_schema")
    if type(approved_commitment_sha256) is not str or not HEX.fullmatch(
            approved_commitment_sha256):
        raise PublicAuthorityCopyRefusal(REFUSAL_COMMITMENT_MALFORMED, "approval")
    store = validate_anchor_store_document(document["anchor_store"])
    derived = commitment_digest(store)
    if not hmac.compare_digest(derived, approved_commitment_sha256):
        # the copy is not the approved authority. Which of the two is "wrong" is not
        # knowable here and does not matter: they disagree, so neither is usable.
        raise PublicAuthorityCopyRefusal(REFUSAL_COMMITMENT_MISMATCH, "public_copy")
    return {"public_authority_verified": True,
            "anchor_commitment_sha256": derived,
            "basis": "approved_commitment_over_published_public_copy",
            "anchor_store": store,
            "source_basis": str(document.get("source_basis", "")),
            "private_material_present": False}


def limitations() -> dict[str, str]:
    """The threat model, in the same words as the module docstring."""
    return {
        "freshness": "OFFLINE_NO_REMOTE_FEED_UNKNOWN_UNTIL_LOCAL_UPDATE",
        "rollback": "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE",
        "compromise": "NOT_PROOF_AGAINST_CUSTODIAN_ACCOUNT_COMPROMISE",
        "purpose": "ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE",
        "platform": "NATIVE_ACCESS_POLICY_REQUIRED_SO_WINDOWS_ONLY",
    }
