"""R4-F01 — the owner-to-worker authentication handoff (Ed25519 deployment attestation).

The problem this solves
-----------------------
:func:`term1_ai_worker.d4r1_educational_admission.admit_educational_artifact` needs the
original symmetric HMAC key in the process that deserializes the model. It has three
uses, and all three require the key itself:

1. ``load_admission`` — HMAC over the admission document;
2. ``verify_trusted_local_bundle`` — HMAC over the manifest core
   (``ai/packaging.py:1366``), which also enforces ``strict_private`` custody on the key
   and on every bundle file;
3. ``verify_accepted_real_artifact_bytes`` — re-verifies (1) and (2) at load time.

So a distinct restricted worker account cannot run that path at all: holding the key is
*signing* capability, and ``strict_private`` admits only the owner, ``SYSTEM`` and
``Administrators`` on it. Central refused both shortcuts — transferring the key, and
widening the policy — and both refusals are correct.

What replaces it
----------------
An **asymmetric deployment attestation**. The custodian, in an owner-identity process
that genuinely holds the HMAC key, does the historical verification the module already
does, and then signs a statement about the *result* with a separate Ed25519 key. The
restricted worker verifies that statement with the **public** key only.

The chain, and why each link is where it is:

``original HMAC key``  ── authenticates the artifact bytes (owner process only)
``Ed25519 private key``── signs the attestation (owner process only)
``Ed25519 public key``  ── in a separate trust-anchor file the worker can READ
``attestation``        ── names the exact revision, tree, deployment, scope,
                          activation/publication pins, artifact identity, pin entry
                          digests, and the digest of every artifact byte and of the
                          admission document
``worker``             ── checks the signature, then checks the bytes against the
                          attestation, then deserializes exactly those bytes

The trust anchor is a *separate file* on purpose. An attestation that carried its own
public key would be self-authenticating and therefore worthless: anyone could mint a
keypair, sign a statement, and hand over both halves.

What this does NOT establish — stated because it is easy to overclaim
---------------------------------------------------------------------
* An Ed25519 signature is not owner custody. It proves the holder of the deployment
  private key made the statement. The custody claim rests on the custodian having
  performed the HMAC verification first, which is why the attestation records the
  producer ``key_id`` it verified under and why the custodian refuses to issue one when
  that verification did not pass.
* It is not producer compatibility, not D-047 identity (that remains
  ``verify_accepted_bundle_identity``'s job, done by the custodian and re-checked here
  against the same pins), and not filesystem protection.
* It does not prove the worker read the bytes it attests — the loader proves that, by
  hashing what it actually captured and comparing before any deserialization.

Scope of authority: one local, educational, synthetic-input, research-only execution.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

#: Deliberately a distinct scheme string from the producer HMAC scheme
#: (``hmac-sha256-local-producer-v1``). Two different authorities must never be
#: confusable in a document, a log or a report.
ATTESTATION_SCHEME: Final[str] = "ed25519-deployment-attestation-v1"
ATTESTATION_SCHEMA_VERSION: Final[str] = "term1.deployment-attestation/v1"

PUBLIC_KEY_FILENAME: Final[str] = "deployment_attestation_ed25519.pub.pem"
PRIVATE_KEY_FILENAME: Final[str] = "deployment_attestation_ed25519.key.pem"
TRUST_ANCHOR_FILENAME: Final[str] = "deployment_attestation_trust_anchor.json"
ATTESTATION_FILENAME: Final[str] = "deployment_attestation.json"

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX16 = re.compile(r"^[0-9a-f]{16}$")
_MAX_DOCUMENT_BYTES: Final[int] = 256 * 1024

#: Every field the attestation must carry. Exact set, no extras: a document with an
#: unrecognised field is refused rather than partially trusted.
ATTESTATION_KEYS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "attestation_kind",
        "operator_confirmation",
        "reviewed_commit_sha",
        "reviewed_tree_sha",
        "deployment_id",
        "admission_scope_id",
        "activation_grant_id",
        "activation_epoch",
        "publication_grant_sha256",
        "artifact_identity",
        "artifact_file_sha256",
        "admission_document_sha256",
        "producer_key_id",
        "attested_at_iso8601",
        "signature_scheme",
        "signer_key_id",
        "signature_hex",
    }
)

#: The identity fields, matching ``ai.packaging.AUTHENTICATED_IDENTITY_PROJECTION_KEYS``
#: plus the manifest digest that the loader pins separately. Kept as an explicit tuple
#: so a change in the packaging module cannot silently widen what is attested.
ARTIFACT_IDENTITY_KEYS: Final[tuple[str, ...]] = (
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "dataset_id",
    "panel_id",
    "panel_contract_sha256",
    "model_id",
    "model_version",
    "protocol_id",
    "execution_profile",
    "model_family",
)


class DeploymentAttestationRefused(Exception):
    """Fail-closed refusal. The code is the diagnosis; nothing is partially trusted."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise DeploymentAttestationRefused(code)


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def _signature_payload(document: Mapping[str, Any]) -> bytes:
    """Everything except the signature fields themselves."""
    return _canonical(
        {
            key: value
            for key, value in document.items()
            if key not in {"signature_scheme", "signer_key_id", "signature_hex"}
        }
    )


def _public_key_id(public_key_bytes: bytes) -> str:
    """A stable, short fingerprint of the PUBLIC key. Not a secret, ever."""
    return hashlib.sha256(public_key_bytes).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Cryptographic primitives — Ed25519 from `cryptography`, no custom construction
# --------------------------------------------------------------------------- #


def _ed25519():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    return Ed25519PrivateKey, Ed25519PublicKey


def generate_deployment_keypair() -> tuple[bytes, bytes]:
    """Generate one Ed25519 keypair as PEM bytes. OWNER action, never automatic.

    Called only from the CLI behind an explicit owner decision phrase. There is no
    default, no fallback and no import-time generation anywhere in this module.
    """
    from cryptography.hazmat.primitives import serialization

    private_key = _generate()
    public_key = private_key.public_key()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def _generate():
    signing_key_cls, _ = _ed25519()
    return signing_key_cls.generate()


def load_public_key(public_pem: bytes):
    from cryptography.hazmat.primitives import serialization

    _, public_key_cls = _ed25519()
    try:
        key = serialization.load_pem_public_key(public_pem)
    except Exception:  # noqa: BLE001 - any parse failure is the same refusal
        raise DeploymentAttestationRefused("trust_anchor_unparseable") from None
    _require(isinstance(key, public_key_cls), "trust_anchor_not_ed25519")
    return key


def sign_document(document: Mapping[str, Any], *, private_pem: bytes) -> dict[str, Any]:
    """Sign ``document`` in place-copy and return the signed form. OWNER action."""
    from cryptography.hazmat.primitives import serialization

    signing_key_cls, _ = _ed25519()
    try:
        private_key = serialization.load_pem_private_key(private_pem, password=None)
    except Exception:  # noqa: BLE001
        raise DeploymentAttestationRefused(
            "deployment_signing_key_unparseable"
        ) from None
    _require(
        isinstance(private_key, signing_key_cls), "deployment_signing_key_not_ed25519"
    )

    from cryptography.hazmat.primitives import serialization as _s

    public_pem = private_key.public_key().public_bytes(
        encoding=_s.Encoding.PEM, format=_s.PublicFormat.SubjectPublicKeyInfo
    )
    signed = dict(document)
    signed["signature_scheme"] = ATTESTATION_SCHEME
    signed["signer_key_id"] = _public_key_id(public_pem)
    signed["signature_hex"] = private_key.sign(_signature_payload(document)).hex()
    return signed


# --------------------------------------------------------------------------- #
# The trust anchor — an independent, protected authority
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class TrustAnchor:
    """The worker's only cryptographic root: a separately provisioned public key."""

    public_key_pem: bytes
    key_id: str
    #: Digest of the *reviewed governance document* that records this deployment key's
    #: authorization. It is a citation, not a check: nothing here can read that document
    #: to confirm the digest is honest, and pretending otherwise would be worse than
    #: useless. What makes a replaced anchor detectable is ``expected_key_id``, supplied
    #: by the caller from a value it did not read out of this file.
    pinned_by: str


def build_trust_anchor(*, public_key_pem: bytes, pinned_by: str) -> dict[str, Any]:
    """Render the anchor document. OWNER action; written once, never by the worker."""
    _require(
        public_key_pem.startswith(b"-----BEGIN PUBLIC KEY-----"), "trust_anchor_not_pem"
    )
    _require(type(pinned_by) is str and pinned_by.strip(), "trust_anchor_pin_required")
    return {
        "schema_version": "term1.deployment-trust-anchor/v1",
        "public_key_pem": public_key_pem.decode("ascii"),
        "public_key_id": _public_key_id(public_key_pem),
        "pinned_by": pinned_by,
    }


def load_trust_anchor(path: Path) -> TrustAnchor:
    """Read and validate the anchor. The worker does this; it never writes it."""
    raw = _read_bounded(path, "trust_anchor_unreadable")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeploymentAttestationRefused("trust_anchor_unparseable") from None
    _require(type(document) is dict, "trust_anchor_invalid")
    _require(
        set(document)
        == {"schema_version", "public_key_pem", "public_key_id", "pinned_by"},
        "trust_anchor_invalid_shape",
    )
    _require(
        document["schema_version"] == "term1.deployment-trust-anchor/v1",
        "trust_anchor_schema_mismatch",
    )
    pem = document["public_key_pem"]
    _require(type(pem) is str, "trust_anchor_invalid")
    pem_bytes = pem.encode("ascii", "ignore")
    # The anchor's own self-description is checked, but it is NOT the authority: the
    # caller compares ``key_id`` against a pin held elsewhere.
    _require(
        document["public_key_id"] == _public_key_id(pem_bytes),
        "trust_anchor_self_check_failed",
    )
    load_public_key(pem_bytes)  # parse check, so an unusable anchor fails here
    return TrustAnchor(
        public_key_pem=pem_bytes,
        key_id=document["public_key_id"],
        pinned_by=document["pinned_by"],
    )


# --------------------------------------------------------------------------- #
# Verification — the restricted worker's side, with the public key only
# --------------------------------------------------------------------------- #


def verify_attestation(
    document: Mapping[str, Any],
    *,
    trust_anchor: TrustAnchor,
    expected_key_id: str | None = None,
) -> dict[str, Any]:
    """Verify the signature and the anchor binding. Returns the unsigned payload.

    Refusals, and why each is separate:

    ``attestation_invalid_shape``      an unknown or missing field
    ``attestation_scheme_mismatch``    a producer HMAC document is not an attestation
    ``trust_anchor_key_mismatch``      signed by a key the anchor does not name
    ``attestation_signature_invalid``  the signature does not verify over this payload
    ``trust_anchor_pin_mismatch``      the caller's independent pin disagrees

    The order matters: the scheme and shape are checked before any crypto, and the
    signature is checked before any value in the document is believed.
    """
    _require(
        type(document) is dict or isinstance(document, Mapping),
        "attestation_invalid_shape",
    )
    document = dict(document)
    _require(set(document) == ATTESTATION_KEYS, "attestation_invalid_shape")
    _require(
        document["schema_version"] == ATTESTATION_SCHEMA_VERSION,
        "attestation_schema_mismatch",
    )
    _require(
        document["attestation_kind"] == "deployment_attestation",
        "attestation_kind_mismatch",
    )
    _require(
        document["signature_scheme"] == ATTESTATION_SCHEME,
        "attestation_scheme_mismatch",
    )
    _require(
        type(document["signer_key_id"]) is str
        and bool(_HEX16.match(document["signer_key_id"])),
        "attestation_invalid_shape",
    )

    _require(
        document["signer_key_id"] == trust_anchor.key_id, "trust_anchor_key_mismatch"
    )
    if expected_key_id is not None:
        _require(
            document["signer_key_id"] == expected_key_id, "trust_anchor_pin_mismatch"
        )

    public_key = load_public_key(trust_anchor.public_key_pem)
    signature_hex = document["signature_hex"]
    _require(
        type(signature_hex) is str
        and bool(re.fullmatch(r"[0-9a-f]{128}", signature_hex)),
        "attestation_invalid_shape",
    )
    try:
        public_key.verify(bytes.fromhex(signature_hex), _signature_payload(document))
    except Exception:  # noqa: BLE001 - InvalidSignature and anything else
        raise DeploymentAttestationRefused("attestation_signature_invalid") from None

    # Only now is any value believed.
    _require(
        bool(_HEX40.match(str(document["reviewed_commit_sha"]))),
        "attestation_invalid_shape",
    )
    _require(
        bool(_HEX40.match(str(document["reviewed_tree_sha"]))),
        "attestation_invalid_shape",
    )
    _require(type(document["artifact_identity"]) is dict, "attestation_invalid_shape")
    _require(
        set(document["artifact_identity"]) == set(ARTIFACT_IDENTITY_KEYS),
        "attestation_identity_invalid_shape",
    )
    _require(
        type(document["artifact_file_sha256"]) is dict
        and document["artifact_file_sha256"],
        "attestation_invalid_shape",
    )
    for name, digest in document["artifact_file_sha256"].items():
        _require(
            type(name) is str and type(digest) is str and bool(_HEX64.match(digest)),
            "attestation_byte_digest_invalid",
        )
    _require(
        bool(_HEX64.match(str(document["admission_document_sha256"]))),
        "attestation_invalid_shape",
    )
    return dict(document)


def verify_attestation_for_this_execution(
    document: Mapping[str, Any],
    *,
    trust_anchor: TrustAnchor,
    expected_key_id: str | None = None,
    reviewed_commit_sha: str,
    reviewed_tree_sha: str,
    deployment_id: str,
) -> dict[str, Any]:
    """Verify, then require the attestation to be FOR THIS revision and deployment.

    An attestation that verifies but was minted for another checkout is a replay. That
    is why revision, tree and deployment are compared here rather than being left to
    the caller.
    """
    verified = verify_attestation(
        document, trust_anchor=trust_anchor, expected_key_id=expected_key_id
    )
    _require(
        verified["reviewed_commit_sha"] == reviewed_commit_sha,
        "attestation_commit_mismatch",
    )
    _require(
        verified["reviewed_tree_sha"] == reviewed_tree_sha, "attestation_tree_mismatch"
    )
    _require(
        verified["deployment_id"] == deployment_id, "attestation_deployment_mismatch"
    )
    return verified


def verify_bytes_against_attestation(
    captured: Mapping[str, bytes], *, verified: Mapping[str, Any]
) -> dict[str, str]:
    """Recompute the digests of the bytes actually in hand and compare.

    This is the load-bearing check for "the deserializer input equals the
    authenticated captured bytes": it runs on the *captured* buffers, so a bundle
    modified on disk after the custodian attested it changes a digest here.
    """
    _require(type(captured) is dict and captured, "captured_bundle_invalid")
    attested = verified["artifact_file_sha256"]
    _require(set(captured) == set(attested), "attested_inventory_mismatch")
    observed: dict[str, str] = {}
    for name, data in captured.items():
        _require(type(data) is bytes, "captured_bundle_invalid")
        digest = hashlib.sha256(data).hexdigest()
        _require(digest == attested[name], f"attested_byte_digest_mismatch:{name}")
        observed[name] = digest
    return observed


def _read_bounded(path: Path, code: str) -> bytes:
    from ai.filesystem_security import is_reparse_or_symlink

    path = Path(path)
    if is_reparse_or_symlink(path) or not path.is_file():
        raise DeploymentAttestationRefused(code)
    try:
        data = path.read_bytes()
    except OSError:
        raise DeploymentAttestationRefused(code) from None
    _require(len(data) <= _MAX_DOCUMENT_BYTES, "attestation_document_too_large")
    return data


def read_attestation(path: Path) -> dict[str, Any]:
    """Read the attestation bytes. Parsing and verification are separate steps."""
    raw = _read_bounded(path, "attestation_unreadable")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise DeploymentAttestationRefused("attestation_unparseable") from None
    _require(type(document) is dict, "attestation_invalid_shape")
    return document


def digest_of_file(path: Path) -> str:
    return hashlib.sha256(_read_bounded(path, "attested_file_unreadable")).hexdigest()


__all__ = [
    "ARTIFACT_IDENTITY_KEYS",
    "ATTESTATION_FILENAME",
    "ATTESTATION_KEYS",
    "ATTESTATION_SCHEMA_VERSION",
    "ATTESTATION_SCHEME",
    "PRIVATE_KEY_FILENAME",
    "PUBLIC_KEY_FILENAME",
    "TRUST_ANCHOR_FILENAME",
    "DeploymentAttestationRefused",
    "TrustAnchor",
    "build_trust_anchor",
    "digest_of_file",
    "generate_deployment_keypair",
    "load_public_key",
    "load_trust_anchor",
    "read_attestation",
    "sign_document",
    "verify_attestation",
    "verify_attestation_for_this_execution",
    "verify_bytes_against_attestation",
]
