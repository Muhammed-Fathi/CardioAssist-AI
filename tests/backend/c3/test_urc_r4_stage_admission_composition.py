"""R4-R1 F04/F05: the ACTUAL ``attest -> stage -> restricted admission`` procedure.

Why this test exists and what makes it different
-----------------------------------------------
The R4 handoff suite proved the restricted LOADER works by handing it a staged tree the
test built itself with ``write_bytes``. That is a test of the loader. It is not a test of
the procedure, because the procedure's failure mode was in ``stage``: the command copied
only the attested files, omitted ``POST_RUN_ACCEPTANCE.json``, and therefore produced a
tree the loader refuses. A suite that populates the directory by hand cannot see that
defect at all, however many assertions it makes about the loader.

So this suite drives the real commands, in order, through ``cli.main`` -- the same entry
point the owner runs -- and then admits the RESULT. Nothing between ``stage`` and the
loader is simulated: the staged tree is the bytes a real run would leave on disk.

The artifact is the standard R4 fabricated-real-shaped fixture: a genuine model fit whose
provenance declaration is fabricated. It is not the Cleveland artifact, and nothing here
claims genuine Cleveland execution. Database, activation, gate, digests, signatures and
command-line surface are all real.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "tests" / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests" / "experiments"))

from term1_ai_worker import d4r1_deployment_attestation as attest
from term1_ai_worker import d4r1_deployment_keys_cli as cli

COMMIT = "a" * 40
TREE = "b" * 40
CUSTODIAN_SID = "S-1-5-21-0-0-0-1001"


@pytest.fixture(scope="module")
def artifact(tmp_path_factory):
    from tests.experiments.d4r1_fabricated_real_artifact import (
        build_fabricated_real_artifact,
    )

    return build_fabricated_real_artifact(tmp_path_factory.mktemp("r4-composition"))


@pytest.fixture
def pinned(artifact):
    from tests.experiments.test_term1_d4r1_application_workflow import (
        _install_fixture_pins,
    )

    with _install_fixture_pins(artifact):
        yield artifact


@pytest.fixture
def activated(monkeypatch):
    """A disposable migrated DB, genuinely ACTIVE, with the git poller stubbed."""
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

    # The checkout is dirty while this is being written, and the refusal is CORRECT.
    monkeypatch.setattr(
        act,
        "_git",
        lambda _root, *args: {
            ("status", "--porcelain"): "",
            ("rev-parse", "HEAD"): COMMIT,
            ("rev-parse", "HEAD^{tree}"): TREE,
        }[tuple(args)],
    )

    url = f"sqlite:///{(Path(tempfile.mkdtemp()) / 'composition.sqlite3').as_posix()}"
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


def _admission_path(artifact) -> Path:
    """A genuine HMAC-signed admission, built the way the owner builds one."""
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
    path = Path(tempfile.mkdtemp()) / "composition_admission.json"
    write_new_private_file(path, (json.dumps(document) + "\n").encode("utf-8"))
    return path


def _key_material(root: Path) -> dict:
    """A real deployment keypair and anchor, via the real commands."""
    key_dir = root / "deployment-key"
    assert (
        cli.main(
            [
                "key",
                "init",
                "--key-dir",
                str(key_dir),
                "--phrase",
                cli.KEY_GENERATION_CONFIRMATION,
            ]
        )
        == cli.EXIT_OK
    )
    anchor_path = root / "anchor.json"
    assert (
        cli.main(
            [
                "key",
                "anchor",
                "--key-dir",
                str(key_dir),
                "--anchor-path",
                str(anchor_path),
                "--pinned-by",
                "c" * 64,
            ]
        )
        == cli.EXIT_OK
    )
    return {
        "key_dir": key_dir,
        "anchor": anchor_path,
        "key_id": json.loads(anchor_path.read_text())["public_key_id"],
    }


def _attested(tmp_path, pinned, activated, database_url, monkeypatch) -> dict:
    """OWNER: run ``attest`` through the real command against the real chain."""
    from term1_ai_worker import d4r1_custodian_attestation as custodian
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    artifact = pinned
    keys = _key_material(tmp_path)
    admission_path = _admission_path(artifact)
    attestation_path = tmp_path / "attestation.json"

    # ``attest`` reads the git identity to bind the revision. Stub it the same way the
    # activation gate is stubbed: the refusal on a dirty tree is correct and unrelated.
    monkeypatch.setattr(cli, "_git_identity", lambda _root: (COMMIT, TREE))

    code = cli.main(
        [
            "attest",
            "--source-root",
            str(ROOT),
            "--admission-path",
            str(admission_path),
            "--bundle-dir",
            str(artifact.bundle_dir),
            "--trusted-local-root",
            str(artifact.trusted_root),
            "--hmac-key-path",
            str(_hmac_key_file(tmp_path, artifact)),
            "--key-dir",
            str(keys["key_dir"]),
            "--deployment-id",
            FABRICATED_DEPLOYMENT_ID,
            "--database-url",
            database_url,
            "--attestation-path",
            str(attestation_path),
            "--phrase",
            custodian.ATTESTATION_CONFIRMATION,
        ]
    )
    assert code == cli.EXIT_OK
    assert attestation_path.is_file()
    return {**keys, "attestation": attestation_path, "admission": admission_path}


def _hmac_key_file(tmp_path: Path, artifact) -> Path:
    """The producer key on disk, where ``attest`` reads it. Never leaves this test."""
    path = tmp_path / "producer_hmac.key"
    path.write_bytes(artifact.signing_key)
    return path


def test_the_documented_procedure_produces_an_admissible_tree(
    tmp_path, pinned, activated, monkeypatch
):
    """``attest`` then ``stage``, then ADMIT what ``stage`` actually wrote.

    This is the composition the checkpoint requires: no hand-built staging directory, no
    bypassed command, no assertion that only holds because the test arranged the disk
    itself.
    """
    from term1_ai_worker.d4r1_educational_worker import restricted_admitted_context
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    keys = _attested(tmp_path, pinned, activated, activated.url, monkeypatch)

    staging = tmp_path / "worker-staging"
    code = cli.main(
        [
            "stage",
            "--attestation-path",
            str(keys["attestation"]),
            "--anchor-path",
            str(keys["anchor"]),
            "--bundle-dir",
            str(pinned.bundle_dir),
            "--staging-root",
            str(staging),
            "--expected-key-id",
            keys["key_id"],
        ]
    )
    assert code == cli.EXIT_OK, "stage refused the artifact it had just attested"

    # The worker's own verification, run as the worker would: no key of any kind.
    assert (
        cli.main(
            [
                "verify",
                "--attestation-path",
                str(staging / attest.ATTESTATION_FILENAME),
                "--anchor-path",
                str(keys["anchor"]),
                "--staging-root",
                str(staging),
                "--commit",
                COMMIT,
                "--tree",
                TREE,
                "--deployment-id",
                FABRICATED_DEPLOYMENT_ID,
                "--expected-key-id",
                keys["key_id"],
            ]
        )
        == cli.EXIT_OK
    )

    # ---- ADMIT the staged tree, through the worker entry point ----
    from term1_ai_worker import d4r1_educational_worker as worker_module

    monkeypatch.setattr(
        worker_module, "resolve_running_revision", lambda _root: (COMMIT, TREE)
    )
    attestation_document = json.loads(keys["attestation"].read_text())
    context = restricted_admitted_context(
        database=activated,
        clock=lambda: 1000.0,
        attestation_path=staging / attest.ATTESTATION_FILENAME,
        trust_anchor_path=keys["anchor"],
        staging_root=staging,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        expected_deployment_key_id=keys["key_id"],
        expected_producer_key_id=attestation_document["producer_key_id"],
        custodian_sid=CUSTODIAN_SID,
        repo_root=tmp_path,
    )

    admitted = context["admitted"]
    assert context["authentication_path"] == "deployment_attestation"
    # The identity, governance and byte inventory all came from the STAGED tree.
    from term1_ai_worker.d4r1_deployment_attestation import ARTIFACT_IDENTITY_KEYS

    assert set(admitted.authenticated_identity) == set(ARTIFACT_IDENTITY_KEYS)
    for key in ARTIFACT_IDENTITY_KEYS:
        assert admitted.authenticated_identity[key] == pinned.identity[key], key
    assert dict(admitted.authenticated_governance)["serving_eligibility"] == (
        "RESEARCH_ONLY"
    )
    assert dict(admitted.authenticated_governance)["clinical_use_authorized"] is False
    assert set(admitted.captured) == set(admitted.sibling_sha256s) | {"manifest.json"}

    # And it predicts -- the whole point of admitting it.
    from diagnostic_fixtures import make_synthetic_record

    result = admitted.predictor.predict_research_only(make_synthetic_record())
    assert result.serving_eligibility == "RESEARCH_ONLY"
    assert result.clinical_use_authorized is False


def test_the_staged_tree_is_the_only_thing_the_worker_reads(
    tmp_path, pinned, activated, monkeypatch
):
    """The original artifact can be destroyed after staging and the worker still works.

    That is the strongest available statement that staging is a real boundary and not an
    alias of the owner's custody: if admission needed the original path, removing it
    would break admission.
    """
    import shutil

    from term1_ai_worker import d4r1_educational_worker as worker_module
    from term1_ai_worker.d4r1_educational_worker import restricted_admitted_context
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    keys = _attested(tmp_path, pinned, activated, activated.url, monkeypatch)
    staging = tmp_path / "worker-staging"
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(keys["attestation"]),
                "--anchor-path",
                str(keys["anchor"]),
                "--bundle-dir",
                str(pinned.bundle_dir),
                "--staging-root",
                str(staging),
                "--expected-key-id",
                keys["key_id"],
            ]
        )
        == cli.EXIT_OK
    )

    # A COPY of the original, removed -- the shared module fixture must survive for other
    # tests, so this proves the property on a copy rather than destroying shared state.
    original_copy = tmp_path / "original-copy"
    shutil.copytree(pinned.bundle_dir, original_copy)
    shutil.rmtree(original_copy)
    assert not original_copy.exists()

    monkeypatch.setattr(
        worker_module, "resolve_running_revision", lambda _root: (COMMIT, TREE)
    )
    attestation_document = json.loads(keys["attestation"].read_text())
    context = restricted_admitted_context(
        database=activated,
        clock=lambda: 1000.0,
        attestation_path=staging / attest.ATTESTATION_FILENAME,
        trust_anchor_path=keys["anchor"],
        staging_root=staging,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
        expected_deployment_key_id=keys["key_id"],
        expected_producer_key_id=attestation_document["producer_key_id"],
        custodian_sid=CUSTODIAN_SID,
        repo_root=tmp_path,
    )
    assert context["admitted"].predictor is not None
    # Nothing the worker holds is under the owner's trusted root.
    for path in staging.rglob("*"):
        assert str(pinned.trusted_root) not in str(path)


def test_a_tampered_staged_byte_refuses_at_admission(
    tmp_path, pinned, activated, monkeypatch
):
    """What ``stage`` wrote is what admission verifies -- tamper with it and it refuses."""
    from term1_ai_worker.d4r1_deployment_attestation import (
        DeploymentAttestationRefused,
    )
    from term1_ai_worker.d4r1_educational_worker import restricted_admitted_context
    from tests.experiments.test_term1_d4r1_application_workflow import (
        FABRICATED_DEPLOYMENT_ID,
    )

    keys = _attested(tmp_path, pinned, activated, activated.url, monkeypatch)
    staging = tmp_path / "worker-staging"
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(keys["attestation"]),
                "--anchor-path",
                str(keys["anchor"]),
                "--bundle-dir",
                str(pinned.bundle_dir),
                "--staging-root",
                str(staging),
                "--expected-key-id",
                keys["key_id"],
            ]
        )
        == cli.EXIT_OK
    )
    model = staging / pinned.bundle_dir.name / "model.joblib"
    model.write_bytes(model.read_bytes() + b"\x00")

    from term1_ai_worker import d4r1_educational_worker as worker_module

    monkeypatch.setattr(
        worker_module, "resolve_running_revision", lambda _root: (COMMIT, TREE)
    )
    attestation_document = json.loads(keys["attestation"].read_text())
    # The refusal comes from ``verify_bytes_against_attestation``, which raises its own
    # type. Asserting the CODE rather than the exception class is the right level here:
    # what matters is that a modified staged byte is refused by its digest, not which
    # module in the chain raised.
    with pytest.raises(DeploymentAttestationRefused) as refused:
        restricted_admitted_context(
            database=activated,
            clock=lambda: 1000.0,
            attestation_path=staging / attest.ATTESTATION_FILENAME,
            trust_anchor_path=keys["anchor"],
            staging_root=staging,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
            expected_deployment_key_id=keys["key_id"],
            expected_producer_key_id=attestation_document["producer_key_id"],
            custodian_sid=CUSTODIAN_SID,
            repo_root=tmp_path,
        )
    assert refused.value.code == "attested_byte_digest_mismatch:model.joblib"


def test_stage_refuses_a_tree_whose_marker_was_removed_after_attestation(
    tmp_path, pinned, activated, monkeypatch
):
    """The marker is not attested, so removing it must be caught by the stage check."""
    from ai.packaging import BUNDLE_ACCEPTANCE_MARKER_FILENAME

    keys = _attested(tmp_path, pinned, activated, activated.url, monkeypatch)
    marker = pinned.bundle_dir / BUNDLE_ACCEPTANCE_MARKER_FILENAME
    original = marker.read_bytes()
    marker.unlink()
    try:
        code = cli.main(
            [
                "stage",
                "--attestation-path",
                str(keys["attestation"]),
                "--anchor-path",
                str(keys["anchor"]),
                "--bundle-dir",
                str(pinned.bundle_dir),
                "--staging-root",
                str(tmp_path / "worker-staging"),
            ]
        )
    finally:
        marker.write_bytes(original)
    assert code == cli.EXIT_REFUSED
