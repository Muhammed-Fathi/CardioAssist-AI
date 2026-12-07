"""R2C-7: real manifest reader and inspection-only account parsing."""
import importlib.util
import json
from pathlib import Path
import pytest

WINDOWS = Path(__file__).resolve().parents[3] / "delivery" / "term1-dashboard" / "windows"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, WINDOWS / "probes" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_actual_manifest_reader_accepts_windows_json(tmp_path, encoding):
    probe = _load("verify_role_layout")
    document = {key: "fixture" for key in probe._REQUIRED}
    document["accounts"] = {role: "host\\user" for role in ("owner", "backend", "ocr", "worker")}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding=encoding)
    assert probe._load_manifest(path) == document


def test_malformed_manifest_still_refused(tmp_path):
    probe = _load("verify_role_layout")
    path = tmp_path / "manifest.json"
    path.write_text("{broken", encoding="utf-8-sig")
    with pytest.raises(ValueError):
        probe._load_manifest(path)


@pytest.mark.parametrize("account, expected", [
    ("host\\cai-backend", ("host", "cai-backend")),
    ("host\\cai-ocr", ("host", "cai-ocr")),
    ("\u0645\u062d\u0637\u0629\\cai-a1-stage-worker", ("\u0645\u062d\u0637\u0629", "cai-a1-stage-worker")),
    ("cai-a1-stage-worker", (".", "cai-a1-stage-worker")),
])
def test_inspection_parser_preserves_identity(account, expected):
    assert _load("windows_account")._split_inspection_account(account) == expected


@pytest.mark.parametrize("account", ["", "host\\", "\\name", "a\\b\\c", "user\x00"])
def test_inspection_parser_rejects_malformed_account(account):
    with pytest.raises(ValueError):
        _load("windows_account")._split_inspection_account(account)
