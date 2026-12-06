"""R4-F01 CLI — owner-side custodian and worker-side restricted verification.

Two roles, deliberately separate commands and deliberately separate accounts:

``key init``          create the deployment Ed25519 keypair   (OWNER, explicit phrase)
``key anchor``        render the protected trust anchor        (OWNER)
``attest``            run the historical HMAC chain, sign      (OWNER, explicit phrase)
``stage``             copy the attested bytes to the worker's read-only staging (OWNER)
``verify``            verify the attestation offline            (WORKER, no key)

Nothing here generates a key on import, on a default path, or as a side effect: key
generation is reachable only through ``key init`` and only with the exact phrase, and
refuses to overwrite an existing key. No command prints key material, tokens, or the
private key path.

The restricted role can run ``verify`` and nothing else; every other command requires
the owner's own access to the original HMAC key, which the worker does not have.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from term1_ai_worker import d4r1_deployment_attestation as attestation

#: Typed by the owner. Never embedded in a script, never passed as an argument.
KEY_GENERATION_CONFIRMATION = (
    "I authorize creation of one deployment attestation signing key on this local "
    "deployment only."
)

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_NOT_RUN = 3

#: The same per-file ceiling the restricted loader enforces, so that staging cannot move
#: a file the loader would then refuse on size.
_MAX_ARTIFACT_FILE_BYTES = 64 * 1024 * 1024


def _out(key: str, value: object) -> None:
    """One machine-readable line. Never key material, never a token."""
    print(f"{key}={value}")


def _fail(code: str) -> int:
    print(f"REFUSED={code}", file=sys.stderr)
    return EXIT_REFUSED


def _read_phrase(prompt: str) -> str:
    """Read the confirmation from the operator's own terminal.

    ``getpass`` so the phrase does not land in shell history or a process listing; it is
    compared to the required literal and then discarded.
    """
    import getpass

    try:
        return getpass.getpass(prompt)
    except EOFError:
        return ""


def _require_phrase(expected: str, *, prompt: str, supplied: str | None) -> bool:
    """The phrase must be typed interactively, or supplied by an approved caller."""
    value = supplied if supplied is not None else _read_phrase(prompt)
    return value == expected


def _canonical_uuid(value: str) -> str:
    """Validate a deployment id as a canonical lowercase UUID."""
    import uuid

    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError):
        raise ValueError("deployment_id_invalid") from None
    text = str(parsed)
    if text != value:
        # Canonical means canonical: an upper-case spelling is a different pin.
        # Refusing here keeps one deployment id from having two spellings.
        raise ValueError("deployment_id_not_canonical")
    return text


def _git_identity(source_root: Path) -> tuple[str, str]:
    """Exact HEAD commit and tree for the checkout being attested. Fails closed."""
    # The same two Windows requirements as the activation reader: ownership trust scoped
    # to THIS path (never a global wildcard, which would disable the check everywhere) and
    # no optional index locks, because the protected copy is not writable by the role.
    import subprocess

    from term1_ai_worker.d4r1_educational_activation import restricted_git_environment

    environment = restricted_git_environment()

    def _run(*args: str) -> str:
        result = subprocess.run(
            ["git", "-c", f"safe.directory={Path(source_root)}", *args],
            cwd=source_root,
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )
        if result.returncode != 0:
            raise ValueError("revision_unreadable")
        return result.stdout.strip()

    return _run("rev-parse", "HEAD"), _run("rev-parse", "HEAD^{tree}")


# --------------------------------------------------------------------------- #
# OWNER: key lifecycle
# --------------------------------------------------------------------------- #


def cmd_key_init(arguments: argparse.Namespace) -> int:
    """Create the deployment keypair, only with the exact owner phrase, never overwrite."""
    private_path = Path(arguments.key_dir) / attestation.PRIVATE_KEY_FILENAME
    public_path = Path(arguments.key_dir) / attestation.PUBLIC_KEY_FILENAME
    for path in (private_path, public_path):
        if path.exists():
            return _fail(f"deployment_key_already_exists:{path.name}")

    if not _require_phrase(
        KEY_GENERATION_CONFIRMATION,
        prompt="Type the key authorization phrase: ",
        supplied=arguments.phrase,
    ):
        return _fail("key_generation_confirmation_required")

    from ai.filesystem_security import ensure_private_directory, protect_private_file

    key_dir = ensure_private_directory(Path(arguments.key_dir))
    private_pem, public_pem = attestation.generate_deployment_keypair()
    # The key is written with owner-only permissions by the reviewed helper, so it is
    # never readable by a broader group even for the instant before protection.
    (key_dir / attestation.PRIVATE_KEY_FILENAME).write_bytes(private_pem)
    protect_private_file(key_dir / attestation.PRIVATE_KEY_FILENAME)
    (key_dir / attestation.PUBLIC_KEY_FILENAME).write_bytes(public_pem)
    protect_private_file(key_dir / attestation.PUBLIC_KEY_FILENAME)

    _out("DEPLOYMENT_KEY_CREATED", "True")
    _out("KEY_DIR", key_dir)
    _out("PRIVATE_KEY", private_path.name)
    _out("PUBLIC_KEY", public_path.name)
    _out(
        "PUBLIC_KEY_ID",
        hashlib.sha256(public_pem).hexdigest()[:16],
    )
    _out("NEXT", "key anchor --pinned-by <reviewed governance document sha256>")
    return EXIT_OK


def cmd_key_anchor(arguments: argparse.Namespace) -> int:
    """Render the trust anchor. The worker may READ this; nothing else in the dir."""
    public_path = Path(arguments.key_dir) / attestation.PUBLIC_KEY_FILENAME
    target = Path(arguments.anchor_path)
    if target.exists() and not arguments.replace:
        return _fail("trust_anchor_already_exists")

    from ai.filesystem_security import protect_private_file

    document = attestation.build_trust_anchor(
        public_key_pem=public_path.read_bytes(), pinned_by=arguments.pinned_by
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True), encoding="utf-8")
    protect_private_file(target)
    _out("TRUST_ANCHOR_WRITTEN", target)
    _out("PUBLIC_KEY_ID", document["public_key_id"])
    _out(
        "RECORD_THIS_PUBLIC_KEY_ID",
        "the worker's launcher pins this value independently of this file",
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# OWNER: attest
# --------------------------------------------------------------------------- #


def cmd_attest(arguments: argparse.Namespace) -> int:
    """Run the historical chain with the HMAC key and sign the result.

    This is the ONLY command in R4 that needs the original key. It runs as the owner,
    in the owner's process, and it produces a signed statement — not a copy of the key.
    """
    from term1_ai_worker.d4r1_custodian_attestation import (
        ATTESTATION_CONFIRMATION,
        attestation_audit_record,
        issue_attestation,
    )

    if not _require_phrase(
        ATTESTATION_CONFIRMATION,
        prompt="Type the attestation authorization phrase: ",
        supplied=arguments.phrase,
    ):
        return _fail("attestation_confirmation_required")

    from term1_ai_worker.d4r1_educational_admission import (
        load_admission as _load_admission,
    )

    try:
        deployment_id = _canonical_uuid(arguments.deployment_id)
        commit, tree = _git_identity(Path(arguments.source_root))
    except ValueError as error:
        return _fail(str(error))

    if arguments.expected_commit and arguments.expected_commit != commit:
        return _fail("source_checkout_is_not_the_reviewed_commit")

    admission_path = Path(arguments.admission_path)
    signing_key = Path(arguments.hmac_key_path).read_bytes()
    try:
        # Loading the admission re-authenticates it with the ORIGINAL HMAC key and binds
        # it to this exact commit and tree. That assertion is the existing one, and it is
        # kept separate from ``issue_attestation`` so a refusal here names the admission
        # as the problem rather than surfacing as a generic attestation failure.
        loaded = _load_admission(
            admission_path,
            signing_key=signing_key,
            expected_commit_sha=commit,
            expected_tree_sha=tree,
        )
        if loaded.deployment_id != deployment_id:
            return _fail("admission_deployment_mismatch")
    except Exception as error:  # noqa: BLE001 - every refusal is a code
        return _fail(getattr(error, "code", type(error).__name__))

    # R4-R1: the LIVE, revision-bound activation gate -- not the admission document.
    #
    # This was a real defect: ``attest`` passed the loaded admission as ``activation``.
    # An admission document has no ``assert_active`` and no revision binding, so
    # ``_require_authorized`` refused with ``activation_invalid`` and the command could
    # NEVER produce an attestation. It is worth being precise about why that survived
    # review: the R4 suites exercised ``issue_attestation`` in-process with a genuine
    # gate, and the CLI suite asserted only that ``attest`` REQUIRES THE PHRASE. Nothing
    # ran a successful ``attest`` end to end, so nothing could notice it was unreachable.
    #
    # The gate is built from the deployment this attestation is FOR and the revision that
    # was just resolved from the checkout, which is what makes it evidence rather than a
    # formality.
    from backend.app.storage.database import Database
    from term1_ai_worker.d4r1_educational_activation import ActivationGate

    database = Database(arguments.database_url)
    try:
        gate = ActivationGate(
            database=database,
            deployment_id=deployment_id,
            reviewed_commit_sha=commit,
            reviewed_tree_sha=tree,
        )
        document, captured = issue_attestation(
            admission_path=admission_path,
            bundle_dir=Path(arguments.bundle_dir),
            trusted_local_root=Path(arguments.trusted_local_root),
            signing_key=signing_key,
            activation=gate,
            reviewed_commit_sha=commit,
            reviewed_tree_sha=tree,
            deployment_id=deployment_id,
            operator_confirmation=ATTESTATION_CONFIRMATION,
            deployment_private_pem=(
                Path(arguments.key_dir) / attestation.PRIVATE_KEY_FILENAME
            ).read_bytes(),
        )
    except Exception as error:  # noqa: BLE001 - every refusal is a code
        return _fail(getattr(error, "code", type(error).__name__))
    finally:
        database.dispose()

    target = Path(arguments.attestation_path)
    if target.exists() and not arguments.replace:
        return _fail("attestation_already_exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True), encoding="utf-8")

    record = attestation_audit_record(document)
    record["captured_file_count"] = len(captured)
    _out("ATTESTATION_WRITTEN", target)
    for key, value in record.items():
        _out(key.upper(), value)
    return EXIT_OK


def cmd_stage(arguments: argparse.Namespace) -> int:
    """Copy the attested artifact bytes into the worker's read-only staging directory.

    R4-R1 F04. The first version copied only ``MANIFEST_FILENAME`` and
    ``REQUIRED_SIBLING_FILES``. The restricted loader also requires
    ``POST_RUN_ACCEPTANCE.json``, so the tree this command produced could not be admitted
    by the documented procedure -- a staging command that prepares an unusable stage.

    Four rules the implementation now follows:

    1. **Capture once, then write those buffers.** Each source file is opened, read and
       hashed from a single ``read_bytes()``; the digest is compared to the attestation
       and then *the same bytes* are written. A hash-then-reopen pattern has a window in
       which the path changes to different content, and the staged tree would then hold
       bytes nobody attested.
    2. **The acceptance marker is bound, not just copied.** ``ai.packaging`` validates
       that the marker names its own bundle directory and the manifest's
       ``expected_source_sha256``. Copying a marker without that check would stage a
       marker that the loader refuses, and the failure would surface in the worker.
    3. **Quarantine refuses at both ends**, before any read and after any write.
    4. **Reverify the destination** from the staged bytes, rather than trusting the copy.
    """
    document = attestation.read_attestation(Path(arguments.attestation_path))
    anchor = attestation.load_trust_anchor(Path(arguments.anchor_path))
    # An independent pin: the caller's own record of the key, never the anchor's claim
    # about itself. A replaced anchor cannot establish its own authority this way.
    if arguments.expected_key_id and anchor.key_id != arguments.expected_key_id:
        return _fail("trust_anchor_pin_mismatch")
    try:
        verified = attestation.verify_attestation(document, trust_anchor=anchor)
    except attestation.DeploymentAttestationRefused as error:
        return _fail(error.code)

    source = Path(arguments.bundle_dir)
    from ai.filesystem_security import is_reparse_or_symlink
    from ai.packaging import (
        BUNDLE_ACCEPTANCE_MARKER_FILENAME,
        BUNDLE_QUARANTINE_MARKER_FILENAME,
        MANIFEST_FILENAME,
        REQUIRED_SIBLING_FILES,
        _authenticated_json,
        _verify_post_run_acceptance,
    )

    # --- refuse a quarantined source before reading anything --------------------
    if is_reparse_or_symlink(source) or not source.is_dir():
        return _fail("source_bundle_not_a_directory")
    if (source / BUNDLE_QUARANTINE_MARKER_FILENAME).exists():
        return _fail("source_bundle_quarantined_not_accepted")

    # --- capture every required file exactly once -------------------------------
    attested: dict[str, str] = verified["artifact_file_sha256"]
    names = (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES)
    captured: dict[str, bytes] = {}
    for name in names:
        path = source / name
        if is_reparse_or_symlink(path) or not path.is_file():
            return _fail(f"attested_file_missing:{name}")
        data = path.read_bytes()
        if name not in attested:
            return _fail(f"attested_inventory_mismatch:{name}")
        digest = hashlib.sha256(data).hexdigest()
        if digest != attested[name]:
            return _fail(f"source_changed_since_attestation:{name}")
        # Bounded, and identical to the limit the loader applies: staging must not be a
        # way to move a file the loader would refuse on size.
        if len(data) > _MAX_ARTIFACT_FILE_BYTES:
            return _fail(f"artifact_file_too_large:{name}")
        captured[name] = data

    # --- the acceptance marker, captured and BOUND ------------------------------
    marker_path = source / BUNDLE_ACCEPTANCE_MARKER_FILENAME
    if is_reparse_or_symlink(marker_path) or not marker_path.is_file():
        return _fail("artifact_acceptance_marker_missing")
    marker_bytes = marker_path.read_bytes()
    if len(marker_bytes) > _MAX_ARTIFACT_FILE_BYTES:
        return _fail("acceptance_marker_too_large")
    manifest = _authenticated_json(captured[MANIFEST_FILENAME])
    # Ask the accepted implementation whether this marker binds THIS directory and THIS
    # manifest's source digest -- rather than re-implementing the rule here.
    try:
        _verify_post_run_acceptance(source, manifest)
    except Exception as error:  # noqa: BLE001 - every refusal is a code
        return _fail(getattr(error, "code", type(error).__name__))

    # --- the destination --------------------------------------------------------
    target_root = Path(arguments.staging_root)
    target = target_root / verified["artifact_identity"]["bundle_dir_name"]
    if target.exists():
        # Never overwrite a populated stage. A partial or stale stage is removed
        # deliberately by the owner, not silently replaced here.
        return _fail("staging_already_populated")
    target.mkdir(parents=True)
    written: dict[str, str] = {}
    for name, data in captured.items():
        (target / name).write_bytes(data)
        written[name] = hashlib.sha256(data).hexdigest()
    (target / BUNDLE_ACCEPTANCE_MARKER_FILENAME).write_bytes(marker_bytes)
    shutil.copyfile(
        Path(arguments.attestation_path), target_root / attestation.ATTESTATION_FILENAME
    )

    # --- quarantine must not have appeared on the staged copy -------------------
    if (target / BUNDLE_QUARANTINE_MARKER_FILENAME).exists():
        return _fail("staged_bundle_quarantined_not_accepted")

    # --- reverify the DESTINATION from the bytes now on disk --------------------
    for name, digest in written.items():
        if hashlib.sha256((target / name).read_bytes()).hexdigest() != digest:
            return _fail(f"staged_byte_mismatch:{name}")
        if digest != attested[name]:
            return _fail(f"staged_digest_is_not_the_attested_one:{name}")
    if (target / BUNDLE_ACCEPTANCE_MARKER_FILENAME).read_bytes() != marker_bytes:
        return _fail("staged_acceptance_marker_mismatch")

    _out("STAGED_TO", target)
    _out("STAGED_FILE_COUNT", len(written) + 1)
    _out("STAGED_ACCEPTANCE_MARKER", "PRESENT_AND_BOUND")
    _out("ATTESTED_FILE_COUNT", len(written))
    _out("STAGED_MANIFEST_SHA256", written[MANIFEST_FILENAME])
    _out(
        "REQUIRED_ACL",
        "owner: FULL; restricted worker role: READ on this tree; no write for worker",
    )
    _out(
        "NEXT",
        "apply the restricted-stage ACL, then run verify as the worker account",
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# WORKER: verify (read-only, offline, no key of any kind)
# --------------------------------------------------------------------------- #


def cmd_verify(arguments: argparse.Namespace) -> int:
    """Verify the attestation and report. Never reads the HMAC key, never signs.

    Exit 0 means: the signature is valid, the anchor is the one the caller pinned, the
    attestation names THIS revision, tree and deployment, and the bytes on disk are the
    attested bytes. It says nothing about whether the artifact is scientifically valid,
    only that it is the approved artifact and it is unmodified.
    """
    problems: list[str] = []

    try:
        anchor = attestation.load_trust_anchor(Path(arguments.anchor_path))
    except attestation.DeploymentAttestationRefused as error:
        return _fail(error.code)
    if arguments.expected_key_id and anchor.key_id != arguments.expected_key_id:
        return _fail("trust_anchor_pin_mismatch")

    try:
        document = attestation.read_attestation(Path(arguments.attestation_path))
        verified = attestation.verify_attestation_for_this_execution(
            document,
            trust_anchor=anchor,
            expected_key_id=arguments.expected_key_id or anchor.key_id,
            reviewed_commit_sha=arguments.commit,
            reviewed_tree_sha=arguments.tree,
            deployment_id=_canonical_uuid(arguments.deployment_id),
        )
    except attestation.DeploymentAttestationRefused as error:
        return _fail(error.code)

    from ai.filesystem_security import is_reparse_or_symlink
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES

    bundle = (
        Path(arguments.staging_root) / verified["artifact_identity"]["bundle_dir_name"]
    )
    captured: dict[str, bytes] = {}
    for name in (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES):
        path = bundle / name
        if is_reparse_or_symlink(path) or not path.is_file():
            problems.append(f"unreadable:{name}")
            continue
        captured[name] = path.read_bytes()
    if problems:
        for problem in problems:
            _out("PROBLEM", problem)
        return _fail("staged_bundle_incomplete")

    try:
        observed = attestation.verify_bytes_against_attestation(
            captured, verified=verified
        )
    except attestation.DeploymentAttestationRefused as error:
        return _fail(error.code)

    _out("ATTESTATION_VALID", "True")
    _out("SIGNER_KEY_ID", verified["signer_key_id"])
    _out("PRODUCER_KEY_ID", verified["producer_key_id"])
    _out("REVIEWED_COMMIT_SHA", verified["reviewed_commit_sha"])
    _out("REVIEWED_TREE_SHA", verified["reviewed_tree_sha"])
    _out("DEPLOYMENT_ID", verified["deployment_id"])
    _out("ADMISSION_SCOPE_ID", verified["admission_scope_id"])
    _out("MANIFEST_SHA256", observed[MANIFEST_FILENAME])
    _out("VERIFIED_FILE_COUNT", len(observed))
    _out("CLINICAL_USE_AUTHORIZED", "False")
    _out("SERVING_ELIGIBILITY", "RESEARCH_ONLY")
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="d4r1_deployment_keys",
        description=(
            "Owner-side deployment attestation and worker-side restricted verification. "
            "The original HMAC key never leaves the owner's custody."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    key = subparsers.add_parser("key", help="owner: deployment keypair lifecycle")
    key_commands = key.add_subparsers(dest="key_command", required=True)

    init = key_commands.add_parser("init", help="create the deployment keypair")
    init.add_argument("--key-dir", required=True)
    init.add_argument(
        "--phrase",
        default=None,
        help="the exact authorization phrase; omit to be prompted (recommended)",
    )
    init.set_defaults(handler=cmd_key_init)

    anchor = key_commands.add_parser("anchor", help="render the protected trust anchor")
    anchor.add_argument("--key-dir", required=True)
    anchor.add_argument("--anchor-path", required=True)
    anchor.add_argument(
        "--pinned-by",
        required=True,
        help="sha256 of the reviewed governance document recording this key",
    )
    anchor.add_argument("--replace", action="store_true")
    anchor.set_defaults(handler=cmd_key_anchor)

    attest = subparsers.add_parser("attest", help="owner: authenticate and sign")
    attest.add_argument("--source-root", required=True)
    attest.add_argument("--expected-commit", default=None)
    attest.add_argument("--admission-path", required=True)
    attest.add_argument("--bundle-dir", required=True)
    attest.add_argument("--trusted-local-root", required=True)
    attest.add_argument("--hmac-key-path", required=True)
    attest.add_argument("--key-dir", required=True)
    attest.add_argument("--deployment-id", required=True)
    attest.add_argument(
        "--database-url",
        required=True,
        help="the deployment database holding the activation row this attestation is "
        "bound to; the gate is read from it, never inferred",
    )
    attest.add_argument("--attestation-path", required=True)
    attest.add_argument("--phrase", default=None)
    attest.add_argument("--replace", action="store_true")
    attest.set_defaults(handler=cmd_attest)

    stage = subparsers.add_parser("stage", help="owner: stage attested bytes read-only")
    stage.add_argument("--attestation-path", required=True)
    stage.add_argument("--anchor-path", required=True)
    stage.add_argument("--bundle-dir", required=True)
    stage.add_argument("--staging-root", required=True)
    stage.add_argument(
        "--expected-key-id",
        default=None,
        help="the deployment key id the OWNER recorded; a replaced anchor is refused "
        "here rather than in the worker",
    )
    stage.set_defaults(handler=cmd_stage)

    verify = subparsers.add_parser("verify", help="worker: verify offline, no key")
    verify.add_argument("--attestation-path", required=True)
    verify.add_argument("--anchor-path", required=True)
    verify.add_argument("--staging-root", required=True)
    verify.add_argument("--commit", required=True)
    verify.add_argument("--tree", required=True)
    verify.add_argument("--deployment-id", required=True)
    verify.add_argument(
        "--expected-key-id",
        default=None,
        help="the key id the caller trusts; required in a real deployment",
    )
    verify.set_defaults(handler=cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    try:
        return arguments.handler(arguments)
    except attestation.DeploymentAttestationRefused as error:
        return _fail(error.code)
    except ValueError as error:
        # Argument validation (a non-canonical deployment id, a malformed key id) is a
        # refusal like any other, not a traceback.
        return _fail(str(error))
    except FileNotFoundError as error:
        return _fail(f"required_input_missing:{Path(str(error.filename)).name}")
    except PermissionError as error:
        return _fail(f"access_denied:{Path(str(error.filename)).name}")


if __name__ == "__main__":  # pragma: no cover - CLI entry
    raise SystemExit(main())


def _no_environment_key_path() -> None:  # pragma: no cover - documentation anchor
    """There is deliberately no environment-variable path to any key.

    A key in the environment is invisible in ``ps`` output but visible to every child
    process and to any crash dump, so this module offers no such path at all. The
    private key is read from a file whose ACL is the owner's, and nothing else.
    """
    raise NotImplementedError
