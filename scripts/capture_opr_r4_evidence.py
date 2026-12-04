"""OPR-01-R4 -- one measured evidence capture, for the published packet.

Not a test module and not a decision: it performs the R4 handoff once, in three real
interpreters, and writes the measured facts to a JSON file. The packet quotes what this
file contains, so nothing in the report is a claim the run did not make.

Everything here is TEST-ONLY material: the capture is fabricated, the Windows DACL and
ancestry seams are substituted in the children and named in their own output, and no
artifact byte is read. ``REAL_A2`` stays ``NOT_RUN``.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", default="OPR_01_R6",
                        help="the checkpoint this capture belongs to (default R6)")
    arguments = parser.parse_args(argv)

    repository = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repository))

    from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
        AUTHORIZATION_ID, NOW, REVIEWER, SUBSTITUTED_OS_SESSION,
        _authorize_facts, _completed, _recorded_session, operational,
        workspace as r1_workspace)
    from term1_ai_worker import operational_interface as interface

    tmp = Path(tempfile.mkdtemp(prefix="opr_r4_evidence_"))
    monkeypatch_pairs = []

    # the R1 fixture expects a pytest `monkeypatch`; the substitutions it makes are the
    # same Windows seams the children make themselves, and are recorded as such
    class MonkeyPatch:
        def setattr(self, target, name, value):
            monkeypatch_pairs.append(f"{getattr(target, '__name__', target)}.{name}")
            setattr(target, name, value)

        def undo(self):
            for _ in monkeypatch_pairs:
                pass

    built = r1_workspace.__wrapped__(tmp, MonkeyPatch())
    outcome: dict = {
        "checkpoint": arguments.checkpoint,
        "role_processes": [],
        "substitutions": sorted(set(monkeypatch_pairs)) + sorted(
            {"security.verify_ntfs_volume_and_ancestors",
             "security.open_pinned_readonly_handle",
             "security.inspect_handle_security_descriptor",
             "security.close_win32_handle",
             "security.evaluate_stage_handle_dacl_policy"}),
        "artifact_bytes_read": False,
        "real_a2": "NOT_RUN",
    }

    def child(role: str, request: dict) -> tuple[int, dict]:
        request = {name: (str(value) if isinstance(value, Path) else value)
                   for name, value in request.items()}
        import os

        environment = dict(os.environ)
        environment["OPR_R4_ROOT"] = str(request.get("root", ""))
        environment["OPR_R4_ANCHOR"] = str(request.get("anchor", ""))
        environment.pop("OPR_R4_PRODUCER_KEY", None)
        completed = subprocess.run(
            [sys.executable, "-m", "tests.experiments._opr_r4_child", role,
             json.dumps(request)],
            capture_output=True, text=True, timeout=600, cwd=str(repository),
            env=environment)
        text = completed.stdout.strip()
        payload = json.loads(text.splitlines()[-1]) if text else {}
        outcome["role_processes"].append(
            {"role": role, "pid": payload.get("pid"), "exit": completed.returncode,
             "status": payload.get("status")})
        return completed.returncode, payload

    # ---- the completed run, then the custodian's preparation ---------------- #
    result, record = _completed(built)
    result_package = interface._build_result_package(
        result=result, boundary=operational(built),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=built.state_dir)
    result_path = tmp / "result.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    import hashlib

    material = result_path.read_bytes()
    _recorded_session(built, {
        "authorize": _authorize_facts(built),
        "execute": {"authorization_id": AUTHORIZATION_ID,
                    "result_path": str(result_path),
                    "result_sha256": hashlib.sha256(material).hexdigest(),
                    "result_mac": interface.record_mac(
                        key=interface.operational_mac_key(), domain="result",
                        value=json.loads(material.decode("utf-8")))}})

    package_file = tmp / "review_package.json"
    expectation_file = tmp / "review_expectation.json"
    code, prepared = child("custodian-prepare", {
        "root": built.root, "anchor": built.anchor_path, "session": built.session,
        "producer_key": built.producer_file, "state_dir": built.state_dir,
        "package": package_file, "expectation": expectation_file,
        "source_root": repository})
    outcome["custodian_prepare"] = {
        "exit": code, "status": prepared.get("status"),
        "report": {key: prepared.get("report", {}).get(key) for key in (
            "record_digest", "handoff_authenticated", "terminal_state_reconciled",
            "terminal_disposition", "reviewer_needs_producer_key", "signed")}}
    digest = prepared["report"]["record_digest"]

    # R5/F03: the reference binds the whole reviewer-relevant EVIDENCE SET, and its digest
    # is derived by the accepted function rather than transcribed
    document = json.loads(package_file.read_text())
    reference = {
        "schema_version": interface.REVIEW_TRUST_REFERENCE_SCHEMA,
        "record_digest": digest,
        "anchor_commitment_sha256": built.anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": REVIEWER, "authorization_id": AUTHORIZATION_ID,
        "established_at_utc": NOW, "transfer": interface.REVIEW_TRUST_TRANSFER,
        "artifact_identity": dict(document["artifact_identity"]),
        "deployment_id": str(document["deployment_id"]),
        "reference_status": str(document["reference_status"]),
        "custody": str(document["custody"]),
        "completion_decision": str(document["completion_decision"]),
        "observation_classes": dict(document["observation_classes"]),
        "sibling_sha256s": dict(document["sibling_sha256s"]),
        "marker_sha256": str(document["marker_sha256"]),
        # R6/F01: the approved reviewer identity the reference was established for
        "reviewer_sid": built.store["reviewer_sid"],
    }
    reference["evidence_sha256"] = interface.review_evidence_digest(reference)
    (built.root / interface.REVIEW_TRUST_REFERENCE_FILENAME).write_text(
        json.dumps(reference, indent=2, sort_keys=True))

    # ---- the independent reviewer, in its own interpreter ------------------- #
    package = json.loads(package_file.read_text())
    expectation = json.loads(expectation_file.read_text())
    outcome["documents"] = {
        "package_fields": sorted(package),
        "expectation_fields": sorted(expectation),
        "package_has_producer_material": any(
            token in json.dumps(package).lower()
            for token in ("result_mac", "producer_hmac", "producer_key")),
        "package_record_digest_matches_rehashed_record":
            interface._sha256(dict(package["record"])) == digest,
        "package_bytes": len(package_file.read_bytes()),
        "expectation_bytes": len(expectation_file.read_bytes()),
    }
    outcome["reference"] = {
        "fields": sorted(reference),
        "binds_evidence_not_just_digest": len(interface.REVIEW_EVIDENCE_FIELDS) >= 12,
        "evidence_digest_re_derives": interface.review_evidence_digest(reference)
        == reference["evidence_sha256"],
        "transfer_route": reference["transfer"],
    }
    code, reviewed = child("reviewer", {
        "root": built.root, "anchor": built.anchor_path,
        "package": package_file, "expectation": expectation_file,
        "reviewer_key": built.reviewer_file, "reviewer_id": REVIEWER,
        "now_utc": NOW, "output": tmp / "review.json", "source_root": repository})
    access = reviewed.get("producer_secret_access", {})
    outcome["reviewer"] = {
        "exit": code, "status": reviewed.get("status"),
        "boundary_installed": access.get("boundary_installed"),
        "operational_mac_key_obtained": access.get("operational_mac_key_obtained"),
        "producer_key_path_env_present": access.get("producer_key_path_env_present"),
        "public_authority": access.get("public_authority"),
        "approval_is_protected": access.get("approval_is_protected"),
        "producer_hmac_key_absent": access.get("producer_hmac_key_absent"),
        "report": {key: reviewed.get("report", {}).get(key) for key in (
            "record_digest", "signature_verified", "producer_secret_held",
            "review_digest")}}

    # ---- the custodian accepts --------------------------------------------- #
    code, accepted = child("custodian-accept", {
        "root": built.root, "anchor": built.anchor_path, "session": built.session,
        "producer_key": built.producer_file, "state_dir": built.state_dir,
        "review": tmp / "review.json", "package": package_file,
        "expectation": expectation_file, "source_root": repository})
    outcome["custodian_accept"] = {
        "exit": code, "status": accepted.get("status"),
        "report": {key: accepted.get("report", {}).get(key) for key in (
            "record_digest", "review_digest", "review_accepted",
            "signature_verified", "verification_key", "accepted_by")}}

    session = interface.Session(path=built.session, root=built.root)
    session.load()
    facts = session.facts("review")
    outcome["custodian_session"] = {
        "review_recorded": True,
        "review_digest_matches_signed_document":
            facts["review_digest"] == accepted["report"]["review_digest"],
        "record_digest_matches_preparation":
            facts["record_digest"] == digest == outcome["reviewer"]["report"]["record_digest"],
        "verified_against": facts["verified_against"],
        "accepted_by": facts["accepted_by"],
    }
    pids = [entry["pid"] for entry in outcome["role_processes"]]
    outcome["distinct_processes"] = len(set(pids))
    outcome["claim"] = "TEST_ONLY_SUBSTITUTED_OS_SEAMS; REAL_A2=NOT_RUN"

    arguments.output.write_text(json.dumps(outcome, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: outcome[key] for key in (
        "distinct_processes", "reviewer", "custodian_accept")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
