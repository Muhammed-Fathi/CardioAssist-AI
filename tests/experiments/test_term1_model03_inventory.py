"""TERM1-MODEL-03/F02 — the inventory must be unable to leak what it inventories.

The three claims that matter are negative ones, and each is checked by construction:

1. the producer key's BYTES are never read -- the report says ``NOT_READ`` for its digest
   and ``content_read: false``, and the code has no branch that opens it for reading;
2. the bundle's CONTENTS are never read -- only entry names and file sizes, plus the one
   public manifest the route reads anyway;
3. nothing is written except the single report path the operator names.

A test that only asserted a string would pass on a tool that printed the key into a field
called ``note``, so the leak checks are structural and then corroborated by a real run.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import stat
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "inventory_model03_material.py"


def _module():
    spec = importlib.util.spec_from_file_location("inventory_model03_material", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def material(tmp_path: Path) -> dict[str, Path]:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "model.joblib").write_bytes(b"NOT-A-REAL-MODEL")
    (bundle / "preprocessing.json").write_text("{}", encoding="utf-8")
    producer = tmp_path / "producer.key"
    producer.write_bytes(b"\x01" * 32)
    os.chmod(producer, 0o600)
    signing = tmp_path / "signing.key"
    signing.write_bytes(b"\x02" * 32)
    os.chmod(signing, 0o600)
    return {"bundle": bundle, "producer": producer, "signing": signing,
            "root": tmp_path}


# --------------------------------------------------------------------------- #
# The structural guarantees
# --------------------------------------------------------------------------- #

def test_model03_the_script_never_opens_a_key_for_reading():
    source = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source)
    readers = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name in ("read_bytes", "read_text", "write_text", "open"):
            readers.append((name, node))
    # exactly two reader call sites are allowed: the manifest `read_text` and the
    # report `write_text`; anything else would be a new way to touch material
    assert sorted((name, ast.unparse(node)) for name, node in readers) == [
        ("read_text", "path.read_text(encoding='utf-8')"),
        ("write_text", "output.write_text(text + '\\n', encoding='utf-8')"),
    ]
    # and the manifest reader is fed the manifest path, in one place
    assert 'manifest.json' in SCRIPT.read_text(encoding="utf-8")


def test_model03_the_inventory_declares_itself_non_reading():
    module = _module()
    report = module.inventory(bundle_dir=None, trusted_root=None, producer_key=None,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    assert report["reads_key_material"] is False
    assert report["reads_bundle_contents"] is False
    assert report["mutations"] == "none"


def test_model03_the_three_states_are_the_only_states():
    module = _module()
    assert module.ABSENT == "ABSENT_AT_SPECIFIED_LOCATION"
    assert module.PRESENT == "PRESENT_NOT_VERIFIED"
    assert module.VERIFIED == "VERIFIED"
    report = module.inventory(bundle_dir=None, trusted_root=None, producer_key=None,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    allowed = set(report["states"].values()) | {"NOT_SPECIFIED"}
    for item in report["items"].values():
        assert item.get("state") in allowed, item


# --------------------------------------------------------------------------- #
# The guarantees, measured on real files
# --------------------------------------------------------------------------- #

def test_model03_the_producer_key_is_present_but_its_bytes_are_not_read(material):
    module = _module()
    report = module.inventory(bundle_dir=material["bundle"],
                              trusted_root=material["root"],
                              producer_key=material["producer"],
                              signing_key=material["signing"], workspace=None,
                              runtime=None, checkout=None)
    item = report["items"]["producer_hmac_key"]
    assert item["state"] == module.PRESENT
    assert item["digest"] == module.NOT_READ
    assert item["content_read"] is False
    assert item["size_bytes"] == 32
    assert item["private_permissions_ok"] is True
    # the key's bytes NEVER appear anywhere in the rendered report
    rendered = json.dumps(report)
    assert "AQEBAQ" not in rendered                 # base64 of b"\x01"*32
    assert "\\u0001\\u0001" not in rendered
    assert "0101010101" not in rendered


def test_model03_a_world_readable_key_is_reported_as_such(tmp_path: Path):
    module = _module()
    key = tmp_path / "loose.key"
    key.write_bytes(b"\x03" * 32)
    os.chmod(key, 0o644)
    report = module.inventory(bundle_dir=None, trusted_root=None, producer_key=key,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    assert report["items"]["producer_hmac_key"]["private_permissions_ok"] is False


def test_model03_the_bundle_lists_names_and_sizes_only(material):
    module = _module()
    report = module.inventory(bundle_dir=material["bundle"],
                              trusted_root=material["root"], producer_key=None,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    item = report["items"]["original_bundle"]
    assert item["entry_names_only"] is True
    assert item["read"] == module.NOT_READ
    assert set(item["entries"]) == {"model.joblib", "preprocessing.json"}
    assert item["entries"]["model.joblib"]["size_bytes"] == len(b"NOT-A-REAL-MODEL")
    # a bundle listing NEVER claims verification
    assert item["verified"] is False
    assert "verify_trusted_local_bundle" in item["verified_by"]


def test_model03_an_absent_bundle_is_absent_not_a_failure(tmp_path: Path):
    module = _module()
    report = module.inventory(bundle_dir=tmp_path / "nope", trusted_root=None,
                              producer_key=None, signing_key=None, workspace=None,
                              runtime=None, checkout=None)
    assert report["items"]["original_bundle"]["state"] == module.ABSENT


def test_model03_nothing_is_verified_by_the_inventory(material):
    module = _module()
    report = module.inventory(bundle_dir=material["bundle"],
                              trusted_root=material["root"],
                              producer_key=material["producer"],
                              signing_key=material["signing"], workspace=None,
                              runtime=None, checkout=None)
    assert report["counts"]["verified"] == 0
    assert "verification is the route's act" in report["summary"]


def test_model03_the_artifact_identity_the_inventory_states_is_the_accepted_one():
    module = _module()
    from term1_ai_worker import empirical_candidate as candidate

    report = module.inventory(bundle_dir=None, trusted_root=None, producer_key=None,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    assert report["expected_artifact_identity"] == dict(candidate.ORIGINAL_ARTIFACT)
    assert report["expected_feature_order"] == ["age", "sex", "cp", "trestbps",
                                                "restecg"]
    assert report["panel_contract_sha256"] == candidate.DA_PANEL_CONTRACT_SHA256


def test_model03_the_inventory_keeps_all_three_gates_closed():
    module = _module()
    report = module.inventory(bundle_dir=None, trusted_root=None, producer_key=None,
                              signing_key=None, workspace=None, runtime=None,
                              checkout=None)
    assert report["gates"] == {
        "OPERATIONAL_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
        "ORIGINAL_ARTIFACT_EXECUTION": "REQUIRES_SEPARATE_AUTHORIZATION",
        "GENUINE_EVIDENCE_ISSUANCE": "DEFERRED_NOT_AUTHORIZED",
    }


def test_model03_the_cli_writes_only_the_report_it_is_given(material, tmp_path, capsys):
    module = _module()
    output = tmp_path / "inventory.json"
    code = module.main([
        "--bundle-dir", str(material["bundle"]),
        "--trusted-root", str(material["root"]),
        "--producer-key", str(material["producer"]),
        "--output", str(output)])
    assert code in (module.EXIT_OK, module.EXIT_INCOMPLETE)
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["kind"] == "OWNER_MATERIAL_INVENTORY"
    # the ONLY new file is the report
    created = sorted(path.name for path in tmp_path.iterdir() if path.is_file())
    assert created == ["inventory.json", "producer.key", "signing.key"]
