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


def _write_staging(tmp_path: Path) -> dict:
    """A minimal staged bundle plus a signed attestation naming it."""
    staging = tmp_path / "staging"
    bundle = staging / "synthetic_bundle"
    bundle.mkdir(parents=True)
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES

    names = (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES)
    for name in names:
        payload = b"synthetic-model" if name.endswith(".joblib") else b"{}"
        (bundle / name).write_bytes(payload)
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
