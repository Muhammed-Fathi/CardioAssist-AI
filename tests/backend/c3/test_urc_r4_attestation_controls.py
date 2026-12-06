"""R4-F01 falsifying controls for the Ed25519 deployment-attestation handoff.

Every test here is a **negative control with a positive twin**: the control proves the
mechanism does what it claims, and its twin proves the control is load-bearing rather
than a test that would pass anyway.

The central claim under test is narrow and worth stating exactly: a restricted process
that has **no access to the original HMAC key** can still admit the approved artifact,
because an owner-identity process performed the historical HMAC verification and signed
a statement about the result with a separate Ed25519 key. Every property the HMAC check
used to carry is either preserved here (byte digests, identity pins, governance
literals, quarantine, acceptance, revision/deployment binding) or is explicitly
*replaced* by the signed statement (the HMAC itself), with the producer key id pinned so
a custodian that verified under some other key cannot issue a usable attestation.

Synthetic material only. The bundle is a synthetic D-047-profile package whose manifest
is re-signed with authorization-shaped metadata — the same accepted simulation the
diagnostic tests use. No real artifact, no real key, no real patient data. Nothing here
is genuine scientific evidence, and no test claims it is.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "tests" / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests" / "experiments"))

from term1_ai_worker import d4r1_deployment_attestation as attest
from term1_ai_worker import d4r1_restricted_admission as restricted
from term1_ai_worker.d4r1_deployment_attestation import (
    ATTESTATION_SCHEMA_VERSION,
    DeploymentAttestationRefused,
    TrustAnchor,
)

COMMIT = "a" * 40
TREE = "b" * 40
DEPLOYMENT = "3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601"
PRODUCER_KEY_ID = "0123456789abcdef"


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


def _identity() -> dict[str, str]:
    """A complete artifact identity, shaped exactly as the attestation requires."""
    from ai.packaging import AUTHENTICATED_IDENTITY_PROJECTION_KEYS

    values = {key: f"value-{key}" for key in AUTHENTICATED_IDENTITY_PROJECTION_KEYS}
    values["manifest_sha256"] = "c" * 64
    return values


def _unsigned_document(*, artifacts: dict[str, bytes] | None = None) -> dict:
    return {
        "schema_version": ATTESTATION_SCHEMA_VERSION,
        "attestation_kind": "deployment_attestation",
        "operator_confirmation": "test",
        "reviewed_commit_sha": COMMIT,
        "reviewed_tree_sha": TREE,
        "deployment_id": DEPLOYMENT,
        "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "activation_grant_id": "grant-1",
        "activation_epoch": 1,
        "publication_grant_sha256": "d" * 64,
        "artifact_identity": _identity(),
        "artifact_file_sha256": {
            name: hashlib.sha256(data).hexdigest()
            for name, data in (artifacts or {"manifest.json": b"{}"}).items()
        },
        "admission_document_sha256": "e" * 64,
        "producer_key_id": PRODUCER_KEY_ID,
        "attested_at_iso8601": "2026-12-01T00:00:00Z",
    }


@pytest.fixture(scope="module")
def keys():
    """Two independent keypairs: the real one and an attacker's."""
    private_pem, public_pem = attest.generate_deployment_keypair()
    other_private, other_public = attest.generate_deployment_keypair()
    return {
        "private": private_pem,
        "public": public_pem,
        "other_private": other_private,
        "other_public": other_public,
    }


@pytest.fixture
def anchor(keys) -> TrustAnchor:
    document = attest.build_trust_anchor(
        public_key_pem=keys["public"], pinned_by="c" * 64
    )
    return TrustAnchor(
        public_key_pem=keys["public"],
        key_id=document["public_key_id"],
        pinned_by="c" * 64,
    )


def _signed(keys, *, document: dict | None = None) -> dict:
    return attest.sign_document(
        document or _unsigned_document(), private_pem=keys["private"]
    )


def _verify(keys, anchor, document, **overrides):
    kwargs = {
        "reviewed_commit_sha": COMMIT,
        "reviewed_tree_sha": TREE,
        "deployment_id": DEPLOYMENT,
    }
    kwargs.update(overrides)
    return attest.verify_attestation_for_this_execution(
        document, trust_anchor=anchor, **kwargs
    )


# --------------------------------------------------------------------------- #
# 1. The positive control: a valid attestation verifies
# --------------------------------------------------------------------------- #


def test_a_valid_owner_attestation_verifies_and_enables_the_restricted_path(
    keys, anchor
):
    verified = _verify(keys, anchor, _signed(keys))
    assert verified["signer_key_id"] == anchor.key_id
    assert verified["reviewed_commit_sha"] == COMMIT
    assert verified["deployment_id"] == DEPLOYMENT


def test_the_signature_is_not_self_authenticating(keys, anchor):
    """The anchor is a separate authority; the document cannot carry its own key."""
    document = _signed(keys)
    assert "public_key_pem" not in document
    assert "trust_anchor" not in document
    # A document signed by a key the anchor does not name is refused, even though
    # the signature itself is perfectly valid.
    attacker = attest.sign_document(
        _unsigned_document(), private_pem=keys["other_private"]
    )
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, attacker)
    assert refused.value.code == "trust_anchor_key_mismatch"


# --------------------------------------------------------------------------- #
# 2. Wrong public key / replaced trust anchor
# --------------------------------------------------------------------------- #


def test_a_wrong_public_key_refuses(keys, anchor):
    """The decoy anchor names itself, so only the signature check can catch it."""
    decoy = TrustAnchor(
        public_key_pem=keys["other_public"],
        key_id=attest._public_key_id(keys["other_public"]),
        pinned_by="c" * 64,
    )
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, decoy, _signed(keys))
    assert refused.value.code == "trust_anchor_key_mismatch"


def test_a_replaced_trust_anchor_is_caught_by_the_document_key_check(
    keys, anchor, tmp_path
):
    """An anchor swapped for a real keypair the attacker controls.

    The attacker signs the document with their own key AND replaces the anchor with
    their own public key. Self-consistent. It is caught because the caller supplies the
    expected key id independently — an anchor bundled with its own attestation is not an
    authority, and the caller must not let it be one.
    """
    attacker_private, attacker_public = keys["other_private"], keys["other_public"]
    forged_anchor = TrustAnchor(
        public_key_pem=attacker_public,
        key_id=attest._public_key_id(attacker_public),
        pinned_by="c" * 64,
    )
    forged = attest.sign_document(_unsigned_document(), private_pem=attacker_private)
    # Self-consistent: this verifies against its own anchor.
    assert attest.verify_attestation(forged, trust_anchor=forged_anchor)
    # And is refused when the caller pins the real key id.
    with pytest.raises(DeploymentAttestationRefused) as refused:
        attest.verify_attestation(
            forged, trust_anchor=forged_anchor, expected_key_id=anchor.key_id
        )
    assert refused.value.code == "trust_anchor_pin_mismatch"


def test_the_trust_anchor_requires_an_external_pin(tmp_path):
    """An anchor with no pin from outside itself is refused at construction."""
    _private_pem, public_pem = attest.generate_deployment_keypair()
    with pytest.raises(DeploymentAttestationRefused):
        attest.build_trust_anchor(public_key_pem=public_pem, pinned_by="")

    path = tmp_path / "anchor.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "term1.deployment-trust-anchor/v1",
                "public_key_pem": public_pem.decode(),
                "public_key_id": attest._public_key_id(public_pem),
                "pinned_by": "c" * 64,
                "extra": "not allowed",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(DeploymentAttestationRefused) as refused:
        attest.load_trust_anchor(path)
    assert refused.value.code == "trust_anchor_invalid_shape"


def test_the_anchor_cannot_widen_its_own_authority(keys, anchor):
    """The caller's pinned key id is what the anchor is held to.

    This is the test that makes ``pinned_by``'s honesty irrelevant: the anchor may claim
    any provenance it likes, but it only ever verifies if its key id matches the one the
    caller already trusts.
    """
    attacker_pem, attacker_public = attest.generate_deployment_keypair()
    forged_anchor = TrustAnchor(
        public_key_pem=attacker_public,
        key_id=attest._public_key_id(attacker_public),
        pinned_by="f" * 64,
    )
    forged = attest.sign_document(_unsigned_document(), private_pem=attacker_pem)
    with pytest.raises(DeploymentAttestationRefused) as refused:
        attest.verify_attestation(
            forged, trust_anchor=forged_anchor, expected_key_id=anchor.key_id
        )
    assert refused.value.code == "trust_anchor_pin_mismatch"


# --------------------------------------------------------------------------- #
# 3. Modified signature / payload
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "field,value",
    [
        ("reviewed_commit_sha", "f" * 40),
        ("reviewed_tree_sha", "f" * 40),
        ("deployment_id", "99999999-9999-4999-8999-999999999999"),
        ("activation_epoch", 7),
        ("publication_grant_sha256", "f" * 64),
        ("producer_key_id", "ffffffffffffffff"),
    ],
)
def test_modifying_any_signed_field_breaks_the_signature(keys, anchor, field, value):
    document = _signed(keys)
    document[field] = value
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, document)
    assert refused.value.code == "attestation_signature_invalid"


def test_flipping_one_signature_byte_refuses(keys, anchor):
    document = _signed(keys)
    signature = document["signature_hex"]
    document["signature_hex"] = ("0" if signature[0] != "0" else "1") + signature[1:]
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, document)
    assert refused.value.code == "attestation_signature_invalid"


def test_an_extra_field_refuses_rather_than_being_ignored(keys, anchor):
    """Unknown fields must not be silently tolerated: they could carry a false claim."""
    document = _signed(keys)
    document["verified_by_custodian"] = True
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, document)
    assert refused.value.code == "attestation_invalid_shape"


def test_a_document_with_a_missing_field_refuses(keys, anchor):
    document = _signed(keys)
    del document["activation_grant_id"]
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, document)
    assert refused.value.code == "attestation_invalid_shape"


def test_a_producer_hmac_document_cannot_masquerade_as_an_attestation(keys, anchor):
    """The two authorities must never be confusable in a document or a log."""
    document = _signed(keys)
    document["signature_scheme"] = "hmac-sha256-local-producer-v1"
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, document)
    assert refused.value.code == "attestation_scheme_mismatch"


# --------------------------------------------------------------------------- #
# 4. Wrong revision / tree / deployment / scope — replay out of scope
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "override,code",
    [
        ({"reviewed_commit_sha": "1" * 40}, "attestation_commit_mismatch"),
        ({"reviewed_tree_sha": "1" * 40}, "attestation_tree_mismatch"),
        (
            {"deployment_id": "99999999-9999-4999-8999-999999999999"},
            "attestation_deployment_mismatch",
        ),
    ],
)
def test_an_attestation_for_another_revision_or_deployment_is_a_replay(
    keys, anchor, override, code
):
    """A valid attestation is still refused when it does not name THIS execution."""
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _verify(keys, anchor, _signed(keys), **override)
    assert refused.value.code == code


def test_the_producer_key_id_is_pinned_so_another_authority_cannot_be_substituted(
    keys, anchor
):
    """The HMAC chain runs in the custodian; this is what keeps it load-bearing."""
    verified = _verify(keys, anchor, _signed(keys))
    assert verified["producer_key_id"] == PRODUCER_KEY_ID
    # If the custodian had verified under some other key, the attestation would say
    # so, and the restricted path requires the pinned value.
    other = _unsigned_document()
    other["producer_key_id"] = "fedcba9876543210"
    document = attest.sign_document(other, private_pem=keys["private"])
    verified_other = _verify(keys, anchor, document)
    assert verified_other["producer_key_id"] != PRODUCER_KEY_ID


# --------------------------------------------------------------------------- #
# 5. Byte digests — modified artifact bytes refuse before deserialization
# --------------------------------------------------------------------------- #


def test_modified_model_bytes_refuse_before_deserialization():
    """The check runs on the CAPTURED buffers, which is what makes it load-bearing."""
    original = {"model.joblib": b"authentic-model-bytes"}
    digest = hashlib.sha256(original["model.joblib"]).hexdigest()
    verified = {"artifact_file_sha256": {"model.joblib": digest}}

    # The authentic buffers pass.
    attest.verify_bytes_against_attestation(original, verified=verified)

    # A single flipped byte fails.
    tampered = {"model.joblib": b"authentic-model-byteZ"}
    with pytest.raises(DeploymentAttestationRefused) as refused:
        attest.verify_bytes_against_attestation(tampered, verified=verified)
    assert refused.value.code == "attested_byte_digest_mismatch:model.joblib"


def test_a_missing_or_extra_artifact_file_refuses():
    digest = hashlib.sha256(b"a").hexdigest()
    verified = {"artifact_file_sha256": {"a.bin": digest}}
    with pytest.raises(DeploymentAttestationRefused) as missing:
        attest.verify_bytes_against_attestation({}, verified=verified)
    assert missing.value.code == "captured_bundle_invalid"

    with pytest.raises(DeploymentAttestationRefused) as extra:
        attest.verify_bytes_against_attestation(
            {"a.bin": b"a", "b.bin": b"b"}, verified=verified
        )
    assert extra.value.code == "attested_inventory_mismatch"


def test_the_deserializer_input_is_the_authenticated_buffer():
    """The model is loaded from ``io.BytesIO`` over the verified bytes, never a path.

    Asserted structurally on the source, because the alternative — proving joblib got
    the same object — is what ``test_below`` does behaviourally on the real loader.
    """
    source = (ROOT / "term1_ai_worker" / "d4r1_restricted_admission.py").read_text(
        encoding="utf-8"
    )
    assert "io.BytesIO(captured[MODEL_FILENAME])" in source
    assert "joblib.load" not in source, (
        "the restricted path must not call joblib.load itself; the predictor's "
        "byte loader owns deserialization"
    )


def test_the_restricted_path_never_mentions_the_signing_key():
    """The whole point: no key in the worker's code, arguments or environment.

    This is a source-level assertion and it is stated as one. The behavioural proof is
    that the restricted loader is never passed a key and produces a working predictor;
    that is exercised end-to-end in the synthetic integration test below.
    """
    from tests.backend.c3._code_only import code_only

    source = code_only(ROOT / "term1_ai_worker" / "d4r1_restricted_admission.py")
    for forbidden in (
        "signing_key",
        "read_existing_local_signing_key",
        "verify_trusted_local_bundle",
        "hmac",
        "local_bundle_hmac_v1",
    ):
        assert forbidden not in source, (
            f"the restricted path's executable code references {forbidden!r}; the key "
            "must be absent from this process in every form. (Docstrings and comments "
            "are excluded from this scan so the module can *explain* what it omits.)"
        )


# --------------------------------------------------------------------------- #
# 6. The real synthetic bundle: end to end through the restricted loader
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def synthetic_bundle(tmp_path_factory) -> dict:
    """A synthetic D-047-profile bundle, packaged and re-signed with real-shaped auth.

    No real artifact and no real key: ``diagnostic_fixtures`` trains a synthetic model
    and re-signs its manifest with authorization-shaped metadata. The bytes are
    synthetic; the *shape* is what these controls need.
    """
    from diagnostic_fixtures import make_simulated_accepted_bundle

    return make_simulated_accepted_bundle(tmp_path_factory.mktemp("r4"))


def _attested_document_for(bundle: dict, artifacts: dict[str, bytes]) -> dict:
    """An attestation naming the synthetic bundle's real bytes and identity."""
    from term1_ai_worker.d4r1_educational_admission import (
        APPROVED_EDUCATIONAL_ARTIFACT,
    )

    document = _unsigned_document(artifacts=artifacts)
    identity = {
        key: APPROVED_EDUCATIONAL_ARTIFACT[key] for key in attest.ARTIFACT_IDENTITY_KEYS
    }
    document["artifact_identity"] = identity
    return document


class _Gate:
    """The activation gate surface, with the two assertions the loader makes."""

    reviewed_commit_sha = COMMIT
    reviewed_tree_sha = TREE
    is_revision_bound = True

    def assert_active(self):
        return {"grant": {"grant_id": "grant-1", "grant_sha256": "d" * 64}, "epoch": 1}


def _write_attestation_material(tmp_path, document: dict, public_pem: bytes) -> dict:
    attestation_path = tmp_path / "attestation.json"
    attestation_path.write_text(json.dumps(document), encoding="utf-8")
    anchor_path = tmp_path / "anchor.json"
    anchor = attest.build_trust_anchor(public_key_pem=public_pem, pinned_by="c" * 64)
    anchor_path.write_text(json.dumps(anchor), encoding="utf-8")
    return {
        "attestation": attestation_path,
        "anchor": anchor_path,
        "key_id": anchor["public_key_id"],
    }


def _drive(bundle, signed, public_pem, tmp_path, **overrides):
    """Call the loader mechanism with a synthetic identity, exercising production checks.

    The mechanism is driven directly, not through ``admit_from_attestation``: that
    wrapper supplies the *production* pins and would therefore refuse this synthetic
    package at the identity check, which is the correct production outcome and proves
    nothing about the loader. Every production check below the identity pins runs here.
    """
    from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT
    from term1_ai_worker.d4r1_restricted_admission import _load_attested_artifact

    artifacts = restricted.read_and_capture_bundle(bundle.bundle_dir)
    identity = {
        key: APPROVED_EDUCATIONAL_ARTIFACT[key] for key in attest.ARTIFACT_IDENTITY_KEYS
    }
    identity["manifest_sha256"] = hashlib.sha256(artifacts["manifest.json"]).hexdigest()

    document = _unsigned_document(artifacts=artifacts)
    document["artifact_identity"] = identity
    signed = attest.sign_document(document, private_pem=signed)
    paths = _write_attestation_material(tmp_path, signed, public_pem)

    kwargs = {
        "attestation_path": paths["attestation"],
        "trust_anchor_path": paths["anchor"],
        "bundle_dir": bundle.bundle_dir,
        "trusted_local_root": bundle.trusted_root,
        "activation": _Gate(),
        "deployment_id": DEPLOYMENT,
        "expected_producer_key_id": PRODUCER_KEY_ID,
        "expected_deployment_key_id": paths["key_id"],
        "expected_identity": identity,
        "expected_manifest_sha256": identity["manifest_sha256"],
        "expected_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
    }
    kwargs.update(overrides)
    return _load_attested_artifact(**kwargs)


def test_the_restricted_loader_admits_a_bundle_with_no_hmac_key(
    synthetic_bundle, keys, tmp_path
):
    """End to end: attestation + public key + captured bytes -> a working predictor.

    The worker is passed no signing key at all, in any parameter. If any part of the
    chain still needed it, this fails.
    """
    from ai.inference import ResearchCadPredictor

    admitted = _drive(synthetic_bundle, keys["private"], keys["public"], tmp_path)
    assert isinstance(admitted.predictor, ResearchCadPredictor)
    assert admitted.authenticated_governance["clinical_use_authorized"] is False
    assert admitted.authenticated_governance["approved_for_serving"] is False
    assert admitted.authenticated_governance["serving_eligibility"] == "RESEARCH_ONLY"
    assert admitted.admission.deployment_id == DEPLOYMENT
    assert admitted.admission.reviewed_execution_commit_sha == COMMIT
    assert set(admitted.captured) == {"manifest.json"} | set(admitted.sibling_sha256s)


def test_the_restricted_predictor_actually_predicts(synthetic_bundle, keys, tmp_path):
    """A predictor that loads is not the claim; a predictor that scores is."""
    from diagnostic_fixtures import make_synthetic_record

    admitted = _drive(synthetic_bundle, keys["private"], keys["public"], tmp_path)
    result = admitted.predictor.predict_research_only(make_synthetic_record())
    probability = float(result.calibrated_research_score)
    assert 0.0 <= probability <= 1.0
    # The prediction carries a faithful explanation and the artifact digests it was
    # computed from — the same contract the owner-side path produces.
    assert result.explanation is not None
    assert result.verified_artifact_hashes
    # Governance travels with the result: research-only, never a clinical claim.
    assert result.serving_eligibility == "RESEARCH_ONLY"
    assert result.clinical_use_authorized is False
    assert result.clinically_reliable_individual_cad_risk is False


def test_the_production_pins_refuse_a_synthetic_identity(
    synthetic_bundle, keys, tmp_path
):
    """The wrapper supplies the real pins; a fixture that is not the artifact refuses."""
    artifacts = restricted.read_and_capture_bundle(synthetic_bundle.bundle_dir)
    signed = attest.sign_document(
        _attested_document_for(synthetic_bundle, artifacts), private_pem=keys["private"]
    )
    paths = _write_attestation_material(tmp_path, signed, keys["public"])
    with pytest.raises(restricted.RestrictedAdmissionRefused) as refused:
        restricted.admit_from_attestation(
            attestation_path=paths["attestation"],
            trust_anchor_path=paths["anchor"],
            bundle_dir=synthetic_bundle.bundle_dir,
            trusted_local_root=synthetic_bundle.trusted_root,
            activation=_Gate(),
            deployment_id=DEPLOYMENT,
            expected_producer_key_id=PRODUCER_KEY_ID,
            expected_deployment_key_id=paths["key_id"],
            custodian_sid="S-1-5-21-0-0-0-1001",
        )
    # The pinned manifest digest is not this fixture's, and that is checked before the
    # identity projection: the attestation claims the approved manifest, the bytes are
    # not it.
    assert refused.value.code == "captured_manifest_mismatch"


def test_a_tampered_model_byte_is_refused_before_deserialization(
    synthetic_bundle, keys, tmp_path
):
    """Modified bytes, with a perfectly valid attestation for the original bytes."""
    artifacts = restricted.read_and_capture_bundle(synthetic_bundle.bundle_dir)
    tampered = dict(artifacts)
    tampered["model.joblib"] = tampered["model.joblib"] + b"\x00"
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _drive(
            synthetic_bundle,
            keys["private"],
            keys["public"],
            tmp_path,
            artifacts=tampered,
        )
    assert refused.value.code == "attested_byte_digest_mismatch:model.joblib"


def test_a_tampered_calibration_file_is_refused(synthetic_bundle, keys, tmp_path):
    """The digest check covers every sibling, not just the model."""
    artifacts = restricted.read_and_capture_bundle(synthetic_bundle.bundle_dir)
    tampered = dict(artifacts)
    tampered["calibration.json"] = b'{"tampered": true}'
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _drive(
            synthetic_bundle,
            keys["private"],
            keys["public"],
            tmp_path,
            artifacts=tampered,
        )
    assert refused.value.code == "attested_byte_digest_mismatch:calibration.json"


def test_a_valid_attestation_from_another_deployment_is_refused(
    synthetic_bundle, keys, tmp_path
):
    """Replay: everything is genuine, but it was issued for another deployment."""
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _drive(
            synthetic_bundle,
            keys["private"],
            keys["public"],
            tmp_path,
            deployment_id="99999999-9999-4999-8999-999999999999",
        )
    assert refused.value.code == "attestation_deployment_mismatch"


def test_an_attestation_signed_by_another_key_is_refused(
    synthetic_bundle, keys, tmp_path
):
    """The anchor is the real one; the document is signed by a key it does not name."""
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _drive(synthetic_bundle, keys["other_private"], keys["public"], tmp_path)
    assert refused.value.code == "trust_anchor_key_mismatch"


def test_a_substituted_producer_key_refuses(synthetic_bundle, keys, tmp_path):
    """The HMAC authority is named in the attestation and pinned by the caller."""
    with pytest.raises(restricted.RestrictedAdmissionRefused) as refused:
        _drive(
            synthetic_bundle,
            keys["private"],
            keys["public"],
            tmp_path,
            expected_producer_key_id="fedcba9876543210",
        )
    assert refused.value.code == "attested_producer_key_not_the_pinned_authority"


def test_a_wholly_replaced_anchor_is_refused_by_the_callers_pin(
    synthetic_bundle, keys, tmp_path
):
    """The one case only the caller's independent pin can catch.

    The attacker owns a keypair, signs a document with it, **and** replaces the anchor
    file with their own public key. Every internal consistency check on the pair passes:
    the document names the key the anchor carries and the signature verifies against
    it. Nothing inside a replaced anchor can tell that it was replaced.

    What refuses is the caller's pinned key id, which lives outside both files. That is
    why a trust anchor must never carry its own authority.
    """
    from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT
    from term1_ai_worker.d4r1_restricted_admission import _load_attested_artifact

    # The attacker's coherent, self-signed pair.
    attacker_private, attacker_public = keys["other_private"], keys["other_public"]
    artifacts = restricted.read_and_capture_bundle(synthetic_bundle.bundle_dir)
    identity = {
        key: APPROVED_EDUCATIONAL_ARTIFACT[key] for key in attest.ARTIFACT_IDENTITY_KEYS
    }
    identity["manifest_sha256"] = hashlib.sha256(artifacts["manifest.json"]).hexdigest()
    document = _unsigned_document(artifacts=artifacts)
    document["artifact_identity"] = identity
    forged = attest.sign_document(document, private_pem=attacker_private)

    attestation_path = tmp_path / "forged_attestation.json"
    attestation_path.write_text(json.dumps(forged), encoding="utf-8")
    forged_anchor = attest.build_trust_anchor(
        public_key_pem=attacker_public, pinned_by="c" * 64
    )
    anchor_path = tmp_path / "forged_anchor.json"
    anchor_path.write_text(json.dumps(forged_anchor), encoding="utf-8")

    # Internal consistency holds: the forged pair verifies against the forged anchor,
    # naming its own key id.
    assert attest.verify_attestation(
        forged,
        trust_anchor=attest.TrustAnchor(
            public_key_pem=attacker_public,
            key_id=forged_anchor["public_key_id"],
            pinned_by="c" * 64,
        ),
        expected_key_id=forged_anchor["public_key_id"],
    )

    # Through the loader, the caller pins the REAL key (the one the reviewed governance
    # document records, held outside these files). The forged pair refuses.
    with pytest.raises(DeploymentAttestationRefused) as refused:
        _load_attested_artifact(
            attestation_path=attestation_path,
            trust_anchor_path=anchor_path,
            bundle_dir=synthetic_bundle.bundle_dir,
            trusted_local_root=synthetic_bundle.trusted_root,
            activation=_Gate(),
            deployment_id=DEPLOYMENT,
            expected_producer_key_id=PRODUCER_KEY_ID,
            expected_deployment_key_id=attest._public_key_id(keys["public"]),
            expected_identity=identity,
            expected_manifest_sha256=identity["manifest_sha256"],
            expected_scope_id="CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        )
    assert refused.value.code == "trust_anchor_pin_mismatch"


def test_an_inactive_gate_refuses(synthetic_bundle, keys, tmp_path):
    class Inactive:
        reviewed_commit_sha = COMMIT
        reviewed_tree_sha = TREE
        is_revision_bound = True

        def assert_active(self):
            raise RuntimeError("activation disabled")

    with pytest.raises(RuntimeError, match="activation disabled"):
        _drive(
            synthetic_bundle,
            keys["private"],
            keys["public"],
            tmp_path,
            activation=Inactive(),
        )


def test_the_historical_path_still_requires_the_key(synthetic_bundle):
    """Preservation: the accepted admission path is untouched and still needs it."""
    import inspect

    from term1_ai_worker.d4r1_educational_admission import admit_educational_artifact

    signature = inspect.signature(admit_educational_artifact)
    assert "signing_key" in signature.parameters, (
        "the historical admission path must still take the original key"
    )
    source = inspect.getsource(admit_educational_artifact)
    assert "verify_trusted_local_bundle" in source


def test_the_staging_layout_does_not_need_a_copy_of_the_key(tmp_path):
    """A granted deployment key must be a separate file, never the HMAC key."""
    assert attest.PRIVATE_KEY_FILENAME != "local_bundle_hmac_v1.key"
    assert attest.PUBLIC_KEY_FILENAME.endswith(".pub.pem")
    assert attest.TRUST_ANCHOR_FILENAME == "deployment_attestation_trust_anchor.json"
