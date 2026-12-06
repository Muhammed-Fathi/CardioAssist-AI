"""R4-F01 CLI controls: the owner→worker handoff, and what each command refuses.

The handoff is exercised as two *processes* would run it: an owner-side sequence that
holds the HMAC key, and a worker-side ``verify`` that holds nothing but a public key.
Both run through ``main(argv)`` with real files under ``tmp_path``, so the assertions are
about behaviour rather than about argument parsing.

Synthetic material only: the deployment keypair here is a test keypair, and no command
touches the owner's real key or artifact.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "tests" / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests" / "experiments"))

from term1_ai_worker import d4r1_deployment_attestation as attest
from term1_ai_worker import d4r1_deployment_keys_cli as cli

COMMIT = "a" * 40
TREE = "b" * 40
DEPLOYMENT = "3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601"


# --------------------------------------------------------------------------- #
# Key lifecycle
# --------------------------------------------------------------------------- #


def test_key_init_refuses_without_the_exact_phrase(tmp_path, capsys):
    code = cli.main(
        ["key", "init", "--key-dir", str(tmp_path / "keys"), "--phrase", "yes please"]
    )
    assert code == cli.EXIT_REFUSED
    assert "key_generation_confirmation_required" in capsys.readouterr().err
    # Nothing was created: a refused phrase is not a partial key.
    assert not (tmp_path / "keys").exists() or not any((tmp_path / "keys").iterdir())


def test_key_init_creates_the_pair_with_the_phrase(tmp_path, capsys):
    code = cli.main(
        [
            "key",
            "init",
            "--key-dir",
            str(tmp_path / "keys"),
            "--phrase",
            cli.KEY_GENERATION_CONFIRMATION,
        ]
    )
    captured = capsys.readouterr().out
    assert code == cli.EXIT_OK, captured
    assert "DEPLOYMENT_KEY_CREATED=True" in captured
    # The private key is never printed. Not its bytes, not its path.
    private_pem = (tmp_path / "keys" / attest.PRIVATE_KEY_FILENAME).read_bytes()
    assert private_pem.decode() not in captured
    assert "BEGIN PRIVATE KEY" not in captured


def test_key_init_refuses_to_overwrite_an_existing_key(tmp_path, capsys):
    args = [
        "key",
        "init",
        "--key-dir",
        str(tmp_path / "keys"),
        "--phrase",
        cli.KEY_GENERATION_CONFIRMATION,
    ]
    assert cli.main(args) == cli.EXIT_OK
    first = (tmp_path / "keys" / attest.PRIVATE_KEY_FILENAME).read_bytes()
    assert cli.main(args) == cli.EXIT_REFUSED
    assert "deployment_key_already_exists" in capsys.readouterr().err
    # The original key is untouched. Regenerating it would orphan every attestation.
    assert (tmp_path / "keys" / attest.PRIVATE_KEY_FILENAME).read_bytes() == first


def test_key_init_writes_a_key_that_is_not_the_hmac_key(tmp_path):
    cli.main(
        [
            "key",
            "init",
            "--key-dir",
            str(tmp_path / "keys"),
            "--phrase",
            cli.KEY_GENERATION_CONFIRMATION,
        ]
    )
    assert attest.PRIVATE_KEY_FILENAME != "local_bundle_hmac_v1.key"
    assert (
        (tmp_path / "keys" / attest.PRIVATE_KEY_FILENAME)
        .read_bytes()
        .startswith(b"-----BEGIN PRIVATE KEY-----")
    )


def test_key_anchor_refuses_to_replace_without_explicit_flag(tmp_path, capsys):
    cli.main(
        [
            "key",
            "init",
            "--key-dir",
            str(tmp_path / "keys"),
            "--phrase",
            cli.KEY_GENERATION_CONFIRMATION,
        ]
    )
    anchor_args = [
        "key",
        "anchor",
        "--key-dir",
        str(tmp_path / "keys"),
        "--anchor-path",
        str(tmp_path / "anchor.json"),
        "--pinned-by",
        "c" * 64,
    ]
    assert cli.main(anchor_args) == cli.EXIT_OK
    first = (tmp_path / "anchor.json").read_bytes()
    assert cli.main(anchor_args) == cli.EXIT_REFUSED
    assert "trust_anchor_already_exists" in capsys.readouterr().err
    assert (tmp_path / "anchor.json").read_bytes() == first


def test_the_anchor_carries_only_the_public_key(tmp_path, capsys):
    cli.main(
        [
            "key",
            "init",
            "--key-dir",
            str(tmp_path / "keys"),
            "--phrase",
            cli.KEY_GENERATION_CONFIRMATION,
        ]
    )
    cli.main(
        [
            "key",
            "anchor",
            "--key-dir",
            str(tmp_path / "keys"),
            "--anchor-path",
            str(tmp_path / "anchor.json"),
            "--pinned-by",
            "c" * 64,
        ]
    )
    anchor = json.loads((tmp_path / "anchor.json").read_text())
    assert set(anchor) == {
        "schema_version",
        "public_key_pem",
        "public_key_id",
        "pinned_by",
    }
    assert anchor["public_key_pem"].startswith("-----BEGIN PUBLIC KEY-----")
    assert "PRIVATE" not in json.dumps(anchor)


# --------------------------------------------------------------------------- #
# verify — the worker's side
# --------------------------------------------------------------------------- #


def _write_acceptance_marker(bundle: Path, *, source_sha256: str | None = None) -> None:
    """Write a marker that BINDS this directory, as the accepted writer does."""
    from ai.packaging import write_bundle_acceptance_marker

    write_bundle_acceptance_marker(
        bundle,
        expected_source_sha256=source_sha256 or "a" * 64,
        accepted_by="test",
        detail="synthetic fixture",
    )


def _write_staging(tmp_path: Path) -> dict:
    """A minimal staged bundle plus a signed attestation naming it."""
    staging = tmp_path / "staging"
    bundle = staging / "synthetic_bundle"
    bundle.mkdir(parents=True)
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES

    names = (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES)
    # The manifest must carry ``research_authorization.expected_source_sha256``: the
    # accepted marker validator binds the marker to THIS manifest's source digest, so a
    # ``{}`` manifest cannot carry a marker at all. The fixture is shaped like a real one
    # for exactly that reason.
    source_sha = "a" * 64
    manifest = json.dumps(
        {
            "research_authorization": {"expected_source_sha256": source_sha},
            "eligibility": {"execution_mode": "INTERNAL_EXPLORATORY_RESEARCH"},
        }
    ).encode("utf-8")
    for name in names:
        payload = (
            b"synthetic-model"
            if name.endswith(".joblib")
            else manifest
            if name == MANIFEST_FILENAME
            else b"{}"
        )
        (bundle / name).write_bytes(payload)
    # R4-R1 F04: a real-provenance bundle carries a post-run acceptance marker, and the
    # restricted loader refuses without one. The stage command must therefore carry it,
    # and this fixture must be shaped like a bundle that has one -- otherwise the test
    # would be exercising a source tree the procedure can never produce.
    _write_acceptance_marker(bundle)
    captured = {name: (bundle / name).read_bytes() for name in names}

    private_pem, public_pem = attest.generate_deployment_keypair()
    document = {
        "schema_version": attest.ATTESTATION_SCHEMA_VERSION,
        "attestation_kind": "deployment_attestation",
        "operator_confirmation": "test",
        "reviewed_commit_sha": COMMIT,
        "reviewed_tree_sha": TREE,
        "deployment_id": DEPLOYMENT,
        "admission_scope_id": "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "activation_grant_id": "grant-1",
        "activation_epoch": 1,
        "publication_grant_sha256": "d" * 64,
        "artifact_identity": {
            **{key: "x" for key in attest.ARTIFACT_IDENTITY_KEYS},
            "bundle_dir_name": "synthetic_bundle",
        },
        "artifact_file_sha256": {
            name: hashlib.sha256(data).hexdigest() for name, data in captured.items()
        },
        "admission_document_sha256": "e" * 64,
        "producer_key_id": "0123456789abcdef",
        "attested_at_iso8601": "2026-12-01T00:00:00Z",
    }
    signed = attest.sign_document(document, private_pem=private_pem)
    attestation_path = staging / attest.ATTESTATION_FILENAME
    attestation_path.write_text(json.dumps(signed), encoding="utf-8")
    anchor_path = tmp_path / "anchor.json"
    anchor = attest.build_trust_anchor(public_key_pem=public_pem, pinned_by="c" * 64)
    anchor_path.write_text(json.dumps(anchor), encoding="utf-8")
    return {
        "staging": staging,
        "bundle": bundle,
        "attestation": attestation_path,
        "anchor": anchor_path,
        "key_id": anchor["public_key_id"],
    }


def _verify_args(material: dict, **overrides) -> list[str]:
    arguments = [
        "verify",
        "--attestation-path",
        str(material["attestation"]),
        "--anchor-path",
        str(material["anchor"]),
        "--staging-root",
        str(material["staging"]),
        "--commit",
        COMMIT,
        "--tree",
        TREE,
        "--deployment-id",
        DEPLOYMENT,
        "--expected-key-id",
        material["key_id"],
    ]
    for key, value in overrides.items():
        arguments.extend([f"--{key.replace('_', '-')}", str(value)])
    return arguments


def test_verify_passes_on_the_attested_bytes(tmp_path, capsys):
    material = _write_staging(tmp_path)
    assert cli.main(_verify_args(material)) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "ATTESTATION_VALID=True" in out
    assert "CLINICAL_USE_AUTHORIZED=False" in out
    assert "SERVING_ELIGIBILITY=RESEARCH_ONLY" in out


def test_verify_refuses_a_modified_bundle_byte(tmp_path, capsys):
    material = _write_staging(tmp_path)
    model = material["bundle"] / "model.joblib"
    model.write_bytes(model.read_bytes() + b"\x00")
    assert cli.main(_verify_args(material)) == cli.EXIT_REFUSED
    assert "attested_byte_digest_mismatch:model.joblib" in capsys.readouterr().err


def test_verify_refuses_a_different_revision(tmp_path, capsys):
    material = _write_staging(tmp_path)
    assert cli.main(_verify_args(material, commit="1" * 40)) == cli.EXIT_REFUSED
    assert "attestation_commit_mismatch" in capsys.readouterr().err


def test_verify_refuses_a_different_deployment(tmp_path, capsys):
    material = _write_staging(tmp_path)
    other = "99999999-9999-4999-8999-999999999999"
    assert cli.main(_verify_args(material, deployment_id=other)) == cli.EXIT_REFUSED
    assert "attestation_deployment_mismatch" in capsys.readouterr().err


def test_verify_refuses_the_wrong_expected_key_id(tmp_path, capsys):
    """The pin that makes a replaced anchor detectable."""
    material = _write_staging(tmp_path)
    assert (
        cli.main(_verify_args(material, expected_key_id="0" * 16)) == cli.EXIT_REFUSED
    )
    assert "trust_anchor_pin_mismatch" in capsys.readouterr().err


def test_verify_refuses_a_non_canonical_deployment_id(tmp_path, capsys):
    material = _write_staging(tmp_path)
    assert (
        cli.main(_verify_args(material, deployment_id=DEPLOYMENT.upper()))
        == cli.EXIT_REFUSED
    )
    assert "deployment_id_not_canonical" in capsys.readouterr().err


def test_verify_reports_an_incomplete_staging_tree_without_reading_it(tmp_path, capsys):
    material = _write_staging(tmp_path)
    (material["bundle"] / "calibration.json").unlink()
    assert cli.main(_verify_args(material)) == cli.EXIT_REFUSED
    err = capsys.readouterr().err
    assert "staged_bundle_incomplete" in err


def test_verify_never_prints_key_material(tmp_path, capsys):
    material = _write_staging(tmp_path)
    cli.main(_verify_args(material))
    out = capsys.readouterr().out
    assert "PRIVATE" not in out
    assert (tmp_path / "anchor.json").read_text() not in out


def test_attest_builds_a_live_revision_bound_gate_not_the_admission_document():
    """R4-R1: the CLI must hand ``attest`` a GATE, and the gate must be revision-bound.

    This is the defect that the R4 suites could not see. ``cmd_attest`` passed the loaded
    admission as ``activation``; ``EducationalAdmission`` has no ``assert_active``, so
    ``_require_authorized`` refused ``activation_invalid`` and the command could never
    produce an attestation. Every in-process test built a real gate instead, and the CLI
    tests asserted only that the phrase was required -- so nothing ran a successful
    ``attest``, and nothing could notice.

    The assertion is structural on purpose: it is about which object the command
    constructs and whether that object is revision-bound, not about argument parsing.
    """
    from term1_ai_worker import d4r1_educational_admission as admission_module

    # An admission document is not a gate: it has no assert_active and no binding.
    assert not hasattr(admission_module.EducationalAdmission, "assert_active")

    source = (ROOT / "term1_ai_worker" / "d4r1_deployment_keys_cli.py").read_text()
    attest_body = source.split("def cmd_attest", 1)[1].split("def cmd_stage", 1)[0]
    assert "ActivationGate(" in attest_body
    assert "reviewed_commit_sha=commit" in attest_body
    assert "reviewed_tree_sha=tree" in attest_body
    # And the old, always-refusing call is gone.
    assert "activation=admission," not in attest_body


def test_attest_requires_the_deployment_database_it_binds_the_gate_to():
    """A gate needs a database. A command that cannot name one cannot be revision-bound."""
    parser = cli.build_parser()
    subparsers = next(
        action
        for action in parser._actions
        if hasattr(action, "choices") and action.choices
    )
    attest = subparsers.choices["attest"]
    named = set(attest._option_string_actions)
    assert "--database-url" in named
    required = {
        action.dest for action in attest._actions if getattr(action, "required", False)
    }
    assert "database_url" in required


def test_attest_still_refuses_without_the_exact_phrase(tmp_path, capsys):
    """The phrase gate is unchanged by the fix above."""
    code = cli.main(
        [
            "attest",
            "--source-root",
            str(ROOT),
            "--admission-path",
            str(tmp_path / "a.json"),
            "--bundle-dir",
            str(tmp_path),
            "--trusted-local-root",
            str(tmp_path),
            "--hmac-key-path",
            str(tmp_path / "k"),
            "--key-dir",
            str(tmp_path),
            "--deployment-id",
            DEPLOYMENT,
            "--database-url",
            "sqlite:///:memory:",
            "--attestation-path",
            str(tmp_path / "attestation.json"),
            "--phrase",
            "yes",
        ]
    )
    assert code == cli.EXIT_REFUSED
    assert "attestation_confirmation_required" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# stage
# --------------------------------------------------------------------------- #


def test_stage_refuses_when_the_source_changed_after_attestation(tmp_path, capsys):
    """A file edited between ``attest`` and ``stage`` cannot reach the worker."""
    material = _write_staging(tmp_path)
    material["bundle"].joinpath("model.joblib").write_bytes(
        b"replaced after attestation"
    )
    code = cli.main(
        [
            "stage",
            "--attestation-path",
            str(material["attestation"]),
            "--anchor-path",
            str(material["anchor"]),
            "--bundle-dir",
            str(material["bundle"]),
            "--staging-root",
            str(tmp_path / "worker_staging"),
        ]
    )
    assert code == cli.EXIT_REFUSED
    assert "source_changed_since_attestation:model.joblib" in capsys.readouterr().err
    assert not (tmp_path / "worker_staging").exists() or not any(
        (tmp_path / "worker_staging").iterdir()
    )


def test_stage_copies_only_attested_bytes_and_the_attestation(tmp_path):
    material = _write_staging(tmp_path)
    staged_root = tmp_path / "worker_staging"
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(staged_root),
            ]
        )
        == cli.EXIT_OK
    )
    # The worker's tree gets the bundle and the attestation -- never a key.
    assert (staged_root / "synthetic_bundle" / "model.joblib").is_file()
    assert (staged_root / attest.ATTESTATION_FILENAME).is_file()
    names = {path.name for path in staged_root.rglob("*")}
    assert not any("key" in name.lower() for name in names), names


def test_stage_refuses_to_overwrite_a_populated_staging_tree(tmp_path, capsys):
    material = _write_staging(tmp_path)
    staged_root = tmp_path / "worker_staging"
    args = [
        "stage",
        "--attestation-path",
        str(material["attestation"]),
        "--anchor-path",
        str(material["anchor"]),
        "--bundle-dir",
        str(material["bundle"]),
        "--staging-root",
        str(staged_root),
    ]
    assert cli.main(args) == cli.EXIT_OK
    assert cli.main(args) == cli.EXIT_REFUSED
    assert "staging_already_populated" in capsys.readouterr().err


def test_stage_carries_the_acceptance_marker_the_loader_requires(tmp_path, capsys):
    """R4-R1 F04. The staged tree must be admissible, not merely digest-matching.

    The first implementation copied the attested files only. The restricted loader also
    requires ``POST_RUN_ACCEPTANCE.json``, so ``stage`` produced a tree that the
    documented procedure then refused -- a staging command that prepares an unusable
    stage. This asserts the marker is carried AND bound, not just present.
    """
    from ai.packaging import BUNDLE_ACCEPTANCE_MARKER_FILENAME

    material = _write_staging(tmp_path)
    staged_root = tmp_path / "worker_staging"
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(staged_root),
            ]
        )
        == cli.EXIT_OK
    )
    marker = staged_root / "synthetic_bundle" / BUNDLE_ACCEPTANCE_MARKER_FILENAME
    assert marker.is_file()
    assert marker.read_bytes() == (
        material["bundle"] / BUNDLE_ACCEPTANCE_MARKER_FILENAME
    ).read_bytes()
    assert "STAGED_ACCEPTANCE_MARKER=PRESENT_AND_BOUND" in capsys.readouterr().out


def test_stage_refuses_a_source_without_the_acceptance_marker(tmp_path, capsys):
    from ai.packaging import BUNDLE_ACCEPTANCE_MARKER_FILENAME

    material = _write_staging(tmp_path)
    (material["bundle"] / BUNDLE_ACCEPTANCE_MARKER_FILENAME).unlink()
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(tmp_path / "worker_staging"),
            ]
        )
        == cli.EXIT_REFUSED
    )
    assert "artifact_acceptance_marker_missing" in capsys.readouterr().err


def test_stage_refuses_a_marker_that_does_not_bind_the_manifest(tmp_path, capsys):
    """A tampered acceptance material must refuse, not be copied through.

    The marker names the bundle directory and the manifest's source digest. A marker
    edited to claim a different source is exactly the substitution the binding exists to
    catch, and copying it would push the refusal into the worker's process.
    """
    from ai.packaging import BUNDLE_ACCEPTANCE_MARKER_FILENAME

    material = _write_staging(tmp_path)
    marker_path = material["bundle"] / BUNDLE_ACCEPTANCE_MARKER_FILENAME
    marker = json.loads(marker_path.read_text())
    marker["expected_source_sha256"] = "b" * 64
    marker_path.write_text(json.dumps(marker))
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(tmp_path / "worker_staging"),
            ]
        )
        == cli.EXIT_REFUSED
    )
    assert "bundle_post_run_acceptance_mismatch" in capsys.readouterr().err
    assert not (tmp_path / "worker_staging").exists()


def test_stage_refuses_a_quarantined_source(tmp_path, capsys):
    from ai.packaging import BUNDLE_QUARANTINE_MARKER_FILENAME

    material = _write_staging(tmp_path)
    (material["bundle"] / BUNDLE_QUARANTINE_MARKER_FILENAME).write_bytes(b"{}")
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(tmp_path / "worker_staging"),
            ]
        )
        == cli.EXIT_REFUSED
    )
    assert "quarantined" in capsys.readouterr().err


def test_stage_writes_the_captured_buffers_not_a_reread_path(tmp_path, monkeypatch):
    """The bytes that were hashed are the bytes that are written.

    A hash-then-reopen implementation passes every digest check and then copies whatever
    is at the path a moment later. This replaces the source file between the hash and the
    copy; if the command reopened the path, the staged bytes would differ from the
    attested ones and the destination reverify would have to fail. It does not, because
    the write never reopens the source.
    """
    from ai.packaging import MANIFEST_FILENAME

    material = _write_staging(tmp_path)
    staged_root = tmp_path / "worker_staging"
    real_read_bytes = Path.read_bytes
    poisoned = {"done": False}

    def read_bytes(self):
        data = real_read_bytes(self)
        is_the_manifest = (
            self.name == MANIFEST_FILENAME and self.parent == material["bundle"]
        )
        if is_the_manifest and not poisoned["done"]:
            poisoned["done"] = True
            self.write_bytes(b'{"substituted": true}')
        return data

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(staged_root),
            ]
        )
        == cli.EXIT_OK
    )
    # The staged manifest is the attested content, not the substituted content.
    assert (
        staged_root / "synthetic_bundle" / MANIFEST_FILENAME
    ).read_bytes() != b'{"substituted": true}'


def test_stage_refuses_a_replaced_anchor_under_an_independent_pin(tmp_path, capsys):
    """The pin is the owner's record, not the anchor's opinion of itself."""
    material = _write_staging(tmp_path)
    assert (
        cli.main(
            [
                "stage",
                "--attestation-path",
                str(material["attestation"]),
                "--anchor-path",
                str(material["anchor"]),
                "--bundle-dir",
                str(material["bundle"]),
                "--staging-root",
                str(tmp_path / "worker_staging"),
                "--expected-key-id",
                "0" * 16,
            ]
        )
        == cli.EXIT_REFUSED
    )
    assert "trust_anchor_pin_mismatch" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# The split itself
# --------------------------------------------------------------------------- #


def test_only_attest_takes_the_hmac_key_and_only_verify_is_keyless():
    """The two roles must not be interchangeable by argument.

    In-process argument inspection is the right level for this: it proves the worker
    surface has no parameter through which a key could arrive.
    """
    parser = cli.build_parser()
    subparsers = next(
        action
        for action in parser._actions
        if hasattr(action, "choices") and action.choices
    )
    verify = subparsers.choices["verify"]
    verify_destinations = {
        action.dest for action in verify._actions if action.dest != "help"
    }
    assert "hmac_key_path" not in verify_destinations
    assert "key_dir" not in verify_destinations
    assert "phrase" not in verify_destinations

    attest_parser = subparsers.choices["attest"]
    attest_destinations = {
        action.dest for action in attest_parser._actions if action.dest != "help"
    }
    assert "hmac_key_path" in attest_destinations
    assert "phrase" in attest_destinations


def test_the_module_has_no_import_time_key_generation():
    from tests.backend.c3._code_only import code_only

    source = code_only(ROOT / "term1_ai_worker" / "d4r1_deployment_keys_cli.py")
    # Generation is reachable only from cmd_key_init, i.e. only behind the phrase check.
    assert source.count("generate_deployment_keypair") == 1


def test_the_key_generation_phrase_is_distinct_from_every_authority_phrase():
    from term1_ai_worker.d4r1_custodian_attestation import ATTESTATION_CONFIRMATION
    from term1_ai_worker.d4r1_educational_admission import (
        ACTIVATION_CONFIRMATION,
        ADMISSION_CONFIRMATION,
    )

    phrases = {
        cli.KEY_GENERATION_CONFIRMATION,
        ATTESTATION_CONFIRMATION,
        ACTIVATION_CONFIRMATION,
        ADMISSION_CONFIRMATION,
    }
    assert len(phrases) == 4


def test_no_authority_phrase_appears_in_the_cli_source():
    """Scripts must not carry a phrase; the operator types it."""
    from tests.backend.c3._code_only import code_only

    source = code_only(ROOT / "term1_ai_worker" / "d4r1_deployment_keys_cli.py")
    for phrase in (
        "I authorize educational result admission",
        "I grant the bounded OCR scope",
        "I grant Patient Display B",
    ):
        assert phrase not in source
