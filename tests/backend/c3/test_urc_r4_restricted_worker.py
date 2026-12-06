"""R4-F01: the restricted worker entry point is a real sibling, not a flag.

The distinction these tests protect is the whole of R4-F01's claim: the owner path and
the restricted path are two functions with two different requirements, and neither can be
talked into the other's mode by an argument. There is no ``restricted=True`` anywhere,
because a boolean is exactly the caller-supplied assertion the mandate forbids.

The end-to-end case runs against the real ``ActivationGate`` and a real in-memory
educational database built by the existing R3 fixtures, and a synthetic D-047-profile
bundle. The artifact is synthetic; the gate, the schema, the digests and the loader are
not.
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
from term1_ai_worker import d4r1_educational_worker as worker

COMMIT = "a" * 40
TREE = "b" * 40


def _code(path: Path) -> str:
    from tests.backend.c3._code_only import code_only

    return code_only(path)


@pytest.fixture
def resolved(monkeypatch):
    """Pin the running revision so these unit tests exercise the step they name.

    ``resolve_running_revision`` genuinely refuses a dirty checkout, and it runs FIRST —
    before the anchor, before anything. A test about the anchor's pin must not depend on
    this checkout's cleanliness, so the resolver is stubbed to a fixed revision. The
    ordering itself is asserted separately in
    ``test_the_revision_is_resolved_before_any_attestation_is_read``.
    """
    monkeypatch.setattr(
        worker, "resolve_running_revision", lambda _root: (COMMIT, TREE)
    )
    return (COMMIT, TREE)


# --------------------------------------------------------------------------- #
# Structural: the two contexts cannot be confused for one another
# --------------------------------------------------------------------------- #


def test_the_restricted_context_takes_no_signing_key():
    import inspect

    parameters = inspect.signature(worker.restricted_admitted_context).parameters
    assert "signing_key" not in parameters
    assert "hmac_key_path" not in parameters
    # And the owner context still does require it.
    owner = inspect.signature(worker.admitted_context).parameters
    assert "signing_key" in owner


def test_the_restricted_context_takes_no_identity_or_digest_or_assertion():
    """The R4 rule, enforced at the signature: no substitutable authority.

    ``expected_identity`` is the one exception and it is not an authority: it is carried
    through to the executor as a *comparison target*, exactly as the owner path does, and
    the loader never reads identity from it.
    """
    import inspect

    parameters = set(inspect.signature(worker.restricted_admitted_context).parameters)
    for forbidden in (
        "verified",
        "verified_bundle",
        "manifest_sha256",
        "artifact_identity",
        "authenticated",
        "already_verified",
        "trusted",
        "is_verified",
    ):
        assert forbidden not in parameters, forbidden


def test_the_restricted_context_never_mentions_the_hmac_key_in_code():
    source = _code(ROOT / "term1_ai_worker" / "d4r1_educational_worker.py")
    restricted_part = source.split("restricted_admitted_context", 1)[1]
    restricted_part = restricted_part.split("def _repository_root", 1)[0]
    for forbidden in ("signing_key", "verify_trusted_local_bundle", "hmac"):
        assert forbidden not in restricted_part, forbidden


def test_the_two_paths_are_selected_by_function_not_by_argument():
    """No boolean selects the authentication mode; the caller names the function."""
    raw = (ROOT / "term1_ai_worker" / "d4r1_educational_worker.py").read_text(
        encoding="utf-8"
    )
    assert "restricted=True" not in raw
    assert "if restricted:" not in raw
    assert '"authentication_path"' in raw


# --------------------------------------------------------------------------- #
# Behaviour: the anchor pin is checked before anything else
# --------------------------------------------------------------------------- #


def test_a_mismatched_anchor_pin_refuses_before_touching_the_artifact(
    tmp_path, resolved
):
    _private_pem, public_pem = attest.generate_deployment_keypair()
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_text(
        json.dumps(
            attest.build_trust_anchor(public_key_pem=public_pem, pinned_by="c" * 64)
        )
    )
    with pytest.raises(Exception) as refused:
        worker.restricted_admitted_context(
            database=object(),
            clock=object(),
            attestation_path=tmp_path / "does-not-exist.json",
            trust_anchor_path=anchor_path,
            staging_root=tmp_path / "staging",
            deployment_id="3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
            expected_deployment_key_id="0" * 16,
            expected_producer_key_id="0123456789abcdef",
            custodian_sid="S-1-5-21-0-0-0-1001",
        )
    assert getattr(refused.value, "code", "") == "trust_anchor_pin_mismatch"


def test_a_missing_anchor_refuses(tmp_path, resolved):
    with pytest.raises(attest.DeploymentAttestationRefused) as refused:
        worker.restricted_admitted_context(
            database=object(),
            clock=object(),
            attestation_path=tmp_path / "attestation.json",
            trust_anchor_path=tmp_path / "missing-anchor.json",
            staging_root=tmp_path / "staging",
            deployment_id="3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
            expected_deployment_key_id="0" * 16,
            expected_producer_key_id="0123456789abcdef",
            custodian_sid="S-1-5-21-0-0-0-1001",
        )
    assert refused.value.code == "trust_anchor_unreadable"


def test_an_attested_bundle_name_cannot_escape_the_staging_root(tmp_path, resolved):
    """A name in the attestation is used to build a path, so it is validated."""
    private_pem, public_pem = attest.generate_deployment_keypair()
    anchor = attest.build_trust_anchor(public_key_pem=public_pem, pinned_by="c" * 64)
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_text(json.dumps(anchor))

    document = {
        "schema_version": attest.ATTESTATION_SCHEMA_VERSION,
        "attestation_kind": "deployment_attestation",
        "operator_confirmation": "test",
        "reviewed_commit_sha": COMMIT,
        "reviewed_tree_sha": TREE,
        "deployment_id": "3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
        "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "activation_grant_id": "g",
        "activation_epoch": 1,
        "publication_grant_sha256": "d" * 64,
        "artifact_identity": {
            **{key: "x" for key in attest.ARTIFACT_IDENTITY_KEYS},
            "bundle_dir_name": "../../etc",
        },
        "artifact_file_sha256": {"manifest.json": "e" * 64},
        "admission_document_sha256": "e" * 64,
        "producer_key_id": "0123456789abcdef",
        "attested_at_iso8601": "2026-12-01T00:00:00Z",
    }
    attestation_path = tmp_path / "attestation.json"
    attestation_path.write_text(
        json.dumps(attest.sign_document(document, private_pem=private_pem))
    )

    with pytest.raises(Exception) as refused:
        worker.restricted_admitted_context(
            database=object(),
            clock=object(),
            attestation_path=attestation_path,
            trust_anchor_path=anchor_path,
            staging_root=tmp_path / "staging",
            deployment_id="3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
            expected_deployment_key_id=anchor["public_key_id"],
            expected_producer_key_id="0123456789abcdef",
            custodian_sid="S-1-5-21-0-0-0-1001",
        )
    assert getattr(refused.value, "code", "") == "attested_bundle_name_invalid"


# --------------------------------------------------------------------------- #
# The revision binding is shared with the owner path, not re-implemented
# --------------------------------------------------------------------------- #


def test_the_revision_is_resolved_before_any_attestation_is_read():
    """A dirty checkout refuses before the anchor or the attestation is touched.

    This is the ordering the owner path has, and the restricted path must keep it: no
    cryptographic work should happen for a revision that is not the reviewed one.
    """
    import inspect

    source = inspect.getsource(worker.restricted_admitted_context)
    # Anchor on the CALL SITES, not on the import block: the imports at the top of the
    # function say nothing about the order the calls are made in, and a naive index()
    # comparison silently passes or fails for the wrong reason.
    resolution = source.index(
        "running_commit, running_tree = resolve_running_revision("
    )
    anchor_read = source.index("anchor = load_trust_anchor(")
    loading = source.index("admitted = admit_from_attestation(")
    assert resolution < anchor_read < loading


def test_the_restricted_path_resolves_the_revision_with_the_shared_resolver():
    source = _code(ROOT / "term1_ai_worker" / "d4r1_educational_worker.py")
    restricted_part = source.split("restricted_admitted_context", 1)[1]
    restricted_part = restricted_part.split("def _repository_root", 1)[0]
    assert "resolve_running_revision" in restricted_part
    assert "ActivationGate" in restricted_part
    assert "assert_active" in restricted_part


def test_a_dirty_checkout_refuses_on_the_restricted_path_too(tmp_path, monkeypatch):
    """The cleanliness rule is the shared resolver's, so it applies to both paths."""

    def _dirty(_root):
        raise RuntimeError("working_tree_not_clean")

    monkeypatch.setattr(worker, "resolve_running_revision", _dirty)
    with pytest.raises(RuntimeError, match="working_tree_not_clean"):
        worker.restricted_admitted_context(
            database=object(),
            clock=object(),
            attestation_path=tmp_path / "attestation.json",
            trust_anchor_path=tmp_path / "anchor.json",
            staging_root=tmp_path / "staging",
            deployment_id="3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
            expected_deployment_key_id="0" * 16,
            expected_producer_key_id="0123456789abcdef",
            custodian_sid="S-1-5-21-0-0-0-1001",
            repo_root=tmp_path,
        )


# --------------------------------------------------------------------------- #
# The return shape the executor consumes
# --------------------------------------------------------------------------- #


def test_the_restricted_context_returns_the_same_keys_as_the_owner_context():
    """Downstream code reads these keys; a divergence would be a silent break."""
    import inspect

    owner_source = inspect.getsource(worker.admitted_context)
    restricted_source = inspect.getsource(worker.restricted_admitted_context)
    for key in (
        '"database"',
        '"clock"',
        '"admitted"',
        '"activation"',
        '"expected_identity"',
        '"running_revision"',
        '"commit_sha"',
        '"tree_sha"',
        '"deployment_id"',
        '"grant_id"',
    ):
        assert key in owner_source, key
        assert key in restricted_source, key


def test_the_restricted_context_marks_which_authentication_path_was_used():
    """Evidence must be able to say how the artifact was authenticated."""
    import inspect

    source = inspect.getsource(worker.restricted_admitted_context)
    assert '"deployment_attestation"' in source
    owner_source = inspect.getsource(worker.admitted_context)
    assert '"authentication_path"' not in owner_source


# --------------------------------------------------------------------------- #
# End to end: the whole restricted chain, on a real DB and a real gate
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def fabricated(tmp_path_factory):
    """A real-shaped artifact: a genuine fit, with fabricated provenance slots.

    This is the fixture the R3/R4 workflow tests use. The model, panel, calibration and
    SHAP background are a genuine fit; only the provenance declaration is fabricated. It
    is therefore suitable for exercising the *loader* end to end without claiming
    anything about the real Cleveland artifact.
    """
    from tests.experiments.d4r1_fabricated_real_artifact import (
        build_fabricated_real_artifact,
    )

    return build_fabricated_real_artifact(tmp_path_factory.mktemp("r4-restricted"))


@pytest.fixture
def pinned_to_fabricated(fabricated):
    """Point the production pins at the fixture for the duration of one test.

    Test-only substitution, restored unconditionally. The restricted loader reads the
    same ``APPROVED_EDUCATIONAL_ARTIFACT`` the owner path reads, which is how the pins
    stay in one place; this fixture moves that one place.
    """
    from types import MappingProxyType

    from term1_ai_worker import d4r1_educational_admission as admission

    saved = (
        admission.APPROVED_EDUCATIONAL_ARTIFACT,
        admission._expected_manifest_sha256,
    )
    pinned = {
        key: fabricated.identity[key] for key in saved[0] if key in fabricated.identity
    }
    admission.APPROVED_EDUCATIONAL_ARTIFACT = MappingProxyType(pinned)
    admission._expected_manifest_sha256 = lambda: fabricated.identity["manifest_sha256"]
    try:
        yield pinned
    finally:
        admission.APPROVED_EDUCATIONAL_ARTIFACT, admission._expected_manifest_sha256 = (
            saved
        )


def _staged_attestation(
    tmp_path,
    fabricated,
    *,
    anchor_pin="c" * 64,
    commit=COMMIT,
    tree=TREE,
    deployment_id="3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601",
):
    """Sign an attestation over the fixture's exact bytes, as the custodian would."""
    from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT
    from term1_ai_worker.d4r1_restricted_admission import read_and_capture_bundle

    captured = read_and_capture_bundle(fabricated.bundle_dir)
    private_pem, public_pem = attest.generate_deployment_keypair()
    document = {
        "schema_version": attest.ATTESTATION_SCHEMA_VERSION,
        "attestation_kind": "deployment_attestation",
        "operator_confirmation": "test",
        "reviewed_commit_sha": commit,
        "reviewed_tree_sha": tree,
        "deployment_id": deployment_id,
        "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "activation_grant_id": "grant-1",
        "activation_epoch": 1,
        "publication_grant_sha256": "d" * 64,
        "artifact_identity": {
            key: APPROVED_EDUCATIONAL_ARTIFACT[key]
            for key in attest.ARTIFACT_IDENTITY_KEYS
        },
        "artifact_file_sha256": {
            name: hashlib.sha256(data).hexdigest() for name, data in captured.items()
        },
        "admission_document_sha256": "e" * 64,
        "producer_key_id": "0123456789abcdef",
        "attested_at_iso8601": "2026-12-01T00:00:00Z",
    }
    attestation_path = tmp_path / "attestation.json"
    attestation_path.write_text(
        json.dumps(attest.sign_document(document, private_pem=private_pem))
    )
    anchor = attest.build_trust_anchor(public_key_pem=public_pem, pinned_by=anchor_pin)
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_text(json.dumps(anchor))
    return {
        "attestation": attestation_path,
        "anchor": anchor_path,
        "key_id": anchor["public_key_id"],
    }


@pytest.fixture
def activated(monkeypatch):
    """A disposable migrated DB with the prepared delta applied and genuinely ACTIVE.

    This reuses the exact activation path the R3 workflow uses: the A3 candidate is
    applied, then ``plan_activation`` + ``apply_activation`` write the durable grant with
    the reviewed activation phrase. The gate is real, the schema is real; only the
    artifact is a fixture.
    """
    import importlib.util
    import tempfile

    from alembic import command
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    from backend.app.storage.database import Database
    from term1_ai_worker import d4r1_educational_activation as act
    from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION
    from tests.experiments.test_term1_d4r1_application_workflow import (
        CANDIDATE_DELTA,
        FABRICATED_DEPLOYMENT_ID,
    )

    # The activation decision is minted from a clean, reviewed revision. This checkout is
    # dirty while R4 is being implemented, and the refusal is CORRECT, so the git poller
    # is stubbed exactly as the R3 workflow stubs it -- not bypassed.
    commit, tree = COMMIT, TREE
    monkeypatch.setattr(
        act,
        "_git",
        lambda _root, *args: {
            ("status", "--porcelain"): "",
            ("rev-parse", "HEAD"): commit,
            ("rev-parse", "HEAD^{tree}"): tree,
        }[tuple(args)],
    )

    url = f"sqlite:///{(Path(tempfile.mkdtemp()) / 'restricted.sqlite3').as_posix()}"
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

    from backend.app.term1.tx import write_transaction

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


def test_the_restricted_context_runs_the_whole_chain(
    tmp_path, fabricated, pinned_to_fabricated, activated, monkeypatch
):
    """revision -> anchor pin -> attestation -> activation -> loader -> predictor.

    The restricted process is given no signing key at any point. The gate, the schema
    and the activation are real; the artifact is the real-shaped fixture.
    """
    import shutil

    from term1_ai_worker import d4r1_educational_worker as worker_module
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    commit, tree = COMMIT, TREE
    monkeypatch.setattr(
        worker_module, "resolve_running_revision", lambda _root: (commit, tree)
    )
    material = _staged_attestation(
        tmp_path,
        fabricated,
        commit=commit,
        tree=tree,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    # The staging root must genuinely satisfy strict_private: the loader refuses a
    # world-readable directory, and on POSIX the reviewed helper is what establishes
    # owner-only access. This is the check that would refuse a misconfigured deployment.
    from ai.filesystem_security import ensure_private_directory

    staging = ensure_private_directory(tmp_path / "staging")
    shutil.copytree(fabricated.bundle_dir, staging / fabricated.bundle_dir.name)
    for item in (staging / fabricated.bundle_dir.name).iterdir():
        from ai.filesystem_security import protect_private_file

        protect_private_file(item)

    context = worker_module.restricted_admitted_context(
        database=activated,
        clock=lambda: 1000.0,
        attestation_path=material["attestation"],
        trust_anchor_path=material["anchor"],
        staging_root=staging,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        expected_deployment_key_id=material["key_id"],
        expected_producer_key_id="0123456789abcdef",
        custodian_sid="S-1-5-21-0-0-0-1001",
        repo_root=tmp_path,
    )

    from ai.inference import ResearchCadPredictor

    assert isinstance(context["admitted"].predictor, ResearchCadPredictor)
    assert context["authentication_path"] == "deployment_attestation"
    assert context["running_revision"]["commit_sha"] == commit
    assert context["running_revision"]["deployment_id"] == FABRICATED_DEPLOYMENT_ID
    assert (
        context["admitted"].authenticated_governance["clinical_use_authorized"] is False
    )


def _activation_phrase() -> str:
    from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION

    return ACTIVATION_CONFIRMATION
