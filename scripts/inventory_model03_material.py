#!/usr/bin/env python
"""TERM1-MODEL-03/F02 — owner-local material inventory. READ-ONLY.

Answers one question per artifact: is the thing the route needs present at its
specified location, and if so, was it *verified*? Three states, and no fourth:

    ABSENT_AT_SPECIFIED_LOCATION   -- not there
    PRESENT_NOT_VERIFIED           -- there, but nothing has authenticated it
    VERIFIED                       -- there, and the ACCEPTED verifier accepted it

Hard rules, and each is enforced rather than intended:

* **no key bytes are read.** The producer HMAC key is opened for ownership/permission
  metadata only. ``--signing-key-path`` is never opened for reading: its presence, mode
  and owner are reported, and the key material is left alone. The digest column for a key
  is the literal string ``NOT_READ``, never a hash of its contents.
* **no bundle contents are read.** The bundle directory's entry names and each file's
  size are listed; the files are not opened. ``manifest.json`` is read ONLY because the
  route itself reads it as public material, and even then only its declared
  ``source_sha256`` and acceptance state are reported.
* **nothing is written.** There is no ``--output`` that creates a directory, no repair
  path, no key generation. ``--output`` names one file the operator chooses, and it is
  written only when asked for.
* **the two decisions are separated.** Presence of a key is not authorization to use it,
  and this tool never treats it as one.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

ABSENT = "ABSENT_AT_SPECIFIED_LOCATION"
PRESENT = "PRESENT_NOT_VERIFIED"
VERIFIED = "VERIFIED"
NOT_READ = "NOT_READ"

EXIT_OK = 0
EXIT_INCOMPLETE = 1
EXIT_USAGE = 2


def _emit(report: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    print(text)
    if output is not None:
        output.write_text(text + "\n", encoding="utf-8")


def _describe_file(path: Path, *, read_bytes: bool = False) -> dict[str, Any]:
    """Metadata ONLY. This function never returns file content."""
    record: dict[str, Any] = {"path_kind": "file", "read": NOT_READ}
    try:
        info = path.stat()
    except OSError:
        record["state"] = ABSENT
        return record
    record["state"] = PRESENT
    record["size_bytes"] = int(getattr(info, "st_size", -1))
    record["mode"] = oct(stat.S_IMODE(info.st_mode))
    try:
        record["owner_uid"] = int(info.st_uid)
        record["group_gid"] = int(info.st_gid)
    except (AttributeError, OSError):
        record["owner_uid"] = None
        record["group_gid"] = None
    record["is_reparse_or_symlink"] = bool(path.is_symlink())
    if read_bytes:
        # ONLY for public documents the route reads anyway: a manifest, a marker.
        record["read"] = "PUBLIC_DOCUMENT"
    return record


def _describe_dir(path: Path) -> dict[str, Any]:
    """Entry NAMES and per-file SIZES. Never a file's contents."""
    record: dict[str, Any] = {"path_kind": "directory", "read": NOT_READ}
    if not path.is_dir():
        record["state"] = ABSENT
        return record
    record["state"] = PRESENT
    entries: dict[str, Any] = {}
    try:
        for child in sorted(path.iterdir()):
            if child.is_dir():
                entries[child.name] = {"kind": "directory"}
            else:
                try:
                    entries[child.name] = {"kind": "file",
                                           "size_bytes": int(child.stat().st_size)}
                except OSError:
                    entries[child.name] = {"kind": "file", "size_bytes": None}
    except OSError:
        record["state"] = PRESENT
        record["listing_error"] = True
    record["entries"] = entries
    record["entry_names_only"] = True
    return record


def _manifest_identity(path: Path) -> dict[str, Any]:
    """The manifest's DECLARED identity -- public material, already read by the route."""
    result: dict[str, Any] = {"read": NOT_READ, "state": ABSENT}
    if not path.is_file():
        return result
    result["state"] = PRESENT
    result["read"] = "PUBLIC_DOCUMENT"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:                          # noqa: BLE001 - reported
        result["parse"] = type(error).__name__
        return result
    result["parse"] = "OK"
    authored = document.get("research_authorization") or {}
    result["declared_source_sha256"] = authored.get("expected_source_sha256")
    result["declared_bundle_dir_name"] = document.get("bundle_dir_name")
    result["declared_panel_id"] = document.get("panel_id")
    result["declared_provenance"] = document.get("provenance")
    # the inventory reports the DECLARATION, not a verification of it
    result["verified"] = False
    return result


def inventory(*, bundle_dir: Path | None, trusted_root: Path | None,
              producer_key: Path | None, signing_key: Path | None,
              workspace: Path | None, runtime: Path | None,
              checkout: Path | None) -> dict[str, Any]:
    from term1_ai_worker import empirical_candidate as candidate

    report: dict[str, Any] = {
        "checkpoint": "TERM1_MODEL_03",
        "kind": "OWNER_MATERIAL_INVENTORY",
        "mutations": "none",
        "reads_key_material": False,
        "reads_bundle_contents": False,
        "states": {"ABSENT": ABSENT, "PRESENT": PRESENT, "VERIFIED": VERIFIED},
        "items": {},
        "gates": {
            "OPERATIONAL_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
            "ORIGINAL_ARTIFACT_EXECUTION": "REQUIRES_SEPARATE_AUTHORIZATION",
            "GENUINE_EVIDENCE_ISSUANCE": "DEFERRED_NOT_AUTHORIZED",
        },
    }

    # ---- the artifact ---------------------------------------------------------- #
    identity = dict(candidate.ORIGINAL_ARTIFACT)
    report["expected_artifact_identity"] = identity
    report["expected_feature_order"] = list(candidate.ORIGINAL_FEATURE_ORDER)
    report["panel_contract_sha256"] = candidate.DA_PANEL_CONTRACT_SHA256

    if bundle_dir is not None:
        described = _describe_dir(Path(bundle_dir))
        described["expected_bundle_dir_name"] = identity["bundle_dir_name"]
        described["name_matches_expected"] = (
            Path(bundle_dir).name == identity["bundle_dir_name"]
            if described.get("state") != ABSENT else None)
        manifest = _manifest_identity(Path(bundle_dir) / "manifest.json")
        manifest["declared_matches_expected"] = bool(
            manifest.get("declared_source_sha256") == identity["source_sha256"]
            and manifest.get("declared_bundle_dir_name") == identity["bundle_dir_name"])
        described["manifest"] = manifest
        # a bundle is only VERIFIED by the route's own verifier, never by this listing
        described["verified"] = False
        described["verified_by"] = ("the route's verify_trusted_local_bundle; "
                                    "this inventory never calls it")
        report["items"]["original_bundle"] = described
    else:
        report["items"]["original_bundle"] = {"state": "NOT_SPECIFIED",
                                              "note": "supply --bundle-dir"}

    # ---- the trusted local root ------------------------------------------------ #
    if trusted_root is not None:
        root = _describe_dir(Path(trusted_root))
        root["contains_bundle"] = (
            bool(bundle_dir is not None)
            and Path(trusted_root).resolve() in Path(bundle_dir).resolve().parents)
        report["items"]["trusted_local_root"] = root
    else:
        report["items"]["trusted_local_root"] = {"state": "NOT_SPECIFIED"}

    # ---- keys: metadata only --------------------------------------------------- #
    for label, path in (("producer_hmac_key", producer_key),
                        ("local_signing_key", signing_key)):
        if path is None:
            report["items"][label] = {"state": "NOT_SPECIFIED",
                                      "note": "supply the path; its BYTES are never read"}
            continue
        described = _describe_file(Path(path), read_bytes=False)
        described["digest"] = NOT_READ
        described["content_read"] = False
        if described.get("state") == PRESENT:
            mode = described.get("mode", "")
            try:
                bits = int(mode, 8)
            except ValueError:
                bits = -1
            described["private_permissions_ok"] = bool(bits >= 0 and bits & 0o077 == 0)
        report["items"][label] = described

    # ---- runtime and workspace -------------------------------------------------- #
    if runtime is not None:
        described = _describe_file(Path(runtime))
        described["expected_runtime_pins"] = candidate.expected_runtime()
        report["items"]["owner_runtime"] = described
    else:
        report["items"]["owner_runtime"] = {"state": "NOT_SPECIFIED"}
    if workspace is not None:
        report["items"]["workspace"] = _describe_dir(Path(workspace))
    else:
        report["items"]["workspace"] = {"state": "NOT_SPECIFIED"}

    # ---- the reviewed checkout -------------------------------------------------- #
    if checkout is not None:
        record: dict[str, Any] = {"state": PRESENT if Path(checkout).is_dir() else ABSENT}
        if Path(checkout).is_dir():
            import subprocess
            for label, args in (("head", ["rev-parse", "HEAD"]),
                                ("tree", ["rev-parse", "HEAD^{tree}"]),
                                ("status", ["status", "--porcelain", "-uno"])):
                completed = subprocess.run(["git", *args], cwd=str(checkout),
                                           capture_output=True, text=True, check=False)
                record[label] = completed.stdout.strip() if label != "status" else \
                    bool(completed.stdout.strip())
            record["worktree_dirty"] = bool(record.get("status"))
        report["items"]["checkout"] = record
    else:
        report["items"]["checkout"] = {"state": "NOT_SPECIFIED"}

    present = sum(1 for item in report["items"].values()
                  if item.get("state") == PRESENT)
    absent = sum(1 for item in report["items"].values()
                 if item.get("state") == ABSENT)
    unspecified = sum(1 for item in report["items"].values()
                      if item.get("state") == "NOT_SPECIFIED")
    report["counts"] = {"present": present, "absent": absent,
                        "not_specified": unspecified,
                        "verified": 0}
    report["summary"] = (
        "no item is VERIFIED: verification is the route's act, and this inventory "
        "does not perform it")
    report["verdict"] = ("INVENTORY_INCOMPLETE" if (absent or unspecified)
                         else "ALL_SPECIFIED_PRESENT_NOT_VERIFIED")
    return report


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    # the script is run both as ``python scripts/...`` and under the isolated bootstrap
    # (``-I`` puts neither the script directory nor PYTHONPATH on the path), so the
    # checkout that contains this file is made importable explicitly
    repository = Path(__file__).resolve().parents[1]
    if str(repository) not in sys.path:
        sys.path.insert(0, str(repository))
    parser = argparse.ArgumentParser(
        prog="inventory_model03_material.py",
        description="READ-ONLY owner material inventory for TERM1-MODEL-03. Never reads "
                    "key bytes, never lists bundle contents beyond names and sizes, "
                    "never writes anything except the report you ask for.")
    parser.add_argument("--bundle-dir", type=Path, default=None)
    parser.add_argument("--trusted-root", type=Path, default=None)
    parser.add_argument("--producer-key", type=Path, default=None)
    parser.add_argument("--signing-key", type=Path, default=None)
    parser.add_argument("--workspace", type=Path, default=None)
    parser.add_argument("--runtime", type=Path, default=None)
    parser.add_argument("--checkout", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None,
                        help="optional; the ONLY file this tool can write")
    arguments = parser.parse_args(raw)

    if arguments.output is not None and Path(arguments.output).is_dir():
        print(json.dumps({"verdict": "REFUSED", "code": "output_is_a_directory"},
                         sort_keys=True))
        return EXIT_USAGE

    report = inventory(bundle_dir=arguments.bundle_dir,
                       trusted_root=arguments.trusted_root,
                       producer_key=arguments.producer_key,
                       signing_key=arguments.signing_key,
                       workspace=arguments.workspace,
                       runtime=arguments.runtime,
                       checkout=arguments.checkout)
    _emit(report, arguments.output)
    return EXIT_OK if report["verdict"] != "INVENTORY_INCOMPLETE" else EXIT_INCOMPLETE


if __name__ == "__main__":                              # pragma: no cover - owner host
    raise SystemExit(main())
