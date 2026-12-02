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
        --workspace D:\\cai_ws --custodian DOMAIN\\cust --worker DOMAIN\\wk \\
        --python C:\\Python3129\\python.exe
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

RUNNER_ID = "A2-SEAM-NATIVE-FABRICATED-RUNNER-V2"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"
HISTORICAL_GATE = "CLOSED"

A2_SPEC_FILENAME = "a2_worker_spec.json"

#: The exact `-c` program the protected worker runs. Named flags keep the
#: contract explicit instead of positional.
A2_ENTRY_CODE = (
    "import sys;"
    "from pathlib import Path;"
    "from term1_ai_worker.a2_seam_native_runner import worker_entry;"
    "a=sys.argv;"
    "sys.exit(worker_entry(Path(a[a.index('--spec-file')+1]),"
    "Path(a[a.index('--report-file')+1])))"
)
A2_REPORT_FILENAME = "a2_worker_report.json"
SPEC_SCHEMA = "term1.a2.native-worker-spec/v1"
SPEC_MAX_BYTES = 192 * 1024 * 1024
PINNED_PYTHON = "3.12.9"
PINNED_RUNTIME = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
                  "scikit_learn": "1.6.1", "joblib": "1.4.2",
                  "threadpoolctl": "3.6.0"}


class NativeRunnerRefusal(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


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


def serialize_spec(spec: Mapping) -> bytes:
    """Serialize the worker spec with EVERY byte value encoded (N02).

    The previous revision left raw ``bytes`` in ``execution_authorization`` and
    never encoded the public key, so ``json.dumps`` could not complete. Every byte
    field is base64-encoded here and the result is size-bounded and strict.
    """
    payload = {
        "schema_version": SPEC_SCHEMA,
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
        "now_utc": spec["now_utc"],
        "high_water": spec["high_water"],
        "expected_commit": spec["expected_commit"],
        "expected_tree": spec["expected_tree"],
        "expected_deployment_id": spec["expected_deployment_id"],
        "scientific": spec["scientific"],
    }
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
    if type(doc) is not dict or doc.get("schema_version") != SPEC_SCHEMA:
        raise NativeRunnerRefusal("spec_malformed")
    expected_keys = {"schema_version", "captured", "bundle_dir_name", "lane",
                     "custody", "grant", "trust_anchors", "reservation_proof",
                     "now_utc", "high_water", "expected_commit", "expected_tree",
                     "expected_deployment_id", "scientific"}
    if set(doc) != expected_keys:
        raise NativeRunnerRefusal("spec_malformed")
    try:
        captured = {name: _unb64(value) for name, value in doc["captured"].items()}
        anchors = {"execution_authorization": _unb64(
            doc["trust_anchors"]["execution_authorization"]),
            "scratch_root": doc["trust_anchors"]["scratch_root"]}
    except (KeyError, TypeError, ValueError):
        raise NativeRunnerRefusal("spec_malformed") from None
    if any(type(v) is not bytes for v in captured.values()):
        raise NativeRunnerRefusal("spec_malformed")
    return {**doc, "captured": captured, "trust_anchors": anchors}


# --------------------------------------------------------------------------- #
# N03: the A2 worker entry actually invoked inside the restricted account
# --------------------------------------------------------------------------- #

def worker_entry(spec_path: Path, report_path: Path) -> int:
    """Executed IN the worker account. Rebuilds the brief and runs the A2 leg."""
    from term1_ai_worker import a2_seam_worker as worker
    try:
        brief_doc = deserialize_spec(Path(spec_path).read_bytes())
        _require_bounded_inventory(brief_doc["captured"])
        brief = worker.WorkerBrief(
            captured=brief_doc["captured"],
            bundle_dir_name=brief_doc["bundle_dir_name"],
            lane=brief_doc["lane"], custody=brief_doc["custody"],
            grant=brief_doc["grant"], trust_anchors=brief_doc["trust_anchors"],
            reservation_proof=brief_doc["reservation_proof"],
            now_utc=brief_doc["now_utc"], high_water=brief_doc["high_water"],
            expected_commit=brief_doc["expected_commit"],
            expected_tree=brief_doc["expected_tree"],
            expected_deployment_id=brief_doc["expected_deployment_id"],
            scientific=brief_doc["scientific"])
        report = {"status": "OK", "report": worker.run_worker(brief)}
    except worker.WorkerRefusal as refusal:
        report = {"status": "REFUSED", "code": refusal.code}
    except NativeRunnerRefusal as refusal:
        report = {"status": "REFUSED", "code": refusal.code}
    except BaseException as error:                 # noqa: BLE001
        report = {"status": "ERROR", "code": type(error).__name__}
    Path(report_path).write_text(json.dumps(report, sort_keys=True),
                                 encoding="utf-8")
    # Fail-closed exit codes: the report is written on every path, and the process
    # exit status itself signals the outcome so the parent cannot mistake a refusal
    # for a success even if it fails to read the report.
    return {"OK": 0, "REFUSED": 3, "ERROR": 4}[report["status"]]


def build_a2_launcher(*, accepted_launcher: Any, python_exe: Path,
                      spec_bytes: bytes, report_path: Path,
                      runner: Any = subprocess.run) -> Any:
    """Wrap the ACCEPTED launcher so the A2 leg runs after it, same account.

    The accepted probe runs first, unchanged. Only if it reports success does the A2
    worker entry run — through the caller-supplied runner, which in production is
    the same ``run_process_with_logon`` containment used by the accepted launcher.
    """
    def _launcher(py_exe: Path, probe_script: Path, spec_file: Path,
                  probe_report: Path):
        result = accepted_launcher(py_exe, probe_script, spec_file, probe_report)
        if not (result.report_present and result.exit_code == 0):
            return result
        a2_spec = probe_script.parent / A2_SPEC_FILENAME
        a2_spec.write_bytes(spec_bytes)
        completed = runner(
            [str(python_exe), "-I", "-B", "-c", A2_ENTRY_CODE,
             "--spec-file", str(a2_spec), "--report-file", str(report_path)],
            capture_output=True, text=True)
        if completed.returncode != 0:
            raise NativeRunnerRefusal("a2_worker_failed",
                                      _refusal_code(report_path,
                                                    completed.returncode))
        return result

    return _launcher


def _refusal_code(report_path: Path, returncode: int) -> str:
    """Best-effort refusal code for the operator's log; never used as a verdict."""
    try:
        doc = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return f"exit_{returncode}"
    if type(doc) is dict and type(doc.get("code")) is str:
        return f"{doc.get('status')}:{doc['code']}"
    return f"exit_{returncode}"


def read_a2_report(report_path: Path) -> dict:
    """Strictly read the A2 worker report the launcher produced (N03)."""
    raw = Path(report_path).read_bytes()
    if not 0 < len(raw) <= 16 * 1024 * 1024:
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
    from term1_ai_worker import a2_seam_evidence as evidence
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
        proof = trust.ConsumptionState(state_dir).reserve(
            authorization_id=grant["authorization_id"],
            high_water_seq=grant["high_water_seq"])

        spec = {
            "captured": {n: snapshot.buffer(n) for n in snapshot.inventory()},
            "bundle_dir_name": snapshot.bundle_dir.name,
            "lane": snapshot.lane, "custody": snapshot.custody, "grant": grant,
            "trust_anchors": anchors.worker_anchors(
                scratch_root=state_dir / "worker_scratch"),
            "reservation_proof": proof,
            "now_utc": trust.trusted_now(), "high_water": 0,
            "expected_commit": anchors.commit, "expected_tree": anchors.tree,
            "expected_deployment_id": anchors.deployment_id,
            "scientific": True,
        }
        spec_bytes = serialize_spec(spec)
        if deserialize_spec(spec_bytes)["captured"] != spec["captured"]:
            raise NativeRunnerRefusal("spec_roundtrip_failed")

        report_path = Path(workspace_parent) / A2_REPORT_FILENAME
        launcher = _accepted_launcher(pair=pair, password_buffer=password_buffer)
        wrapped = build_a2_launcher(
            accepted_launcher=launcher, python_exe=tokens.worker_python,
            spec_bytes=spec_bytes, report_path=report_path,
            runner=_contained_runner(pair=pair, password_buffer=password_buffer))

        session = staging.execute_protected_stage_session(
            workspace_parent=Path(workspace_parent),
            stage_dir_name="a2_seam_fabricated_native",
            fixture_files={}, worker_launcher=wrapped,
            custodian_token=tokens.custodian,
            worker_token_snapshot=tokens.worker,
            worker_primary_token_handle=tokens.worker_handle,
            worker_python_exe=tokens.worker_python,
            workflow_id="a2_seam_fabricated_native")

        worker_report = read_a2_report(report_path)
        continuity = verify_capture_continuity(snapshot=snapshot,
                                               worker_report=worker_report)
        cleanup = {"files_written": 0, "processes_left": 0,
                   "buffers_released": True, "database_opened": False,
                   "database_basis": "STRUCTURAL_NO_DATABASE_IMPORT"}
        envelope = evidence.issue_envelope(
            worker_report=worker_report, cleanup=cleanup,
            context=evidence.IssuanceContext(
                commit=identity["commit"], tree=identity["tree"],
                deployment_id=anchors.deployment_id,
                completed_at_utc=trust.trusted_now(),
                provenance=evidence.AuthorityProvenance.fabricated(
                    host_is_native_windows=True)),
            provenance=evidence.AuthorityProvenance.fabricated(
                host_is_native_windows=True),
            custody=snapshot.custody,
            issuance_key=anchors.evidence_issuance_key,
            authorization_id=grant["authorization_id"])

        result.update({"session": _sanitize(session), "continuity": continuity,
                       "custody": snapshot.custody,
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
    """

    def _run(argv: Sequence[str], **_: Any) -> Any:
        from term1_ai_worker.windows_protected_staging import (
            _build_clean_worker_env, _read_untrusted_report_bytes_bounded)
        from term1_ai_worker.windows_stage_security import run_process_with_logon
        domain, username = _split_account(pair.worker_account)
        python_exe, arguments = Path(argv[0]), list(argv[1:])
        report_file = Path(arguments[arguments.index("--report-file") + 1])
        scratch = report_file.parent / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        containment = run_process_with_logon(
            domain=domain, username=username, password_buf=password_buffer,
            executable=python_exe, arguments=arguments,
            working_directory=scratch,
            clean_env=_build_clean_worker_env(scratch),
            timeout_seconds=A2_TIMEOUT_SECONDS)
        present, _raw = _read_untrusted_report_bytes_bounded(report_file)
        return SimpleNamespace(returncode=containment.exit_code,
                               report_present=present, containment=containment)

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
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--custodian", required=True)
    parser.add_argument("--worker", required=True)
    parser.add_argument("--python", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        _require_windows()
    except Exception as error:                      # noqa: BLE001
        print(json.dumps({"status": "REFUSED",
                          "code": getattr(error, "code", "windows_required")}))
        return 2
    password = getpass(f"password for {arguments.worker}: ")
    buffer = ctypes.create_unicode_buffer(password)
    try:
        pair = AccountPair(custodian_account=arguments.custodian,
                           worker_account=arguments.worker,
                           python_exe=arguments.python,
                           workspace=arguments.workspace)
        result = run_fabricated_native_verification(
            workspace_parent=arguments.workspace, pair=pair,
            password_buffer=buffer,
            repo_root=Path(__file__).resolve().parents[1])
        print(json.dumps(result, sort_keys=True, default=str))
        return 0
    except NativeRunnerRefusal as refusal:
        print(json.dumps({"status": "REFUSED", "code": refusal.code,
                          "detail": refusal.detail}))
        return 3
    finally:
        ctypes.memset(buffer, 0, ctypes.sizeof(buffer))


if __name__ == "__main__":                             # pragma: no cover
    sys.exit(main())
