"""Owner-run Windows probe for the separate ``cai-ocr`` account.

Two-step workflow when protected parent directories deny ``cai-ocr`` even
directory traversal/attribute access (the strongest NTFS isolation):

1. As the backend-owning account (NOT ``cai-ocr``), verify existing synthetic,
   non-sensitive probe files (never real keys or clinical files) and write a
   small existence manifest::

       python scripts/verify_c2_restricted_storage.py ^
           --write-probe-manifest D:\\cai-private\\probe-manifest.json ^
           --deny-read D:\\cai-private\\db\\probe.db ^
           --deny-read D:\\cai-ai\\bundles\\probe.bin ^
           --deny-read D:\\cai-ai\\signing-keys\\probe.key ^
           --deny-read D:\\cai-research\\probe.txt

2. As the restricted ``cai-ocr`` account, verify the store's Windows DACL
   policy, read one known stored blob with its recorded digest/size, prove
   ``cai-ocr`` cannot create a file in the private root, and prove it cannot
   read any probe file listed in ``--deny-read-manifest`` (and/or direct
   ``--deny-read`` when the parent directory allows attribute inspection).

This is an owner-local check and is NOT evidence until the owner captures its
output on native Windows.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import secrets
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.term1_c2_documents.storage import (  # noqa: E402
    PrivateDocStore,
    _is_reparse_or_symlink,
)

_MANIFEST_VERSION = "cardioassist.restricted_probe_manifest/v1"


def _is_access_denied(error: OSError) -> bool:
    return (
        isinstance(error, PermissionError)
        or error.errno in (errno.EACCES, errno.EPERM)
        or getattr(error, "winerror", None) == 5
    )


def _is_sha256_hex(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(ch in "0123456789abcdef" for ch in value)
    )


def _canonical_probe_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _windows_token_username() -> str:
    buffer = ctypes.create_unicode_buffer(512)
    size = ctypes.c_ulong(len(buffer))
    if not ctypes.windll.advapi32.GetUserNameW(buffer, ctypes.byref(size)):
        raise OSError(ctypes.get_last_error(), "GetUserNameW failed")
    return buffer.value.rsplit("\\", 1)[-1]


def _write_probe_manifest(
    manifest_path: Path, probe_paths: list[Path], *, verified_by: str
) -> dict:
    """Owner-side preflight: verify each synthetic probe exists and record proof."""
    if not verified_by or not verified_by.strip():
        raise RuntimeError("Owner username could not be determined for probe manifest.")
    if not probe_paths:
        raise RuntimeError(
            "Supply one or more existing synthetic --deny-read probe files to record."
        )
    probes: list[dict] = []
    seen: set[str] = set()
    for raw_path in probe_paths:
        if not raw_path.is_absolute():
            raise RuntimeError(f"Probe path must be absolute: {raw_path}")
        for ancestor in (raw_path, *raw_path.parents):
            if _is_reparse_or_symlink(ancestor):
                raise RuntimeError(
                    f"Probe path must not traverse a symlink/reparse point: {raw_path}"
                )
        try:
            info = os.lstat(raw_path)
        except FileNotFoundError as error:
            raise RuntimeError(f"Synthetic probe file does not exist: {raw_path}") from error
        except OSError as error:
            raise RuntimeError(f"Cannot inspect synthetic probe file: {raw_path}") from error
        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError(f"Synthetic probe path is not a regular file: {raw_path}")
        if info.st_size <= 0:
            raise RuntimeError(
                f"Synthetic probe file must be non-empty (at least 1 byte): {raw_path}"
            )
        resolved = raw_path.resolve()
        key = _canonical_probe_key(resolved)
        if key in seen:
            continue
        seen.add(key)
        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        probes.append(
            {
                "path": str(resolved),
                "size": int(info.st_size),
                "sha256": digest,
            }
        )
    document = {
        "manifest_version": _MANIFEST_VERSION,
        "verified_by": verified_by,
        "probes": probes,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return document


def _load_probe_manifest(
    manifest_path: Path, *, restricted_user: str
) -> list[Path]:
    """Load and validate an owner-verified probe manifest for ``restricted_user``."""
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Cannot read probe manifest {manifest_path}: {error}") from error
    if not isinstance(document, dict) or document.get("manifest_version") != _MANIFEST_VERSION:
        raise RuntimeError(f"Unsupported or malformed probe manifest: {manifest_path}")
    verified_by = document.get("verified_by")
    if not isinstance(verified_by, str) or not verified_by.strip():
        raise RuntimeError("Probe manifest is missing owner verified_by identity.")
    if verified_by.strip().casefold() == restricted_user.strip().casefold():
        raise RuntimeError(
            f"Probe manifest cannot be self-attested by restricted account {restricted_user!r}."
        )
    raw_probes = document.get("probes")
    if not isinstance(raw_probes, list) or not raw_probes:
        raise RuntimeError("Probe manifest contains no verified synthetic probe entries.")
    paths: list[Path] = []
    for entry in raw_probes:
        if not isinstance(entry, dict):
            raise RuntimeError("Malformed probe manifest entry.")
        raw_path = entry.get("path")
        size = entry.get("size")
        digest = entry.get("sha256")
        if not isinstance(raw_path, str) or not Path(raw_path).is_absolute():
            raise RuntimeError(f"Probe manifest path must be absolute: {raw_path!r}")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise RuntimeError(f"Probe manifest size must be a positive integer: {raw_path!r}")
        if not _is_sha256_hex(digest):
            raise RuntimeError(f"Probe manifest sha256 must be lowercase hex: {raw_path!r}")
        paths.append(Path(raw_path))
    return paths


def _assert_read_denied(path: Path, *, owner_verified: bool = False) -> str:
    """Verify ``path`` cannot be read by the restricted account.

    A missing file is NEVER treated as a PASS. When ``path.stat()`` itself
    fails with Access Denied (e.g., because the protected parent directory
    denies traversal/attribute reads to ``cai-ocr``), the probe ALSO confirms
    ``open("rb")`` returns Access Denied and accepts the result ONLY when
    ``owner_verified=True`` (backed by an owner-generated probe manifest).
    """
    try:
        info = path.stat()
    except FileNotFoundError as error:
        raise RuntimeError(f"Sensitive probe file does not exist: {path}") from error
    except OSError as error:
        if _is_access_denied(error):
            # Confirm open() is also denied (never silently readable) and
            # require owner-side existence proof so a typo inside an
            # inaccessible directory can never produce a false PASS.
            try:
                with path.open("rb") as handle:
                    handle.read(1)
            except FileNotFoundError as open_error:
                raise RuntimeError(
                    f"Sensitive probe file does not exist: {path}"
                ) from open_error
            except OSError as open_error:
                if not _is_access_denied(open_error):
                    raise RuntimeError(
                        f"Probe could not distinguish read denial for {path}"
                    ) from open_error
            else:
                raise RuntimeError(
                    f"Restricted account unexpectedly read sensitive file: {path}"
                )
            if owner_verified:
                print(
                    f"PASS denied-read (parent/attribute denied, owner-verified): {path.name}"
                )
                return "owner_verified_parent_denied"
            raise RuntimeError(
                f"Probe could not verify an existing file at {path} because stat() "
                f"returned access denied (inaccessible parent directory). Run "
                f"--write-probe-manifest as the owning account over existing "
                f"synthetic probe files first, then pass --deny-read-manifest."
            ) from error
        raise RuntimeError(f"Probe could not verify an existing file at {path}") from error

    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError(f"Sensitive probe path is not a regular file: {path}")
    if info.st_size <= 0:
        raise RuntimeError(
            f"Sensitive probe file is empty (use a non-empty synthetic probe): {path}"
        )
    try:
        with path.open("rb") as handle:
            handle.read(1)
    except OSError as error:
        if _is_access_denied(error):
            print(f"PASS denied-read (file-level): {path.name}")
            return "file_level_denied"
        raise RuntimeError(f"Probe could not distinguish read denial for {path}") from error
    raise RuntimeError(f"Restricted account unexpectedly read sensitive file: {path}")


def _assert_root_write_denied(root: Path) -> None:
    probe = root / f".cai-ocr-write-probe-{secrets.token_hex(8)}"
    try:
        handle = probe.open("xb")
    except OSError as error:
        if _is_access_denied(error):
            print("PASS denied-write: private document root")
            return
        raise RuntimeError("Probe could not distinguish document-root write denial") from error

    # Successful exclusive creation already proves that the account can mutate
    # the root. Attempt to remove the marker for hygiene, but report FAIL even if
    # a later data write would itself be denied.
    try:
        with handle:
            handle.write(b"probe")
    except OSError:
        pass
    try:
        probe.unlink(missing_ok=True)
    except OSError:
        pass
    raise RuntimeError("Restricted account unexpectedly created a file in the private root")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-probe-manifest",
        type=Path,
        default=None,
        help=(
            "Owner-account preflight mode: verify each existing synthetic "
            "--deny-read probe file and write a JSON manifest for cai-ocr."
        ),
    )
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--storage-key", default=None)
    parser.add_argument("--sha256", default=None)
    parser.add_argument("--size", type=int, default=None)
    parser.add_argument("--expected-user", default="cai-ocr")
    parser.add_argument(
        "--deny-read", action="append", default=[], type=Path,
        help="Existing synthetic DB/bundle/key/research probe file; repeatable.",
    )
    parser.add_argument(
        "--deny-read-manifest",
        type=Path,
        default=None,
        help="Owner-verified probe manifest written by --write-probe-manifest.",
    )
    args = parser.parse_args()

    if os.name != "nt":
        raise RuntimeError("This procedure must run on native Windows.")
    actual_user = _windows_token_username()

    if args.write_probe_manifest is not None:
        if actual_user.casefold() == args.expected_user.casefold():
            raise RuntimeError(
                f"Run --write-probe-manifest as the owning account, not {args.expected_user!r}."
            )
        doc = _write_probe_manifest(
            args.write_probe_manifest, args.deny_read, verified_by=actual_user
        )
        print(
            f"PASS probe-manifest: {len(doc['probes'])} existing synthetic probes "
            f"verified by {actual_user} -> {args.write_probe_manifest}"
        )
        return 0

    if actual_user.casefold() != args.expected_user.casefold():
        raise RuntimeError(
            f"Expected restricted account {args.expected_user!r}; "
            f"current account is {actual_user.casefold()!r}."
        )
    if args.root is None or not args.storage_key or not args.sha256 or args.size is None:
        raise RuntimeError("--root, --storage-key, --sha256 and --size are required.")
    if not _is_sha256_hex(args.sha256):
        raise RuntimeError("--sha256 must be lowercase SHA-256 hex.")
    if args.size <= 0:
        raise RuntimeError("--size must be positive.")

    owner_verified_paths: list[Path] = []
    if args.deny_read_manifest is not None:
        owner_verified_paths = _load_probe_manifest(
            args.deny_read_manifest, restricted_user=actual_user
        )
    verified_keys = {_canonical_probe_key(p) for p in owner_verified_paths}

    ordered_probes: list[tuple[Path, bool]] = []
    seen_keys: set[str] = set()
    for path in owner_verified_paths:
        key = _canonical_probe_key(path)
        if key not in seen_keys:
            seen_keys.add(key)
            ordered_probes.append((path, True))
    for path in args.deny_read:
        key = _canonical_probe_key(path)
        if key not in seen_keys:
            seen_keys.add(key)
            ordered_probes.append((path, key in verified_keys))
    if not ordered_probes:
        raise RuntimeError(
            "Supply existing synthetic --deny-read probe files or --deny-read-manifest "
            "for DB, AI and research roots."
        )

    store = PrivateDocStore(args.root, read_only=True)
    blob = store.read_verified(
        args.storage_key, expected_sha256=args.sha256, expected_size=args.size
    )
    if hashlib.sha256(blob).hexdigest() != args.sha256:
        raise RuntimeError("Read-only blob digest did not match the expected identity.")
    print(f"PASS read-verified: {args.storage_key}")
    _assert_root_write_denied(store.root)
    for path, owner_verified in ordered_probes:
        _assert_read_denied(path, owner_verified=owner_verified)
    print(f"PASS restricted-account: {actual_user.casefold()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 - concise operator-facing failure
        print(f"FAIL restricted-storage probe: {error}", file=sys.stderr)
        raise SystemExit(1) from error
