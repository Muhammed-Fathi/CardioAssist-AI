"""Residual P0-02 regressions: read-only worker storage access, ancestor
containment, TOCTOU-safe reads and locale-independent Windows ACL policy.

Reviewer residual review #7235517859: the constructor unconditionally chmods the
shared root (a read-only OCR account is not the owner and cannot chmod); the
Windows ACL check matched English principal names and write only; the ancestor
reparse/containment check vanished after ``resolve()``. These lock the fixes.

The Windows DACL *reader* is Windows-only and NOT_RUN here; its policy decision is
a pure, locale-independent function (``_acl_violation``) exercised on Linux with
synthetic ACEs. Native Windows verification remains an owner procedure.
"""

from __future__ import annotations

import hashlib
import os
import stat
import uuid
from pathlib import Path

import pytest

from backend.app.term1_c2_documents.storage import (
    IntegrityError,
    PrivateDocStore,
    StorageError,
    _acl_violation,
    _read_windows_dacl,
    make_storage_key,
)

from ._win_acl import (
    _guard_test_root_target,
    build_restricted_test_sddl,
    provision_private_doc_root,
    unprotect_windows_root_dacl,
    weaken_windows_root_with_broad_ace,
)

FIXTURES = Path(__file__).resolve().parents[3] / "backend" / "app" / "term1_c2_documents" / "fixtures"


def _blob():
    return (FIXTURES / "resting_text.pdf").read_bytes()


def _promote(store):
    data = _blob()
    key = make_storage_key(str(uuid.uuid4()), str(uuid.uuid4()))
    store.promote(store.stage(data, key), key)
    return key, hashlib.sha256(data).hexdigest(), len(data)


# --- read-only worker access ------------------------------------------------
def test_read_only_store_never_chmods(tmp_path, monkeypatch):
    root = provision_private_doc_root(tmp_path / "docs", allowed_base=tmp_path)
    PrivateDocStore(root)  # backend writer owns + chmods (POSIX) or verifies DACL (Windows)
    mode_before = stat.S_IMODE(os.stat(root).st_mode)
    dacl_before = _read_windows_dacl(root) if os.name == "nt" else None

    # A read-only OCR account is NOT the owner: chmod would fail. Prove the
    # read-only constructor never even attempts it.
    def deny_chmod(*_a, **_k):
        raise PermissionError("read-only account cannot chmod")

    monkeypatch.setattr(os, "chmod", deny_chmod)
    reader = PrivateDocStore(root, read_only=True)  # must succeed without chmod
    assert reader.read_only is True
    assert stat.S_IMODE(os.stat(root).st_mode) == mode_before  # unchanged
    if os.name == "nt":
        assert _read_windows_dacl(root) == dacl_before


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX chmod ownership check; Windows verifies protected NTFS DACL",
)
def test_writer_constructor_would_chmod_and_fail_if_not_owner(tmp_path, monkeypatch):
    # Contrast: the writer constructor DOES chmod, so a non-owner writer fails
    # closed (this is why the worker must use read_only=True).
    def deny_chmod(*_a, **_k):
        raise PermissionError("not owner")

    monkeypatch.setattr(os, "chmod", deny_chmod)
    with pytest.raises(StorageError):
        PrivateDocStore(tmp_path / "docs")


def test_read_only_store_refuses_all_writes(tmp_path):
    root = provision_private_doc_root(tmp_path / "docs", allowed_base=tmp_path)
    writer = PrivateDocStore(root)
    key, sha, size = _promote(writer)
    reader = PrivateDocStore(root, read_only=True)
    # Reads work.
    assert reader.read_verified(key, expected_sha256=sha, expected_size=size) == _blob()
    # Every mutating operation is refused.
    with pytest.raises(StorageError):
        reader.stage(_blob(), make_storage_key(str(uuid.uuid4()), str(uuid.uuid4())))
    with pytest.raises(StorageError):
        reader.promote(key, key)
    with pytest.raises(StorageError):
        reader.remove(key)
    with pytest.raises(StorageError):
        reader.discard_staging(key + ".tmp-0000000000000000")
    assert reader.exists(key)  # the blob is untouched


def test_read_only_store_does_not_create_missing_root(tmp_path):
    missing = tmp_path / "does-not-exist"
    with pytest.raises(StorageError):
        PrivateDocStore(missing, read_only=True)
    assert not missing.exists()  # no mkdir in read-only mode


# --- ancestor containment ---------------------------------------------------
def test_symlink_ancestor_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "docs").mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    # 'link' is a symlink ancestor of the root: resolve() would collapse it, but
    # the lexical ancestor walk refuses it (P0-02).
    with pytest.raises(StorageError):
        PrivateDocStore(link / "docs")
    with pytest.raises(StorageError):
        PrivateDocStore(link / "docs", read_only=True)


def test_root_itself_symlink_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(StorageError):
        PrivateDocStore(link)


@pytest.mark.skipif(os.name == "nt", reason="POSIX dir_fd read path")
def test_read_refuses_swapped_patient_dir_symlink(tmp_path):
    store = PrivateDocStore(tmp_path / "docs")
    key, sha, size = _promote(store)
    patient_id = key.split("/")[0]
    patient_dir = store.root / patient_id
    # Swap the patient directory for a symlink pointing outside the root AFTER
    # the blob was promoted: the handle-relative O_NOFOLLOW open must refuse it.
    outside = tmp_path / "outside"
    outside.mkdir()
    for entry in patient_dir.iterdir():
        entry.rename(outside / entry.name)
    patient_dir.rmdir()
    patient_dir.symlink_to(outside, target_is_directory=True)
    with pytest.raises(IntegrityError):
        store.read_verified(key, expected_sha256=sha, expected_size=size)


@pytest.mark.skipif(os.name == "nt", reason="POSIX O_NOFOLLOW read path")
def test_read_refuses_final_file_symlink(tmp_path):
    store = PrivateDocStore(tmp_path / "docs")
    key, sha, size = _promote(store)
    target = store.root / key
    outside = tmp_path / "outside.bin"
    outside.write_bytes(_blob())
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(IntegrityError):
        store.read_verified(key, expected_sha256=sha, expected_size=size)


# --- POSIX policy fails closed ----------------------------------------------
@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX chmod permission-bit check; Windows covered by native NTFS DACL tests",
)
def test_verify_policy_refuses_world_and_group_write(tmp_path):
    root = tmp_path / "docs"
    store = PrivateDocStore(root)
    os.chmod(root, 0o777)
    with pytest.raises(StorageError):
        store.verify_access_policy()
    os.chmod(root, 0o770)
    with pytest.raises(StorageError):
        store.verify_access_policy()
    os.chmod(root, 0o750)
    store.verify_access_policy()  # acceptable again


# --- Windows test-root ACL helper invariants (portable) & native NTFS tests --
def test_win_acl_sddl_builder_grants_only_system_admins_and_specific_user():
    sddl = build_restricted_test_sddl("S-1-5-21-1-2-3-1001")
    assert sddl == "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;S-1-5-21-1-2-3-1001)"
    # Deduplicate when running as SYSTEM or Administrators.
    assert build_restricted_test_sddl("S-1-5-18") == "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    assert build_restricted_test_sddl("S-1-5-32-544") == "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    # Broad or malformed SIDs are never accepted.
    for bad in ("S-1-1-0", "S-1-5-11", "S-1-5-32-545", "Everyone", "not-a-sid"):
        with pytest.raises(ValueError):
            build_restricted_test_sddl(bad)


def test_win_acl_target_guard_enforces_disposable_root_and_rejects_redirections(tmp_path):
    import tempfile

    repo_root = Path(__file__).resolve().parents[3]
    sibling_base = tmp_path.parent / f"{tmp_path.name}-sibling"
    sibling_base.mkdir(exist_ok=True)

    # Rejects relative, repo, TEMP root, home, fs root, allowed_base itself,
    # traversal, and arbitrary paths outside allowed_base.
    for forbidden in (
        Path("relative-docs"),
        repo_root,
        repo_root / "private-docs",
        Path(tempfile.gettempdir()),
        Path.home(),
        Path(tmp_path.anchor),
        tmp_path,
        tmp_path / ".." / "escape",
        sibling_base / "unrelated-dir",
        Path("/var/tmp/arbitrary-outside-dir") if os.name != "nt" else Path("C:\\arbitrary-outside-dir"),
    ):
        with pytest.raises(ValueError):
            _guard_test_root_target(forbidden, allowed_base=tmp_path)

    # Rejects an allowed_base outside the OS temporary directory (e.g. repo or home).
    with pytest.raises(ValueError):
        _guard_test_root_target(repo_root / "private-docs", allowed_base=repo_root)
    with pytest.raises(ValueError):
        _guard_test_root_target(Path.home() / "private-docs", allowed_base=Path.home())
    with pytest.raises(ValueError):
        _guard_test_root_target(
            Path(tempfile.gettempdir()) / "direct-child",
            allowed_base=Path(tempfile.gettempdir()),
        )

    # Rejects symlink/reparse point on target itself, on an intermediate ancestor
    # of target, AND on an ancestor of allowed_base.
    unrelated = sibling_base / "unrelated-user-dir"
    unrelated.mkdir(exist_ok=True)
    link_parent = tmp_path / "link-parent"
    link_parent.symlink_to(unrelated, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        _guard_test_root_target(link_parent, allowed_base=tmp_path)
    with pytest.raises(ValueError, match="symlink/reparse"):
        _guard_test_root_target(link_parent / "private-docs", allowed_base=tmp_path)
    with pytest.raises(ValueError, match="symlink/reparse"):
        _guard_test_root_target(link_parent / "private-docs", allowed_base=link_parent)

    # Refuses pre-existing target directory unless allow_existing=True is explicit.
    existing = tmp_path / "already-exists"
    existing.mkdir()
    with pytest.raises(ValueError, match="already-existing"):
        provision_private_doc_root(existing, allowed_base=tmp_path)
    assert (
        provision_private_doc_root(existing, allowed_base=tmp_path, allow_existing=True)
        == existing
    )

    # A fresh disposable child directory strictly inside tmp_path is accepted.
    assert (
        _guard_test_root_target(tmp_path / "private-docs", allowed_base=tmp_path)
        == tmp_path / "private-docs"
    )


@pytest.mark.skipif(os.name != "nt", reason="Native Windows NTFS DACL check")
def test_windows_unprotected_root_is_refused(tmp_path):
    # A fresh unprovisioned directory under tmp_path inherits parent ACEs;
    # production PrivateDocStore must fail closed in both writer and read-only modes.
    unprotected = tmp_path / "unprotected-docs"
    unprotected.mkdir()
    with pytest.raises(StorageError):
        PrivateDocStore(unprotected)
    with pytest.raises(StorageError):
        PrivateDocStore(unprotected, read_only=True)


@pytest.mark.skipif(os.name != "nt", reason="Native Windows NTFS DACL check")
def test_windows_verify_policy_refuses_broad_access_and_unprotected_dacl(tmp_path):
    root = provision_private_doc_root(tmp_path / "docs", allowed_base=tmp_path)
    store = PrivateDocStore(root)

    # Broad READ (Everyone / S-1-1-0) must fail closed.
    weaken_windows_root_with_broad_ace(
        root, allowed_base=tmp_path, broad_sid="S-1-1-0", rights="FR"
    )
    with pytest.raises(StorageError):
        store.verify_access_policy()

    # Broad WRITE (BUILTIN\Users / S-1-5-32-545) must fail closed.
    weaken_windows_root_with_broad_ace(
        root, allowed_base=tmp_path, broad_sid="S-1-5-32-545", rights="FW"
    )
    with pytest.raises(StorageError):
        store.verify_access_policy()

    # Unprotected DACL (inheritance enabled) must fail closed.
    unprotect_windows_root_dacl(root, allowed_base=tmp_path)
    with pytest.raises(StorageError):
        store.verify_access_policy()

    # Re-applying the restricted protected DACL restores compliance.
    provision_private_doc_root(root, allowed_base=tmp_path, allow_existing=True)
    store.verify_access_policy()


# --- Windows ACL policy (pure, locale-independent; reader is NOT_RUN) --------
def test_acl_violation_broad_principal_read_is_denied():
    # Everyone with GENERIC_READ: unintended READ must be denied (P0-02).
    assert _acl_violation([("S-1-1-0", 0x80000000, 0)], dacl_protected=True) is not None
    # Authenticated Users with FILE_READ_DATA.
    assert _acl_violation([("S-1-5-11", 0x00000001, 0)], dacl_protected=True) is not None


def test_acl_violation_broad_principal_write_is_denied():
    assert _acl_violation([("S-1-5-32-545", 0x00000002, 0)], dacl_protected=True) is not None
    assert _acl_violation([("S-1-1-0", 0x00040000, 0)], dacl_protected=True) is not None  # WRITE_DAC


def test_acl_violation_specific_account_allowed():
    # A specific (non-broad) account SID with full control is the backend writer.
    assert _acl_violation([("S-1-5-21-1-2-3-1001", 0x10000000, 0)], dacl_protected=True) is None
    # Administrators (management) are not in the broad set.
    assert _acl_violation([("S-1-5-32-544", 0x10000000, 0)], dacl_protected=True) is None


def test_acl_violation_unprotected_dacl_fails_closed():
    assert _acl_violation([], dacl_protected=False) is not None


def test_acl_violation_deny_ace_ignored():
    # A DENY ACE (type 1) grants nothing; a broad DENY is fine.
    assert _acl_violation([("S-1-1-0", 0x80000000, 1)], dacl_protected=True) is None


def test_acl_violation_clean_dacl_passes():
    aces = [
        ("S-1-5-21-1-2-3-1001", 0x10000000, 0),  # backend writer full
        ("S-1-5-21-1-2-3-1002", 0x00000001 | 0x00000020, 0),  # OCR reader read+execute
    ]
    assert _acl_violation(aces, dacl_protected=True) is None


# --- clean-environment Windows launcher (P0-02; build_clean_env is portable) --
def _worker_config():
    return {
        "CARDIOASSIST_OCR_IPC_TOKEN": "c2-test-launcher-token-0000000000001",
        "CARDIOASSIST_PRIVATE_DOC_DIR": "D:\\cai-private\\documents",
        "CARDIOASSIST_TESSERACT_CMD": "C:\\ocr\\tesseract\\tesseract.exe",
        "TESSDATA_PREFIX": "C:\\ocr\\tesseract\\tessdata",
        "PATH": "C:\\Windows\\system32;C:\\ocr\\venv\\Scripts",
        "SYSTEMROOT": "C:\\Windows",
    }


def test_launcher_allowlist_matches_worker():
    from backend.app.term1_c2_documents.windows_launch_worker import ALLOWED_ENV
    from backend.app.term1_c2_documents.worker import _ALLOWED_ENV
    assert ALLOWED_ENV == _ALLOWED_ENV


def test_launcher_builds_exact_allowlisted_env():
    from backend.app.term1_c2_documents.windows_launch_worker import ALLOWED_ENV, build_clean_env
    env = build_clean_env(_worker_config())
    assert set(env) <= ALLOWED_ENV
    assert env["CARDIOASSIST_PRIVATE_DOC_DIR"] == "D:\\cai-private\\documents"


def test_launcher_refuses_non_allowlisted_key():
    from backend.app.term1_c2_documents.windows_launch_worker import LauncherError, build_clean_env
    cfg = _worker_config()
    cfg["CARDIOASSIST_PEPPER"] = "leaked"  # a backend secret must never pass
    with pytest.raises(LauncherError):
        build_clean_env(cfg)


def test_launcher_refuses_missing_required_key():
    from backend.app.term1_c2_documents.windows_launch_worker import LauncherError, build_clean_env
    cfg = _worker_config()
    del cfg["CARDIOASSIST_OCR_IPC_TOKEN"]
    with pytest.raises(LauncherError):
        build_clean_env(cfg)


def test_launcher_does_not_inherit_logon_env():
    from backend.app.term1_c2_documents.windows_launch_worker import build_clean_env
    # A polluted logon environment is NOT inherited: only config + minimal OS
    # defaults appear, and a leaked secret in os_defaults is ignored.
    env = build_clean_env(_worker_config(), os_defaults={
        "SYSTEMROOT": "C:\\Windows", "CARDIOASSIST_PEPPER": "leaked", "RANDOM_VAR": "x"})
    assert "CARDIOASSIST_PEPPER" not in env and "RANDOM_VAR" not in env


# --- restricted-storage probe script invariants (portable unit tests) --------
def test_restricted_storage_probe_never_treats_missing_file_as_pass(tmp_path):
    import scripts.verify_c2_restricted_storage as probe

    missing = tmp_path / "does-not-exist.txt"
    with pytest.raises(RuntimeError, match="does not exist"):
        probe._assert_read_denied(missing, owner_verified=False)
    # Even if listed in an owner manifest, a missing file MUST NEVER pass.
    with pytest.raises(RuntimeError, match="does not exist"):
        probe._assert_read_denied(missing, owner_verified=True)


def test_restricted_storage_probe_inaccessible_parent_requires_owner_manifest(
    tmp_path, monkeypatch
):
    import errno
    import scripts.verify_c2_restricted_storage as probe

    target = tmp_path / "locked-parent" / "synthetic-probe.txt"
    orig_stat = Path.stat
    orig_open = Path.open

    def deny_stat(self, *args, **kwargs):
        if self == target:
            raise PermissionError(errno.EACCES, "Access is denied", str(self))
        return orig_stat(self, *args, **kwargs)

    def deny_open(self, *args, **kwargs):
        if self == target:
            raise PermissionError(errno.EACCES, "Access is denied", str(self))
        return orig_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", deny_stat)
    monkeypatch.setattr(Path, "open", deny_open)

    # Without an owner-verified manifest, stat() Access Denied fails closed so
    # a typo inside an inaccessible directory can never become a false PASS.
    with pytest.raises(RuntimeError, match="write-probe-manifest"):
        probe._assert_read_denied(target, owner_verified=False)

    # With an owner-verified manifest (and open() also denied), PASS is recorded.
    outcome = probe._assert_read_denied(target, owner_verified=True)
    assert outcome == "owner_verified_parent_denied"

    # If open() unexpectedly succeeds despite stat() denial, always FAIL.
    import io

    def allow_target_open(self, *args, **kwargs):
        if self == target:
            return io.BytesIO(b"secret")
        return orig_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", allow_target_open)
    with pytest.raises(RuntimeError, match="unexpectedly read"):
        probe._assert_read_denied(target, owner_verified=True)


def test_restricted_storage_probe_three_phase_evidence_lifecycle_and_tamper_rejection(
    tmp_path, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    import errno
    import json
    import scripts.verify_c2_restricted_storage as probe

    synthetic_a = tmp_path / "synthetic-db-probe.txt"
    synthetic_a.write_bytes(b"synthetic-db-probe-only\n")
    synthetic_b = tmp_path / "synthetic-key-probe.txt"
    synthetic_b.write_bytes(b"synthetic-key-probe-only\n")
    empty = tmp_path / "empty-probe.txt"
    empty.write_bytes(b"")
    symlink_probe = tmp_path / "symlink-probe.txt"
    symlink_probe.symlink_to(synthetic_a)
    manifest_file = tmp_path / "probe-manifest.json"
    observation_file = tmp_path / "probe-observation.json"
    t0 = datetime(2026, 11, 28, 12, 0, 0, tzinfo=timezone.utc)

    # Phase 1 rejects missing, empty, relative, symlinked probes, and running as cai-ocr.
    with pytest.raises(RuntimeError, match="does not exist"):
        probe._write_probe_manifest(
            manifest_file, [tmp_path / "missing.txt"], verified_by="cai-backend", now_utc=t0
        )
    with pytest.raises(RuntimeError, match="non-empty"):
        probe._write_probe_manifest(
            manifest_file, [empty], verified_by="cai-backend", now_utc=t0
        )
    with pytest.raises(RuntimeError, match="absolute"):
        probe._write_probe_manifest(
            manifest_file, [Path("relative-probe.txt")], verified_by="cai-backend", now_utc=t0
        )
    with pytest.raises(RuntimeError, match="symlink/reparse"):
        probe._write_probe_manifest(
            manifest_file, [symlink_probe], verified_by="cai-backend", now_utc=t0
        )
    with pytest.raises(RuntimeError, match="owning account"):
        probe._write_probe_manifest(
            manifest_file, [synthetic_a], verified_by="cai-ocr", now_utc=t0
        )

    # Phase 1 succeeds as owner and returns exact raw-byte manifest SHA-256.
    doc, manifest_sha = probe._write_probe_manifest(
        manifest_file, [synthetic_a, synthetic_b], verified_by="cai-backend", now_utc=t0
    )
    assert len(doc["probes"]) == 2
    assert b"\r" not in manifest_file.read_bytes()
    assert manifest_sha == hashlib.sha256(manifest_file.read_bytes()).hexdigest()

    # Phase 2 refuses a writable manifest (proving restricted-account write protection).
    with pytest.raises(RuntimeError, match="writable"):
        probe._load_probe_manifest(
            manifest_file,
            expected_sha256=manifest_sha,
            restricted_user="cai-ocr",
            enforce_read_only=True,
        )

    # Simulate read-only protection on manifest (open("r+b") -> Access Denied).
    orig_open = Path.open

    def deny_manifest_write(self, mode="r", *args, **kwargs):
        if self == manifest_file and "+" in mode:
            raise PermissionError(errno.EACCES, "Access is denied", str(self))
        return orig_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_manifest_write)

    # This is a simulated account lifecycle, not real NTFS evidence. On Windows
    # exercise the actual manifest policy against simulated DACL observations
    # before moving on to the hash and role checks. Never patch the policy itself.
    if os.name == "nt":
        def read_manifest_dacl(path):
            assert path == manifest_file
            return [], False

        monkeypatch.setattr(probe, "_read_windows_dacl", read_manifest_dacl)
        with pytest.raises(RuntimeError, match="DACL is not protected"):
            probe._load_probe_manifest(
                manifest_file, expected_sha256=manifest_sha, restricted_user="cai-ocr"
            )

        def read_broad_write_dacl(path):
            assert path == manifest_file
            return [("S-1-1-0", 0x00040000, 0)], True  # Everyone / WRITE_DAC

        monkeypatch.setattr(probe, "_read_windows_dacl", read_broad_write_dacl)
        with pytest.raises(RuntimeError, match="write/mutate rights to broad SID"):
            probe._load_probe_manifest(
                manifest_file, expected_sha256=manifest_sha, restricted_user="cai-ocr"
            )

        def read_protected_manifest_dacl(path):
            assert path == manifest_file
            return [("S-1-5-18", 0x001F01FF, 0)], True  # SYSTEM only

        monkeypatch.setattr(probe, "_read_windows_dacl", read_protected_manifest_dacl)

    # Phase 2 rejects wrong/missing manifest SHA-256, tampered content, and self-attestation.
    with pytest.raises(RuntimeError, match="64-char"):
        probe._load_probe_manifest(
            manifest_file, expected_sha256="not-a-sha", restricted_user="cai-ocr"
        )
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        probe._load_probe_manifest(
            manifest_file, expected_sha256="0" * 64, restricted_user="cai-ocr"
        )
    with pytest.raises(RuntimeError, match="self-attested"):
        probe._load_probe_manifest(
            manifest_file, expected_sha256=manifest_sha, restricted_user="cai-backend"
        )

    # Phase 2 loads bound, read-only owner manifest cleanly.
    loaded_doc, loaded_sha = probe._load_probe_manifest(
        manifest_file, expected_sha256=manifest_sha, restricted_user="cai-ocr"
    )
    assert loaded_sha == manifest_sha
    assert loaded_doc["run_id"] == doc["run_id"]

    # Phase 2 records a PROVISIONAL observation bound to run_id and manifest_sha.
    obs, obs_sha = probe._write_observation(
        observation_file,
        run_id=loaded_doc["run_id"],
        manifest_sha256=loaded_sha,
        restricted_user="cai-ocr",
        storage_root=tmp_path / "docs",
        storage_key=f"{uuid.uuid4()}/{uuid.uuid4()}.bin",
        storage_sha256="a" * 64,
        storage_size=123,
        probe_results=[
            {"path": str(synthetic_a.resolve()), "outcome": "owner_verified_parent_denied"},
            {"path": str(synthetic_b.resolve()), "outcome": "file_level_denied"},
        ],
        now_utc=t0 + timedelta(seconds=10),
    )
    assert obs["status"] == "PROVISIONAL"

    # Phase 3 owner post-check passes ONLY when manifest, observation, freshness,
    # and post-run synthetic probe digests all match.
    summary = probe._finalize_evidence(
        manifest_file,
        expected_manifest_sha256=manifest_sha,
        observation_path=observation_file,
        expected_observation_sha256=obs_sha,
        owner_user="cai-backend",
        now_utc=t0 + timedelta(seconds=20),
    )
    assert summary["run_id"] == doc["run_id"]
    assert summary["probe_count"] == 2

    # Phase 3 rejects tampered/mismatched observation SHA-256.
    with pytest.raises(RuntimeError, match="Observation SHA-256 mismatch"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256="0" * 64,
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects wrong owner / restricted account attempting finalization.
    with pytest.raises(RuntimeError, match="created by"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256=obs_sha,
            owner_user="cai-ocr",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects stale evidence exceeding max_age_seconds.
    with pytest.raises(RuntimeError, match="stale"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256=obs_sha,
            owner_user="cai-backend",
            max_age_seconds=60,
            now_utc=t0 + timedelta(seconds=120),
        )

    # Phase 3 rejects replayed observation with mismatched run_id.
    replayed_obs = tmp_path / "replayed-obs.json"
    tampered = dict(obs)
    tampered["run_id"] = "f" * 32
    replayed_bytes = json.dumps(tampered).encode("utf-8")
    replayed_obs.write_bytes(replayed_bytes)
    with pytest.raises(RuntimeError, match="run_id"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=replayed_obs,
            expected_observation_sha256=hashlib.sha256(replayed_bytes).hexdigest(),
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects observation predating manifest creation.
    early_obs = tmp_path / "early-obs.json"
    tampered_early = dict(obs)
    tampered_early["observed_at_utc"] = (t0 - timedelta(seconds=30)).isoformat()
    early_bytes = json.dumps(tampered_early).encode("utf-8")
    early_obs.write_bytes(early_bytes)
    with pytest.raises(RuntimeError, match="predates"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=early_obs,
            expected_observation_sha256=hashlib.sha256(early_bytes).hexdigest(),
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects incomplete probe coverage in observation.
    partial_obs = tmp_path / "partial-obs.json"
    tampered_partial = dict(obs)
    tampered_partial["probe_results"] = [obs["probe_results"][0]]
    partial_bytes = json.dumps(tampered_partial).encode("utf-8")
    partial_obs.write_bytes(partial_bytes)
    with pytest.raises(RuntimeError, match="do not exactly match"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=partial_obs,
            expected_observation_sha256=hashlib.sha256(partial_bytes).hexdigest(),
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects a probe modified between pre-check and post-check.
    synthetic_b.write_bytes(b"tampered-after-precheck!\n")
    with pytest.raises(RuntimeError, match="changed between pre-check and post-check"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256=obs_sha,
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects a probe replaced by a symlink between pre-check and post-check.
    decoy = tmp_path / "decoy-identical.txt"
    decoy.write_bytes(b"synthetic-key-probe-only\n")
    synthetic_b.unlink()
    synthetic_b.symlink_to(decoy)
    with pytest.raises(RuntimeError, match="symlink/reparse"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256=obs_sha,
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )

    # Phase 3 rejects a probe deleted between pre-check and post-check.
    synthetic_b.unlink()
    with pytest.raises(RuntimeError, match="does not exist"):
        probe._finalize_evidence(
            manifest_file,
            expected_manifest_sha256=manifest_sha,
            observation_path=observation_file,
            expected_observation_sha256=obs_sha,
            owner_user="cai-backend",
            now_utc=t0 + timedelta(seconds=20),
        )
