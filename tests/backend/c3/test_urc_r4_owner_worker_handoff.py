"""R4-F01: the complete owner->worker handoff, end to end, on one artifact.

This is the test that matters. It runs BOTH paths over the same bytes and asserts they
produce the same authenticated identity, the same governance declaration and a working
predictor — one path holding the original HMAC key, the other holding nothing but a
public key.

The artifact is the R3/R4 "fabricated real-shaped" fixture: a genuine model fit whose
provenance *declaration* is fabricated (a synthetic model re-signed with real-shaped
authorization metadata). It is suitable for exercising the loader and the handoff. It is
NOT the Cleveland artifact, and nothing here claims genuine Cleveland execution.

Database, activation, gate, schema, digests and loader are all real.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "tests" / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests" / "experiments"))

from term1_ai_worker import d4r1_deployment_attestation as attest
from term1_ai_worker import d4r1_educational_admission as admission_module
from term1_ai_worker import d4r1_educational_worker as worker_module
from term1_ai_worker.d4r1_restricted_admission import (
    read_and_capture_bundle,
)

COMMIT = "a" * 40
TREE = "b" * 40

#: The owner account's SID as this test states it. On POSIX the restricted-stage custody
#: policy degrades to an explicit "not group- or world-writable" check, so this value is
#: recorded rather than evaluated; its use on Windows is covered by the custody suite.
CUSTODIAN_SID = "S-1-5-21-0-0-0-1001"


@pytest.fixture(scope="module")
def artifact(tmp_path_factory):
    from tests.experiments.d4r1_fabricated_real_artifact import (
        build_fabricated_real_artifact,
    )

    return build_fabricated_real_artifact(tmp_path_factory.mktemp("r4-handoff"))


@pytest.fixture
def pinned(artifact):
    """Point both pin statements at the fixture, restoring them afterwards.

    The same helper the D4-R1 workflow suite uses, imported rather than copied so the
    two suites cannot drift. Both statements are patched because
    ``_assert_pins_agree()`` cross-checks them.
    """
    from tests.experiments.test_term1_d4r1_application_workflow import (
        _install_fixture_pins,
    )

    with _install_fixture_pins(artifact):
        yield artifact


@pytest.fixture
def activated(monkeypatch):
    """A disposable migrated DB with the A3 candidate applied and genuinely ACTIVE."""
    import importlib.util
    import tempfile

    from alembic import command
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    from backend.app.storage.database import Database
    from backend.app.term1.tx import write_transaction
    from term1_ai_worker import d4r1_educational_activation as act
    from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION
    from tests.experiments.test_term1_d4r1_application_workflow import (
        CANDIDATE_DELTA,
        FABRICATED_DEPLOYMENT_ID,
    )

    # The activation decision is minted from a clean, reviewed revision. This checkout is
    # dirty while R4 is being implemented, and the refusal is CORRECT, so the git poller
    # is stubbed exactly as the R3 workflow stubs it.
    monkeypatch.setattr(
        act,
        "_git",
        lambda _root, *args: {
            ("status", "--porcelain"): "",
            ("rev-parse", "HEAD"): COMMIT,
            ("rev-parse", "HEAD^{tree}"): TREE,
        }[tuple(args)],
    )

    url = f"sqlite:///{(Path(tempfile.mkdtemp()) / 'handoff.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    spec = importlib.util.spec_from_file_location("d4r1_a3_candidate", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            module.op = Operations(MigrationContext.configure(connection))
            module.upgrade()
    finally:
        engine.dispose()

    database = Database(url)
    try:
        decision = act.plan_activation(
            repo_root=ROOT, deployment_id=FABRICATED_DEPLOYMENT_ID
        )
        with write_transaction(database) as session:
            act.apply_activation(
                session,
                decision=decision,
                operator_confirmation=ACTIVATION_CONFIRMATION,
            )
    except BaseException:
        database.dispose()
        raise
    yield database
    database.dispose()


def _admission_path(tmp_path, artifact) -> Path:
    """Write a genuine, HMAC-signed admission for this revision and deployment."""
    import tempfile

    from ai.packaging import write_new_private_file
    from term1_ai_worker.d4r1_educational_admission import build_admission_document
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    path = Path(tempfile.mkdtemp()) / "handoff_admission.json"
    write_new_private_file(path, (json.dumps(document) + "\n").encode("utf-8"))
    return path


def _gate(database):
    from term1_ai_worker.d4r1_educational_activation import ActivationGate
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    return ActivationGate(
        database=database,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        reviewed_commit_sha=COMMIT,
        reviewed_tree_sha=TREE,
    )


def test_the_owner_path_and_the_restricted_path_agree(
    tmp_path, pinned, activated, monkeypatch
):
    """One artifact, two authentication paths, one answer.

    The owner path holds the HMAC key. The restricted path holds a public key and an
    attestation. Both must produce the same identity, the same governance and a working
    predictor -- otherwise the substitution Central authorized has changed something it
    was not allowed to change.
    """
    from term1_ai_worker import d4r1_custodian_attestation as custodian
    from term1_ai_worker.d4r1_educational_admission import load_admission
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)

    # ---- OWNER: the existing admission, then the signed attestation ----
    admission_document = load_admission(
        admission_path,
        signing_key=artifact.signing_key,
        expected_commit_sha=COMMIT,
        expected_tree_sha=TREE,
    )
    assert admission_document.deployment_id == FABRICATED_DEPLOYMENT_ID

    deployment_private, deployment_public = attest.generate_deployment_keypair()
    gate = _gate(activated)
    signed, captured = custodian.issue_attestation(
        admission_path=admission_path,
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        activation=gate,
        reviewed_commit_sha=COMMIT,
        reviewed_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
        deployment_private_pem=deployment_private,
    )
    assert set(captured) == set(signed["artifact_file_sha256"])

    # The owner's own authenticated artifact, for comparison.
    from term1_ai_worker.d4r1_educational_admission import admit_educational_artifact

    owner_admitted = admit_educational_artifact(
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        admission=admission_document,
        activation=gate,
    )

    # ---- STAGE: the attested bytes, read-only ----
    from ai.filesystem_security import ensure_private_directory, protect_private_file

    staging = ensure_private_directory(tmp_path / "staging")
    staged_bundle = ensure_private_directory(staging / artifact.bundle_dir.name)
    for name, data in captured.items():
        target = staged_bundle / name
        target.write_bytes(data)
        protect_private_file(target)
    # The acceptance marker is not part of the attested inventory but the loader requires
    # it, exactly as the owner path does.
    marker = artifact.bundle_dir / "POST_RUN_ACCEPTANCE.json"
    shutil.copyfile(marker, staged_bundle / marker.name)
    protect_private_file(staged_bundle / marker.name)

    attestation_path = tmp_path / "attestation.json"
    attestation_path.write_text(json.dumps(signed), encoding="utf-8")
    anchor = attest.build_trust_anchor(
        public_key_pem=deployment_public, pinned_by="c" * 64
    )
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_text(json.dumps(anchor), encoding="utf-8")

    # ---- WORKER: no signing key, no admission document, no bundle path ----
    monkeypatch.setattr(
        worker_module, "resolve_running_revision", lambda _root: (COMMIT, TREE)
    )
    context = worker_module.restricted_admitted_context(
        database=activated,
        clock=lambda: 1000.0,
        attestation_path=attestation_path,
        trust_anchor_path=anchor_path,
        staging_root=staging,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        expected_deployment_key_id=anchor["public_key_id"],
        expected_producer_key_id=signed["producer_key_id"],
        custodian_sid=CUSTODIAN_SID,
        repo_root=tmp_path,
    )
    restricted_admitted = context["admitted"]

    # ---- the comparison ----
    assert context["authentication_path"] == "deployment_attestation"
    assert dict(restricted_admitted.authenticated_identity) == dict(
        owner_admitted.authenticated_identity
    )
    assert dict(restricted_admitted.authenticated_governance) == dict(
        owner_admitted.authenticated_governance
    )
    assert restricted_admitted.sibling_sha256s == owner_admitted.sibling_sha256s

    from diagnostic_fixtures import make_synthetic_record

    owner_result = owner_admitted.predictor.predict_research_only(
        make_synthetic_record()
    )
    restricted_result = restricted_admitted.predictor.predict_research_only(
        make_synthetic_record()
    )
    # The same bytes deserialize to the same model, so the same input scores the same.
    assert (
        owner_result.calibrated_research_score
        == restricted_result.calibrated_research_score
    )
    assert restricted_result.serving_eligibility == "RESEARCH_ONLY"
    assert restricted_result.clinical_use_authorized is False


def test_the_attestation_records_the_producer_key_fingerprint_not_the_key(
    tmp_path, pinned, activated
):
    """The document names which HMAC authority it rests on; it reveals nothing."""
    from term1_ai_worker import d4r1_custodian_attestation as custodian

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, _public = attest.generate_deployment_keypair()
    signed, _captured = custodian.issue_attestation(
        admission_path=admission_path,
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        activation=_gate(activated),
        reviewed_commit_sha=COMMIT,
        reviewed_tree_sha=TREE,
        deployment_id="f1c7a0de-0000-4000-8000-00000000d4e1",
        operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
        deployment_private_pem=deployment_private,
    )
    serialised = json.dumps(signed)
    # The key itself must not appear, in hex or base64, in the document.
    assert artifact.signing_key.hex() not in serialised
    import base64

    assert base64.b64encode(artifact.signing_key).decode() not in serialised
    # And the fingerprint it does carry is short and one-way.
    import hashlib

    assert (
        signed["producer_key_id"]
        == hashlib.sha256(artifact.signing_key).hexdigest()[:16]
    )


def test_the_attestation_captures_the_exact_bytes_the_owner_verified(
    tmp_path, pinned, activated
):
    """``stage`` copies these buffers, so they must be the authenticated ones."""
    from term1_ai_worker import d4r1_custodian_attestation as custodian

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, _public = attest.generate_deployment_keypair()
    _signed, captured = custodian.issue_attestation(
        admission_path=admission_path,
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        activation=_gate(activated),
        reviewed_commit_sha=COMMIT,
        reviewed_tree_sha=TREE,
        deployment_id="f1c7a0de-0000-4000-8000-00000000d4e1",
        operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
        deployment_private_pem=deployment_private,
    )
    on_disk = read_and_capture_bundle(artifact.bundle_dir)
    assert captured == on_disk


def test_the_custodian_refuses_without_the_attestation_phrase(
    tmp_path, pinned, activated
):
    """A different phrase is not an attestation authorization."""
    from term1_ai_worker import d4r1_custodian_attestation as custodian

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, _public = attest.generate_deployment_keypair()
    with pytest.raises(Exception) as refused:
        custodian.issue_attestation(
            admission_path=admission_path,
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            activation=_gate(activated),
            reviewed_commit_sha=COMMIT,
            reviewed_tree_sha=TREE,
            deployment_id="f1c7a0de-0000-4000-8000-00000000d4e1",
            operator_confirmation=admission_module.ADMISSION_CONFIRMATION,
            deployment_private_pem=deployment_private,
        )
    assert refused.value.code == "attestation_confirmation_required"


def test_the_custodian_refuses_a_revision_the_admission_does_not_name(
    tmp_path, pinned, activated
):
    """The attestation cannot describe a revision the signed admission does not cover."""
    from term1_ai_worker import d4r1_custodian_attestation as custodian

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, _public = attest.generate_deployment_keypair()
    with pytest.raises(Exception) as refused:
        custodian.issue_attestation(
            admission_path=admission_path,
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            activation=_gate(activated),
            reviewed_commit_sha="1" * 40,
            reviewed_tree_sha=TREE,
            deployment_id="f1c7a0de-0000-4000-8000-00000000d4e1",
            operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
            deployment_private_pem=deployment_private,
        )
    # The admission's own HMAC check runs first and reports the mismatch.
    assert "commit" in str(getattr(refused.value, "code", refused.value))


def test_a_substituted_identity_field_is_refused_even_with_the_right_manifest(
    tmp_path, pinned, activated, monkeypatch
):
    """The dual of the mutation that skips the identity pin loop.

    Every other field in the attestation is genuine and the manifest digest is correct.
    Only ``dataset_id`` is wrong. The manifest check cannot catch this — it compares the
    manifest *digest* — so this test is the only thing that exercises the per-field pin
    comparison for fields other than the digest.
    """
    from term1_ai_worker import d4r1_custodian_attestation as custodian
    from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT
    from term1_ai_worker.d4r1_restricted_admission import (
        RestrictedAdmissionRefused,
        admit_from_attestation,
    )
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, deployment_public = attest.generate_deployment_keypair()
    signed, _captured = custodian.issue_attestation(
        admission_path=admission_path,
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        activation=_gate(activated),
        reviewed_commit_sha=COMMIT,
        reviewed_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
        deployment_private_pem=deployment_private,
    )
    # Re-sign with one identity field changed. This is a coherently signed document:
    # the signature is valid, the manifest digest matches the bytes. Only the pin fails.
    tampered = json.loads(json.dumps(signed))
    for field in ("signature_scheme", "signer_key_id", "signature_hex"):
        del tampered[field]
    assert (
        tampered["artifact_identity"]["dataset_id"]
        == (APPROVED_EDUCATIONAL_ARTIFACT["dataset_id"])
    )
    tampered["artifact_identity"]["dataset_id"] = "DA-NOT-THE-APPROVED-ONE"
    resigned = attest.sign_document(tampered, private_pem=deployment_private)

    attestation_path = tmp_path / "tampered_identity.json"
    attestation_path.write_text(json.dumps(resigned), encoding="utf-8")
    anchor = attest.build_trust_anchor(
        public_key_pem=deployment_public, pinned_by="c" * 64
    )
    anchor_path = tmp_path / "anchor_tampered.json"
    anchor_path.write_text(json.dumps(anchor), encoding="utf-8")

    with pytest.raises(RestrictedAdmissionRefused) as refused:
        admit_from_attestation(
            attestation_path=attestation_path,
            trust_anchor_path=anchor_path,
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            activation=_gate(activated),
            deployment_id=FABRICATED_DEPLOYMENT_ID,
            expected_producer_key_id=signed["producer_key_id"],
            expected_deployment_key_id=anchor["public_key_id"],
            custodian_sid=CUSTODIAN_SID,
        )
    assert refused.value.code == "attested_identity_pin_mismatch:dataset_id"


def test_the_custodian_propagates_a_scope_refusal(
    tmp_path, pinned, activated, monkeypatch
):
    """The dual of the mutation that removes ``verify_accepted_bundle_identity``.

    The fixture genuinely satisfies the D-047 scope, so deleting that call changes
    nothing observable on it. This test makes the call's presence load-bearing by
    replacing the accepted verifier with one that refuses: if the custodian stops calling
    it, an attestation would be issued for an out-of-scope artifact and nothing here
    would notice.
    """
    import ai.diagnostic_inference
    from term1_ai_worker import d4r1_custodian_attestation as custodian

    class _ScopeRefused(Exception):
        code = "accepted_bundle_identity_refused"

    def _refuse(*_args, **_kwargs):
        raise _ScopeRefused("the scope does not authorize this operation")

    monkeypatch.setattr(
        ai.diagnostic_inference, "verify_accepted_bundle_identity", _refuse
    )

    artifact = pinned
    admission_path = _admission_path(tmp_path, artifact)
    deployment_private, _public = attest.generate_deployment_keypair()
    with pytest.raises(_ScopeRefused):
        custodian.issue_attestation(
            admission_path=admission_path,
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            activation=_gate(activated),
            reviewed_commit_sha=COMMIT,
            reviewed_tree_sha=TREE,
            deployment_id="f1c7a0de-0000-4000-8000-00000000d4e1",
            operator_confirmation=custodian.ATTESTATION_CONFIRMATION,
            deployment_private_pem=deployment_private,
        )
