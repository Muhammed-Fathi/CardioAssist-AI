"""Owner-controlled Windows probe for the separate ``cai-ocr`` account.

Bounded three-phase evidence lifecycle using **synthetic probe files only**
(never real keys, databases, or clinical records):

1. **Owner pre-check** (run as owning account, NOT ``cai-ocr``): verifies every
   existing non-empty synthetic probe file on disk (regular file, non-reparse,
   size and SHA-256) and emits a run-bound manifest plus its exact raw-byte
   ``MANIFEST_SHA256``::

       python scripts/verify_c2_restricted_storage.py ^
           --write-probe-manifest D:\\cai-private\\probe-manifest.json ^
           --deny-read D:\\cai-private\\db\\probe.db ^
           --deny-read D:\\cai-ai\\bundles\\probe.bin ^
           --deny-read D:\\cai-ai\\signing-keys\\probe.key ^
           --deny-read D:\\cai-research\\probe.txt

   The owner then protects ``probe-manifest.json`` read-only for ``cai-ocr``
   (no write/modify/delete rights for ``cai-ocr`` or broad principals).

2. **Restricted-account provisional probe** (run as ``cai-ocr``): binds the
   exact ``--manifest-sha256``, verifies the manifest cannot be modified by
   ``cai-ocr``, verifies the private document root DACL and read-only blob
   access, proves root write denial, proves read denial on every listed probe,
   and writes a **PROVISIONAL** observation file (never final acceptance on its
   own when parent directories deny ``stat()``)::

       runas /user:cai-ocr "python scripts\\verify_c2_restricted_storage.py ^
           --root D:\\cai-private\\documents --storage-key <key> ^
           --sha256 <blob-sha256> --size <bytes> ^
           --deny-read-manifest D:\\cai-private\\probe-manifest.json ^
           --manifest-sha256 <manifest-sha256> ^
           --write-observation D:\\cai-private\\probe-observation.json"

3. **Owner post-check & finalization** (run as owning account immediately after
   Phase 2): verifies exact manifest SHA-256, run ID, freshness window, complete
   1:1 probe coverage, and re-verifies on disk that EVERY synthetic probe file
   still exists with the exact pre-check byte size and SHA-256 before emitting
   final owner-verified evidence::

       python scripts/verify_c2_restricted_storage.py ^
           --finalize-evidence ^
           --deny-read-manifest D:\\cai-private\\probe-manifest.json ^
           --manifest-sha256 <manifest-sha256> ^
           --observation D:\\cai-private\\probe-observation.json ^
           --observation-sha256 <observation-sha256>

This is an owner-local procedure and is NOT evidence until the owner captures
all three phases on native Windows.
"""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timedelta, timezone
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.term1_c2_documents.storage import (  # noqa: E402
    PrivateDocStore,
    _BROAD_SIDS,
    _is_reparse_or_symlink,
    _read_windows_dacl,
)

_MANIFEST_VERSION = "cardioassist.restricted_probe_manifest/v2"
_OBSERVATION_VERSION = "cardioassist.restricted_probe_observation/v1"
_RUN_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_VALID_DENY_OUTCOMES = frozenset({"file_level_denied", "owner_verified_parent_denied"})
_DEFAULT_MAX_AGE_SECONDS = 1800
_CLOCK_SKEW_SECONDS = 5
_WRITE_OR_MUTATE_RIGHTS = (
    0x00000002  # FILE_WRITE_DATA
    | 0x00000004  # FILE_APPEND_DATA
    | 0x00000010  # FILE_WRITE_EA
    | 0x00010000  # DELETE
    | 0x00040000  # WRITE_DAC
    | 0x00080000  # WRITE_OWNER
    | 0x10000000  # GENERIC_ALL
    | 0x40000000  # GENERIC_WRITE
)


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


def _assert_no_reparse_ancestors(path: Path, *, label: str) -> None:
    for ancestor in (path, *path.parents):
        if _is_reparse_or_symlink(ancestor):
            raise RuntimeError(
                f"{label} must not traverse a symlink/reparse point: {path}"
            )


def _parse_utc_timestamp(value: object, *, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"Missing UTC timestamp for {label}.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise RuntimeError(f"Malformed ISO-8601 timestamp for {label}: {value!r}") from error
    if parsed.tzinfo is None:
        raise RuntimeError(f"Timestamp for {label} must include explicit UTC offset.")
    return parsed.astimezone(timezone.utc)


def _windows_token_username() -> str:
    buffer = ctypes.create_unicode_buffer(512)
    size = ctypes.c_ulong(len(buffer))
    if not ctypes.windll.advapi32.GetUserNameW(buffer, ctypes.byref(size)):
        raise OSError(ctypes.get_last_error(), "GetUserNameW failed")
    return buffer.value.rsplit("\\", 1)[-1]


def _inspect_existing_synthetic_probe(raw_path: Path) -> tuple[Path, int, str]:
    """Verify one existing non-empty regular synthetic probe file as the owner."""
    if not raw_path.is_absolute():
        raise RuntimeError(f"Probe path must be absolute: {raw_path}")
    _assert_no_reparse_ancestors(raw_path, label="Synthetic probe path")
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
    _assert_no_reparse_ancestors(resolved, label="Resolved synthetic probe path")
    data = resolved.read_bytes()
    if len(data) != int(info.st_size):
        raise RuntimeError(f"Synthetic probe changed size while reading: {raw_path}")
    digest = hashlib.sha256(data).hexdigest()
    return resolved, len(data), digest


def _write_probe_manifest(
    manifest_path: Path,
    probe_paths: list[Path],
    *,
    verified_by: str,
    expected_restricted_user: str = "cai-ocr",
    now_utc: datetime | None = None,
) -> tuple[dict, str]:
    """Phase 1 (owner pre-check): verify synthetic probes and bind manifest SHA-256."""
    if not verified_by or not verified_by.strip():
        raise RuntimeError("Owner username could not be determined for probe manifest.")
    if not expected_restricted_user or not expected_restricted_user.strip():
        raise RuntimeError("expected_restricted_user must be non-empty.")
    if verified_by.strip().casefold() == expected_restricted_user.strip().casefold():
        raise RuntimeError(
            f"Run --write-probe-manifest as the owning account, not {expected_restricted_user!r}."
        )
    if not probe_paths:
        raise RuntimeError(
            "Supply one or more existing synthetic --deny-read probe files to record."
        )
    if not manifest_path.is_absolute():
        raise RuntimeError(f"Manifest path must be absolute: {manifest_path}")
    _assert_no_reparse_ancestors(manifest_path, label="Probe manifest path")

    probes: list[dict] = []
    seen: set[str] = set()
    for raw_path in probe_paths:
        resolved, size, digest = _inspect_existing_synthetic_probe(raw_path)
        key = _canonical_probe_key(resolved)
        if key in seen:
            continue
        seen.add(key)
        probes.append({"path": str(resolved), "size": size, "sha256": digest})

    created_at = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    document = {
        "manifest_version": _MANIFEST_VERSION,
        "run_id": secrets.token_hex(16),
        "created_at_utc": created_at.isoformat(),
        "verified_by": verified_by.strip(),
        "expected_restricted_user": expected_restricted_user.strip(),
        "probes": probes,
    }
    encoded = (
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_bytes(encoded)
    manifest_sha256 = hashlib.sha256(encoded).hexdigest()
    return document, manifest_sha256


def _assert_manifest_protected_against_restricted_write(manifest_path: Path) -> None:
    """Prove the restricted account cannot modify ``manifest_path`` on disk."""
    try:
        handle = manifest_path.open("r+b")
    except OSError as error:
        if not _is_access_denied(error):
            raise RuntimeError(
                f"Could not verify read-only protection on probe manifest {manifest_path}: {error}"
            ) from error
    else:
        handle.close()
        raise RuntimeError(
            f"Probe manifest {manifest_path} is writable by the restricted account; "
            f"protect it read-only before running the restricted-account probe."
        )

    if os.name == "nt":
        aces, dacl_protected = _read_windows_dacl(manifest_path)
        if not dacl_protected:
            raise RuntimeError(
                f"Probe manifest {manifest_path} DACL is not protected against inheritance."
            )
        for sid, mask, ace_type in aces:
            if ace_type == 0 and sid in _BROAD_SIDS and (mask & _WRITE_OR_MUTATE_RIGHTS):
                raise RuntimeError(
                    f"Probe manifest {manifest_path} grants write/mutate rights to broad SID {sid}."
                )


def _load_probe_manifest(
    manifest_path: Path,
    *,
    expected_sha256: str,
    restricted_user: str | None = None,
    owner_user: str | None = None,
    enforce_read_only: bool = True,
) -> tuple[dict, str]:
    """Load a manifest strictly bound by raw-byte SHA-256 and role identity."""
    if not _is_sha256_hex(expected_sha256):
        raise RuntimeError(
            "--manifest-sha256 must be the exact 64-char lowercase SHA-256 printed by --write-probe-manifest."
        )
    if not manifest_path.is_absolute():
        raise RuntimeError(f"Manifest path must be absolute: {manifest_path}")
    _assert_no_reparse_ancestors(manifest_path, label="Probe manifest path")
    if enforce_read_only:
        _assert_manifest_protected_against_restricted_write(manifest_path)

    try:
        raw_bytes = manifest_path.read_bytes()
    except OSError as error:
        raise RuntimeError(f"Cannot read probe manifest {manifest_path}: {error}") from error
    actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha256 != expected_sha256:
        raise RuntimeError(
            f"Probe manifest SHA-256 mismatch: expected {expected_sha256}, observed {actual_sha256}."
        )
    try:
        document = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise RuntimeError(f"Cannot parse probe manifest {manifest_path}: {error}") from error
    if not isinstance(document, dict) or document.get("manifest_version") != _MANIFEST_VERSION:
        raise RuntimeError(f"Unsupported or malformed probe manifest: {manifest_path}")
    run_id = document.get("run_id")
    if not isinstance(run_id, str) or not _RUN_ID_RE.match(run_id):
        raise RuntimeError("Probe manifest has an invalid run_id.")
    _parse_utc_timestamp(document.get("created_at_utc"), label="manifest.created_at_utc")

    verified_by = document.get("verified_by")
    expected_restricted = document.get("expected_restricted_user")
    if not isinstance(verified_by, str) or not verified_by.strip():
        raise RuntimeError("Probe manifest is missing owner verified_by identity.")
    if not isinstance(expected_restricted, str) or not expected_restricted.strip():
        raise RuntimeError("Probe manifest is missing expected_restricted_user identity.")
    if verified_by.strip().casefold() == expected_restricted.strip().casefold():
        raise RuntimeError("Probe manifest verified_by and expected_restricted_user cannot match.")
    if restricted_user is not None:
        if verified_by.strip().casefold() == restricted_user.strip().casefold():
            raise RuntimeError(
                f"Probe manifest cannot be self-attested by restricted account {restricted_user!r}."
            )
        if expected_restricted.strip().casefold() != restricted_user.strip().casefold():
            raise RuntimeError(
                f"Probe manifest expects restricted account {expected_restricted!r}, "
                f"not {restricted_user!r}."
            )
    if owner_user is not None:
        if owner_user.strip().casefold() != verified_by.strip().casefold():
            raise RuntimeError(
                f"Probe manifest was created by {verified_by!r}, not current owner {owner_user!r}."
            )
        if owner_user.strip().casefold() == expected_restricted.strip().casefold():
            raise RuntimeError(
                f"Finalize must run as the owning account, not {expected_restricted!r}."
            )

    raw_probes = document.get("probes")
    if not isinstance(raw_probes, list) or not raw_probes:
        raise RuntimeError("Probe manifest contains no verified synthetic probe entries.")
    seen_keys: set[str] = set()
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
        key = _canonical_probe_key(Path(raw_path))
        if key in seen_keys:
            raise RuntimeError(f"Duplicate probe entry in manifest: {raw_path!r}")
        seen_keys.add(key)
    return document, actual_sha256


def _assert_read_denied(path: Path, *, owner_verified: bool = False) -> str:
    """Verify ``path`` cannot be read by the restricted account.

    A missing file is NEVER treated as a PASS. When ``path.stat()`` itself
    fails with Access Denied (e.g., because the protected parent directory
    denies traversal/attribute reads to ``cai-ocr``), the probe ALSO confirms
    ``open("rb")`` returns Access Denied and records a **provisional**
    parent-denied observation ONLY when ``owner_verified=True`` (backed by a
    hash-bound, read-only owner manifest that must later pass owner post-check
    via ``--finalize-evidence``).
    """
    try:
        info = path.stat()
    except FileNotFoundError as error:
        raise RuntimeError(f"Sensitive probe file does not exist: {path}") from error
    except OSError as error:
        if _is_access_denied(error):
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
                    f"PROVISIONAL denied-read (parent/attribute denied; requires owner post-check): "
                    f"{path.name}"
                )
                return "owner_verified_parent_denied"
            raise RuntimeError(
                f"Probe could not verify an existing file at {path} because stat() "
                f"returned access denied (inaccessible parent directory). Run "
                f"--write-probe-manifest as the owning account over existing "
                f"synthetic probe files first, protect the manifest read-only, "
                f"pass --deny-read-manifest and --manifest-sha256, then run "
                f"--finalize-evidence as the owning account."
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


def _write_observation(
    observation_path: Path,
    *,
    run_id: str,
    manifest_sha256: str,
    restricted_user: str,
    storage_root: Path,
    storage_key: str,
    storage_sha256: str,
    storage_size: int,
    probe_results: list[dict[str, str]],
    now_utc: datetime | None = None,
) -> tuple[dict, str]:
    """Write a Phase 2 PROVISIONAL observation JSON record for owner finalization."""
    if not observation_path.is_absolute():
        raise RuntimeError(f"Observation path must be absolute: {observation_path}")
    _assert_no_reparse_ancestors(observation_path, label="Observation path")
    observed_at = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    record = {
        "observation_version": _OBSERVATION_VERSION,
        "status": "PROVISIONAL",
        "run_id": run_id,
        "manifest_sha256": manifest_sha256,
        "restricted_user": restricted_user.strip().casefold(),
        "observed_at_utc": observed_at.isoformat(),
        "storage_root": str(storage_root),
        "storage_key": storage_key,
        "storage_sha256": storage_sha256,
        "storage_size": int(storage_size),
        "root_write_denied": True,
        "probe_results": probe_results,
    }
    encoded = (
        json.dumps(record, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")
    observation_path.parent.mkdir(parents=True, exist_ok=True)
    observation_path.write_bytes(encoded)
    return record, hashlib.sha256(encoded).hexdigest()


def _finalize_evidence(
    manifest_path: Path,
    *,
    expected_manifest_sha256: str,
    observation_path: Path,
    expected_observation_sha256: str,
    owner_user: str,
    max_age_seconds: int = _DEFAULT_MAX_AGE_SECONDS,
    now_utc: datetime | None = None,
) -> dict:
    """Phase 3 (owner post-check): verify run binding, freshness, and post-run probe digests."""
    if max_age_seconds <= 0:
        raise RuntimeError("--max-age-seconds must be positive.")
    if not _is_sha256_hex(expected_observation_sha256):
        raise RuntimeError(
            "--observation-sha256 must be the exact 64-char lowercase SHA-256 printed by Phase 2."
        )
    manifest, manifest_sha256 = _load_probe_manifest(
        manifest_path,
        expected_sha256=expected_manifest_sha256,
        owner_user=owner_user,
        enforce_read_only=False,
    )
    if not observation_path.is_absolute():
        raise RuntimeError(f"Observation path must be absolute: {observation_path}")
    _assert_no_reparse_ancestors(observation_path, label="Observation path")
    try:
        obs_raw_bytes = observation_path.read_bytes()
    except OSError as error:
        raise RuntimeError(
            f"Cannot read observation file {observation_path}: {error}"
        ) from error
    actual_obs_sha256 = hashlib.sha256(obs_raw_bytes).hexdigest()
    if actual_obs_sha256 != expected_observation_sha256:
        raise RuntimeError(
            f"Observation SHA-256 mismatch: expected {expected_observation_sha256}, observed {actual_obs_sha256}."
        )
    try:
        observation = json.loads(obs_raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise RuntimeError(
            f"Cannot parse observation file {observation_path}: {error}"
        ) from error
    if not isinstance(observation, dict) or observation.get("observation_version") != _OBSERVATION_VERSION:
        raise RuntimeError(f"Unsupported or malformed observation file: {observation_path}")
    if observation.get("status") != "PROVISIONAL":
        raise RuntimeError("Observation record must carry status='PROVISIONAL'.")
    if observation.get("run_id") != manifest["run_id"]:
        raise RuntimeError(
            "Observation run_id does not match the owner manifest (possible stale or replayed evidence)."
        )
    if observation.get("manifest_sha256") != manifest_sha256:
        raise RuntimeError("Observation manifest_sha256 does not match the bound manifest.")

    expected_restricted = manifest["expected_restricted_user"].strip().casefold()
    obs_user = observation.get("restricted_user")
    if not isinstance(obs_user, str) or obs_user.strip().casefold() != expected_restricted:
        raise RuntimeError(
            f"Observation restricted_user {obs_user!r} does not match manifest {expected_restricted!r}."
        )
    if obs_user.strip().casefold() == owner_user.strip().casefold():
        raise RuntimeError("Observation cannot be produced by the owning account.")
    if observation.get("root_write_denied") is not True:
        raise RuntimeError("Observation does not confirm root write denial.")
    if not _is_sha256_hex(observation.get("storage_sha256")):
        raise RuntimeError("Observation is missing a valid storage_sha256.")
    storage_size = observation.get("storage_size")
    if not isinstance(storage_size, int) or isinstance(storage_size, bool) or storage_size <= 0:
        raise RuntimeError("Observation is missing a positive storage_size.")
    if not isinstance(observation.get("storage_key"), str) or not observation["storage_key"].strip():
        raise RuntimeError("Observation is missing storage_key.")

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created_at = _parse_utc_timestamp(manifest["created_at_utc"], label="manifest.created_at_utc")
    observed_at = _parse_utc_timestamp(
        observation.get("observed_at_utc"), label="observation.observed_at_utc"
    )
    skew = timedelta(seconds=_CLOCK_SKEW_SECONDS)
    if observed_at < created_at - skew:
        raise RuntimeError(
            "Observation timestamp predates manifest creation (stale or tampered evidence)."
        )
    if observed_at > now + skew or created_at > now + skew:
        raise RuntimeError("Manifest or observation timestamp lies in the future.")
    if (now - created_at).total_seconds() > max_age_seconds:
        raise RuntimeError(
            f"Evidence manifest is stale (older than {max_age_seconds}s); re-run pre-check."
        )
    if (now - observed_at).total_seconds() > max_age_seconds:
        raise RuntimeError(
            f"Restricted-account observation is stale (older than {max_age_seconds}s); re-run probe."
        )

    raw_results = observation.get("probe_results")
    if not isinstance(raw_results, list) or not raw_results:
        raise RuntimeError("Observation contains no probe_results.")
    observed_by_key: dict[str, str] = {}
    for item in raw_results:
        if not isinstance(item, dict):
            raise RuntimeError("Malformed probe_results entry in observation.")
        item_path = item.get("path")
        outcome = item.get("outcome")
        if not isinstance(item_path, str) or not Path(item_path).is_absolute():
            raise RuntimeError(f"Malformed probe path in observation: {item_path!r}")
        if outcome not in _VALID_DENY_OUTCOMES:
            raise RuntimeError(f"Invalid denial outcome in observation: {outcome!r}")
        key = _canonical_probe_key(Path(item_path))
        if key in observed_by_key:
            raise RuntimeError(f"Duplicate probe result in observation: {item_path!r}")
        observed_by_key[key] = outcome

    expected_by_key = {
        _canonical_probe_key(Path(entry["path"])): entry for entry in manifest["probes"]
    }
    if set(observed_by_key) != set(expected_by_key):
        raise RuntimeError(
            "Observation probe_results do not exactly match the bound manifest probes."
        )

    # Post-run owner verification: every synthetic probe must STILL exist with
    # the exact pre-check byte size and SHA-256 right now.
    for entry in manifest["probes"]:
        probe_path = Path(entry["path"])
        resolved, post_size, post_sha256 = _inspect_existing_synthetic_probe(probe_path)
        if _canonical_probe_key(resolved) != _canonical_probe_key(probe_path):
            raise RuntimeError(f"Synthetic probe path resolved differently post-run: {probe_path}")
        if post_size != entry["size"] or post_sha256 != entry["sha256"]:
            raise RuntimeError(
                f"Synthetic probe changed between pre-check and post-check: {probe_path}"
            )

    return {
        "run_id": manifest["run_id"],
        "manifest_sha256": manifest_sha256,
        "owner_user": owner_user.strip(),
        "restricted_user": expected_restricted,
        "probe_count": len(manifest["probes"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-probe-manifest",
        type=Path,
        default=None,
        help=(
            "Phase 1 (owner pre-check): verify existing non-empty synthetic "
            "--deny-read probe files and write a run-bound JSON manifest."
        ),
    )
    parser.add_argument(
        "--finalize-evidence",
        action="store_true",
        help=(
            "Phase 3 (owner post-check): verify bound manifest, observation, "
            "freshness, and post-run synthetic probe existence/digests."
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
    parser.add_argument(
        "--manifest-sha256",
        default=None,
        help="Exact 64-char SHA-256 of --deny-read-manifest (mandatory with manifest).",
    )
    parser.add_argument(
        "--write-observation",
        type=Path,
        default=None,
        help="Phase 2 output path for the PROVISIONAL restricted-account observation JSON.",
    )
    parser.add_argument(
        "--observation",
        type=Path,
        default=None,
        help="Phase 3 input path to the PROVISIONAL observation JSON produced in Phase 2.",
    )
    parser.add_argument(
        "--observation-sha256",
        default=None,
        help="Exact 64-char SHA-256 of --observation printed by Phase 2 (mandatory with --finalize-evidence).",
    )
    parser.add_argument(
        "--max-age-seconds",
        type=int,
        default=_DEFAULT_MAX_AGE_SECONDS,
        help="Maximum allowed age (seconds) for manifest/observation during --finalize-evidence.",
    )
    args = parser.parse_args()

    if os.name != "nt":
        raise RuntimeError("This procedure must run on native Windows.")
    actual_user = _windows_token_username()

    # Phase 1: owner pre-check manifest creation.
    if args.write_probe_manifest is not None:
        if args.finalize_evidence:
            raise RuntimeError("Use --write-probe-manifest and --finalize-evidence separately.")
        doc, manifest_sha256 = _write_probe_manifest(
            args.write_probe_manifest,
            args.deny_read,
            verified_by=actual_user,
            expected_restricted_user=args.expected_user,
        )
        print(
            f"PASS pre-check manifest: {len(doc['probes'])} existing synthetic probes "
            f"verified by {actual_user} -> {args.write_probe_manifest}"
        )
        print(f"RUN_ID={doc['run_id']}")
        print(f"MANIFEST_SHA256={manifest_sha256}")
        return 0

    # Phase 3: owner post-check and final evidence verification.
    if args.finalize_evidence:
        if (
            args.deny_read_manifest is None
            or not args.manifest_sha256
            or args.observation is None
            or not args.observation_sha256
        ):
            raise RuntimeError(
                "--finalize-evidence requires --deny-read-manifest, --manifest-sha256, "
                "--observation, and --observation-sha256."
            )
        summary = _finalize_evidence(
            args.deny_read_manifest,
            expected_manifest_sha256=args.manifest_sha256,
            observation_path=args.observation,
            expected_observation_sha256=args.observation_sha256,
            owner_user=actual_user,
            max_age_seconds=args.max_age_seconds,
        )
        print(
            f"PASS owner-verified final evidence: run_id={summary['run_id']} "
            f"manifest_sha256={summary['manifest_sha256']} "
            f"probes={summary['probe_count']}/{summary['probe_count']} "
            f"verified pre+post by {summary['owner_user']} "
            f"against restricted account {summary['restricted_user']}"
        )
        return 0

    # Phase 2: restricted-account probe execution.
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

    manifest_doc: dict | None = None
    manifest_sha256: str | None = None
    owner_verified_paths: list[Path] = []
    if args.deny_read_manifest is not None:
        if args.deny_read:
            raise RuntimeError(
                "Do not combine --deny-read-manifest with unbound --deny-read paths; "
                "include all synthetic probes in the Phase 1 manifest."
            )
        if not args.manifest_sha256:
            raise RuntimeError(
                "--manifest-sha256 is required whenever --deny-read-manifest is supplied."
            )
        manifest_doc, manifest_sha256 = _load_probe_manifest(
            args.deny_read_manifest,
            expected_sha256=args.manifest_sha256,
            restricted_user=actual_user,
            enforce_read_only=True,
        )
        owner_verified_paths = [Path(entry["path"]) for entry in manifest_doc["probes"]]
    elif args.manifest_sha256:
        raise RuntimeError("--manifest-sha256 requires --deny-read-manifest.")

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

    probe_results: list[dict[str, str]] = []
    any_parent_denied = False
    for path, owner_verified in ordered_probes:
        outcome = _assert_read_denied(path, owner_verified=owner_verified)
        if outcome == "owner_verified_parent_denied":
            any_parent_denied = True
        probe_results.append({"path": str(path), "outcome": outcome})

    if args.write_observation is not None:
        if manifest_doc is None or manifest_sha256 is None:
            raise RuntimeError("--write-observation requires --deny-read-manifest and --manifest-sha256.")
        _obs, obs_sha256 = _write_observation(
            args.write_observation,
            run_id=manifest_doc["run_id"],
            manifest_sha256=manifest_sha256,
            restricted_user=actual_user,
            storage_root=store.root,
            storage_key=args.storage_key,
            storage_sha256=args.sha256,
            storage_size=args.size,
            probe_results=probe_results,
        )
        print(f"OBSERVATION_PATH={args.write_observation}")
        print(f"OBSERVATION_SHA256={obs_sha256}")

    if manifest_doc is not None or any_parent_denied:
        print(
            f"PROVISIONAL restricted-account observation: {actual_user.casefold()} "
            f"(run_id={manifest_doc['run_id'] if manifest_doc else 'unbound'}, "
            f"manifest_sha256={manifest_sha256 or 'none'}). "
            f"Final acceptance requires owner --finalize-evidence post-check."
        )
    else:
        print(f"PASS file-level restricted-account probe: {actual_user.casefold()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 - concise operator-facing failure
        print(f"FAIL restricted-storage probe: {error}", file=sys.stderr)
        raise SystemExit(1) from error
