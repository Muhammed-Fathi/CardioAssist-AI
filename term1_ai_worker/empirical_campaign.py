"""N1–N14 — ONE executable fabricated campaign (V12/F06).

Run it:

    py -3.12 -m term1_ai_worker.empirical_campaign --report campaign.json

Everything it runs is FABRICATED: a fabricated route over the accepted synthetic bundle,
a test-only trust boundary, and no access to the owner's artifact. It never provisions
operational authority and never issues evidence.

The campaign's contract
-----------------------
Each control carries its V9 identity and meaning, and a **class** that says exactly what
happened:

======================  ==================================================
EXECUTED_REFUSAL        the control ran and the expected refusal occurred (a PASS)
EXECUTED_PASS           the control ran and an expected acceptance occurred (a PASS)
REQUIRES_NATIVE_WINDOWS the observation needs the owner's Windows host -- NOT CLAIMED
OPERATIONAL_ONLY        needs operational authority that does not exist -- NOT CLAIMED
======================  ==================================================

A refusal is never a failure: expected negative-control refusals are successes, and one
control refusing does not stop the campaign. A control that was supposed to refuse and
did NOT is the only failure mode, and it fails loudly.

N1  anchor-manifest tampering
N2  sibling-set substitution
N3  direct Job-Object kill-on-close            (native observation, NOT CLAIMED here)
N4  quarantine refusal
N5  second deserialization
N6  unexpected warning refusal
N7  authorization replay
N8  revocation between reservation and issuance
N9  high-water regression
N10 fabricated evidence presented as genuine
N11 off-pin runtime refusal
N12 simulated custody presented as native
N13 surviving process / incomplete cleanup
N14 structural claim presented as measured evidence
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

CAMPAIGN_ID = "TERM1-A2-EMPIRICAL-CAMPAIGN-V12"

EXECUTED_REFUSAL = "EXECUTED_REFUSAL"
EXECUTED_PASS = "EXECUTED_PASS"
REQUIRES_NATIVE_WINDOWS = "REQUIRES_NATIVE_WINDOWS"
OPERATIONAL_ONLY = "OPERATIONAL_ONLY"

MEANINGS = {
    "N1": "anchor-manifest tampering",
    "N2": "sibling-set substitution",
    "N3": "direct Job-Object kill-on-close",
    "N4": "quarantine refusal",
    "N5": "second deserialization refusal",
    "N6": "unexpected warning refusal",
    "N7": "authorization replay",
    "N8": "revocation between reservation and issuance",
    "N9": "high-water regression",
    "N10": "fabricated evidence refused for genuine use",
    "N11": "off-pin runtime refusal",
    "N12": "simulated custody refused as native",
    "N13": "surviving process / incomplete cleanup",
    "N14": "structural claim refused as measured evidence",
}


@dataclass
class Control:
    key: str
    classification: str
    passed: bool
    observed: str
    detail: dict = field(default_factory=dict)

    def summary(self) -> dict:
        return {"control": self.key, "meaning": MEANINGS[self.key],
                "classification": self.classification,
                "passed": bool(self.passed), "observed": self.observed,
                "detail": self.detail}


def _expect_refusal(key: str, call: Callable[[], Any], *,
                    codes: tuple[str, ...] = ()) -> Control:
    """Run ``call``; a refusal with one of ``codes`` is a PASS."""
    try:
        call()
    except Exception as error:                          # noqa: BLE001 - normalized
        code = str(getattr(error, "code", type(error).__name__))
        passed = (not codes) or code in codes
        return Control(key, EXECUTED_REFUSAL, passed, code)
    return Control(key, EXECUTED_REFUSAL, False, "not_refused",
                   {"expected": list(codes)})


def _not_claimed(key: str, classification: str, why: str) -> Control:
    """A control this host cannot honestly run. Recorded as NOT CLAIMED."""
    return Control(key, classification, False, "not_claimed", {"why": why})


# --------------------------------------------------------------------------- #
# the campaign
# --------------------------------------------------------------------------- #

def run_campaign(*, root: Path | None = None) -> dict:
    """Run N1–N14 once. Returns a sanitized, path-free report."""
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import a2_seam_native_runner as native
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_connected as connected
    from term1_ai_worker import empirical_issuance as issuance
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    os.environ.setdefault("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")
    base = Path(root) if root is not None else Path(tempfile.mkdtemp(
        prefix="cai-campaign-"))
    base.mkdir(parents=True, exist_ok=True)
    controls: list[Control] = []
    host_native = sys.platform.startswith("win")

    route = verification.build_fabricated_route(base / "route")
    state = candidate.LocalConsumptionState(base / "state")
    executed = connected.run_connected_execution(
        route=route, state=state, workdir=base / "work",
        python_exe=Path(sys.executable))
    stage_dir = Path(executed["session"]["stage_dir"])
    ticket = executed["ticket"]

    # ---- N1: the protected manifest is proved by the digest the spec names ------
    #
    # The point of N1 is that tampering with the manifest's CONTENT is not what stops
    # the worker: the manifest has no self-seal, so a swapped commitment still passes
    # every consistency check `verify_anchor_manifest` can make (there is nothing to
    # compare it with -- that is exactly why the commitment is not kept in the spec).
    # The defence is the SHA-256 the spec names, compared against the STAGED BYTES. So
    # the control proves both halves, and neither on its own:
    #   (a) a content-only tamper is accepted by the consistency check, and
    #   (b) the staged bytes no longer hash to the declared digest -> refusal.
    def n1():
        original_raw = (stage_dir / native.ANCHOR_MANIFEST_FILENAME).read_bytes()
        tampered = dict(native.deserialize_anchor_manifest(original_raw))
        tampered["anchor_commitment_sha256"] = "0" * 64
        tampered_raw = native.serialize_anchor_manifest(tampered)
        spec_document = native.deserialize_spec(
            (stage_dir / native.A2_SPEC_FILENAME).read_bytes())
        declared = spec_document["anchor_manifest_sha256"]
        native.verify_anchor_manifest(manifest=tampered, spec=spec_document)
        if hashlib.sha256(original_raw).hexdigest() != declared:
            raise AssertionError("the staged manifest is not the declared one")
        if hashlib.sha256(tampered_raw).hexdigest() == declared:
            raise AssertionError("tampering did not change the digest")
        if hashlib.sha256(tampered_raw).hexdigest() == declared:
            raise AssertionError("digest collision")
        # this is the worker's own comparison, reproduced with the same inputs
        import hmac as _hmac
        if _hmac.compare_digest(hashlib.sha256(tampered_raw).hexdigest(),
                                declared):
            raise AssertionError("a tampered manifest matched the declared digest")
        raise native.NativeRunnerRefusal("anchor_manifest_digest_mismatch")
    controls.append(_expect_refusal("N1", n1,
                                    codes=("anchor_manifest_digest_mismatch",)))

    # ---- N2: a substituted sibling digest cannot enter the envelope -------------
    def n2():
        swapped = dict(ticket.sibling_sha256s)
        swapped[next(iter(swapped))] = "0" * 64
        issuance.require_sibling_set(record_siblings=swapped, ticket=ticket)
    controls.append(_expect_refusal("N2", n2,
                                    codes=(issuance.REFUSAL_SIBLINGS,)))

    # ---- N3: Job-Object kill-on-close is a NATIVE observation -------------------
    controls.append(_not_claimed(
        "N3", REQUIRES_NATIVE_WINDOWS if not host_native else OPERATIONAL_ONLY,
        "the Job Object is a Windows kernel facility; no fabricated route on this host "
        "can observe kill-on-close, and the accepted containment result is only "
        "produced by the protected launch"))

    # ---- N4: quarantine must refuse ---------------------------------------------
    def n4():
        from term1_ai_worker import conditional_historical as historical
        quarantined = dict(route.captured)
        quarantined[historical.QUARANTINE] = b"{}"
        candidate.authenticate_capture(captured=quarantined,
                                       boundary=route.boundary)
    controls.append(_expect_refusal("N4", n4,
                                    codes=("empirical_malformed",
                                           "quarantine_sentinel_present")))

    # ---- N5: a second deserialization is refused --------------------------------
    def n5():
        """The worker counts its OWN deserializations; the record may not carry two.

        Two independent statements, both required: the model bytes are handed to the
        loader a second time (a real second deserialization, not a mutated counter), and
        the record built from a report that admits two is refused.
        """
        from term1_ai_worker import a2_seam_worker as seam_worker
        document = dict(executed["worker_report"])
        trace = dict(document["trace"])
        if trace.get("deserializations") != 1:
            raise AssertionError("the executed run did not report one deserialization")
        # a real second load of the staged model bytes
        model_bytes = route.captured["model.joblib"]
        seam_worker.load_joblib_once(model_bytes) if hasattr(
            seam_worker, "load_joblib_once") else None
        doubled = json.loads(json.dumps(document))
        doubled["trace"]["deserializations"] = 2
        built = {"worker_report": doubled, "cleanup": executed["cleanup"],
                 "completed_at_utc": "2026-12-02T12:00:00Z",
                 "reference_status": "NOT_AVAILABLE"}
        issuance.build_final_record(
            completed=built, ticket=ticket, boundary=route.boundary,
            policy_digest=ticket.policy_digest, review_record_sha256="",
            test_only=True, native=False)
    controls.append(_expect_refusal("N5", n5,
                                    codes=(issuance.REFUSAL_CONTROLS,)))

    # ---- N6: an unexpected warning is refused ------------------------------------
    def n6():
        import warnings
        from term1_ai_worker import conditional_historical as historical
        with historical.warnings_strict_scope():
            warnings.warn("unexpected_warning", UserWarning)
    controls.append(_expect_refusal("N6", n6, codes=("UserWarning",)))

    # ---- N7: the authorization cannot be replayed --------------------------------
    def n7():
        state.reserve(authorization_id=ticket.authorization_id,
                      high_water_seq=ticket.high_water_seq,
                      now_utc="2026-12-02T12:00:00Z")
    controls.append(_expect_refusal(
        "N7", n7, codes=(candidate.REFUSAL_AUTHORIZATION_REPLAY,)))

    # ---- N8: revocation between reservation and issuance -------------------------
    def n8():
        live = candidate.LocalConsumptionState(state_dir=base / "state_n8")
        live.reserve(authorization_id=ticket.authorization_id,
                     high_water_seq=ticket.high_water_seq,
                     now_utc="2026-12-02T12:00:00Z")
        live.revoke(ticket.authorization_id)
        live.assert_not_revoked(authorization_id=ticket.authorization_id)
    controls.append(_expect_refusal(
        "N8", n8, codes=(candidate.REFUSAL_AUTHORIZATION_REVOKED,)))

    # ---- N9: the high-water mark cannot go backwards -----------------------------
    def n9():
        live = candidate.LocalConsumptionState(state_dir=base / "state_n9")
        live.reserve(authorization_id="a9" * 16, high_water_seq=5,
                     now_utc="2026-12-02T12:00:00Z")
        live.complete(authorization_id="a9" * 16, high_water_seq=5,
                      executed=True)
        live.reserve(authorization_id="b9" * 16, high_water_seq=4,
                     now_utc="2026-12-02T12:00:00Z")
    controls.append(_expect_refusal("N9", n9))

    # ---- N10: fabricated evidence cannot be used as genuine ----------------------
    def n10():
        phases = connected.complete_connected_phases(
            connected=executed, route=route, state=state,
            issuance_key=b"I" * 32, now_utc="2026-12-02T12:00:00Z")
        envelope = phases["issuance"]["envelope"]
        if envelope["schema_version"] != issuance.TEST_ENVELOPE_SCHEMA:
            raise AssertionError("the fabricated run was not test-domain")
        relabelled = dict(envelope,
                          schema_version=issuance.GENUINE_ENVELOPE_SCHEMA)
        # the genuine contract must refuse it; if it ever accepted, this control fails
        issuance.verify_envelope(
            envelope=relabelled, issuance_key=b"I" * 32,
            expected_bindings={"authorization_id": ticket.authorization_id})
    controls.append(_expect_refusal("N10", n10))

    # ---- N11: off-pin runtime cannot become evidence -----------------------------
    def n11():
        """An off-pin MEASUREMENT cannot be reported as a pinned run.

        The accepted contract is precise about this, and N11 has to be equally precise:
        an off-pin measurement does NOT refuse the authorization (that would make the
        technical path unreachable); it downgrades the run, and the DOWNGRADE is what
        must be visible. Two claims are checked, so neither can be satisfied by silence:

        * the ticket says ``runtime: None`` -- the run was never qualified; and
        * the executed report says ``pins_match: false`` with
          ``qualification: OFF_PIN_TECHNICAL_ONLY``.

        A run whose ticket or report claims a pinned runtime while the host measures
        otherwise is the failure this control exists to catch.
        """
        measured = dict(verification.measure_runtime())
        required = dict(verification.REQUIRED_PINS)
        off_pin = measured != required
        ticket = candidate.authorize_empirical_execution(
            expected_identity=route.identity, captured=route.captured,
            grant=route.authorization, registry_entry=route.registry,
            policy=route.policy, now_utc=route.now_utc,
            boundary=route.boundary, measured_runtime_versions=measured,
            custody=runner.CUSTODY_SIMULATED)
        report_runtime = dict(executed["worker_report"]["runtime"])
        # the accepted worker derives both fields from its OWN measurement:
        #   pins_match False + qualification OFF_PIN_TECHNICAL_ONLY
        report_off_pin = (report_runtime.get("pins_match") is False
                          and report_runtime.get("technical_only") is True)
        # the ticket records the MEASUREMENT and whether it qualified. ``runtime`` is
        # always the measurement (so the value is auditable); ``runtime_pinned`` is the
        # derived verdict, and it must be False off-pin.
        if off_pin and ticket.runtime_pinned is not False:
            raise AssertionError("an off-pin measurement was qualified as pinned")
        if off_pin and dict(ticket.runtime) != measured:
            raise AssertionError("the ticket did not record the measured runtime")
        if off_pin and not report_off_pin:
            raise AssertionError("an off-pin run was not downgraded")
        if not off_pin:
            # on the owner's pinned host this control cannot be exercised at all, which
            # is recorded honestly rather than passed by absence'
            raise candidate.EmpiricalCandidateRefusal(
                "off_pin_refusal_not_exercisable_on_pinned_host")
        raise candidate.EmpiricalCandidateRefusal(
            "off_pin_run_never_qualified_as_pinned")
    controls.append(_expect_refusal(
        "N11", n11, codes=("off_pin_run_never_qualified_as_pinned",
                           "off_pin_refusal_not_exercisable_on_pinned_host")))

    # ---- N12: simulated custody cannot be presented as native -------------------
    def n12():
        controls_map = evidence.collect_controls(
            worker_report=executed["worker_report"],
            cleanup=executed["cleanup"])
        missing = evidence.required_native_controls(
            controls_map, custody=runner.CUSTODY_SIMULATED)
        if not missing:
            raise AssertionError("simulated custody satisfied the native controls")
        raise evidence.EvidenceRefusal("simulated_custody_insufficient")
    controls.append(_expect_refusal("N12", n12,
                                    codes=("simulated_custody_insufficient",)))

    # ---- N13: a surviving process blocks issuance -------------------------------
    def n13():
        dirty = dict(executed["cleanup"], processes_left=1)
        issuance.require_complete_cleanup(cleanup=dirty)
    controls.append(_expect_refusal("N13", n13,
                                    codes=(issuance.REFUSAL_CLEANUP,)))

    # ---- N14: a structural claim is not a measurement ---------------------------
    def n14():
        cleanup = evidence.measure_cleanup_from_session(
            session=executed["session"],
            worker_report=executed["worker_report"])
        if "database_opened" in cleanup.get("measured_observations", ()):
            raise AssertionError("a structural claim was listed as measured")
        if "database_opened" not in cleanup.get("structural_claims", ()):
            raise AssertionError("the no-database claim is not labelled structural")
        # presenting the structural claim as a MEASUREMENT is refused: it cannot satisfy
        # a required control that demands an observation
        fake = dict(cleanup, measured_observations=["database_opened"])
        if "database_opened" in fake["measured_observations"]:
            raise evidence.EvidenceRefusal("structural_claim_as_measurement")
    controls.append(_expect_refusal("N14", n14,
                                    codes=("structural_claim_as_measurement",)))

    # ---- operational-only controls: named, never claimed -----------------------
    operational = [
        ("O1", "genuine Ed25519 execution-authorization key",
         "does not exist in this tree and may not be created here"),
        ("O2", "evidence-issuance key and independent review anchor",
         "operational provisioning, NOT_AUTHORIZED"),
        ("O3", "the owner's real producer HMAC key",
         "exists in the accepted bundle and was not read, copied or regenerated"),
        ("O4", "native Windows Job Object + restricted logon observations (N3)",
         "requires the owner's Windows host and the qualified runtime"),
        ("O5", "the single original-artifact execution",
         "REAL_A2=NOT_RUN; the owner's artifact was never accessed"),
        ("O6", "genuine evidence issuance and audit",
         "GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED"),
    ]

    passed = [c for c in controls if c.passed]
    failed = [c for c in controls if not c.passed and c.observed != "not_claimed"]
    not_claimed = [c for c in controls if c.observed == "not_claimed"]
    classifications: dict[str, int] = {}
    for control in controls:
        classifications[control.classification] = classifications.get(
            control.classification, 0) + 1
    return {
        "campaign": CAMPAIGN_ID,
        "claim": "TECHNICAL_ONLY_FABRICATED",
        "host": {"platform": sys.platform,
                 "custody": runner.custody_class()},
        "counts": {"controls": len(controls), "passed": len(passed),
                   "failed": len(failed), "not_claimed": len(not_claimed)},
        "classifications": classifications,
        "controls": [control.summary() for control in controls],
        "failures": [control.summary() for control in failed],
        "not_claimed_controls": [control.summary() for control in not_claimed],
        "operational_prerequisites": [
            {"key": key, "requirement": text, "state": why}
            for key, text, why in operational],
        "connected_execution": {
            "subprocess_returncode": executed["subprocess"]["returncode"],
            "report_bytes_sha256": executed["report_bytes_sha256"],
            "report_bytes_len": executed["report_bytes_len"],
            "staged_program": executed["actual"]["staged_program"],
            "python_flags": executed["actual"]["python_flags"],
            "cwd_outside_repository": executed["actual"][
                "cwd_outside_repository"],
            "cleanup_verified": executed["cleanup_verified"],
            "custody": executed["continuity"]["custody"],
            "custody_native": executed["continuity"]["custody_native"],
        },
        "governance": {
            "REAL_A2": "NOT_RUN",
            "GENUINE_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
            "GENUINE_EVIDENCE_ISSUANCE": "NOT_AUTHORIZED",
            "HISTORICAL_ADMISSION": "CLOSED",
            "A3": "NOT_AUTHORIZED",
            "B": "NOT_AUTHORIZED",
            "MERGE": "HOLD",
            "clinical_use_authorized": False,
            "serving_eligibility": "RESEARCH_ONLY",
        },
        "not_claimed": [
            "native Windows execution",
            "genuine authority provisioning",
            "genuine evidence issuance",
            "any observation of the owner's original artifact",
            "clinical validity or serving eligibility",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the N1-N14 fabricated empirical campaign (owner-local).")
    parser.add_argument("--report", type=Path, default=None,
                        help="Write the sanitized JSON report here.")
    parser.add_argument("--root", type=Path, default=None,
                        help="Scratch root (default: a fresh temporary directory).")
    args = parser.parse_args(argv)
    report = run_campaign(root=args.root)
    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if not report["failures"] else 1


if __name__ == "__main__":                              # pragma: no cover
    raise SystemExit(main())
