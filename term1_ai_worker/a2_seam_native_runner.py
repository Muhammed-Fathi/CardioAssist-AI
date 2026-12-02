r"""A2 SEAM NATIVE RUNNER — the consolidated Windows fabricated verification (C06).

This is the executable runner Central asked for, not prose. It performs the whole
W-1…W-4 sequence with **fabricated artifacts and test-only authorities**, and it
reuses the already accepted Windows components rather than inventing a parallel
isolation framework:

* ``windows_stage_security`` — token/ACL/SDDL policy
  (``evaluate_custodian_and_worker_tokens``, ``build_custodian_only_sddl``, …);
* ``windows_protected_staging.execute_protected_stage_session`` — the custodian →
  cross-account worker → post-verify → cleanup lifecycle, including NTFS/volume
  verification, handle pinning and Job-Object containment;
* ``windows_stage_worker_probe.validate_worker_probe_report`` — strict validation
  of the worker's bounded report;
* ``WindowsBundleCapture`` — handle-pinned capture of the exact bytes.

What runs *inside* the protected worker is the real connected leg: grant
verification, runtime measurement, the single byte-only deserialization and the
full scientific battery (``a2_seam_worker``). The producer HMAC key never crosses
the account boundary: the child receives captured bytes plus digests and the
Ed25519 **public** execution anchor only.

Usage (owner host, fabricated verification only):

    py -3.12 -m term1_ai_worker.a2_seam_native_runner --workspace D:\cai_ws

It refuses on a non-Windows host (``windows_required``) and refuses to run at all
unless every artefact it needs is a *fabricated* fixture. It cannot execute the
owner's historical bundle: that lane is closed in the worker before any byte is
interpreted.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

RUNNER_ID = "A2-SEAM-NATIVE-FABRICATED-RUNNER-V1"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"
HISTORICAL_GATE = "CLOSED"


class NativeRunnerRefusal(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _require_windows() -> None:
    """Refuse everywhere except Windows, via the accepted guard."""
    from term1_ai_worker.windows_stage_security import require_windows_nt
    require_windows_nt()


def _windows_modules():
    """Import the accepted Windows components lazily (they are Windows-only)."""
    from term1_ai_worker import windows_protected_staging as staging
    from term1_ai_worker import windows_stage_security as security
    from term1_ai_worker import windows_stage_worker_probe as probe
    return staging, security, probe


# --------------------------------------------------------------------------- #
# 1. the custodian and worker identities
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class AccountPair:
    """The two accounts the accepted staging lifecycle already requires."""

    custodian_account: str          # DOMAIN\\user with the private ACL
    worker_account: str             # unprivileged account that runs the load
    python_exe: Path
    workspace: Path


def capture_tokens(pair: AccountPair):
    """Open both accounts and snapshot their tokens via the accepted helpers."""
    _, security, _ = _windows_modules()
    custodian = security.capture_token_identity(pair.custodian_account)
    worker_snapshot, worker_handle = security.capture_worker_token(
        pair.worker_account)
    return custodian, worker_snapshot, worker_handle


# --------------------------------------------------------------------------- #
# 2. the fabricated fixture (never the owner's artifact)
# --------------------------------------------------------------------------- #

def build_fabricated_fixture(private_base: Path) -> dict:
    """Build the fabricated accepted-inventory twin through the test harness.

    The result is explicitly labelled fabricated. This runner refuses to accept a
    path to the owner's historical bundle in its place.
    """
    from term1_ai_worker import synthetic_ipc_harness as harness
    package = harness.build_synthetic_accepted_package(private_base)
    captured = harness.capture_artifact_inventory(package.bundle_dir)
    manifest = json.loads(captured["manifest.json"])
    if manifest.get("eligibility", {}).get("synthetic_only") is not True:
        raise NativeRunnerRefusal("fixture_not_fabricated",
                                  "refusing to run against a non-synthetic bundle")
    return {"package": package, "captured": captured,
            "bundle_dir": package.bundle_dir,
            "trusted_root": package.trusted_root,
            "producer_key": package.signing_key, "fabricated": True}


def test_only_authorities() -> dict:
    """Generate the four separated TEST authorities for this run.

    These are throwaway keys for fabricated verification. The genuine authorities
    are provisioned separately and are not created here.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    execution = Ed25519PrivateKey.generate()
    review = Ed25519PrivateKey.generate()
    return {"execution_private": execution,
            "execution_public": execution.public_key(),
            "review_private": review,
            "review_public": review.public_key(),
            "evidence_key": b"F" * 32, "test_only": True}


# --------------------------------------------------------------------------- #
# 3. the worker leg executed inside the protected worker account
# --------------------------------------------------------------------------- #

WORKER_SPEC_FILENAME = "a2_seam_worker_spec.json"
WORKER_REPORT_FILENAME = "a2_seam_worker_report.json"


def build_worker_spec(*, fixture: Mapping, authorities: Mapping, anchors_boundary: Mapping,
                      grant: Mapping, now_utc: str, high_water: int,
                      state_dir: Path) -> dict:
    """The bounded spec the protected worker reads. No producer key crosses."""
    from term1_ai_worker import a2_seam_worker as worker
    return {
        "runner": RUNNER_ID,
        "captured": {name: data for name, data in fixture["captured"].items()},
        "bundle_dir_name": fixture["bundle_dir"].name,
        "lane": worker.LANE_SYNTHETIC_FIXTURE,
        "custody": "NATIVE_HANDLE_PINNED",
        "grant": {k: v for k, v in grant.items()},
        "trust_anchors": {
            "execution_authorization": anchors_boundary["execution_public_raw"],
            "scratch_root": str(state_dir / "worker_scratch"),
        },
        "now_utc": now_utc,
        "high_water": high_water,
        "expected_commit": anchors_boundary["commit"],
        "expected_tree": anchors_boundary["tree"],
        "expected_deployment_id": anchors_boundary["deployment_id"],
        "scientific": True,
    }


def worker_entry(spec_path: Path, report_path: Path) -> int:
    """Entry point executed in the worker account by the staging launcher.

    Reads the bounded spec, rebuilds the brief, runs the real connected worker leg
    and writes a bounded report. It holds no producer key and no authorization
    private key.
    """
    from term1_ai_worker import a2_seam_worker as worker
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
        brief = worker.WorkerBrief(
            captured={k: bytes.fromhex(v) if isinstance(v, str) else v
                      for k, v in spec["captured"].items()},
            bundle_dir_name=spec["bundle_dir_name"], lane=spec["lane"],
            custody=spec["custody"], grant=spec["grant"],
            trust_anchors=spec["trust_anchors"], now_utc=spec["now_utc"],
            high_water=spec["high_water"],
            expected_commit=spec["expected_commit"],
            expected_tree=spec["expected_tree"],
            expected_deployment_id=spec["expected_deployment_id"],
            scientific=spec["scientific"])
        report = {"status": "OK", "report": worker.run_worker(brief)}
    except worker.WorkerRefusal as refusal:
        report = {"status": "REFUSED", "code": refusal.code}
    except BaseException as error:                 # noqa: BLE001
        report = {"status": "ERROR", "code": type(error).__name__}
    Path(report_path).write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
    return 0


# --------------------------------------------------------------------------- #
# 4. the consolidated sequence
# --------------------------------------------------------------------------- #

def run_fabricated_native_verification(*, workspace_parent: Path,
                                       pair: AccountPair,
                                       worker_launcher: Any) -> dict:
    """W-1…W-4 in one connected pass, on fabricated artefacts only."""
    _require_windows()
    staging, security, probe = _windows_modules()
    from term1_ai_worker import a2_seam as seam
    from term1_ai_worker import a2_seam_trust as trust

    pair_workspace = Path(pair.workspace)
    fixture = build_fabricated_fixture(pair_workspace / "fixture")
    authorities = test_only_authorities()

    # Independently pinned identity: taken from the reviewed fixture records, and
    # never from the bytes under admission.
    import hashlib
    manifest = json.loads(fixture["captured"]["manifest.json"])
    pinned = trust.PinnedArtifactIdentity(
        bundle_dir_name=fixture["bundle_dir"].name,
        manifest_sha256=hashlib.sha256(
            fixture["captured"]["manifest.json"]).hexdigest(),
        source_sha256=manifest["research_authorization"]["expected_source_sha256"],
        marker_sha256=hashlib.sha256(
            fixture["captured"]["POST_RUN_ACCEPTANCE.json"]).hexdigest(),
        panel_contract_sha256=manifest["panel_contract"]["contract_sha256"])

    state_dir = pair_workspace / "state"
    anchors = trust.build_trust_anchors(
        producer_hmac_key=fixture["producer_key"],
        execution_authorization_public_key=authorities["execution_public"],
        evidence_issuance_key=authorities["evidence_key"],
        review_anchor=authorities["review_public"].public_bytes_raw(),
        deployment_id="fabricated-native-deployment-0001",
        commit="0" * 40, tree="0" * 40, state_dir=state_dir)

    # W-3: capture through the accepted native boundary, under the custodian ACL.
    snapshot = seam.capture_and_authenticate(
        bundle_dir=fixture["bundle_dir"], trusted_root=fixture["trusted_root"],
        signing_key=fixture["producer_key"], pinned=pinned, native=True)
    if snapshot.custody != seam.CUSTODY_NATIVE:
        raise NativeRunnerRefusal("custody_not_native", str(snapshot.custody))

    grant = _sign_fabricated_grant(snapshot=snapshot, authorities=authorities,
                                   anchors=anchors)
    now_utc = trust.trusted_now()
    spec = build_worker_spec(
        fixture=fixture, authorities=authorities,
        anchors_boundary={"execution_public_raw":
                          authorities["execution_public"].public_bytes_raw(),
                          "commit": anchors.commit, "tree": anchors.tree,
                          "deployment_id": anchors.deployment_id},
        grant=grant, now_utc=now_utc,
        high_water=trust.ConsumptionState(state_dir).high_water(),
        state_dir=state_dir)

    # W-4: run the real worker inside the accepted protected staging lifecycle.
    session = staging.execute_protected_stage_session(
        workspace_parent=Path(workspace_parent),
        stage_dir_name="a2_seam_fabricated_native",
        fixture_files={
            WORKER_SPEC_FILENAME:
                (json.dumps({**spec, "captured": {
                    name: data.hex() for name, data in spec["captured"].items()}},
                    sort_keys=True)).encode("utf-8"),
        },
        custodian_token=security.capture_token_identity(pair.custodian_account),
        worker_token_snapshot=security.capture_worker_token(pair.worker_account)[0],
        worker_primary_token_handle=security.capture_worker_token(
            pair.worker_account)[1],
        worker_launcher=worker_launcher,
        worker_python_exe=Path(pair.python_exe),
        workflow_id="a2_seam_fabricated_native")

    return {
        "runner": RUNNER_ID, "state": STATE,
        "operational_effect": OPERATIONAL_EFFECT,
        "historical_gate": HISTORICAL_GATE,
        "fabricated": True,
        "custody": snapshot.custody,
        "authorization_id": grant["authorization_id"],
        "staging": {k: session[k] for k in sorted(session)} if isinstance(
            session, Mapping) else session,
        "evidence_issuable_as_genuine": False,
    }


def _sign_fabricated_grant(*, snapshot, authorities, anchors) -> dict:
    """Sign a TEST-ONLY grant for the fabricated fixture."""
    import base64
    import hashlib
    from term1_ai_worker import a2_seam_worker as worker
    payload = {
        "schema_version": worker.AUTHORIZATION_SCHEMA,
        "authorization_id": "00000000-0000-4000-8000-0000000000aa",
        "route": "synthetic_verification",
        "commit": anchors.commit, "tree": anchors.tree,
        "deployment_id": anchors.deployment_id,
        "owner_id": "fabricated-owner", "reviewer_id": "fabricated-reviewer",
        "issued_at_utc": "2026-01-01T00:00:00Z",
        "not_before_utc": "2026-01-01T00:00:00Z",
        "expires_at_utc": "2030-01-01T00:00:00Z",
        "high_water_seq": 1, "lane": worker.LANE_SYNTHETIC_FIXTURE,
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
# 5. operator entry point (fabricated verification only)
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    """CLI for the OWNER HOST. Refuses everywhere except Windows."""
    import argparse
    parser = argparse.ArgumentParser(
        prog="a2_seam_native_runner",
        description="Term-1 A2 fabricated native verification (NOT real A2).")
    parser.add_argument("--workspace", required=True, type=Path,
                        help="scratch workspace outside the repository")
    parser.add_argument("--custodian", required=True,
                        help="DOMAIN\\custodian-account")
    parser.add_argument("--worker", required=True, help="DOMAIN\\worker-account")
    parser.add_argument("--python", required=True, type=Path,
                        help="Python 3.12.9 executable for the worker")
    arguments = parser.parse_args(argv)

    try:
        _require_windows()
    except Exception as error:                      # noqa: BLE001
        print(json.dumps({"status": "REFUSED",
                          "code": getattr(error, "code", "windows_required"),
                          "detail": str(error)[:200]}))
        return 2

    pair = AccountPair(custodian_account=arguments.custodian,
                       worker_account=arguments.worker,
                       python_exe=arguments.python,
                       workspace=arguments.workspace)
    from getpass import getpass
    password = getpass(f"password for {pair.worker_account}: ")
    import ctypes
    buffer = ctypes.create_unicode_buffer(password)
    try:
        try:
            result = run_fabricated_native_verification(
                workspace_parent=arguments.workspace, pair=pair,
                worker_launcher=_default_launcher(
                    worker_account=pair.worker_account,
                    password_buffer=buffer))
        finally:
            ctypes.memset(buffer, 0, ctypes.sizeof(buffer))
    except NativeRunnerRefusal as refusal:
        print(json.dumps({"status": "REFUSED", "code": refusal.code,
                          "detail": refusal.detail}))
        return 3
    print(json.dumps(result, sort_keys=True, default=str))
    return 0


def _default_launcher(*, worker_account: str, password_buffer: Any,
                      timeout_seconds: float = 900.0):
    """The accepted suspended-process + Job-Object launcher.

    Built from the resolved worker account and its credential buffer, exactly as
    ``windows_protected_staging`` expects; no new containment is implemented here.
    """
    from term1_ai_worker.windows_protected_staging import _build_worker_launcher
    from term1_ai_worker.windows_stage_security import split_windows_account_spec
    domain, username = split_windows_account_spec(worker_account)
    return _build_worker_launcher(domain=domain, username=username,
                                  pw_buf=password_buffer,
                                  timeout_seconds=timeout_seconds)


if __name__ == "__main__":                             # pragma: no cover
    sys.exit(main())
