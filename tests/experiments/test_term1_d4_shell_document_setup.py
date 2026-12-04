"""D4-E — private-document root provisioning and the Windows DACL failure mode.

The owner's Windows smoke run reached **33 PASS / 0 BLOCKED / exit 0** only
after manually protecting the DACL of an empty, current-user-owned demo
document directory. The single blocker was ``GET /v1/me/documents`` returning
**500** — the store raised ``StorageError`` on the unprotected DACL and the API
did not catch it.

Two defects are closed here, and both are tested off-Windows:

1. ``PrivateDocStore`` refuses an unverified/unprotected root; the document API
   must surface that as the DOCUMENTED ``503 worker_unavailable`` instead of an
   unhandled 500 (fail closed, never a 200 with a half-built service).
2. ``setup_demo.prepare_private_doc_root`` must create **and prove** a private
   root using the existing ``ai.filesystem_security`` primitives, so a new
   developer reproduces a safe setup instead of inheriting a permissive parent
   DACL.

Evidence class: **Arena-side Linux reproduction**. The Windows DACL itself is
verified by the owner using the runbook; nothing here claims a Windows run.
"""

from __future__ import annotations

import importlib.util
import os
import stat
from pathlib import Path

import pytest

from backend.app.term1_c2_documents import api as doc_api
from backend.app.term1_c2_documents.api import DocumentHandler
from backend.app.term1_c2_documents.storage import PrivateDocStore, StorageError

ROOT = Path(__file__).resolve().parents[2]
SETUP_DEMO = ROOT / "delivery" / "term1-shell" / "scripts" / "setup_demo.py"


class _Term1Stub:
    """Minimal Term1 boundary (``clock`` and ``settings().pepper`` are all
    that the document handler reaches before opening the store)."""

    clock = None

    def settings(self):
        return type("Term1Settings", (), {"pepper": b"0" * 32})()


def _refused_root(tmp_path: Path) -> Path:
    """A root ``PrivateDocStore`` REFUSES deterministically on any platform.

    A symlink/reparse root is refused before any permission is applied, so no
    POSIX self-heal can mask it. (Windows refuses the inherited DACL the same
    way; that is the owner-confirmed condition from the D4-E report.)
    """
    real = tmp_path / "refused-real"
    real.mkdir()
    os.chmod(real, 0o700)
    link = tmp_path / "refused-link"
    link.symlink_to(real, target_is_directory=True)
    return link


def _load_setup_demo():
    spec = importlib.util.spec_from_file_location("d4e_setup_demo", SETUP_DEMO)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- #
# 1 — the storage primitive still refuses unsafe roots
# --------------------------------------------------------------------------- #


def test_posix_store_tightens_a_permissive_root(tmp_path):
    """(POSIX) a permissive mode is CORRECTED, not inherited.

    The writer-mode store applies the private directory mode before verifying,
    so Linux self-heals. That is exactly the asymmetry behind D4-E: on Windows
    ``_apply_dir_mode`` deliberately does nothing and the DACL is an explicit
    operator/runbook step, so an inherited permissive DACL reached the verifier
    and the resulting ``StorageError`` escaped as a 500.
    """
    loose = tmp_path / "loose"
    loose.mkdir()
    os.chmod(loose, 0o777)

    PrivateDocStore(loose)

    mode = stat.S_IMODE(os.stat(loose).st_mode)
    assert mode & 0o007 == 0
    assert mode & 0o020 == 0


def test_store_accepts_a_correctly_protected_root(tmp_path):
    safe = tmp_path / "safe"
    safe.mkdir()
    os.chmod(safe, 0o700)
    store = PrivateDocStore(safe)
    assert store.root == safe.resolve()


def test_store_refuses_a_symlinked_root(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    os.chmod(real, 0o700)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(StorageError):
        PrivateDocStore(link)


def test_store_refuses_a_relative_root():
    with pytest.raises(StorageError):
        PrivateDocStore(Path("relative/docs"))


# --------------------------------------------------------------------------- #
# 2 — the API fails CLOSED (503), never 500, when the root is unsafe
# --------------------------------------------------------------------------- #


def test_storage_error_is_caught_and_mapped_to_worker_unavailable(tmp_path):
    """The exact defect behind the owner's 500 is now a documented 503 code."""
    unsafe = _refused_root(tmp_path)

    handler = DocumentHandler(database=None, term1=_Term1Stub())
    settings = type(
        "Settings",
        (),
        {
            "private_doc_dir": unsafe,
            "ocr_worker_url": "http://127.0.0.1:8077",
            "ocr_ipc_token": "0" * 48,
        },
    )()

    original_settings = doc_api.load_document_settings
    original_manifest = doc_api.load_manifest
    doc_api.load_document_settings = lambda: settings
    doc_api.load_manifest = lambda: object()
    try:
        with pytest.raises(doc_api.ApiError) as excinfo:
            handler.service()
    finally:
        doc_api.load_document_settings = original_settings
        doc_api.load_manifest = original_manifest

    assert excinfo.value.code == "worker_unavailable"
    assert excinfo.value.status == 503


def test_the_unsafe_root_is_never_opened_for_writing(tmp_path):
    """No service is cached when the store refuses: nothing is half-built."""
    unsafe = _refused_root(tmp_path)
    before = sorted(p.name for p in unsafe.iterdir())

    handler = DocumentHandler(database=None, term1=_Term1Stub())
    settings = type(
        "Settings",
        (),
        {
            "private_doc_dir": unsafe,
            "ocr_worker_url": "http://127.0.0.1:8077",
            "ocr_ipc_token": "0" * 48,
        },
    )()
    original_settings = doc_api.load_document_settings
    original_manifest = doc_api.load_manifest
    doc_api.load_document_settings = lambda: settings
    doc_api.load_manifest = lambda: object()
    try:
        with pytest.raises(doc_api.ApiError):
            handler.service()
        # the cache stays empty: no half-built service is retained
        assert handler._service is None
    finally:
        doc_api.load_document_settings = original_settings
        doc_api.load_manifest = original_manifest

    assert sorted(p.name for p in unsafe.iterdir()) == before


# --------------------------------------------------------------------------- #
# 3 — setup creates AND verifies the private demo root
# --------------------------------------------------------------------------- #


def test_prepare_private_doc_root_creates_a_private_directory(tmp_path):
    module = _load_setup_demo()
    target = tmp_path / "term1-demo-docs"
    assert not target.exists()

    result = module.prepare_private_doc_root(target)

    assert result.exists() and result.is_dir()
    mode = stat.S_IMODE(os.stat(result).st_mode)
    assert mode & 0o007 == 0, f"world bits present: {oct(mode)}"
    assert mode & 0o020 == 0, f"group write present: {oct(mode)}"
    # the very store the document service opens accepts it
    PrivateDocStore(result)


def test_prepare_private_doc_root_is_idempotent(tmp_path):
    module = _load_setup_demo()
    target = tmp_path / "repeat"
    module.prepare_private_doc_root(target)
    first = os.stat(target).st_mode
    module.prepare_private_doc_root(target)
    assert os.stat(target).st_mode == first


def test_prepare_private_doc_root_refuses_a_reparse_point(tmp_path):
    module = _load_setup_demo()
    real = tmp_path / "real"
    real.mkdir()
    os.chmod(real, 0o700)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(SystemExit):
        module.prepare_private_doc_root(link)


def test_prepare_private_doc_root_does_not_touch_the_parent(tmp_path):
    """Only the demo root is hardened; its parent keeps its own mode (D4-E)."""
    parent = tmp_path / "shared-parent"
    parent.mkdir()
    os.chmod(parent, 0o755)
    before = os.stat(parent).st_mode

    module = _load_setup_demo()
    module.prepare_private_doc_root(parent / "demo-docs")

    assert os.stat(parent).st_mode == before


def test_prepare_private_doc_root_preserves_existing_documents(tmp_path):
    """An existing directory with data is hardened, never deleted (D4-E)."""
    module = _load_setup_demo()
    target = tmp_path / "with-data"
    target.mkdir()
    os.chmod(target, 0o700)
    existing = target / "11111111-1111-4111-8111-111111111111"
    existing.mkdir()
    payload = existing / "22222222-2222-4222-8222-222222222222.bin"
    payload.write_bytes(b"synthetic demo bytes")

    module.prepare_private_doc_root(target)

    assert payload.read_bytes() == b"synthetic demo bytes"


# --------------------------------------------------------------------------- #
# 4 — the setup script wires the helper in (no bare mkdir for the doc root)
# --------------------------------------------------------------------------- #


def test_setup_uses_the_verifying_helper_for_the_doc_root():
    source = SETUP_DEMO.read_text(encoding="utf-8")
    assert "prepare_private_doc_root(DOC_STORE_DIR)" in source
    assert "DOC_STORE_DIR.mkdir(" not in source, (
        "the demo document root must be created by the verifying helper, "
        "not by a bare mkdir that inherits a permissive parent DACL"
    )
    assert "ensure_private_directory" in source
