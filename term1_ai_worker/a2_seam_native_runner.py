r"""A2 SEAM NATIVE RUNNER — consolidated Windows fabricated verification (N01–N06).

Rewritten against the **actual** accepted interfaces. The previous revision called
`capture_token_identity` / `capture_worker_token`, which do not exist in
`windows_stage_security`; those names are gone.

Accepted interfaces used (verified by signature-binding tests):

* ``inspect_current_process_token()``                       custodian identity
* ``logon_worker_token_for_inspection(domain, username, pw_buf)``  worker identity
* ``inspect_token_handle(handle)``                          worker identity snapshot
* ``close_win32_handle(handle)``                            handle lifecycle
* ``evaluate_custodian_and_worker_tokens(custodian, worker)`` separation policy
* ``_resolve_worker_python_executable(token, explicit_worker_python=...)``
* ``_build_worker_launcher(domain=, username=, pw_buf=, timeout_seconds=)``
* ``execute_protected_stage_session(... worker_launcher= ...)``
  (NTFS/volume verification, handle pinning, Job-Object containment)
* ``WindowsBundleCapture``                                  native byte capture

Worker routing (N03): the accepted session copies ``WORKER_PROBE_SOURCE_PATH`` and
launches **that** file through ``worker_launcher``. The A2 worker leg is therefore
attached by *wrapping the accepted launcher*: the wrapper writes the A2 spec beside
the probe, runs the accepted probe exactly as before, and only if the probe
succeeds does it run the A2 worker entry in the same restricted account through the
same launcher. The probe's own checks are never bypassed or replaced.

Command (owner host, fabricated verification only):

    py -3.12 -m term1_ai_worker.a2_seam_native_runner \\
        --workspace D:\\cai_ws --custodian DOMAIN\\cust --worker-account DOMAIN\\wk \\
        --python C:\\Python3129\\python.exe
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Mapping, Sequence

RUNNER_ID = "A2-SEAM-NATIVE-FABRICATED-RUNNER-V2"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"
HISTORICAL_GATE = "CLOSED"

A2_SPEC_FILENAME = "a2_worker_spec.json"

#: The staged entry point runs as ``<python> -I -P -B <staged>/.../runner.py
#: --worker --spec-file ... --report-file ...``. There is no ``-c`` program: an
#: inline program could not import the reviewed candidate under ``-I``.
A2_REPORT_FILENAME = "a2_worker_report.json"
A2_STAGE_DIR_NAME = "a2_seam_fabricated_native"
WORKER_IO_DIR_NAME = "worker_io"
WORKER_STAGE_SUBDIR_NAME = "worker_stage"
A2_SOURCE_DIR = "candidate_source"
A2_ENTRY_NAME = "a2_seam_native_runner.py"
A2_ENTRY_RELATIVE_PATH = f"{A2_SOURCE_DIR}/{A2_ENTRY_NAME}"
#: F05: the explicit TEST-ONLY entry. Staged under the same tree so the packaged source
#: inventory covers it; a fabricated leg executes THIS program, never the operational one.
A2_TEST_ONLY_ENTRY_NAME = "a2_test_only_entry.py"
A2_TEST_ONLY_ENTRY_RELATIVE_PATH = f"{A2_SOURCE_DIR}/{A2_TEST_ONLY_ENTRY_NAME}"
#: v1 is the accepted fabricated transport contract, byte for byte. v2 adds the
#: empirical document set and is used ONLY for the contemporary empirical lane, so the
#: accepted synthetic contract is neither widened nor reinterpreted.
SPEC_SCHEMA = "term1.a2.native-worker-spec/v1"
SPEC_SCHEMA_EMPIRICAL = "term1.a2.native-worker-spec/v2"

#: V13/F02 — THE CLOSED ENTRY TABLE. One row per transport version, and nothing else
#: may name a program. V12's defect was that ``build_a2_launcher`` hard-coded the
#: OPERATIONAL entry while its own orchestrator built a fabricated manifest, so the
#: spec, the staged inventory and the program actually executed could disagree while
#: every individual digest still checked out. Here the entry is chosen from
#: ``(schema_version, manifest mode)``, and that choice is bound into the spec, into the
#: manifest and into the source inventory, so a substitution in either direction is a
#: refusal rather than a silent success.
#:
#: * v1 (accepted fabricated contract, unchanged) -> the operational entry, exactly as
#:   V8 accepted it. No new field, no new file, no new selection step.
#: * v2 operational                              -> ``A2_ENTRY_RELATIVE_PATH``
#: * v2 fabricated / test-only                  -> ``A2_TEST_ONLY_ENTRY_RELATIVE_PATH``
ENTRY_MODE_OPERATIONAL = "OPERATIONAL"
ENTRY_MODE_FABRICATED = "FABRICATED_TEST_ONLY"
ENTRY_MODES = (ENTRY_MODE_OPERATIONAL, ENTRY_MODE_FABRICATED)

ENTRY_BY_SCHEMA_AND_MODE: Final[dict[tuple[str, str], str]] = {
    (SPEC_SCHEMA, ENTRY_MODE_OPERATIONAL): A2_ENTRY_RELATIVE_PATH,
    (SPEC_SCHEMA_EMPIRICAL, ENTRY_MODE_OPERATIONAL): A2_ENTRY_RELATIVE_PATH,
    (SPEC_SCHEMA_EMPIRICAL, ENTRY_MODE_FABRICATED): A2_TEST_ONLY_ENTRY_RELATIVE_PATH,
}

#: The only programs a leg may execute. Used to refuse an entry that is "staged" but is
#: not one of the two reviewed programs (a path traversing out of the tree, a name that
#: merely looks like an entry, a variant left behind by an earlier run).
REVIEWED_ENTRY_PROGRAMS: Final[tuple[str, ...]] = (
    A2_ENTRY_RELATIVE_PATH, A2_TEST_ONLY_ENTRY_RELATIVE_PATH)


def entry_mode_for(manifest: Mapping) -> str:
    """The mode an authenticated manifest declares. Never inferred from a filename."""
    mode = manifest.get("mode")
    if mode == ANCHOR_MANIFEST_MODE_TEST:
        return ENTRY_MODE_FABRICATED
    if mode == ANCHOR_MANIFEST_MODE_OPERATIONAL:
        return ENTRY_MODE_OPERATIONAL
    raise NativeRunnerRefusal("anchor_manifest_malformed", "mode")


def select_entry(*, schema_version: str, entry_mode: str) -> str:
    """The ONE selection step (F02). Unreachable combinations are refused, not guessed."""
    key = (schema_version, entry_mode)
    if key not in ENTRY_BY_SCHEMA_AND_MODE:
        raise NativeRunnerRefusal("candidate_source_entry_not_permitted",
                                  f"{schema_version}/{entry_mode}")
    entry = ENTRY_BY_SCHEMA_AND_MODE[key]
    if entry not in REVIEWED_ENTRY_PROGRAMS:
        raise NativeRunnerRefusal("candidate_source_entry_not_permitted", entry)
    return entry


def require_bound_entry(*, entry: str, schema_version: str, inventory: Mapping,
                        declared_entry_sha256: str | None = None) -> dict:
    """F02: the entry must be the selected one AND the staged one.

    Two independent facts, both required: the closed table picks the program for this
    transport, and the packed inventory actually contains it with the digest the spec
    declares as ``candidate_source_sha256``. A package that stages only one of the two
    entries therefore cannot be launched at all, which is what makes the substitution
    testable in both directions.
    """
    if entry not in REVIEWED_ENTRY_PROGRAMS:
        raise NativeRunnerRefusal("candidate_source_entry_not_permitted", str(entry))
    if entry not in inventory:
        raise NativeRunnerRefusal("candidate_source_entry_absent", entry)
    if declared_entry_sha256 is not None:
        if declared_entry_sha256 != inventory[entry]:
            raise NativeRunnerRefusal("candidate_source_entry_mismatch", entry)
    return {"entry": entry, "entry_sha256": inventory[entry],
            "selection_basis": "closed_table(schema_version,manifest_mode)"}
SPEC_MAX_BYTES = 192 * 1024 * 1024

#: The empirical trust anchors that may cross into the worker. PUBLIC material and
#: signed documents only: no producer HMAC key, no execution private key, no reviewer
#: private key, no evidence-issuance secret. Enforced by :func:`_empirical_anchors`
#: on the way out AND on the way in, so a hand-built spec cannot smuggle a secret.
EMPIRICAL_ANCHOR_PUBLIC_FIELDS = (
    "execution_authorization_public", "evidence_issuance_public", "review_public",
    "deployment_id", "commit", "tree", "owner_id", "reviewer_id",
    # R6/F02: the three APPROVED role SIDs. They travel as plain strings (the decoder
    # base64-decodes only ``*_public``), and they are part of the store the worker
    # reconstructs, so omitting one would make an honest transport fail closed-side.
    "custodian_sid", "reviewer_sid", "issuer_sid",
    # the two DOMAIN flags: which trust domain this leg runs in, and which artifact it
    # may target. Not secrets, and the worker's own view cannot be reconstructed
    # without them (V11 connected execution refused for exactly this gap).
    "test_only", "target_identity")
#: V12/F03: the anchor commitment is deliberately NOT in this block. It belongs to the
#: PROTECTED ANCHOR MANIFEST, staged beside the spec and named by digest inside it. A
#: commitment that travelled with the keys it vouches for would be recomputable by
#: whoever forged the keys, which is not independent establishment.
EMPIRICAL_ANCHOR_DOCUMENT_FIELDS = (
    "empirical_policy", "empirical_authorization", "empirical_registry")
#: Field names that would make a spec a key-transport rather than a document transport.
EMPIRICAL_ANCHOR_SECRET_MARKERS = (
    "private", "secret", "hmac_key", "signing_key", "producer_hmac", "password",
    "key_bytes")
#: F03/V12: the PROTECTED ANCHOR MANIFEST. It travels as its own staged fixture, never
#: inside the worker spec, because a commitment carried in the same document as the keys
#: it vouches for is not independent.
#:
#: Layout: the accepted protected session stages it flat, beside the spec:
#:
#:     <stage_dir>/a2_worker_spec.json
#:     <stage_dir>/a2_anchor_manifest.json   <-- this
#:     <stage_dir>/worker_io/
#:
#: The worker therefore learns the commitment from a file the CUSTODIAN staged (ACL'd,
#: digest-pinned by the spec) and not from the document it was asked to authenticate.
ANCHOR_MANIFEST_FILENAME = "a2_anchor_manifest.json"
ANCHOR_MANIFEST_SCHEMA = "term1.a2.anchor-manifest/v1"
ANCHOR_MANIFEST_MODE_OPERATIONAL = "OPERATIONAL"
ANCHOR_MANIFEST_MODE_TEST = "TEST_ONLY_FABRICATED"
ANCHOR_MANIFEST_MAX_BYTES = 8 * 1024
ANCHOR_MANIFEST_FIELDS = ("schema_version", "domain", "anchor_commitment_sha256",
                          "deployment_id", "commit", "tree", "owner_id",
                          "reviewer_id", "test_only", "mode",
                          # V13/F02: the manifest names the ONE program this leg may
                          # execute, so entry selection is authenticated in the same
                          # document that carries the anchor commitment. Without it the
                          # launcher had to guess, and it guessed wrong.
                          "candidate_source_entry")

PINNED_PYTHON = "3.12.9"
PINNED_RUNTIME = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
                  "scikit_learn": "1.6.1", "joblib": "1.4.2",
                  "threadpoolctl": "3.6.0"}


class NativeRunnerRefusal(Exception):
    """A bounded refusal. ``diagnostics`` holds only sanitized, classified fields."""

    def __init__(self, code: str, detail: str = "",
                 diagnostics: Mapping[str, Any] | None = None):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.diagnostics: dict[str, Any] = dict(diagnostics or {})


def _require_windows() -> None:
    from term1_ai_worker.windows_stage_security import require_windows_nt
    require_windows_nt()


# --------------------------------------------------------------------------- #
# N01: identities through the real token API
# --------------------------------------------------------------------------- #

#: Bound on the A2 leg. The accepted probe keeps its own bound; this one covers
#: authorization verification, byte-only loading and the scientific verification.
A2_TIMEOUT_SECONDS = 900.0


@dataclass(frozen=True, slots=True)
class AccountPair:
    custodian_account: str          # not used for logon: the custodian is us
    worker_account: str             # DOMAIN\\user
    python_exe: Path
    workspace: Path


@dataclass(frozen=True, slots=True)
class VerifiedTokens:
    custodian: Any
    worker: Any
    worker_handle: Any
    worker_python: Path

    def report(self) -> dict:
        # ``account_name_local_only`` is the field the accepted TokenIdentitySnapshot
        # actually carries: an account NETBIOS name is not resolved here, and this
        # report must read the real attribute (a wrong attribute would only fail on
        # a live Windows run).
        return {"custodian_sid": self.custodian.user_sid,
                "custodian_account": self.custodian.account_name_local_only,
                "worker_sid": self.worker.user_sid,
                "worker_account": self.worker.account_name_local_only,
                "tokens_distinct": self.custodian.user_sid != self.worker.user_sid,
                "worker_integrity_rid": self.worker.integrity_rid,
                "worker_is_elevated": self.worker.is_elevated,
                "worker_is_system": self.worker.is_system,
                "worker_python": str(self.worker_python)}


def verify_identities(pair: AccountPair, password_buffer: Any) -> VerifiedTokens:
    """Resolve both identities via the accepted API and enforce the policy."""
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security
    custodian = security.inspect_current_process_token()
    handle = security.logon_worker_token_for_inspection(
        *_split_account(pair.worker_account), password_buffer)
    try:
        worker = security.inspect_token_handle(handle)
        decision = security.evaluate_custodian_and_worker_tokens(custodian, worker)
        if not decision.ok:
            raise NativeRunnerRefusal(decision.code or "token_policy_failed",
                                      decision.detail)
        worker_python = staging._resolve_worker_python_executable(
            handle, explicit_worker_python=Path(pair.python_exe))
    except BaseException:
        security.close_win32_handle(handle)
        raise
    return VerifiedTokens(custodian=custodian, worker=worker,
                          worker_handle=handle, worker_python=Path(worker_python))


def release_tokens(tokens: VerifiedTokens) -> None:
    from term1_ai_worker.windows_stage_security import close_win32_handle
    close_win32_handle(tokens.worker_handle)


def _split_account(spec: str) -> tuple[str, str]:
    from term1_ai_worker.windows_stage_security import split_windows_account_spec
    return split_windows_account_spec(spec)


# --------------------------------------------------------------------------- #
# N05: the actual reviewed checkout identity
# --------------------------------------------------------------------------- #

def measure_checkout_identity(repo_root: Path) -> dict:
    """Measure the real commit/tree and refuse a dirty worktree."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=repo_root, capture_output=True,
                              text=True, check=True).stdout.strip()

    commit = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    status = git("status", "--porcelain")
    if len(commit) != 40 or len(tree) != 40:
        raise NativeRunnerRefusal("checkout_identity_unmeasurable")
    if status:
        raise NativeRunnerRefusal("worktree_not_clean", status[:200])
    return {"commit": commit, "tree": tree, "clean": True,
            "worker_source_sha256": hashlib.sha256(
                (repo_root / "term1_ai_worker" / "a2_seam_worker.py").read_bytes()
            ).hexdigest()}


def measure_python_identity(executable: Path, *, run: Any = subprocess.run) -> dict:
    """Ask the interpreter itself for its version and pins (N06)."""
    code = ("import json,platform,numpy,scipy,sklearn,joblib,threadpoolctl as t;"
            "print(json.dumps({'python':platform.python_version(),"
            "'numpy':numpy.__version__,'scipy':scipy.__version__,"
            "'scikit_learn':sklearn.__version__,'joblib':joblib.__version__,"
            "'threadpoolctl':t.__version__}))")
    completed = run([str(executable), "-I", "-c", code], capture_output=True,
                    text=True, check=True)
    measured = json.loads(completed.stdout.strip().splitlines()[-1])
    if measured != PINNED_RUNTIME:
        raise NativeRunnerRefusal("runtime_not_pinned", json.dumps(measured))
    return {"measured": measured, "pinned": True}


# --------------------------------------------------------------------------- #
# N02: complete, bounded, strict spec serialization round-trip
# --------------------------------------------------------------------------- #

def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def _empirical_anchors(anchors: Mapping) -> dict:
    """The empirical transport block, validated as PUBLIC + DOCUMENT only (F02).

    Three separate obligations, checked on both the encode and the decode side:

    * every required public field is present and is plain JSON data;
    * every required signed document is present and is plain JSON data;
    * NOTHING secret crosses: no private key, no producer HMAC key, no issuance
      secret. A field name that looks like a secret is refused outright rather than
      silently dropped, because a silent drop would hide the defect.
    """
    if not isinstance(anchors, Mapping):
        raise NativeRunnerRefusal("spec_empirical_anchors_malformed")
    # secret fields FIRST: the diagnosis must name the capability leak, not the
    # bookkeeping consequence of it
    for name in anchors:
        lowered = str(name).lower()
        for marker in EMPIRICAL_ANCHOR_SECRET_MARKERS:
            if marker in lowered:
                raise NativeRunnerRefusal("spec_empirical_secret_field", name)
    expected = set(EMPIRICAL_ANCHOR_PUBLIC_FIELDS) | set(
        EMPIRICAL_ANCHOR_DOCUMENT_FIELDS)
    missing = [name for name in (*EMPIRICAL_ANCHOR_PUBLIC_FIELDS,
                                 *EMPIRICAL_ANCHOR_DOCUMENT_FIELDS)
               if name not in anchors]
    if missing:
        raise NativeRunnerRefusal("spec_empirical_fields_missing",
                                  ",".join(sorted(missing)))
    if set(anchors) != expected:
        # CLOSED set: an unexpected field is refused, never carried. A permissive
        # block would let a future field arrive without a contract decision.
        raise NativeRunnerRefusal("spec_empirical_anchors_not_closed",
                                  ",".join(sorted(set(anchors) - expected)))
    block: dict = {}
    for name in EMPIRICAL_ANCHOR_PUBLIC_FIELDS:
        value = anchors[name]
        if isinstance(value, (bytes, bytearray)):
            block[name] = _b64(bytes(value))
            continue
        if isinstance(value, Mapping):
            # only ``target_identity`` is a document; it is closed and JSON-clean
            if name != "target_identity":
                raise NativeRunnerRefusal("spec_empirical_field_type", name)
            block[name] = json.loads(json.dumps(dict(value), sort_keys=True))
            continue
        if not isinstance(value, (str, bool, int)):
            raise NativeRunnerRefusal("spec_empirical_field_type", name)
        block[name] = value
    for name in EMPIRICAL_ANCHOR_DOCUMENT_FIELDS:
        document = anchors[name]
        if not isinstance(document, Mapping):
            raise NativeRunnerRefusal("spec_empirical_document_malformed", name)
        try:
            block[name] = json.loads(json.dumps(document, sort_keys=True,
                                                allow_nan=False))
        except (TypeError, ValueError):
            # a document carrying a non-JSON value is not a transportable document
            raise NativeRunnerRefusal("spec_empirical_document_malformed",
                                      name) from None
    return block


def serialize_anchor_manifest(manifest: Mapping) -> bytes:
    """Serialize the protected anchor manifest, strictly (F03).

    The manifest is a small closed document. It is staged by the same protected-file
    lifecycle as the spec and is named by digest INSIDE the spec, so the worker can
    prove that the commitment it is handed is the one the custodian staged -- and can
    refuse a spec whose payload disagrees with the manifest's own identity fields.
    """
    if type(manifest) is not dict or set(manifest) != set(ANCHOR_MANIFEST_FIELDS):
        raise NativeRunnerRefusal("anchor_manifest_malformed", "fields")
    if manifest["schema_version"] != ANCHOR_MANIFEST_SCHEMA:
        raise NativeRunnerRefusal("anchor_manifest_malformed", "schema")
    if manifest["domain"] != "OPERATIONAL" and not str(
            manifest["domain"]).startswith("FABRICATED"):
        raise NativeRunnerRefusal("anchor_manifest_malformed", "domain")
    digest = manifest["anchor_commitment_sha256"]
    if type(digest) is not str or not _SHA256_RE.fullmatch(digest):
        raise NativeRunnerRefusal("anchor_manifest_malformed", "commitment")
    if type(manifest["test_only"]) is not bool:
        raise NativeRunnerRefusal("anchor_manifest_malformed", "test_only")
    if manifest["mode"] not in ("OPERATIONAL", "TEST_ONLY_FABRICATED"):
        raise NativeRunnerRefusal("anchor_manifest_malformed", "mode")
    # V13/F02: the manifest declares the program for its own domain, and only that one.
    expected_entry = (A2_TEST_ONLY_ENTRY_RELATIVE_PATH
                      if manifest["mode"] == ANCHOR_MANIFEST_MODE_TEST
                      else A2_ENTRY_RELATIVE_PATH)
    if manifest["candidate_source_entry"] != expected_entry:
        # a manifest that names the other domain's program is a substitution attempt,
        # and it is caught here -- before any staging -- rather than at launch time
        raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                  "manifest_domain_entry")
    encoded = json.dumps(dict(manifest), sort_keys=True, ensure_ascii=True,
                         allow_nan=False).encode("utf-8")
    if len(encoded) > ANCHOR_MANIFEST_MAX_BYTES:
        raise NativeRunnerRefusal("anchor_manifest_bounds")
    return encoded


def deserialize_anchor_manifest(raw: bytes) -> dict:
    """Strict inverse of :func:`serialize_anchor_manifest`."""
    if type(raw) is not bytes or not 0 < len(raw) <= ANCHOR_MANIFEST_MAX_BYTES:
        raise NativeRunnerRefusal("anchor_manifest_bounds")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise NativeRunnerRefusal("anchor_manifest_malformed") from None
    if type(doc) is not dict or set(doc) != set(ANCHOR_MANIFEST_FIELDS):
        raise NativeRunnerRefusal("anchor_manifest_malformed", "fields")
    serialize_anchor_manifest(doc)                 # one validator, both directions
    return doc


def verify_anchor_manifest(*, manifest: Mapping, spec: Mapping) -> dict:
    """Bind the protected manifest to the spec it accompanies (F03).

    Two independent documents must agree on every identity field, and the spec must
    carry the manifest's digest. A worker given a manifest for a different deployment,
    a different commit, a different pair of principals or a different domain refuses.
    """
    for manifest_field, spec_field in (
            ("deployment_id", "expected_deployment_id"),
            ("commit", "expected_commit"), ("tree", "expected_tree")):
        if manifest[manifest_field] != spec[spec_field]:
            raise NativeRunnerRefusal("anchor_manifest_identity_conflict",
                                      manifest_field)
    anchors = spec.get("empirical_anchors") or {}
    # the commitment is NOT in the closed anchor set (V12 F03): it travels only in this
    # manifest, and the worker re-derives it from the manifest's own content. Comparing
    # it against a spec field would be comparing the caller's document with itself.
    for manifest_field, anchor_field in (("deployment_id", "deployment_id"),
                                         ("commit", "commit"), ("tree", "tree"),
                                         ("owner_id", "owner_id"),
                                         ("reviewer_id", "reviewer_id")):
        if manifest[manifest_field] != anchors.get(anchor_field):
            raise NativeRunnerRefusal("anchor_manifest_identity_conflict",
                                      anchor_field)
    if anchors.get("anchor_commitment_sha256") is not None:
        # if a caller smuggles one in anyway, it is not ignored: it must agree, or the
        # documents are inconsistent and the worker refuses rather than picking a side
        if anchors["anchor_commitment_sha256"] != manifest["anchor_commitment_sha256"]:
            raise NativeRunnerRefusal("anchor_manifest_commitment_conflict")
    # The manifest's DOMAIN must be the domain this leg is running in. A fabricated leg
    # runs with ``test_only=True`` in its anchors; an operational leg with False. A
    # manifest from the other domain is a substitution, so it is refused here -- in the
    # worker, before anything is executed -- and not merely "noted".
    domain_test_only = manifest["mode"] == ANCHOR_MANIFEST_MODE_TEST
    if domain_test_only is not (anchors.get("test_only") is True):
        raise NativeRunnerRefusal("anchor_manifest_domain_mismatch",
                                  "test_only" if domain_test_only else "operational")
    # V13/F02: the program is part of the domain, and it is bound to the spec that
    # accompanies this manifest. A spec that selects one program while carrying a
    # manifest that names the other has two documents that disagree, which is exactly
    # the state V12 launched from.
    expected_entry = (A2_TEST_ONLY_ENTRY_RELATIVE_PATH if domain_test_only
                      else A2_ENTRY_RELATIVE_PATH)
    if manifest.get("candidate_source_entry") != expected_entry:
        raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                  "manifest_domain_entry")
    declared_entry = spec.get("candidate_source_entry")
    if declared_entry is not None and declared_entry != expected_entry:
        raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                  "spec_manifest_disagree")
    return {"anchor_manifest_verified": True,
            "candidate_source_entry": expected_entry,
            "anchor_commitment_sha256": manifest["anchor_commitment_sha256"],
            "mode": manifest["mode"],
            "source": "protected_staged_fixture"}


def serialize_spec(spec: Mapping) -> bytes:
    """Serialize the worker spec with EVERY byte value encoded (N02/F02).

    The accepted v1 payload is produced EXACTLY as before when the spec carries no
    empirical block, so the accepted fabricated contract is unchanged. A spec that
    carries ``empirical_anchors`` is emitted as v2 with one additional closed block;
    nothing else in the document moves.
    """
    empirical = spec.get("empirical_anchors")
    payload = {
        "schema_version": (SPEC_SCHEMA if empirical is None else SPEC_SCHEMA_EMPIRICAL),
        "captured": {name: _b64(data) for name, data in spec["captured"].items()},
        "bundle_dir_name": spec["bundle_dir_name"],
        "lane": spec["lane"],
        "custody": spec["custody"],
        "grant": json.loads(json.dumps(spec["grant"])),   # plain data by contract
        "trust_anchors": {
            "execution_authorization": _b64(bytes(
                spec["trust_anchors"]["execution_authorization"])),
            "scratch_root": spec["trust_anchors"]["scratch_root"],
        },
        "reservation_proof": json.loads(json.dumps(spec["reservation_proof"])),
        "reservation_binding": json.loads(json.dumps(spec["reservation_binding"])),
        "now_utc": spec["now_utc"],
        "high_water": spec["high_water"],
        "expected_commit": spec["expected_commit"],
        "expected_tree": spec["expected_tree"],
        "expected_deployment_id": spec["expected_deployment_id"],
        "scientific": spec["scientific"],
        "candidate_source_sha256": spec["candidate_source_sha256"],
        "candidate_source_sha256s": dict(spec["candidate_source_sha256s"]),
    }
    if empirical is not None:
        # F03: the digest of the PROTECTED ANCHOR MANIFEST that travels beside this
        # spec. The commitment itself is NOT here -- this names where it can be read.
        # It is emitted ONLY in the empirical transport: the accepted v1 fabricated
        # contract must stay byte-for-byte what V8 accepted, and adding a field to it
        # would change the contract Central required to remain unchanged.
        anchor_manifest_sha256 = spec.get("anchor_manifest_sha256")
        if type(anchor_manifest_sha256) is not str:
            raise NativeRunnerRefusal("anchor_manifest_digest_absent")
        payload["anchor_manifest_sha256"] = anchor_manifest_sha256
        # V13/F02: the entry the leg is permitted to execute travels IN the spec, so the
        # program the worker authenticates against the inventory is the program the
        # custodian selected, not one the worker picks for itself. Absent in v1, whose
        # accepted contract is unchanged.
        entry_relative_path = spec.get("candidate_source_entry")
        if entry_relative_path not in REVIEWED_ENTRY_PROGRAMS:
            raise NativeRunnerRefusal("candidate_source_entry_not_permitted",
                                      str(entry_relative_path))
        payload["candidate_source_entry"] = entry_relative_path
        payload["empirical_anchors"] = _empirical_anchors(empirical)
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True,
                         allow_nan=False).encode("utf-8")
    if len(encoded) > SPEC_MAX_BYTES:
        raise NativeRunnerRefusal("spec_too_large", str(len(encoded)))
    return encoded


def deserialize_spec(raw: bytes) -> dict:
    """Strict inverse of :func:`serialize_spec`, with bounded parsing (N02)."""
    if type(raw) is not bytes or not 0 < len(raw) <= SPEC_MAX_BYTES:
        raise NativeRunnerRefusal("spec_bounds")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise NativeRunnerRefusal("spec_malformed") from None
    if type(doc) is not dict:
        raise NativeRunnerRefusal("spec_malformed")
    schema = doc.get("schema_version")
    if schema not in (SPEC_SCHEMA, SPEC_SCHEMA_EMPIRICAL):
        raise NativeRunnerRefusal("spec_schema_unknown")
    expected_keys = {"schema_version", "captured", "bundle_dir_name", "lane",
                     "custody", "grant", "trust_anchors", "reservation_proof",
                     "reservation_binding",
                     "now_utc", "high_water", "expected_commit", "expected_tree",
                     "expected_deployment_id", "scientific",
                     "candidate_source_sha256", "candidate_source_sha256s"}
    # v1 and v2 differ by exactly the empirical block plus the protected-manifest
    # digest, and the schema name must agree with whether they are present: a v1
    # document carrying empirical fields, or a v2 document missing them, is malformed
    # rather than "close enough". V1 itself is UNCHANGED from the accepted contract.
    if schema == SPEC_SCHEMA_EMPIRICAL:
        expected_keys = expected_keys | {"empirical_anchors",
                                         "anchor_manifest_sha256",
                                         "candidate_source_entry"}
    if set(doc) != expected_keys:
        # the schema and the payload must agree; the diagnosis names which side broke
        raise NativeRunnerRefusal(
            "spec_schema_payload_mismatch",
            "empirical_anchors" if schema == SPEC_SCHEMA_EMPIRICAL else "v1")
    try:
        captured = {name: _unb64(value) for name, value in doc["captured"].items()}
        anchors = {"execution_authorization": _unb64(
            doc["trust_anchors"]["execution_authorization"]),
            "scratch_root": doc["trust_anchors"]["scratch_root"]}
    except (KeyError, TypeError, ValueError):
        raise NativeRunnerRefusal("spec_malformed") from None
    if any(type(v) is not bytes for v in captured.values()):
        raise NativeRunnerRefusal("spec_malformed")
    restored = {**doc, "captured": captured, "trust_anchors": anchors}
    if schema == SPEC_SCHEMA_EMPIRICAL:
        manifest_sha256 = doc["anchor_manifest_sha256"]
        if type(manifest_sha256) is not str or not _SHA256_RE.fullmatch(manifest_sha256):
            raise NativeRunnerRefusal("spec_malformed", "anchor_manifest_sha256")
        # F02: the declared entry must be one of the two reviewed programs. The closed
        # table is applied by the worker and the launcher; this only rejects a document
        # that names something outside it at all.
        entry_relative_path = doc["candidate_source_entry"]
        if entry_relative_path not in REVIEWED_ENTRY_PROGRAMS:
            raise NativeRunnerRefusal("candidate_source_entry_not_permitted",
                                      str(entry_relative_path))
        # F02: the empirical documents and public fields are restored EXACTLY, and the
        # same secret-field refusal is applied on the way in as on the way out, so a
        # hand-crafted spec cannot introduce key material the encoder would reject.
        empirical = doc["empirical_anchors"]
        if not isinstance(empirical, dict):
            raise NativeRunnerRefusal("spec_malformed")
        expected_empirical = set(EMPIRICAL_ANCHOR_PUBLIC_FIELDS) | set(
            EMPIRICAL_ANCHOR_DOCUMENT_FIELDS)
        if set(empirical) != expected_empirical:
            raise NativeRunnerRefusal("spec_empirical_fields_missing",
                                      ",".join(sorted(set(empirical)
                                                      ^ expected_empirical)))
        restored["empirical_anchors"] = _empirical_anchors_decode(empirical)
    return restored


def _empirical_anchors_decode(block: Mapping) -> dict:
    """Inverse of :func:`_empirical_anchors`, with the same refusals."""
    for name in block:
        lowered = str(name).lower()
        for marker in EMPIRICAL_ANCHOR_SECRET_MARKERS:
            if marker in lowered:
                raise NativeRunnerRefusal("spec_empirical_secret_field", name)
    decoded: dict = {}
    for name in EMPIRICAL_ANCHOR_PUBLIC_FIELDS:
        value = block[name]
        if type(value) is str:
            # the three public keys travel base64-encoded; the identifiers do not,
            # and are told apart by whether the field is one of the key fields
            if name.endswith("_public"):
                try:
                    decoded[name] = _unb64(value)
                except (ValueError, TypeError):
                    raise NativeRunnerRefusal("spec_empirical_key_malformed",
                                              name) from None
                if len(decoded[name]) != 32:
                    raise NativeRunnerRefusal("spec_empirical_key_malformed", name)
                continue
            decoded[name] = value
            continue
        if type(value) is dict:
            if name != "target_identity":
                raise NativeRunnerRefusal("spec_empirical_field_type", name)
            decoded[name] = dict(value)
            continue
        if type(value) in (bool, int):
            decoded[name] = value
            continue
        raise NativeRunnerRefusal("spec_empirical_field_type", name)
    for name in EMPIRICAL_ANCHOR_DOCUMENT_FIELDS:
        document = block[name]
        if not isinstance(document, dict):
            raise NativeRunnerRefusal("spec_empirical_document_malformed", name)
        decoded[name] = document
    return decoded


# --------------------------------------------------------------------------- #
# N03: the A2 worker entry actually invoked inside the restricted account
# --------------------------------------------------------------------------- #

def _bounded_error_detail(error: BaseException, limit: int = 600) -> str:
    """A short, path-scrubbed reason. Never a traceback, never a path."""
    return _scrub_error_text(f"{type(error).__name__}: {error}", limit)


#: A dotted module name that is safe to echo back to the custodian: identifier
#: characters and dots only, bounded, and never a path.
_SHA256_RE: Final = re.compile(r"[0-9a-f]{64}\Z")
_MODULE_NAME_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,119}$")

#: ``cannot import name 'X' from 'Y' [optional (path)]`` -- ANCHORED, so an arbitrary
#: message (which may quote a path or artifact content) can never be mined for a name;
#: only the two identifier groups are ever read, and the trailing path is ignored.
_CANNOT_IMPORT_RE: Final = re.compile(
    r"cannot import name '([A-Za-z_][A-Za-z0-9_.]{0,119})' "
    r"from '([A-Za-z_][A-Za-z0-9_.]{0,119})'"
    r"(?: \([^()]*\))?")


def _scrub_error_text(text: str, limit: int = 600) -> str:
    """Replace anything path-like, then bound the length."""
    text = text.replace("\\", "/")
    for fragment in text.split():
        if "/" in fragment:
            text = text.replace(fragment, "<path>")
    return text[:limit]


def _missing_module_name(error: BaseException) -> str | None:
    """The module name an import failure is about, if it is safe to echo.

    Two shapes matter, and both are classified the same way because both mean "the
    staged closure is incomplete":

    * ``ModuleNotFoundError`` -- the import system could not find ``error.name``;
    * ``ImportError: cannot import name 'X' from 'Y'`` -- ``Y`` imported fine but the
      submodule ``X`` is not inside the staged copy, so the missing module is ``Y.X``.

    Only a plain dotted identifier is ever echoed: never a path, never a filesystem
    separator, bounded by length. Anything else yields ``None``, so the refusal stays
    classified without quoting untrusted text.
    """
    candidates: list[str | None] = []
    if isinstance(error, ModuleNotFoundError):
        candidates.append(getattr(error, "name", None))
    elif isinstance(error, ImportError):
        message = str(error)
        match = _CANNOT_IMPORT_RE.fullmatch(message)
        if match is not None and _MODULE_NAME_RE.fullmatch(match.group(1)):
            candidates.append(f"{match.group(2)}.{match.group(1)}"
                              if match.group(2) else match.group(1))
    for name in candidates:
        if type(name) is str and _MODULE_NAME_RE.fullmatch(name) is not None:
            return name
    return None


#: Bound on the staged candidate source. It is the reviewed local import closure of
#: the worker entry (currently ~0.8 MB across 27 modules); the cap leaves room for
#: growth without letting the staging path carry an arbitrary tree.
CANDIDATE_SOURCE_MAX_BYTES = 8 * 1024 * 1024
CANDIDATE_SOURCE_MAX_FILES = 128

#: Reviewed non-source files the candidate reads AT IMPORT TIME. This is a closed
#: allowlist: the staged tree carries these and nothing else. They are frozen,
#: versioned CONTRACTS (a schema dictionary, a research plan, an authorization
#: template) -- not data, not a model, not a key -- and the package loads them while
#: it initialises. Without them the restricted worker could not import the staged
#: candidate at all, which would show up as a Windows-host mystery instead of here.
CANDIDATE_DATA_PATHS = (
    "research/uci412/schemas/uci412_feature_dictionary.v1.json",
    "research/uci412/uci412_cad_research_plan.v0.1.json",
    "research/uci412/internal_research_authorization.template.json",
    "research/experiments/cleveland_d047_exploratory_plan.v0.1.json",
)


#: The top-level packages whose names may resolve to a LOCAL MODULE in the closure.
#: Anything else (``sys``, ``json``, ``numpy``, ``cryptography``) is stdlib or
#: third-party and is never staged by this walker.
_NAMESPACE_PREFIXES: Final[frozenset[str]] = frozenset({"term1_ai_worker", "ai"})

#: The reviewed trees the worker's executable closure may reach INTO, and the ones it
#: never may. ``term1_ai_worker`` and ``ai`` are the worker and the science it runs; the
#: two ``research`` packages are the accepted contract/schema carriers those modules
#: import (feature dictionary, research plan, field contract) and their init-time
#: dependencies. ``backend`` is reachable only through the accepted wire validators
#: (``scientific_wire``/``lime_wire``/``coalition_oracle``) and is admitted by name
#: because those modules import it directly. The TEST tree is not part of the executable
#: closure at all: a test helper is development material, never worker code.
#:
#: A closure that needed a test-tree module would be a refusal ("the worker cannot run
#: without test code"), not a reason to ship test code into the restricted stage.
_TEST_TREE_PREFIXES: Final[tuple[str, ...]] = ("tests",)


def _module_source(repo_root: Path, dotted: str) -> tuple[Path, tuple[str, ...]] | None:
    """The reviewed source file for a dotted module path, and its package parts."""
    parts = tuple(dotted.split("."))
    for cut in range(len(parts), 0, -1):
        head = Path(*parts[:cut])
        candidate = repo_root / head.with_suffix(".py")
        if candidate.is_file():
            return candidate, parts[:cut]
        candidate = repo_root / head / "__init__.py"
        if candidate.is_file():
            return candidate, parts[:cut]
    return None


def _local_module_references(
    path: Path, package_parts: tuple[str, ...], repo_root: Path
) -> set[str]:
    """Every LOCAL MODULE a source file references, including deferred imports.

    ``ast.walk`` reaches imports inside functions, guards, exception handlers and
    ``try`` blocks, so deferred imports -- the ones only executed during authorization,
    construction, prediction, scientific verification or the refusal controls -- are
    resolved exactly like module-level ones. What is NOT done: treating every imported
    NAME as a module. ``from term1_ai_worker import independent_checks as ichecks``
    names a real submodule and must be resolved; ``from sys import argv`` names a
    symbol and must not. The two cases are told apart by asking the reviewed tree
    whether the candidate path actually exists as a module. Third-party and stdlib
    names never resolve here, so nothing outside the reviewed source can be staged.
    """
    import ast

    tree = ast.parse(path.read_bytes().decode("utf-8"))
    references: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                # relative import: resolve against this module's CONTAINING package
                # (an ``__init__`` IS its package), never the filesystem, and refuse
                # anything that would climb above the reviewed packages
                package = (package_parts if path.name == "__init__.py"
                           else package_parts[:-1])
                base = package[: len(package) - node.level + 1]
                if not base:
                    raise NativeRunnerRefusal("candidate_source_bad_relative_import",
                                              str(node.level))
                module = ".".join(base + (tuple((node.module or "").split("."))
                                          if node.module else ()))
            else:
                module = node.module or ""
            if not module:
                continue
            references.add(module)
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidate = f"{module}.{alias.name}"
                if candidate.split(".")[0] in _NAMESPACE_PREFIXES:
                    if _module_source(repo_root, candidate) is not None:
                        references.add(candidate)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                references.add(alias.name)
    # The test tree is NOT part of the worker's executable closure. The only references
    # into it are the custodian-side fixture builders (development material), which run
    # in the custodian's process and never inside the restricted stage; staging test
    # code into a worker account would be both wasteful and wrong. If a worker code path
    # ever needed one of them, the worker refuses with a bounded ``missing_module``
    # diagnostic naming it -- a defect surfaced honestly, not a silent omission.
    return {reference for reference in references
            if reference.split(".")[0] not in _TEST_TREE_PREFIXES}


def pack_candidate_source(repo_root: Path) -> dict[str, bytes]:
    """The COMPLETE bounded local import closure of the fabricated A2 worker (B02/V6).

    Under ``python -I`` neither the script directory nor ``PYTHONPATH`` is on the import
    path, so the restricted worker cannot import this repository. The closure is staged
    the same way every other input to the worker is staged: by the accepted
    protected-file path. Only SOURCE is packed -- no data, no model, no key, no test
    file -- and the whole package is closed and bounded.

    The walk starts at the worker program and follows EVERY local module reference,
    including the shapes a naive walk misses:

    * ``from pkg import submodule as alias`` (the alias names a real local module),
    * relative imports inside a package,
    * implicit package initializers (``import a.b`` executes ``a/__init__``),
    * deferred imports inside functions, which are only reached during
      authorization, construction, prediction, scientific verification or refusal.

    A module that the closure needs but cannot resolve inside the reviewed packages is
    a refusal, not a silent omission: an omission would resurface as an unexplained
    import failure inside the restricted account.
    """
    repo_root = Path(repo_root)
    included: dict[str, bytes] = {}
    pending: list[str] = ["term1_ai_worker.a2_seam_worker",
                          "term1_ai_worker.a2_seam_trust",
                          "term1_ai_worker.a2_seam_native_runner"]
    visited: set[str] = set()
    while pending:
        dotted = pending.pop()
        if not dotted or dotted in visited:
            continue
        resolved = _module_source(repo_root, dotted)
        if resolved is None:
            # unresolvable and not ours: stdlib/third-party (never staged), or a local
            # reference that does not exist in this checkout (a real defect)
            visited.add(dotted)
            if dotted.split(".")[0] in _NAMESPACE_PREFIXES:
                raise NativeRunnerRefusal("candidate_source_module_absent", dotted)
            continue
        path, parts = resolved
        name = ".".join(parts)
        if name in visited:
            continue
        visited.add(name)
        # every ancestor package must be importable: importing ``a.b`` executes
        # ``a/__init__``, whose own imports then have to be staged as well
        pending.extend(".".join(parts[:depth]) for depth in range(1, len(parts)))
        data = path.read_bytes()
        if path.name == "__init__.py":
            staged = f"{Path(*parts).as_posix()}/__init__.py"
        else:
            staged = Path(*parts).with_suffix(".py").as_posix()
        if len(included) + 1 > CANDIDATE_SOURCE_MAX_FILES:
            raise NativeRunnerRefusal("candidate_source_too_large", "files")
        included[staged] = data
        pending.extend(sorted(_local_module_references(path, parts, repo_root)))
    leaked = sorted(name for name in included
                    if name.split("/")[0] in _TEST_TREE_PREFIXES)
    if leaked:
        # refused, never packed: worker code must not depend on the test tree
        raise NativeRunnerRefusal("candidate_source_test_dependency", leaked[0])
    for relative in CANDIDATE_DATA_PATHS:
        path = repo_root / relative
        if not path.is_file():
            raise NativeRunnerRefusal("candidate_source_data_absent", relative)
        included[relative] = path.read_bytes()
    total = sum(len(v) for v in included.values())
    if total > CANDIDATE_SOURCE_MAX_BYTES:
        raise NativeRunnerRefusal("candidate_source_too_large", str(total))
    for name, data in included.items():
        if name in CANDIDATE_DATA_PATHS:
            continue
        if not name.endswith(".py"):
            raise NativeRunnerRefusal("candidate_source_malformed", name)
        # an empty __init__.py is a legitimate package marker; an empty module is not
        if not data and not name.endswith("/__init__.py"):
            raise NativeRunnerRefusal("candidate_source_malformed", name)
    return included


def _repo_source_bytes(relative_name: str) -> bytes:
    """Read one reviewed source file from THIS repository, for packaging only."""
    path = Path(__file__).resolve().parent.parent / relative_name
    data = path.read_bytes()
    if not data or len(data) > 2 * 1024 * 1024:
        raise NativeRunnerRefusal("candidate_source_entry_absent", relative_name)
    return data


def candidate_source_package(packed: Mapping[str, bytes]) -> dict[str, bytes]:
    """The staged fixtures: the source tree plus the entry program.

    V12/F05 made two of these names fixed rather than incidental:

    * ``A2_ENTRY_RELATIVE_PATH`` is the operational program the production launcher
      executes, and
    * ``A2_TEST_ONLY_ENTRY_RELATIVE_PATH`` is the explicit TEST-ONLY program a fabricated
      connected leg executes.

    Both are staged from the SAME packaging operation, so the digest map the worker
    authenticates is the map of what is actually on disk -- including the entry that is
    running. Deriving either name separately is what made V11's source verification
    unmatchable.
    """
    package = {f"{A2_SOURCE_DIR}/{name}": data for name, data in packed.items()}
    if "term1_ai_worker/a2_test_only_entry.py" not in packed:
        # the TEST-ONLY entry is not reachable from the worker's import graph, so the
        # closure walk does not pull it in. It is packaged HERE, from the same call, so
        # the digest map still describes the bytes that are actually staged.
        package[f"{A2_SOURCE_DIR}/{A2_TEST_ONLY_ENTRY_NAME}"] = (
            _repo_source_bytes("term1_ai_worker/a2_test_only_entry.py"))
    package[A2_ENTRY_RELATIVE_PATH] = packed["term1_ai_worker/a2_seam_native_runner.py"]
    package[A2_TEST_ONLY_ENTRY_RELATIVE_PATH] = package[
        f"{A2_SOURCE_DIR}/{A2_TEST_ONLY_ENTRY_NAME}"]
    return package


def staged_source_root(running_program: Path | None = None) -> Path:
    """The custodian-staged source tree, derived from the RUNNING program's location.

    Two layouts exist and both are legitimate:

    * production: the operational entry IS ``<stage>/candidate_source/a2_seam_native_runner.py``,
      so the tree is its own directory;
    * the explicit TEST-ONLY entry runs ``<stage>/candidate_source/a2_test_only_entry.py``
      and imports the operational module from the package beside it, so the tree is
      again the directory the running program lives in.

    Deriving the tree from ``this module's`` path instead only worked for the first
    layout -- the module lives one level deeper (``.../candidate_source/term1_ai_worker/``)
    and produced a doubled path. That is the difference the V11 connected leg never
    exercised, because it never ran the staged program at all.
    """
    program = Path(running_program) if running_program is not None else Path(__file__)
    return program.resolve().parent


def _install_staged_candidate_source(*, running_program: Path | None = None) -> str:
    """Make the staged copy of THIS program the importable ``term1_ai_worker``.

    Under ``python -I`` there is no script directory on ``sys.path`` and no
    ``PYTHONPATH``, so a staged program cannot rely on ``import term1_ai_worker``
    finding anything at all. The accepted protected staging writes the reviewed
    source tree and this program into one custodian-sealed stage directory; the
    entry point authenticates its own file by digest and then imports the package
    FROM THAT COPY. Nothing outside the stage is added to the import path.
    """
    import importlib
    # V13/F02: the digest that matters is the digest of the program that is RUNNING --
    # the entry the specification selected and the custodian staged -- not of this
    # module's own file. For the v1 fabricated contract the two are the same file and
    # nothing changes; for the test-only entry they are different programs, and V12
    # compared the spec's declared entry digest (always the operational one) against this
    # module's digest, so a fabricated leg could only ever "match" by executing the
    # operational program. That is precisely the substitution F02 closes.
    digest = hashlib.sha256(
        Path(running_program or __file__).read_bytes()).hexdigest()
    # the staged tree sits beside this file: <A2_SOURCE_DIR>/...
    staged = staged_source_root(running_program)
    if not (staged / "term1_ai_worker" / "__init__.py").is_file():
        raise NativeRunnerRefusal("candidate_source_unimportable", "stage_root")
    if str(staged) not in sys.path:
        sys.path.insert(0, str(staged))
    try:
        package = importlib.import_module("term1_ai_worker")
    except Exception:                                   # noqa: BLE001
        raise NativeRunnerRefusal("candidate_source_unimportable") from None
    package_root = Path(package.__file__).resolve().parent
    if package_root.parent != staged:
        # a repository checkout, an installed package, or any other copy
        raise NativeRunnerRefusal("candidate_source_outside_stage")
    return digest


def _verify_staged_source(sha256s: Mapping[str, str], *,
                          entry_name: str | None = None,
                          running_program: Path | None = None) -> None:
    """B02: authenticate EVERY staged module, not only the entry point.

    A file that reached the stage but is not in the reviewed digest map, or a
    reviewed file that is missing or altered, is refused before any import.

    ``entry_name`` (F05) is the staged name of the program that is SUPPOSED to be
    executing. The whole tree is authenticated either way; the difference is that the
    running file must be exactly the one the spec named, so a fabricated leg cannot be
    executed by the operational entry (or the reverse) while every digest still checks.
    """
    staged = staged_source_root(running_program)
    # the digest map is keyed by the STAGED path, which carries the source prefix
    present = {f"{A2_SOURCE_DIR}/{path.relative_to(staged).as_posix()}": path
               for path in staged.rglob("*") if path.is_file()}
    if set(present) != set(sha256s):
        extra = sorted(set(present) - set(sha256s))[:5]
        missing = sorted(set(sha256s) - set(present))[:5]
        raise NativeRunnerRefusal("candidate_source_inventory_mismatch",
                                  f"extra={extra} missing={missing}")
    for name, expected in sha256s.items():
        if type(expected) is not str or len(expected) != 64:
            raise NativeRunnerRefusal("candidate_source_sha256_absent", name)
        actual = hashlib.sha256(present[name].read_bytes()).hexdigest()
        if not hmac.compare_digest(actual, expected):
            raise NativeRunnerRefusal("candidate_source_sha256_mismatch", name)
    if entry_name is not None:
        if entry_name not in sha256s:
            raise NativeRunnerRefusal("candidate_source_entry_absent", entry_name)
        running = hashlib.sha256(
            Path(running_program or __file__).read_bytes()).hexdigest()
        if not hmac.compare_digest(running, sha256s[entry_name]):
            # the program executing is not the program the spec declared
            raise NativeRunnerRefusal("candidate_source_entry_mismatch", entry_name)


def _containment_self(pid: int) -> dict:
    """Observations the worker can make about ITSELF inside the Job Object.

    These are what the worker can honestly report; the definitive containment
    evidence is the custodian's ``run_process_with_logon`` result, which the runner
    enforces separately. Nothing here is inferred from the probe.
    """
    observed = {"reporting_process_id": pid}
    try:
        observed["in_job_object"] = _process_is_in_job(pid)
    except Exception:                                   # noqa: BLE001
        observed["in_job_object"] = None
    return observed


def _process_is_in_job(pid: int) -> bool | None:       # pragma: no cover - Windows
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        in_job = wintypes.BOOL(0)
        ok = kernel32.IsProcessInJob(handle, None, ctypes.byref(in_job))
        return bool(in_job.value) if ok else None
    finally:
        kernel32.CloseHandle(handle)


def _worker_refusal() -> type:
    """The worker's own refusal type, imported from the authenticated stage.

    Kept in one place so a refusal raised before the staged tree is importable is
    still reported honestly, as a ``NativeRunnerRefusal``, instead of escaping as an
    ImportError with no bounded code.
    """
    try:
        from term1_ai_worker import a2_seam_worker as worker
    except Exception:                                   # noqa: BLE001
        return NativeRunnerRefusal
    return worker.WorkerRefusal


def worker_entry(spec_path: Path, report_path: Path, *,
                 running_program: Path | None = None) -> int:
    """Executed IN the worker account. Rebuilds the brief and runs the A2 leg.

    ``running_program`` names the file that is executing. The production launcher leaves
    it unset (this module IS the program). The explicit TEST-ONLY entry passes its own
    path, so the same authentication proves that the program running is the program the
    spec declared -- not merely that both files exist in the tree.
    """
    pid = os.getpid()
    try:
        brief_doc = deserialize_spec(Path(spec_path).read_bytes())
        # B01: the reviewed candidate source travels WITH the protected spec and is
        # staged by the accepted protected-file path. The worker imports exactly that
        # copy, which it has just confirmed by digest -- not a repo checkout it
        # cannot read under ``-I`` and not an unverified side copy.
        source_sha256 = brief_doc.get("candidate_source_sha256")
        if type(source_sha256) is not str or len(source_sha256) != 64:
            raise NativeRunnerRefusal("candidate_source_sha256_absent")
        staged_sha256s = brief_doc.get("candidate_source_sha256s")
        if type(staged_sha256s) is not dict or not staged_sha256s:
            raise NativeRunnerRefusal("candidate_source_sha256_absent", "inventory")
        # F03: the anchor commitment is read from the PROTECTED MANIFEST the custodian
        # staged beside the spec, and bound to the exact manifest digest the spec
        # names. It is deliberately NOT transported inside the spec: a commitment that
        # arrives with the keys it vouches for proves nothing, because whoever forged
        # the keys could have recomputed the commitment over them.
        #
        # The manifest is MANDATORY for the empirical transport (v2) and absent from the
        # accepted v1 fabricated contract, which must keep the exact bytes V8 accepted.
        # A v2 spec without a staged manifest therefore refuses; a v1 spec is unchanged.
        empirical_transport = (brief_doc.get("schema_version")
                               == SPEC_SCHEMA_EMPIRICAL)
        anchor_manifest = None
        if empirical_transport:
            # the ANCHOR MANIFEST is proved FIRST: it is the document that decides which
            # entry program this leg may run, so the source gate below must not run (and
            # must not pick an entry) before the manifest has been authenticated.
            manifest_path = Path(spec_path).parent / ANCHOR_MANIFEST_FILENAME
            if not manifest_path.is_file():
                raise NativeRunnerRefusal("anchor_manifest_not_staged")
            manifest_raw = manifest_path.read_bytes()
            declared_manifest_sha256 = brief_doc.get("anchor_manifest_sha256")
            if type(declared_manifest_sha256) is not str:
                raise NativeRunnerRefusal("anchor_manifest_digest_absent")
            if not hmac.compare_digest(
                    hashlib.sha256(manifest_raw).hexdigest(),
                    declared_manifest_sha256):
                raise NativeRunnerRefusal("anchor_manifest_digest_mismatch")
            anchor_manifest = deserialize_anchor_manifest(manifest_raw)
            verify_anchor_manifest(manifest=anchor_manifest, spec=brief_doc)
        # V13/F02: the entry is selected by the CLOSED TABLE from two authenticated
        # facts -- the spec's schema version and the AUTHENTICATED manifest's mode -- and
        # then it must also be the program the spec declared and the program actually
        # running. V12 chose from the manifest alone and never compared the result with
        # the spec, so a spec that named the operational entry while the manifest was
        # fabricated launched a program the spec had not selected. All three now agree
        # or nothing executes.
        entry_mode = (ENTRY_MODE_OPERATIONAL if anchor_manifest is None
                      else entry_mode_for(anchor_manifest))
        entry_name = select_entry(schema_version=brief_doc["schema_version"],
                                  entry_mode=entry_mode)
        declared_entry = brief_doc.get("candidate_source_entry")
        if declared_entry is not None and declared_entry != entry_name:
            # the custodian's own selection and the authenticated documents disagree
            raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                      "spec_manifest_disagree")
        if anchor_manifest is not None and anchor_manifest.get(
                "candidate_source_entry") not in (None, entry_name):
            raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                      "manifest_disagree")
        _verify_staged_source(staged_sha256s, entry_name=entry_name,
                              running_program=running_program)
        staged_sha256 = _install_staged_candidate_source(
            running_program=running_program)
        if not hmac.compare_digest(source_sha256, staged_sha256):
            raise NativeRunnerRefusal("candidate_source_sha256_mismatch")
        # imported ONLY after the staged tree is on sys.path and authenticated
        from term1_ai_worker import a2_seam_worker as worker
        _require_bounded_inventory(brief_doc["captured"])
        # F02: the empirical documents and public anchors, restored EXACTLY by the
        # spec decoder, are merged into the worker's anchors. The worker still
        # verifies every signature itself -- this only transports the documents.
        anchors = dict(brief_doc["trust_anchors"])
        anchors.update(brief_doc.get("empirical_anchors") or {})
        if anchor_manifest is not None:
            # the manifest -- not the spec -- is the source of the commitment
            anchors["anchor_manifest_commitment_sha256"] = anchor_manifest[
                "anchor_commitment_sha256"]
            anchors["anchor_manifest_verified"] = True
            # ... and that commitment is the one the empirical anchors must reproduce.
            # The keys in the spec are worthless unless they hash to the manifest's
            # value. (A fabricated manifest has a derived commitment and says so; only an
            # operational one asserts an independently established value.)
            from term1_ai_worker import empirical_authority as authority
            if anchor_manifest["test_only"] is False:
                authority.verify_anchor_commitment(
                    anchors=anchors,
                    expected_commitment_sha256=anchor_manifest[
                        "anchor_commitment_sha256"])
        brief = worker.WorkerBrief(
            captured=brief_doc["captured"],
            bundle_dir_name=brief_doc["bundle_dir_name"],
            lane=brief_doc["lane"], custody=brief_doc["custody"],
            grant=brief_doc["grant"], trust_anchors=anchors,
            reservation_proof=brief_doc["reservation_proof"],
            reservation_binding=brief_doc["reservation_binding"],
            now_utc=brief_doc["now_utc"], high_water=brief_doc["high_water"],
            expected_commit=brief_doc["expected_commit"],
            expected_tree=brief_doc["expected_tree"],
            expected_deployment_id=brief_doc["expected_deployment_id"],
            scientific=brief_doc["scientific"])
        if brief_doc.get("empirical_anchors") is not None:
            # F02/F03: the transported anchor commitment must AGREE with the spec's
            # own code/deployment identity. Two disagreeing statements of the same
            # fact are a refusal, never a precedence rule.
            empirical = brief_doc["empirical_anchors"]
            for spec_field, anchor_field in (
                    ("expected_commit", "commit"), ("expected_tree", "tree"),
                    ("expected_deployment_id", "deployment_id")):
                if brief_doc[spec_field] != empirical[anchor_field]:
                    raise NativeRunnerRefusal(
                        "spec_empirical_identity_conflict", spec_field)
        worker_result = worker.run_worker(brief)
        report = {"status": "OK",
                  "report": {**worker_result, "worker_pid": pid,
                             "containment_self": _containment_self(pid)},
                  "containment_self": _containment_self(pid)}
    except _worker_refusal() as refusal:
        report = {"status": "REFUSED", "code": refusal.code}
    except NativeRunnerRefusal as refusal:
        report = {"status": "REFUSED", "code": refusal.code}
    except BaseException as error:                 # noqa: BLE001
        # A worker that dies must leave a truthful, bounded reason behind -- a bare
        # exception class name is not diagnosable from the custodian's side.
        report = {"status": "ERROR", "code": type(error).__name__,
                  "detail": _bounded_error_detail(error)}
        missing = _missing_module_name(error)
        if missing is not None:
            # V6: the ONE case that must be diagnostic. A staged import closure that is
            # incomplete is a packaging defect, not a mystery, so the missing dotted
            # module name is carried out (identifier-bounded, never a path).
            report.update({"code": "missing_module", "module": missing})
    Path(report_path).write_text(json.dumps(report, sort_keys=True),
                                 encoding="utf-8")
    # Fail-closed exit codes: the report is written on every path, and the process
    # exit status itself signals the outcome so the parent cannot mistake a refusal
    # for a success even if it fails to read the report.
    return {"OK": 0, "REFUSED": 3, "ERROR": 4}[report["status"]]


A2_REPORT_MAX_BYTES = 64 * 1024 * 1024


def _a2_report_validator(raw_report: bytes, context: Mapping[str, Any]) -> dict:
    """Custodian-side gate for the A2 worker's report inside the accepted session.

    This replaces ONLY the probe-report validator, for a session whose staged
    program is the A2 worker instead of the probe. It is deliberately strict, and
    it checks exactly the fields that bind the report to the process the custodian
    launched:

    * the report parses, is bounded, and reports success;
    * the reporting PID is the launched PID (the report cannot come from elsewhere);
    * the worker's self-observed Job-Object membership is true;
    * the custodian SID is the custodian's, the worker SID is the worker's.

    The definitive containment evidence (suspended-at-create, job-bound-before-
    resume, descendants terminated, zero remaining) remains the accepted
    ``run_process_with_logon`` result, enforced by :func:`_require_a2_containment`.
    """
    report = read_a2_report(raw=raw_report)
    detail = {"worker_pid": report.get("worker_pid"),
              "report_transport": {"source": "protected_worker_io",
                                   "bytes_len": len(raw_report),
                                   "bytes_sha256": hashlib.sha256(
                                       raw_report).hexdigest()},
              "identity_source": report.get("identity_source")}
    launched_pid = context.get("worker_pid")
    if report.get("worker_pid") is None:
        # the worker entry does not claim a PID it cannot prove; the session binds
        # the process identity, so we record it from the context instead
        detail["worker_pid"] = launched_pid
    elif report.get("worker_pid") != launched_pid:
        raise NativeRunnerRefusal("a2_report_pid_mismatch",
                                  f"{report.get('worker_pid')}!={launched_pid}")
    self_report = report.get("containment_self") or {}
    if self_report.get("in_job_object") is not True:
        raise NativeRunnerRefusal("a2_worker_not_in_job_object",
                                  str(self_report.get("in_job_object")))
    if self_report.get("reporting_process_id") != launched_pid:
        raise NativeRunnerRefusal("a2_self_report_pid_mismatch")
    detail["a2_report"] = report
    return detail


def build_a2_launcher(*, accepted_launcher: Any, python_exe: Path,
                      spec_bytes: bytes, report_path: Path,
                      runner: Any = None, stage_dir_name: str = "",
                      expected_entry: str | None = None) -> Any:
    """Wrap the ACCEPTED launcher so the A2 leg runs after it, same account (N03/B02).

    The accepted probe runs **first and unchanged**. Only if it reports success does
    the A2 worker entry run, through the same accepted ``run_process_with_logon``
    containment, in the same restricted account.

    B02: the A2 leg's OWN containment evidence is required and retained. The probe's
    containment result is never substituted for it -- and the probe result is not
    returned as the session's worker result either, because the session validates
    the report *it* reads against the process *it* launched. The evidence is
    published through :func:`a2_containment_result`.
    """
    if runner is None:
        raise NativeRunnerRefusal("a2_launcher_runner_required")

    observed: dict[str, Any] = {}

    def _launcher(py_exe: Path, probe_script: Path, spec_file: Path,
                  probe_report: Path):
        result = accepted_launcher(py_exe, probe_script, spec_file, probe_report)
        if not (result.report_present and result.exit_code == 0):
            observed.update({"probe_ok": False})
            return result
        # B01: the spec is ALREADY staged -- the accepted protected-file path wrote,
        # sealed, ACL-checked and pinned it as a fixture in the stage directory. The
        # launcher never creates it; it proves the staged bytes are exactly the bytes
        # it serialized. The stage directory is located through the accepted layout:
        #   <run_root>/probe_code/<probe>.py  and  <run_root>/trusted_stage_parent/<stage_dir_name>
        run_root = probe_script.parent.parent
        a2_spec = (run_root / "trusted_stage_parent" / stage_dir_name
                   / A2_SPEC_FILENAME)
        if not a2_spec.exists():
            observed.update({"probe_ok": True, "a2_spec_staged": False})
            raise NativeRunnerRefusal("a2_spec_not_staged", a2_spec.name)
        if not hmac.compare_digest(a2_spec.read_bytes(), spec_bytes):
            raise NativeRunnerRefusal("a2_spec_bytes_mismatch")
        observed.update({"a2_spec_staged": True})
        # F03: the anchor manifest is a SECOND staged fixture. It is proved by the
        # digest the spec names, so the worker cannot be handed a manifest that was
        # swapped after the spec was signed off.
        # The manifest is part of the EMPIRICAL transport only. The accepted v1
        # fabricated confirmation has no manifest and must behave exactly as V8 did.
        spec_document = json.loads(spec_bytes.decode("utf-8"))
        expected_manifest_hex = spec_document.get("anchor_manifest_sha256")
        a2_manifest = (run_root / "trusted_stage_parent" / stage_dir_name
                       / ANCHOR_MANIFEST_FILENAME)
        if spec_document.get("schema_version") == SPEC_SCHEMA_EMPIRICAL:
            if not isinstance(expected_manifest_hex, str):
                raise NativeRunnerRefusal("anchor_manifest_digest_absent")
            if not a2_manifest.is_file():
                raise NativeRunnerRefusal("anchor_manifest_not_staged")
            if not hmac.compare_digest(
                    hashlib.sha256(a2_manifest.read_bytes()).hexdigest(),
                    expected_manifest_hex):
                raise NativeRunnerRefusal("anchor_manifest_digest_mismatch")
            observed.update({"anchor_manifest_staged": True})
        # T02: the A2 report is written into the ACCEPTED protected worker_io
        # directory -- the same directory, and the same DACL, the accepted probe's
        # report uses. Nothing is written to an ordinary workspace path.
        worker_io = run_root / WORKER_IO_DIR_NAME
        if not worker_io.is_dir():
            raise NativeRunnerRefusal("protected_worker_io_absent", str(worker_io))
        a2_report = worker_io / report_path.name
        # B02/T01: the isolated interpreter must import the EXACT REVIEWED CANDIDATE.
        # It cannot be this checkout -- ``-I`` puts neither the script directory nor
        # PYTHONPATH on the import path -- so it runs the staged copy the accepted
        # protected-file path wrote, inside the staged packaged-source tree.
        # ``-P`` keeps the entry's own directory off the path so nothing staged can
        # shadow a stdlib or third-party module.
        # V13/F02: the launcher executes the entry the SPECIFICATION selected, verified
        # against the staged inventory -- not a hard-coded operational program. V12 ran
        # ``A2_ENTRY_RELATIVE_PATH`` unconditionally, so a fabricated empirical leg was
        # launched as the operational program (which refuses a test domain) while the
        # spec, the manifest and the inventory all said the fabricated entry. The
        # closed table, the spec's own declaration and the staged digests must now name
        # ONE program before a process is created.
        staged_entries = spec_document.get("candidate_source_sha256s") or {}
        if not isinstance(staged_entries, dict):
            raise NativeRunnerRefusal("candidate_source_inventory_absent")
        if spec_document.get("schema_version") == SPEC_SCHEMA_EMPIRICAL:
            # R1: the launcher parses the manifest it just proved by digest. V13 read a
            # name (`anchor_manifest`) that is a PARAMETER of ``build_empirical_launcher``
            # and never a local of this function, so the native launcher raised
            # NameError on every v2 leg -- one of the reasons no native campaign could
            # reach a worker. The manifest is authenticated here by the same parser the
            # worker uses, so a caller cannot hand over a document that only looks like a
            # manifest.
            staged_manifest = deserialize_anchor_manifest(a2_manifest.read_bytes())
            entry_mode = entry_mode_for(staged_manifest)
            declared_entry = spec_document.get("candidate_source_entry")
            if declared_entry is None:
                raise NativeRunnerRefusal("candidate_source_entry_absent", "spec")
            selected_entry = select_entry(
                schema_version=spec_document["schema_version"],
                entry_mode=entry_mode)
            if declared_entry != selected_entry:
                raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                          "spec_manifest_disagree")
            if expected_entry is not None and expected_entry != declared_entry:
                # V13/F02: the caller that assembled the leg and the specification it
                # handed over must agree about which program runs. Two callers, one
                # program -- or nothing is launched.
                raise NativeRunnerRefusal("candidate_source_entry_mismatch",
                                          "caller_spec_disagree")
            bound = require_bound_entry(
                entry=declared_entry,
                schema_version=spec_document["schema_version"],
                inventory=staged_entries,
                declared_entry_sha256=spec_document.get(
                    "candidate_source_sha256"))
            entry_relative_path = bound["entry"]
        else:
            # v1: the accepted fabricated contract, byte for byte. Its program is the
            # accepted operational entry and no selection step is introduced.
            entry_relative_path = A2_ENTRY_RELATIVE_PATH
        entry_name = Path(entry_relative_path).name
        a2_entry = (run_root / "trusted_stage_parent" / stage_dir_name
                    / WORKER_STAGE_SUBDIR_NAME / entry_relative_path)
        if not a2_entry.is_file():
            raise NativeRunnerRefusal("candidate_source_not_staged", entry_name)
        observed.update({"entry_relative_path": entry_relative_path,
                         "entry_sha256": hashlib.sha256(
                             a2_entry.read_bytes()).hexdigest()})
        # the test-only entry demands to be invoked AS the test-only entry; that flag is
        # part of its own closed argument contract, not a weakening of the operational
        # one (whose ``--worker`` contract is unchanged).
        entry_arguments = ([str(python_exe), "-I", "-P", "-B", str(a2_entry),
                            "--worker", "--spec-file", str(a2_spec),
                            "--report-file", str(a2_report)]
                           if entry_relative_path == A2_ENTRY_RELATIVE_PATH else
                           [str(python_exe), "-I", "-P", "-B", str(a2_entry),
                            "--test-only", "--spec-file", str(a2_spec),
                            "--report-file", str(a2_report)])
        completed = runner(
            entry_arguments,
            capture_output=True, text=True)
        # T02: the launcher's runner returns the accepted WorkerExecutionResult.
        containment = completed
        observed.update({"probe_ok": True,
                         "exit_code": completed.exit_code,
                         "containment": _containment_evidence(containment),
                         "report_present": completed.report_present,
                         "report_bytes_len": len(completed.raw_report_bytes),
                         "report_bytes_sha256": hashlib.sha256(
                             completed.raw_report_bytes).hexdigest()})
        _require_a2_containment(containment=containment,
                                returncode=completed.exit_code,
                                report_present=completed.report_present,
                                report_bytes=completed.raw_report_bytes)
        # The A2 worker IS this staging session's worker: hand the session the A2
        # containment result so it validates the A2 report against the A2 process.
        return containment

    _launcher.a2_evidence = observed          # type: ignore[attr-defined]
    return _launcher


# --------------------------------------------------------------------------- #
# F01/F04: the EMPIRICAL leg through the ACCEPTED native session
# --------------------------------------------------------------------------- #

def build_empirical_launcher(*, accepted_launcher: Any, python_exe: Path,
                            spec_bytes: bytes, report_path: Path,
                            runner: Any = None,
                            stage_dir_name: str = A2_STAGE_DIR_NAME,
                            expected_entry: str | None = None) -> Any:
    """The accepted launcher, marked as an EMPIRICAL leg. No second staging path.

    The session lifecycle, the staging directory, the DACL, the pinned handles, the
    Job Object, the protected ``worker_io`` report transport and the cleanup are all
    the accepted ones. What this wrapper adds is bookkeeping only: it records that the
    leg it launched was the empirical one, so the consumer can require the empirical
    classification without guessing from the lane.

    It delegates to :func:`build_a2_launcher`, so there is exactly one implementation.
    """
    inner = build_a2_launcher(accepted_launcher=accepted_launcher,
                              python_exe=python_exe, spec_bytes=spec_bytes,
                              report_path=report_path, runner=runner,
                              stage_dir_name=stage_dir_name,
                              expected_entry=expected_entry)

    def _launcher(py_exe: Path, probe_script: Path, spec_file: Path,
                  probe_report: Path):
        # the accepted launcher runs the probe and then the A2 leg; nothing here
        # alters what it does or what it observes
        result = inner(py_exe, probe_script, spec_file, probe_report)
        # R1: the A2 containment evidence is published by the INNER launcher when it
        # runs. This wrapper used to return a bare function, so ``launcher.a2_evidence``
        # did not exist and the native leg raised AttributeError after its session had
        # already run -- invisible on the portable path, fatal on the owner's.
        _launcher.a2_evidence = getattr(inner, "a2_evidence", {})
        return result

    _launcher.a2_evidence = {}
    return _launcher


def execute_empirical_native_leg(*, staging: Any, workspace_parent: Path,
                                 pair: Any, password_buffer: Any,
                                 spec: Mapping, spec_bytes: bytes,
                                 candidate_package: Mapping[str, bytes],
                                 stage_dir_name: str = A2_STAGE_DIR_NAME,
                                 report_filename: str = A2_REPORT_FILENAME,
                                 anchor_manifest: bytes | None = None,
                                 entry_relative_path: str | None = None,
                                 workflow_id: str = "a2_seam_empirical_native"
                                 ) -> dict:
    """Run ONE empirical worker leg inside the accepted protected session (F01).

    This is the only way an empirical verification may execute for real. It shares
    every mechanism with the accepted fabricated native leg::

        launcher  -> build_empirical_launcher -> build_a2_launcher -> accepted launcher
        session   -> staging.execute_protected_stage_session  (unchanged)
        program   -> worker_entry (unchanged), executing worker.run_worker (unchanged)

    The empirical documents travel inside the v2 spec, and the worker authenticates
    them itself. Nothing here is a second Windows staging implementation.
    """
    tokens = verify_identities(pair, password_buffer)
    try:
        launcher = build_empirical_launcher(
            accepted_launcher=_accepted_launcher(pair=pair,
                                                 password_buffer=password_buffer),
            python_exe=tokens.worker_python, spec_bytes=spec_bytes,
            report_path=Path(report_filename),
            runner=_contained_runner(pair=pair, password_buffer=password_buffer),
            stage_dir_name=stage_dir_name,
            expected_entry=entry_relative_path)
        session = staging.execute_protected_stage_session(
            workspace_parent=Path(workspace_parent),
            stage_dir_name=stage_dir_name,
            fixture_files={A2_SPEC_FILENAME: spec_bytes,
                           **({ANCHOR_MANIFEST_FILENAME: anchor_manifest}
                              if anchor_manifest is not None else {})},
            worker_launcher=launcher, custodian_token=tokens.custodian,
            worker_token_snapshot=tokens.worker,
            worker_primary_token_handle=tokens.worker_handle,
            worker_python_exe=tokens.worker_python, workflow_id=workflow_id,
            untrusted_report_validator=_a2_report_validator,
            nested_stage_fixtures=dict(candidate_package))
        containment = flatten_a2_evidence(launcher.a2_evidence)
        _require_a2_containment(
            containment=_containment_object(containment),
            returncode=containment.get("exit_code"),
            report_present=containment.get("report_present"),
            report_bytes=session.get("caller_program_report_raw"))
        return {"session": session, "containment": containment,
                "tokens_report": tokens.report(), "launcher": launcher}
    finally:
        release_tokens(tokens)


def _staging_module() -> Any:
    """The accepted staging module, imported lazily.

    It imports Windows-only facilities at module scope, so it must not be imported at
    load time on a host that cannot run the route -- a refusal must come from an
    explicit check, not from an ImportError during a dry run.
    """
    from term1_ai_worker import windows_protected_staging as staging
    return staging


def _containment_object(published: Mapping) -> Any:
    """Rebuild the accepted containment result from its transported fields.

    The launcher publishes plain fields; the consumer re-applies the ACCEPTED
    ``_require_a2_containment`` rule to exactly those fields, so the enforcement is
    the same code that guards the fabricated leg.
    """
    from types import SimpleNamespace
    # R1: the launcher publishes the containment clauses in their own nested block
    # (``a2_evidence["containment"]``), beside the probe/exit/report facts. Reading them
    # from the TOP level found nothing and refused every native leg with
    # ``a2_containment_unverified`` -- after the session had already run.
    clauses = published.get("containment")
    source = clauses if isinstance(clauses, Mapping) else published
    return SimpleNamespace(**{name: source.get(name)
                              for name in (*CONTAINMENT_EVIDENCE_KEYS,
                                           *CONTAINMENT_OPTIONAL_KEYS)})


def flatten_a2_evidence(published: Mapping) -> dict:
    """One flat view of what the launcher published, for the observation readers.

    ``native_observations_from_session`` reads the containment clauses from the TOP level
    of the mapping it is given, while the launcher publishes them in their own nested
    ``containment`` block (``test_term1_a2_native_runner_interface`` asserts that block
    exists, so the nesting is the accepted shape). Rather than teach every reader about
    both shapes, the leg hands over ONE flattened view: the top-level facts are kept
    verbatim, the nested clauses are lifted beside them, and the nested block is retained
    so ``_containment_summary`` still finds it. Nothing is added, dropped or recomputed.
    """
    flat = dict(published)
    clauses = published.get("containment")
    if isinstance(clauses, Mapping):
        for key, value in clauses.items():
            flat.setdefault(key, value)
    return flat


#: V13/F04 — THE OBSERVATION TAXONOMY. Every reported fact carries which of these it
#: is, because "the session's cleanup block had a zero in it" and "this host cannot
#: observe Job Objects" are not the same kind of statement, and V12 reported them
#: identically.
OBSERVED_HERE = "OBSERVED_HERE"                  # measured on this host, this run
OBSERVED_BY_PARENT = "OBSERVED_BY_PARENT"        # the parent watched the child it made
STRUCTURAL = "STRUCTURAL"                        # a property of the code, not a measure
NOT_OBSERVABLE_ON_HOST = "NOT_OBSERVABLE_ON_HOST"  # genuinely unavailable here
SIMULATED_SUBSTITUTE = "SIMULATED_SUBSTITUTE"    # a labelled stand-in; never evidence
ABSENT = "ABSENT"                                # nobody observed it
OBSERVATION_CLASSES = (OBSERVED_HERE, OBSERVED_BY_PARENT, STRUCTURAL,
                       NOT_OBSERVABLE_ON_HOST, SIMULATED_SUBSTITUTE, ABSENT)

#: facts only a Windows kernel can produce, so a portable host must SAY it cannot see
#: them rather than reporting the value a Windows host would have produced.
WINDOWS_ONLY_OBSERVATIONS = ("created_suspended", "job_bound_before_resume",
                             "job_kill_on_close_configured",
                             "descendants_terminated_verified",
                             "active_job_processes_remaining",
                             "open_handles_remaining")

#: which channel produced each fact, by construction (not by inference at read time)
_OBSERVATION_CHANNEL = {
    "worker_pid": OBSERVED_BY_PARENT,
    "worker_creation_filetime": OBSERVED_BY_PARENT,
    "exit_code": OBSERVED_BY_PARENT,
    "exit_code_is_int": STRUCTURAL,
    "created_suspended": OBSERVED_HERE,
    "job_bound_before_resume": OBSERVED_HERE,
    "job_kill_on_close_configured": OBSERVED_HERE,
    "job_kill_on_close_folded_into_job_bound": STRUCTURAL,
    "descendants_terminated_verified": OBSERVED_HERE,
    "total_job_processes_observed": OBSERVED_HERE,
    "active_job_processes_remaining": OBSERVED_HERE,
    "open_handles_remaining": OBSERVED_HERE,
    "run_root_removed_verified": OBSERVED_HERE,
    "cleanup_ok": OBSERVED_HERE,
    "report_transport_source": STRUCTURAL,
    "report_bytes_present": OBSERVED_BY_PARENT,
    "observation_conflicts": STRUCTURAL,
}


def observed_pid(*, session: Mapping) -> dict:
    """F04: what the PARENT observed about the child it created.

    ``worker_execution.worker_pid`` is written by the launching code from the handle it
    holds. ``declared_pid`` is what the child says about itself. Keeping the two apart is
    the whole point: the consumer compares them and refuses a report whose self-report
    names a process the parent never launched.
    """
    execution = session.get("worker_execution") or {}
    launched = execution.get("worker_pid")
    return {"pid_observed_by_parent": launched if type(launched) is int else None,
            "pid_declared_by_worker": execution.get("declared_pid"),
            "pid_observed_by": execution.get("pid_observed_by", OBSERVED_BY_PARENT),
            "pid_binding_class": (OBSERVED_BY_PARENT
                                  if type(launched) is int and launched > 0 else ABSENT)}


def native_observations_from_session(*, session: Mapping,
                                     containment: Mapping) -> dict:
    """F04: the native observations, taken ONLY from real native results.

    Every value here comes from the accepted session or from the accepted
    ``ProcessContainmentResult``. Nothing is derived from a platform string, a custody
    label, a worker's self-report of success, or a ``status == EXECUTED``.
    """
    resources = dict(session.get("resource_and_cleanup") or {})
    worker_exec = dict(session.get("worker_execution") or {})
    exit_code = worker_exec.get("exit_code")
    # The session publishes the same facts the containment result carries. Two
    # disagreeing observations of one fact are a CONFLICT, not a precedence rule:
    # the later source must never silently win.
    conflict = []

    def _observed(field: str) -> Any:
        """One fact, observed twice. Both copies must agree; absence stays absent.

        The session's ``resource_and_cleanup`` block is the measurement taken during
        the staged lifecycle, and the containment result is the process-level result
        it was built from. Reading either alone would let a consumer accept a value
        that the other contradicts, so a disagreement is a refusal.
        """
        here = resources.get(field)
        there = containment.get(field)
        if here is not None and there is not None and here != there:
            conflict.append(field)
        return here if here is not None else there
    return {
        "source": "accepted_native_session",
        # process identity
        "worker_pid": containment.get("worker_pid"),
        "worker_creation_filetime": containment.get("worker_creation_filetime"),
        # the actual integer exit code of the launched process
        "exit_code": exit_code,
        "exit_code_is_int": type(exit_code) is int,
        # containment, observed at create/resume/close
        "created_suspended": containment.get("created_suspended"),
        "job_bound_before_resume": containment.get("job_bound_before_resume"),
        "job_kill_on_close_configured": _observed("job_kill_on_close_configured"),
        "job_kill_on_close_folded_into_job_bound": containment.get(
            "job_kill_on_close_folded_into_job_bound"),
        "descendants_terminated_verified": containment.get(
            "descendants_terminated_verified"),
        "total_job_processes_observed": containment.get(
            "total_job_processes_observed"),
        "active_job_processes_remaining": _observed(
            "active_job_processes_remaining"),
        # handles and disposal, from the session's own measurements
        "open_handles_remaining": resources.get("open_handles_remaining"),
        "run_root_removed_verified": resources.get("run_root_removed_verified"),
        "cleanup_ok": resources.get("cleanup_ok"),
        # the report arrived through the protected worker_io transport
        "report_transport_source": "protected_worker_io",
        "report_bytes_present": type(
            session.get("caller_program_report_raw")) is bytes,
        "observation_conflicts": conflict,
        # V13/F04: the honest taxonomy. Each fact says who observed it and how; a
        # simulated stand-in is labelled as one and is NEVER counted as evidence, and a
        # Windows-only fact on a host that cannot see it is reported as unavailable
        # rather than as the value a Windows host would have produced.
        "pid_binding": observed_pid(session=session),
        "observation_classes": _observation_classes(
            session=session, containment=containment),
    }


def _observation_classes(*, session: Mapping, containment: Mapping) -> dict:
    """Classify every observation by its source, from the session's own labels.

    The labels the session carries (``simulated_labels``) are the producer's statement
    about its own values; the classification here is the consumer's reading of them. A
    value the producer labelled simulated is ``SIMULATED_SUBSTITUTE`` -- whatever it
    happens to equal -- and a Windows-only fact this host did not measure is
    ``NOT_OBSERVABLE_ON_HOST``, not ``False``.
    """
    # R3/F02: BOTH label spellings are read. The accepted session publishes
    # ``simulated_session_observations`` and the portable leg publishes
    # ``simulated_labels``; reading only one of them let a producer label a value as a
    # stand-in and still have it classified as a measurement.
    from term1_ai_worker import empirical_declaration as _declaration

    simulated = _declaration._simulation_labels(session)
    classes: dict[str, str] = {}
    for field, channel in _OBSERVATION_CHANNEL.items():
        if field in simulated:
            classes[field] = SIMULATED_SUBSTITUTE
            continue
        classes[field] = channel
    for field in WINDOWS_ONLY_OBSERVATIONS:
        value = (containment.get(field) if containment.get(field) is not None
                 else (session.get("resource_and_cleanup") or {}).get(field))
        if field in simulated:
            classes[field] = SIMULATED_SUBSTITUTE
        elif value is None:
            classes[field] = NOT_OBSERVABLE_ON_HOST
        else:
            classes[field] = OBSERVED_HERE
    return classes


def require_no_simulation_in_evidence(*, observed: Mapping) -> dict:
    """F04/F05: a genuine-eligible observation set may contain NO stand-in.

    The gate that decides whether a run may be treated as native evidence is separate
    from the gate that decides whether the mechanism ran correctly.
    """
    classes = dict(observed.get("observation_classes") or {})
    substituted = sorted(field for field, kind in classes.items()
                         if kind == SIMULATED_SUBSTITUTE)
    if substituted:
        raise NativeRunnerRefusal("native_observation_simulated",
                                  ",".join(substituted))
    return {"simulation_absent": True, "classified": len(classes)}


def report_pid_binding(*, session: Mapping, worker_report: Mapping) -> dict:
    """F04: the report's PID must be the PID the parent launched, not merely an int.

    ``read_worker_report_from_session`` already refuses a mismatch between the transport
    commitment and the launched process. This is the other half: the report's OWN
    ``worker_pid`` and containment self-report are compared with the parent's
    observation, so a child that names a different process is refused here even if the
    transport bytes are internally consistent.
    """
    binding = observed_pid(session=session)
    launched = binding["pid_observed_by_parent"]
    if type(launched) is not int or launched <= 0:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch", "no_parent_pid")
    declared = worker_report.get("worker_pid")
    if declared is not None and declared != launched:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch", "report_pid")
    containment_self = worker_report.get("containment_self") or {}
    own = containment_self.get("reporting_process_id")
    if own is not None and own != launched:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch",
                                  "containment_self_pid")
    return {"pid_bound": True, "pid": launched, "basis": binding["pid_observed_by"]}


def require_native_observations(observed: Mapping[str, Any]) -> None:
    """F04: refuse any genuine-eligible path whose native observations are absent.

    This is the rule F04 asks for. It is NOT satisfied by a platform string, a
    caller-supplied custody label, a folded field, or an inferred value: each clause
    below is an observation the accepted session either made or did not make.
    """
    if not isinstance(observed, Mapping):
        raise NativeRunnerRefusal("native_observations_absent")
    required_true = ("created_suspended", "job_bound_before_resume",
                     "descendants_terminated_verified",
                     "run_root_removed_verified",
                     "report_bytes_present")
    missing = [name for name in required_true if observed.get(name) is not True]
    if observed.get("exit_code_is_int") is not True or observed.get("exit_code") != 0:
        missing.append("exit_code")
    if observed.get("active_job_processes_remaining") != 0:
        missing.append("active_job_processes_remaining")
    if observed.get("open_handles_remaining") != 0:
        missing.append("open_handles_remaining")
    if not isinstance(observed.get("worker_pid"), int) or observed.get("worker_pid") <= 0:
        missing.append("worker_pid")
    if observed.get("observation_conflicts"):
        raise NativeRunnerRefusal(
            "native_observation_conflict",
            ",".join(sorted(observed["observation_conflicts"])))
    if missing:
        raise NativeRunnerRefusal("native_observation_unverified",
                                  ",".join(sorted(missing)))


def _containment_evidence(containment: Any) -> dict:
    """Only the booleans the accepted containment actually reports."""
    if containment is None:
        return {}
    evidence = {key: getattr(containment, key, None)
                for key in (CONTAINMENT_EVIDENCE_KEYS + CONTAINMENT_OPTIONAL_KEYS
                            + CONTAINMENT_PROCESS_KEYS)}
    # the accepted contract folds kill-on-close into ``job_bound``; record that
    # explicitly instead of silently reporting a clause nobody measured
    evidence["job_kill_on_close_folded_into_job_bound"] = (
        getattr(containment, "job_kill_on_close_configured", None) is None
        and getattr(containment, "job_bound", None) is True)
    return evidence


def _require_a2_containment(*, containment: Any, returncode: int,
                            report_present: Any,
                            report_bytes: bytes | None = None) -> None:
    """B02: the A2 process must prove its OWN containment before anything else.

    Every clause is an observation of the process this launcher actually created:
    suspended at creation, assigned to the Job Object before it was resumed, kill-
    on-close configured, descendants terminated, zero job processes remaining, and
    a zero exit with a report present.
    """
    if containment is None:
        raise NativeRunnerRefusal("a2_containment_absent")
    required = {name: getattr(containment, name, None)
                for name in CONTAINMENT_EVIDENCE_KEYS}
    failed = [name for name, value in required.items()
              if (value != 0 if name == "active_job_processes_remaining"
                  else value is not True)]
    if failed:
        raise NativeRunnerRefusal("a2_containment_unverified", ",".join(failed))
    if report_present is not True:
        raise NativeRunnerRefusal("a2_report_absent")
    if returncode != 0:
        raise NativeRunnerRefusal(
            "a2_worker_failed",
            _refusal_code_from_bytes(report_bytes, returncode),
            diagnostics={"worker_detail": _refusal_detail_from_bytes(report_bytes)})


A2_CALLER_REPORT_CONTRACT = {
    "authoritative_field": "caller_program_report_raw",
    "diagnostic_field": "caller_program_report",
}


def read_worker_report_from_session(*, session: Mapping) -> tuple[dict, dict]:
    """V7-F01: consume the EXACT protected report bytes, never the diagnostic summary.

    The accepted protected-staging session hands the caller two different things:

    * ``caller_program_report_raw`` -- the authoritative evidence: exactly the bytes
      the worker wrote into the access-controlled ``worker_io`` directory;
    * ``caller_program_report`` -- a bounded, allowlisted DIGEST of those bytes for
      operator diagnostics, which is lossy by construction (identifier-only keys, no
      floats, truncated collections) and can never be evidence.

    The earlier reader took the parsed document out of the diagnostic digest, which
    silently dropped the six sibling FILENAMES (``model.joblib``, ``preprocessing.json``
    ... contain a dot) and every scientific float, and the run then failed continuity
    against a report that was never actually lost. Here the raw bytes are bound to the
    session's own transport commitment and to the launched process, parsed by the real
    strict parser, and NOTHING from the diagnostic digest is used as evidence.

    Returns ``(worker_report, transport)``.
    """
    raw = session.get(A2_CALLER_REPORT_CONTRACT["authoritative_field"])
    if type(raw) is not bytes:
        raise NativeRunnerRefusal("a2_report_transport_absent",
                                  A2_CALLER_REPORT_CONTRACT["authoritative_field"])
    contract = session.get("caller_program_report_contract")
    if type(contract) is not dict:
        raise NativeRunnerRefusal("a2_report_contract_absent")
    if contract.get("authoritative_field") != A2_CALLER_REPORT_CONTRACT[
            "authoritative_field"]:
        raise NativeRunnerRefusal("a2_report_contract_mismatch")
    if contract.get("diagnostic_is_lossy") is not True:
        # the producer must SAY the diagnostic copy is lossy; a session that claims
        # otherwise would be inviting exactly the substitution this function prevents
        raise NativeRunnerRefusal("a2_report_contract_mismatch")
    declared = contract.get("transport")
    if type(declared) is not dict:
        raise NativeRunnerRefusal("a2_report_transport_absent", "transport")
    # the bytes the session says it captured must be the bytes handed over
    if declared.get("report_bytes_len") != len(raw):
        raise NativeRunnerRefusal("a2_report_transport_mismatch", "report_bytes_len")
    digest = hashlib.sha256(raw).hexdigest()
    if not hmac.compare_digest(str(declared.get("report_bytes_sha256") or ""), digest):
        raise NativeRunnerRefusal("a2_report_transport_mismatch",
                                  "report_bytes_sha256")
    # ... and the report must be the one THIS process wrote.
    execution = session.get("worker_execution") or {}
    launched_pid = execution.get("worker_pid")
    if type(launched_pid) is not int or launched_pid <= 0:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch", "worker_pid")
    if declared.get("worker_pid") != launched_pid:
        # the transport was committed for a different process than the one launched
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch", "worker_pid")
    if execution.get("report_present") is not True:
        raise NativeRunnerRefusal("a2_report_absent")
    worker_report = read_a2_report(raw=raw)
    worker_report = _require_strict_report(worker_report)
    if worker_report.get("worker_pid") != launched_pid:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch", "report_pid")
    if (worker_report.get("containment_self") or {}).get(
            "reporting_process_id") != launched_pid:
        raise NativeRunnerRefusal("a2_report_process_binding_mismatch",
                                  "reporting_process_id")
    return worker_report, {
        "source": "protected_worker_io",
        "bytes_len": len(raw),
        "bytes_sha256": digest,
        "declared_bytes_sha256": declared.get("report_bytes_sha256"),
        "transport_bound": True,
        "worker_pid": launched_pid,
        "diagnostic_copy_used": False,
        "diagnostic_copy_lossy": True,
    }


def _require_strict_report(report: Any) -> dict:
    """Re-assert the strict report contract on an already-parsed A2 report."""
    if type(report) is not dict or report.get("status") != "EXECUTED":
        raise NativeRunnerRefusal("a2_report_malformed")
    for key in ("identity", "sibling_sha256s", "authorization", "runtime",
                "science", "controls", "continuity", "refusal_controls"):
        if key not in report:
            raise NativeRunnerRefusal("a2_report_malformed", key)
    return report


def _refusal_code_from_bytes(raw: bytes | None, returncode: int) -> str:
    """Best-effort refusal code for the operator's log; never used as a verdict.

    T02: read from the bytes the protected session already captured, so the custodian
    never has to reach into a path to explain a failure.
    """
    try:
        if not raw:
            return f"exit_{returncode}"
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        return f"exit_{returncode}"
    if type(doc) is dict and type(doc.get("code")) is str:
        return f"{doc.get('status')}:{doc['code']}"
    return f"exit_{returncode}"


def _refusal_detail_from_bytes(raw: bytes | None) -> str | None:
    """The bounded diagnostic the worker left, for the operator's log.

    V6: only the fields the worker itself classified are preserved -- the missing
    module name (validated again here, never trusted) and the short scrubbed detail.
    Never a traceback, never a path, never a byte of the artifact.
    """
    try:
        if not raw:
            return None
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        return None
    if type(doc) is not dict:
        return None
    parts: list[str] = []
    module = doc.get("module")
    if type(module) is str and _MODULE_NAME_RE.fullmatch(module) is not None:
        parts.append(f"module={module}")
    detail = doc.get("detail")
    if type(detail) is str:
        parts.append(_scrub_error_text(detail, 300))
    return "; ".join(part for part in parts if part) or None


def read_a2_report(*, raw: bytes | None = None,
                   report_path: Path | None = None) -> dict:
    """Strictly read the A2 worker report (N03/B01).

    ``raw`` is the report the accepted staging session actually read from the
    protected worker-IO directory; ``report_path`` is only a fallback for callers
    outside that session. The protected path is preferred: it needs no unprotected
    copy of the worker's output.
    """
    if raw is None:
        if report_path is None:
            raise NativeRunnerRefusal("a2_report_absent")
        raw = Path(report_path).read_bytes()
    if type(raw) is not bytes or not 0 < len(raw) <= A2_REPORT_MAX_BYTES:
        raise NativeRunnerRefusal("a2_report_bounds")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise NativeRunnerRefusal("a2_report_malformed") from None
    if type(doc) is not dict or doc.get("status") not in (
            "OK", "REFUSED", "ERROR"):
        raise NativeRunnerRefusal("a2_report_malformed")
    if doc["status"] != "OK":
        raise NativeRunnerRefusal("a2_worker_refused",
                                  str(doc.get("code", "unknown")))
    report = doc.get("report")
    if type(report) is not dict or report.get("status") != "EXECUTED":
        raise NativeRunnerRefusal("a2_report_malformed")
    return report


def _require_controls_consistent(worker_report: Mapping) -> dict:
    """V7 §6: the report's own control claims must agree with its measurements.

    ``build_evidence_record`` folds the worker's ``controls`` mapping into the evidence
    record, so a report whose summary says ``discrepancy_within_tolerance: true`` while
    its ``science`` block has no finite in-tolerance measurement would be issued as if
    the measurement had happened. The worker's own production functions are re-run
    here over the transported science/authorization/runtime/refusal blocks and any
    disagreement -- in either direction -- is refused. This is not a second pipeline:
    it is the same ``scientific_controls`` the worker ran, applied by the consumer to
    the bytes it received.
    """
    from term1_ai_worker import a2_seam_worker as worker

    claimed = dict(worker_report.get("controls") or {})
    science = worker_report.get("science") or {}
    derived = worker.scientific_controls(science)
    authorization = worker_report.get("authorization") or {}
    runtime = worker_report.get("runtime") or {}
    derived["authorization_verified_inside_worker"] = (
        authorization.get("verified_inside_worker") is True)
    derived["runtime_measured_inside_worker"] = (
        runtime.get("measured_inside_worker") is True)
    derived["scientific_requested"] = True
    derived["single_deserialization"] = (
        (worker_report.get("trace") or {}).get("deserializations") == 1)
    derived["single_loader_invocation"] = (
        (worker_report.get("trace") or {}).get("loader_invocations") == 1)
    derived["no_pathname_fallback"] = (
        (worker_report.get("trace") or {}).get(
            "unbound_descriptor_path_absent") is True)
    derived["refusal_controls_passed"] = (
        (worker_report.get("refusal_controls") or {}).get("passed") is True)
    # a MEASURED float in tolerance is the only thing that can satisfy the discrepancy
    # control; an int, a bool, a string, NaN or an absent value cannot
    measurement = science.get("max_abs_discrepancy")
    derived["discrepancy_within_tolerance"] = (
        type(measurement) is float and math.isfinite(measurement)
        and measurement <= 1e-9)
    disagreements = sorted(
        name for name, value in derived.items()
        if name in claimed and claimed.get(name) is not value)
    if disagreements:
        raise NativeRunnerRefusal("a2_report_controls_inconsistent",
                                  ",".join(disagreements))
    return derived


def consume_worker_session(*, session: Mapping, snapshot: Any, identity: Mapping,
                          anchors: Any, custody: str, authorization_id: str,
                          revocation_guard: Any = None) -> dict:
    """V7: the COMPLETE post-worker consumer path, in production, in one place.

    This is the only implementation of "the worker ran; now turn its output into
    verified fabricated evidence". The native runner calls it, and so does the
    mandatory end-to-end verification -- so a defect in this path cannot be hidden by
    a test double that re-implements it.

    Order is deliberate and each step re-checks the previous one:

    1. the report arrives as the EXACT protected bytes, bound to the transport
       commitment and to the launched process (:func:`read_worker_report_from_session`);
    2. complete capture continuity over all six siblings and the bound identity;
    3. cleanup, measured from the session's own recorded observations;
    4. revocation, immediately before issuance;
    5. record construction and envelope signing;
    6. independent envelope verification, with the fabricated classification being the
       only acceptable outcome -- anything else is fatal;
    7. the sanitized operator result.

    Every refusal is a :class:`NativeRunnerRefusal` carrying its own bounded code.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import a2_seam_trust as trust

    worker_report, report_transport = read_worker_report_from_session(session=session)
    scientific = _require_controls_consistent(worker_report)
    continuity = verify_capture_continuity(snapshot=snapshot,
                                           worker_report=worker_report)
    cleanup = evidence.measure_cleanup_from_session(session=session,
                                                   worker_report=worker_report)
    if not evidence.cleanup_verified(cleanup):
        raise NativeRunnerRefusal("cleanup_unverified",
                                  ",".join(evidence.cleanup_failures(cleanup)))
    # revocation is re-checked immediately before issuance: the grant is committed by
    # now, so only revocation can still forbid it
    if revocation_guard is not None:
        revocation_guard()
    provenance = evidence.AuthorityProvenance.fabricated(host_is_native_windows=True)
    envelope = evidence.issue_envelope(
        worker_report=worker_report, cleanup=cleanup,
        context=evidence.IssuanceContext(
            commit=identity["commit"], tree=identity["tree"],
            deployment_id=anchors.deployment_id,
            completed_at_utc=trust.trusted_now(), provenance=provenance),
        provenance=provenance, custody=custody,
        issuance_key=anchors.evidence_issuance_key,
        authorization_id=authorization_id)
    # VERIFY the fabricated envelope before reporting success. The accepted verifier
    # checks the HMAC over the whole payload (classification included), the signed
    # domain, the record digest and every bound identity -- and then refuses a
    # fabricated envelope FOR GENUINE USE. That refusal is the correct classification,
    # so it is the expected outcome; any OTHER refusal means the envelope cannot be
    # trusted and is fatal. A genuine classification here is impossible, and fatal.
    try:
        evidence.verify_envelope(
            envelope=envelope, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=authorization_id,
            expected_commit=identity["commit"], expected_tree=identity["tree"],
            expected_deployment_id=anchors.deployment_id,
            expected_identity=snapshot.identity,
            expected_sibling_sha256s=snapshot.sibling_sha256s)
    except evidence.EvidenceRefusal as refusal:
        if refusal.code != evidence.REFUSAL_NOT_ISSUABLE_AS_GENUINE:
            raise NativeRunnerRefusal("envelope_unverified", refusal.code) from None
        envelope_verification = {"verified": True, "issuable_as_genuine": False,
                                 "refused_for_genuine_use": refusal.code}
    else:                                        # pragma: no cover - impossible today
        raise NativeRunnerRefusal("envelope_classified_genuine")
    return {"worker_report": worker_report, "report_transport": report_transport,
            "scientific_controls": scientific,
            "continuity": continuity, "cleanup": cleanup, "envelope": envelope,
            "envelope_verification": envelope_verification,
            "operator_result": _operator_result(
                worker_report=worker_report, cleanup=cleanup,
                continuity=continuity, envelope=envelope,
                envelope_verification=envelope_verification,
                transport=report_transport, custody=custody)}


def _operator_result(*, worker_report: Mapping, cleanup: Mapping,
                     continuity: Mapping, envelope: Mapping,
                     envelope_verification: Mapping, transport: Mapping,
                     custody: str) -> dict:
    """The final sanitized operator result: measurements, never bytes or paths."""
    return {"status": "FABRICATED_NATIVE_VERIFIED",
            "custody": custody,
            "custody_native": custody == "NATIVE_HANDLE_PINNED",
            "report_transport": dict(transport),
            "continuity": dict(continuity),
            "cleanup": _cleanup_summary(cleanup),
            "science": _science_summary(worker_report),
            "envelope_verification": dict(envelope_verification),
            "evidence_domain": envelope["domain"],
            "evidence_issuable_as_genuine": False,
            "evidence_classification": {
                key: envelope["payload"][key]
                for key in ("domain", "evidence_class", "issuable_as_genuine",
                            "derived_from")},
            "historical_gate": HISTORICAL_GATE}


# --------------------------------------------------------------------------- #
# N04: custody and continuity from the ACTUAL capture
# --------------------------------------------------------------------------- #

def verify_capture_continuity(*, snapshot: Any, worker_report: Mapping) -> dict:
    """Complete marker/manifest/source/panel/six-sibling continuity (N04).

    The runner consumes the authenticated snapshot's bytes; custody is whatever the
    capture boundary reported, never a hard-coded constant.
    """
    from term1_ai_worker import a2_seam_worker as worker
    from term1_ai_worker.captured_bundle import SIBLINGS
    problems = []
    for key in worker.BOUND_IDENTITY_KEYS:
        if worker_report["identity"][key] != snapshot.identity[key]:
            problems.append(key)
    if dict(worker_report["sibling_sha256s"]) != dict(snapshot.sibling_sha256s):
        problems.append("sibling_sha256s")
    # Reachable guard: the worker must report EXACTLY the accepted six sibling
    # names, and the authenticated snapshot must carry exactly those too. A
    # snapshot cannot be built with a short inventory (the trust boundary refuses
    # it), so the count is asserted against the accepted constant, and the
    # comparison above already makes any substituted name a mismatch.
    if set(worker_report["sibling_sha256s"]) != set(SIBLINGS):
        problems.append("sibling_names")
    if set(snapshot.sibling_sha256s) != set(SIBLINGS):
        problems.append("snapshot_sibling_names")
    if len(SIBLINGS) != 6:                       # the accepted inventory itself
        problems.append("accepted_sibling_count")
    # Marker continuity is checked against the bytes the snapshot actually holds,
    # not merely for a non-empty field: the accepted marker must be in the
    # authenticated inventory and its digest must be the one the capture bound.
    from term1_ai_worker.a2_seam import MARKER
    if MARKER not in snapshot.inventory():
        problems.append("marker_absent")
    elif not hmac.compare_digest(
            hashlib.sha256(snapshot.buffer(MARKER)).hexdigest(),
            snapshot.marker_sha256 or ""):
        problems.append("marker_digest")
    if snapshot.custody not in ("NATIVE_HANDLE_PINNED", "SIMULATED_CAPTURE_BYTES"):
        problems.append("custody_class")
    if problems:
        raise NativeRunnerRefusal("capture_continuity_failed",
                                  ",".join(problems))
    return {"continuity_verified": True, "siblings": len(SIBLINGS),
            "custody": snapshot.custody,
            "custody_native": snapshot.custody == "NATIVE_HANDLE_PINNED"}


# --------------------------------------------------------------------------- #
# The consolidated runner
# --------------------------------------------------------------------------- #

def run_fabricated_native_verification(*, workspace_parent: Path, pair: AccountPair,
                                       password_buffer: Any, repo_root: Path,
                                       staging: Any = None,
                                       runner: Any = subprocess.run) -> dict:
    """W-1…W-4 in one pass. Fabricated artefacts and test-only authorities only."""
    _require_windows()
    from term1_ai_worker import a2_seam as seam
    from term1_ai_worker import a2_seam_trust as trust
    from term1_ai_worker import synthetic_ipc_harness as harness

    if staging is None:                              # pragma: no cover - Windows
        from term1_ai_worker import windows_protected_staging as staging

    identity = measure_checkout_identity(Path(repo_root))
    runtime = measure_python_identity(Path(pair.python_exe), run=runner)
    tokens = verify_identities(pair, password_buffer)
    result: dict = {"runner": RUNNER_ID, "checkout": identity, "runtime": runtime,
                    "tokens": tokens.report(), "fabricated": True}
    try:
        fixture = harness.build_synthetic_accepted_package(
            Path(workspace_parent) / "fixture")
        captured = harness.capture_artifact_inventory(fixture.bundle_dir)
        _require_bounded_inventory(captured)
        manifest = json.loads(captured["manifest.json"])
        _require_fabricated_manifest(manifest)

        pinned = trust.PinnedArtifactIdentity(
            bundle_dir_name=fixture.bundle_dir.name,
            manifest_sha256=hashlib.sha256(captured["manifest.json"]).hexdigest(),
            source_sha256=manifest["research_authorization"][
                "expected_source_sha256"],
            marker_sha256=hashlib.sha256(
                captured["POST_RUN_ACCEPTANCE.json"]).hexdigest(),
            panel_contract_sha256=manifest["panel_contract"]["contract_sha256"])

        # N04: native capture under the custodian ACL; custody is MEASURED.
        snapshot = seam.capture_and_authenticate(
            bundle_dir=fixture.bundle_dir, trusted_root=fixture.trusted_root,
            signing_key=fixture.signing_key, pinned=pinned, native=True)

        state_dir = Path(workspace_parent) / "state"
        authorities = _test_authorities()
        anchors = trust.build_trust_anchors(
            producer_hmac_key=fixture.signing_key,
            execution_authorization_public_key=authorities["execution_public"],
            evidence_issuance_key=authorities["evidence_key"],
            review_anchor=authorities["review_public"].public_bytes_raw(),
            deployment_id="fabricated-native-deployment-0001",
            commit=identity["commit"], tree=identity["tree"], state_dir=state_dir)
        grant = _sign_fabricated_grant(snapshot=snapshot, authorities=authorities,
                                       anchors=anchors)
        consumption = trust.ConsumptionState(state_dir)
        proof = consumption.reserve(
            authorization_id=grant["authorization_id"],
            high_water_seq=grant["high_water_seq"])
        # T03: the CUSTODIAN -- the only holder of the authority key -- authenticates
        # the receipt MAC and proves the reservation is live in the durable state,
        # before any process is launched. The worker's keyless check below is a
        # structural consistency check and is NOT called authentication anywhere.
        reservation = consumption.verify_reservation_proof(
            proof, authorization_id=grant["authorization_id"],
            high_water_seq=grant["high_water_seq"],
            authority_key=consumption.authority_key())
        if reservation.get("receipt_authenticated") is not True:
            raise NativeRunnerRefusal("reservation_not_authenticated")
        consumption.assert_live(authorization_id=grant["authorization_id"])
        if grant["authorization_id"] not in consumption.reserved():
            raise NativeRunnerRefusal("reservation_not_live")

        spec = {
            "captured": {n: snapshot.buffer(n) for n in snapshot.inventory()},
            "bundle_dir_name": snapshot.bundle_dir.name,
            "lane": snapshot.lane, "custody": snapshot.custody, "grant": grant,
            "trust_anchors": anchors.worker_anchors(
                scratch_root=state_dir / "worker_scratch"),
            "reservation_proof": proof,
            # T03: the reservation the custodian just authenticated and proved live,
            # bound into the protected spec by digest so the worker verifies against
            # the same material the custodian validated -- not a caller's copy.
            "reservation_binding": consumption.reservation_binding(
                proof=proof, authorization_id=grant["authorization_id"],
                high_water_seq=grant["high_water_seq"]),
            "now_utc": trust.trusted_now(), "high_water": 0,
            "expected_commit": anchors.commit, "expected_tree": anchors.tree,
            "expected_deployment_id": anchors.deployment_id,
            "scientific": True,
            # B01/B02: the program that must run this spec is authenticated by digest,
            # and so is every staged module it will import.
            "candidate_source_sha256": hashlib.sha256(
                Path(__file__).read_bytes()).hexdigest(),
            "candidate_source_sha256s": {},
        }
        # The reviewed candidate source travels WITH the spec, staged by the same
        # protected-file lifecycle. The restricted worker cannot import a checkout
        # under ``-I``; it imports exactly this staged copy.
        candidate_package = candidate_source_package(
            pack_candidate_source(Path(__file__).resolve().parents[1]))
        spec["candidate_source_sha256s"] = {
            name: hashlib.sha256(data).hexdigest()
            for name, data in candidate_package.items()}
        if spec["candidate_source_sha256s"].get(A2_ENTRY_RELATIVE_PATH) != \
                spec["candidate_source_sha256"]:
            raise NativeRunnerRefusal("candidate_source_entry_mismatch")
        spec_bytes = serialize_spec(spec)
        if deserialize_spec(spec_bytes)["captured"] != spec["captured"]:
            raise NativeRunnerRefusal("spec_roundtrip_failed")

        # B01/T01: the A2 spec is a flat staged FIXTURE -- written, sealed, ACL-checked,
        # identity-pinned and byte-verified by the accepted flat lifecycle, as part of
        # the non-empty fixture map the accepted session requires. The packaged SOURCE
        # cannot be a flat map (the accepted contract compares os.listdir(stage_dir)
        # against the fixture names), so it travels through the bounded nested-staging
        # extension: one flat, safely-named directory, every entry staged by the same
        # lifecycle, verified recursively. The flat contract is unchanged.
        fixture_map = {A2_SPEC_FILENAME: spec_bytes}
        state = trust.ConsumptionState(state_dir)
        authorization_id = grant["authorization_id"]
        high_water_seq = grant["high_water_seq"]
        # T02: the report leaves the restricted account only through the session's
        # bounded read of the protected worker_io directory. The runner supplies the
        # FILENAME; the accepted session supplies the directory, its DACL, and the
        # bounded read. No unprotected report path is created or used.
        report_path = Path(A2_REPORT_FILENAME)
        launcher = build_a2_launcher(
            accepted_launcher=_accepted_launcher(
                pair=pair, password_buffer=password_buffer),
            python_exe=tokens.worker_python, spec_bytes=spec_bytes,
            report_path=report_path,
            runner=_contained_runner(pair=pair, password_buffer=password_buffer),
            stage_dir_name=A2_STAGE_DIR_NAME)

        executed = False
        try:
            # B03: revocation is re-read from disk immediately before execution.
            state.assert_live(authorization_id=authorization_id)
            session = staging.execute_protected_stage_session(
                workspace_parent=Path(workspace_parent),
                stage_dir_name=A2_STAGE_DIR_NAME,
                fixture_files=fixture_map, worker_launcher=launcher,
                custodian_token=tokens.custodian,
                worker_token_snapshot=tokens.worker,
                worker_primary_token_handle=tokens.worker_handle,
                worker_python_exe=tokens.worker_python,
                workflow_id="a2_seam_fabricated_native",
                untrusted_report_validator=_a2_report_validator,
                nested_stage_fixtures=dict(candidate_package))
            executed = True
        finally:
            # B03: ONE completion point. Success commits; any failure BURNS the
            # reservation permanently so it can never be replayed.
            state.complete(authorization_id=authorization_id,
                           high_water_seq=high_water_seq, executed=executed)

        # V7: everything after the worker returns goes through ONE production function,
        # so this native path and the mandatory end-to-end verification in the test
        # suite exercise the SAME code -- there is no second evidence pipeline. The
        # only thing this path adds is its own revocation guard, re-read from disk.
        post = consume_worker_session(
            session=session, snapshot=snapshot, identity=identity,
            anchors=anchors, custody=snapshot.custody,
            authorization_id=authorization_id,
            revocation_guard=lambda: state.assert_not_revoked(
                authorization_id=authorization_id))
        worker_report = post["worker_report"]
        continuity = post["continuity"]
        cleanup = post["cleanup"]
        envelope = post["envelope"]
        envelope_verification = post["envelope_verification"]

        containment = dict(launcher.a2_evidence)

        result.update({"session": _sanitize(session), "continuity": continuity,
                       "report_transport": post["report_transport"],
                       "custody": snapshot.custody,
                       "authorization": {
                           "authorization_id": authorization_id,
                           "high_water_seq": high_water_seq,
                           "reserved_before_execution": True,
                           "committed_after_success": True,
                           "receipt_authenticated": trust.ConsumptionState
                               .verify_reservation_proof(
                                   proof, authorization_id=authorization_id,
                                   high_water_seq=high_water_seq,
                                   authority_key=state.authority_key())
                               ["receipt_authenticated"],
                           "revocation_checked_before_execution": True,
                           "revocation_checked_before_issuance": True},
                       "containment": _containment_summary(containment),
                       "cleanup": _cleanup_summary(cleanup),
                       "envelope_verification": envelope_verification,
                       "science": _science_summary(worker_report),
                       "evidence_domain": envelope["domain"],
                       "evidence_issuable_as_genuine": False,
                       "evidence_classification": {
                           key: envelope["payload"][key]
                           for key in ("domain", "evidence_class",
                                       "issuable_as_genuine", "derived_from")},
                       "historical_gate": HISTORICAL_GATE})
        return result
    finally:
        release_tokens(tokens)


SCIENCE_KEYS = ("fixture_count", "verified_fixture_count",
                 "abstained_fixture_count", "other_fixture_count",
                 "all_coalitions_evaluated", "repeatable", "additivity_passed",
                 "score_calibration_passed", "shap_sum_check_passed", "lime_status",
                 "lime_withheld", "serving_eligibility", "clinical_use_authorized",
                 "approved_for_serving", "max_abs_discrepancy")


def _require_bounded_inventory(captured: Mapping[str, bytes]) -> None:
    """Refuse an inventory that is not exactly the accepted one, byte-bounded.

    The names are the accepted ``INVENTORY`` (manifest + marker + six siblings) and
    the bounds are the accepted ``MAX_FILE`` / ``MAX_TOTAL`` -- the transport must
    not be able to carry anything the library would refuse to load.
    """
    from term1_ai_worker.captured_bundle import INVENTORY, MAX_FILE, MAX_TOTAL
    if set(captured) != set(INVENTORY):
        raise NativeRunnerRefusal("spec_inventory_unexpected",
                                  ",".join(sorted(set(captured) ^ set(INVENTORY))))
    total = 0
    for name, data in captured.items():
        if type(data) is not bytes or not data:
            raise NativeRunnerRefusal("spec_inventory_unexpected", name)
        if len(data) > MAX_FILE:
            raise NativeRunnerRefusal("spec_too_large", name)
        total += len(data)
    if total > MAX_TOTAL:
        raise NativeRunnerRefusal("spec_too_large", str(total))


def _require_fabricated_manifest(manifest: Mapping) -> None:
    """Fabricated-only gate: a non-synthetic manifest never enters this runner."""
    if not isinstance(manifest, Mapping):
        raise NativeRunnerRefusal("fixture_not_fabricated")
    if manifest.get("eligibility", {}).get("synthetic_only") is not True:
        raise NativeRunnerRefusal("fixture_not_fabricated")


CONTAINMENT_KEYS = ("probe_ok", "exit_code", "report_present")
#: The containment clauses proven by the ACCEPTED ``WorkerExecutionResult``, which is
#: what ``run_process_with_logon`` is reduced to by the accepted staging launcher.
#: Note ``job_bound``: the accepted contract defines it as
#: ``job_bound_before_resume and job_kill_on_close_configured``, so kill-on-close is
#: a conjunct of this clause and is not a separate field of that type.
CONTAINMENT_EVIDENCE_KEYS = ("created_suspended", "job_bound",
                             "job_bound_before_resume",
                             "descendants_terminated_verified",
                             "active_job_processes_remaining")

#: Reported only when a caller hands over the RAW containment object (which does
#: expose it). Never required from the accepted type, and never invented.
CONTAINMENT_OPTIONAL_KEYS = ("job_kill_on_close_configured",)

#: R1: the PROCESS identity facts the accepted containment result also carries. They are
#: published separately from the containment clauses because they are not Job Object
#: clauses, but a consumer that reads only the clauses cannot bind the report to a
#: process -- ``native_observations_from_session`` therefore saw ``worker_pid: None`` on
#: every launcher-produced leg and refused it.
CONTAINMENT_PROCESS_KEYS = ("worker_pid", "worker_creation_filetime",
                            "total_job_processes_observed")


def _containment_summary(observed: Mapping) -> dict:
    """B02: the A2 leg's OWN containment, as reported by the accepted launcher."""
    summary = {key: observed.get(key) for key in CONTAINMENT_KEYS}
    observed_clauses = observed.get("containment") or {}
    summary["kill_on_close_folded_into_job_bound"] = bool(
        observed_clauses.get("job_kill_on_close_folded_into_job_bound"))
    summary["a2"] = {key: observed_clauses.get(key)
                     for key in CONTAINMENT_EVIDENCE_KEYS
                     + CONTAINMENT_OPTIONAL_KEYS}
    # the accepted contract folds kill-on-close into ``job_bound``; only require the
    # separate clause when the raw containment object actually exposed it
    separate_kill_on_close = summary["a2"].get("job_kill_on_close_configured")
    summary["enforced"] = (
        summary["a2"]["created_suspended"] is True
        and summary["a2"]["job_bound"] is True
        and summary["a2"]["job_bound_before_resume"] is True
        and separate_kill_on_close in (None, True)
        and summary["a2"]["descendants_terminated_verified"] is True
        and summary["a2"]["active_job_processes_remaining"] == 0
        and summary["exit_code"] == 0
        and summary["report_present"] is True)
    return summary


def _cleanup_summary(cleanup: Mapping) -> dict:
    """B04: only observed values, plus the failures if there were any."""
    from term1_ai_worker.a2_seam_evidence import CLEANUP_KEYS
    return {"verified": not _cleanup_failures(cleanup),
            "failures": list(_cleanup_failures(cleanup)),
            "values": {key: cleanup.get(key) for key in CLEANUP_KEYS},
            "observations": dict(cleanup.get("observations") or {}),
            "observed_from": list(cleanup.get("observed_from") or [])}


def _cleanup_failures(cleanup: Mapping) -> tuple[str, ...]:
    from term1_ai_worker.a2_seam_evidence import cleanup_failures
    return cleanup_failures(cleanup)


def _science_summary(worker_report: Mapping) -> dict:
    """The bounded scientific outcome the worker measured, plus the controls met.

    Only the named scientific fields and the control verdicts are echoed -- no
    bytes, no paths -- so an operator can evidence N06 without widening the
    evidence schema.
    """
    science = dict(worker_report.get("science") or {})
    summary = {key: science.get(key) for key in SCIENCE_KEYS}
    summary["controls_met"] = sorted(
        name for name, value in (worker_report.get("controls") or {}).items()
        if value is True)
    summary["controls_failed"] = sorted(
        name for name, value in (worker_report.get("controls") or {}).items()
        if value is not True)
    return summary


def _sanitize(session: Any) -> Any:
    """Never echo paths or bytes from the staging session."""
    if not isinstance(session, Mapping):
        return str(session)[:200]
    keep = ("workflow_id", "cleanup_completed", "stage_removed",
            "custodian_private_probe_denied", "worker_report_present")
    return {k: session[k] for k in keep if k in session}


def _accepted_launcher(*, pair: AccountPair, password_buffer: Any) -> Any:
    from term1_ai_worker.windows_protected_staging import _build_worker_launcher
    domain, username = _split_account(pair.worker_account)
    return _build_worker_launcher(domain=domain, username=username,
                                  pw_buf=password_buffer,
                                  timeout_seconds=A2_TIMEOUT_SECONDS)


def _contained_runner(*, pair: AccountPair, password_buffer: Any) -> Any:
    """The A2 leg's process launcher: the SAME accepted Job-Object containment.

    The A2 worker is launched with ``run_process_with_logon`` under the same
    restricted logon, into the same suspended-then-job-assigned protocol, with the
    same clean environment and the same bounded timeout as the accepted probe. It
    is deliberately NOT a plain ``subprocess.run``: an uncontained child would
    execute outside the Job Object that the accepted staging relies on.

    T02: the return value is the ACCEPTED ``WorkerExecutionResult`` -- the contract
    the protected session consumes -- carrying the report bytes read by the accepted
    bounded reader from the protected ``worker_io`` report path. The scratch and
    report directories are the ones the accepted session already created; this
    launcher never creates a directory of its own.
    """

    def _run(argv: Sequence[str], **_: Any) -> Any:
        from term1_ai_worker.windows_protected_staging import (
            WorkerExecutionResult, _build_clean_worker_env,
            _read_untrusted_report_bytes_bounded)
        from term1_ai_worker.windows_stage_security import run_process_with_logon
        domain, username = _split_account(pair.worker_account)
        python_exe, arguments = Path(argv[0]), list(str(item) for item in argv[1:])
        report_file = Path(arguments[arguments.index("--report-file") + 1])
        scratch = report_file.parent / "scratch"
        # the accepted session creates worker_io and worker_io/scratch under the
        # worker-IO DACL. If either is missing we are not in that lifecycle, and
        # creating it here would put worker-writable state outside the accepted ACL.
        if not report_file.parent.is_dir() or not scratch.is_dir():
            raise NativeRunnerRefusal("protected_worker_io_absent",
                                      str(report_file.parent))
        if report_file.parent.name != WORKER_IO_DIR_NAME:
            raise NativeRunnerRefusal("report_not_in_protected_worker_io",
                                      report_file.parent.name)
        containment = run_process_with_logon(
            domain=domain, username=username, password_buf=password_buffer,
            executable=python_exe, arguments=arguments,
            working_directory=scratch,
            clean_env=_build_clean_worker_env(scratch),
            timeout_seconds=A2_TIMEOUT_SECONDS)
        present, raw = _read_untrusted_report_bytes_bounded(report_file)
        return WorkerExecutionResult(
            exit_code=containment.exit_code,
            worker_pid=containment.worker_pid,
            worker_creation_filetime=containment.worker_creation_filetime,
            created_suspended=containment.created_suspended,
            job_bound=(containment.job_bound_before_resume
                       and containment.job_kill_on_close_configured),
            job_bound_before_resume=containment.job_bound_before_resume,
            descendants_terminated_verified=(
                containment.descendants_terminated_verified),
            active_job_processes_remaining=(
                containment.active_job_processes_remaining),
            raw_report_bytes=raw,
            report_present=present)

    return _run


def _test_authorities() -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    execution = Ed25519PrivateKey.generate()
    review = Ed25519PrivateKey.generate()
    return {"execution_private": execution, "execution_public": execution.public_key(),
            "review_private": review, "review_public": review.public_key(),
            "evidence_key": b"F" * 32, "test_only": True}


def _sign_fabricated_grant(*, snapshot, authorities, anchors) -> dict:
    from term1_ai_worker import a2_seam_worker as worker
    payload = {
        "schema_version": worker.AUTHORIZATION_SCHEMA,
        "authorization_id": "00000000-0000-4000-8000-0000000000aa",
        "route": "synthetic_verification", "commit": anchors.commit,
        "tree": anchors.tree, "deployment_id": anchors.deployment_id,
        "owner_id": "fabricated-owner", "reviewer_id": "fabricated-reviewer",
        "issued_at_utc": "2026-01-01T00:00:00Z",
        "not_before_utc": "2026-01-01T00:00:00Z",
        "expires_at_utc": "2030-01-01T00:00:00Z", "high_water_seq": 1,
        "lane": worker.LANE_SYNTHETIC_FIXTURE,
        "identity": dict(snapshot.identity),
        "sibling_sha256s": dict(snapshot.sibling_sha256s),
        "key_id": hashlib.sha256(
            authorities["execution_public"].public_bytes_raw()).hexdigest(),
        "signature_b64": "",
    }
    payload["signature_b64"] = base64.urlsafe_b64encode(
        authorities["execution_private"].sign(
            worker.grant_payload(payload))).decode().rstrip("=")
    return payload


# --------------------------------------------------------------------------- #
# Operator entry point
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    import argparse
    from getpass import getpass
    parser = argparse.ArgumentParser(prog="a2_seam_native_runner")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--custodian")
    parser.add_argument("--worker-account")
    parser.add_argument("--python", type=Path)
    # B02: the SAME file is the staged worker entry. ``--worker`` runs the worker leg
    # and nothing else -- no operator arguments, no password prompt, no custodian code
    # path -- so the isolated process can only ever execute the reviewed candidate.
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--spec-file", type=Path)
    parser.add_argument("--report-file", type=Path)
    arguments = parser.parse_args(argv)
    if not arguments.worker:
        missing = [name for name in ("workspace", "custodian", "worker_account",
                                     "python") if getattr(arguments, name) is None]
        if missing:
            parser.error("missing required arguments: " + ", ".join(
                "--" + name.replace("_", "-") for name in missing))
    if arguments.worker:
        if arguments.spec_file is None or arguments.report_file is None:
            print(json.dumps({"status": "REFUSED", "code": "worker_arguments_absent"}))
            return 3
        return worker_entry(arguments.spec_file, arguments.report_file)
    try:
        _require_windows()
    except Exception as error:                      # noqa: BLE001
        print(json.dumps({"status": "REFUSED",
                          "code": getattr(error, "code", "windows_required")}))
        return 2
    password = getpass(f"password for {arguments.worker_account}: ")
    buffer = ctypes.create_unicode_buffer(password)
    try:
        pair = AccountPair(custodian_account=arguments.custodian,
                           worker_account=arguments.worker_account,
                           python_exe=arguments.python,
                           workspace=arguments.workspace)
        result = run_fabricated_native_verification(
            workspace_parent=arguments.workspace, pair=pair,
            password_buffer=buffer,
            repo_root=Path(__file__).resolve().parents[1])
        print(json.dumps(result, sort_keys=True, default=str))
        return 0
    except NativeRunnerRefusal as refusal:
        payload = {"status": "REFUSED", "code": refusal.code,
                   "detail": refusal.detail}
        if refusal.diagnostics.get("worker_detail"):
            payload["worker_detail"] = refusal.diagnostics["worker_detail"]
        print(json.dumps(payload))
        return 3
    finally:
        ctypes.memset(buffer, 0, ctypes.sizeof(buffer))


if __name__ == "__main__":                             # pragma: no cover
    sys.exit(main())
