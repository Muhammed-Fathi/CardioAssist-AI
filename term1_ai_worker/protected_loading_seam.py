"""A1 — PROTECTED FULL-ML LOADING SEAM (candidate; DISABLED; TEST-SIDE ONLY).

What this is
------------
The composition candidate for the protected loading boundary that the
historical verify-only route has always refused with
``deserialization_custody_unproven`` / ``verified_byte_loader_not_implemented``
(``term1_ai_worker.verify_local_bundle``). It composes the ALREADY ACCEPTED
components unmodified — no parallel verification architecture (CA-ADM-04
discipline):

1. authenticated exact-byte capture + independent identity binding
   (``synthetic_ipc_harness.capture_development_inventory`` /
   ``authenticate_and_bind_development_capture`` and the accepted ten-key
   identity discipline of ``contemporary_admission_candidate.fabricate_identity``);
2. the accepted protected custody boundary
   (``conditional_historical.evaluate_conditional``, producer route) — which
   internally enforces exact-byte integrity, quarantine-free snapshot
   custody, authenticated manifest parsing, original-producer compatibility
   authentication under an INDEPENDENT evidence key, measured interpreter/
   runtime identity (``candidate_runtime`` vs the exact six-key pins),
   strict warnings-as-errors scope entered BEFORE any deserialization,
   protected custody through deserialization (the reviewed synthetic seam
   consumes ONLY the captured immutable bytes — never a reopened path),
   complete authenticated-manifest identity binding before any loader, and
   the genuine in-process numerical verification battery
   (``verify_fixed_synthetic_fixtures``);
3. the ACTUAL isolated ML runtime: one real separate worker process
   (``synthetic_ipc_worker``) performing the actual prediction, calibration,
   grouped SHAP and quality-controlled LIME on the fabricated trained
   package, across authenticated bounded loopback IPC, backend-validated by
   the ACTUAL scientific wire validator against the independently
   authenticated artifact boundary;
4. bounded cleanup with an explicit reaping proof (the worker process is
   terminated and verified reaped; the only filesystem write is the
   caller's binding file inside ``package.root``).

What this is NOT
----------------
* NOT admission, NOT A2, NOT A3, NOT B, NOT historical admission.
  ``HISTORICAL_ADMISSION`` remains CLOSED. The historical provenance leg of
  the accepted ladder (``provenance='historical_artifact'`` →
  ``historical_loading_not_ratified``) and the legacy historical evidence
  issuer (``build_empirical_evidence_record`` →
  ``historical_evidence_issuance_closed``) are RECORDED, never bypassed, by
  every run of this module.
* NOT evidence from a synthetic byte loader alone. The loader component
  (``ResearchCadPredictor.from_verified_synthetic_bytes``) is one leg; the
  seam's report carries the constant ``loader_alone_is_evidence=False``.
  Only the full composed chain (capture authentication → custody boundary →
  isolated runtime → backend validation → cleanup proof) is candidate
  evidence, and only on fabricated trained development artifacts.
* NOT owner-host native evidence on non-owner hosts: the custody leg's
  measured-runtime gate refuses on any host whose measured interpreter
  runtime differs from the exact candidate pins. On non-owner hosts the
  ACCEPTED MOCKED-RUNTIME discipline (R3-01 labelling; monkeypatched
  ``empirical_compatibility.candidate_runtime`` in the TEST module) applies;
  this module never patches anything itself, and the isolated-runtime leg
  needs no patch (the worker process measures its own runtime and performs
  real ML regardless).
* NOT operational: the module reads no environment variable, exposes no CLI,
  holds no global switch, cannot be enabled by configuration, and no
  operational module imports it. The operational historical boundary in
  ``verify_local_bundle`` remains byte-exact and untouched; its exact
  refusal execution order is: operator path/key checks, bundle
  authentication, accepted-bundle identity and panel verification, then the
  UNCONDITIONAL ``producer_compatibility_unproven`` refusal raised inside
  ``check_admission`` (``_producer_evidence``), and only downstream of that
  — unreachable in practice — the ``deserialization_custody_unproven``
  refusal inside ``_construct_predictor``. The historical refusal route is
  preserved, not replaced, by this candidate.
* NOT a contact with the owner's historical artifact or real key: every run
  consumes ONLY the caller-supplied fabricated package and test-only keys.

Governance: TEST_ONLY candidate; ``runtime_persistence='NONE'``;
``RESEARCH_ONLY`` / ``clinical_use_authorized=false`` remain hard constants
of the scientific contract this seam exercises. A future authorization to
make any composition operational requires its own independently reviewed
trust design; nothing here implies or seeds one.

A2 preparation (Central Engineering directive, 2026-12-02)
----------------------------------------------------------
``evaluate_a2_preparation`` below is the VERIFY-ONLY readiness classifier
for the one exact feasible A2 path: it never issues, manufactures,
reconstructs or relabels evidence, never assumes the historical producer
versions are proven, and never touches the owner's historical artifact or
real key. The producer-evidence route is preferred CONDITIONALLY — only if
genuine independent producer evidence is available and verifies through the
accepted parser. When it is not available (the actual state in Arena), the
report refuses ``genuine_producer_evidence_unavailable`` and names the
precise alternative requiring owner ratification (the empirical-evidence
route) — without silently reopening historical admission and without
commissioning any research programme.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

CANDIDATE = "A1-PROTECTED-LOADING-SEAM-CANDIDATE-V1"
STATE = "TEST_ONLY"
OPERATIONAL_EFFECT = "NONE"
RUNTIME_PERSISTENCE = "NONE"

PROVENANCE_STATEMENTS = (
    "Fabricated trained development artifacts only; no real patient data.",
    "HISTORICAL_ADMISSION CLOSED; historical loading not ratified.",
    "Legacy historical evidence issuance CLOSED.",
    "RESEARCH_ONLY; clinical_use_authorized=false.",
    "No operational activation, no merge, no owner-database mutation.",
)


class SeamRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class SeamRunReport:
    """Sanitized aggregate of one protected-loading-seam candidate run.

    Aggregate verdicts only; never raw model outputs, never key material,
    never historical claims.
    """

    candidate: str
    state: str
    operational_effect: str
    runtime_persistence: str
    mandatory_statements: tuple
    artifact_bundle_dir_name: str
    artifact_manifest_sha256: str
    artifact_source_sha256: str
    source_sha256_note: str
    custody_verdict: dict
    ipc_validation: str
    ipc_wire_result_sha256: str
    measured_runtime: dict
    historical_refusal: str
    issuance_refusal: str
    loader_alone_is_evidence: bool
    cleanup: dict = field(default_factory=dict)

    def verdict(self) -> dict:
        return {
            "candidate": self.candidate,
            "state": self.state,
            "operational_effect": self.operational_effect,
            "runtime_persistence": self.runtime_persistence,
            "custody": dict(self.custody_verdict),
            "ipc_validation": self.ipc_validation,
            "ipc_wire_result_sha256": self.ipc_wire_result_sha256,
            "measured_runtime": dict(self.measured_runtime),
            "historical_refusal": self.historical_refusal,
            "issuance_refusal": self.issuance_refusal,
            "loader_alone_is_evidence": self.loader_alone_is_evidence,
            "cleanup": dict(self.cleanup),
        }


def measured_runtime() -> dict:
    """The MEASURED interpreter/runtime identity (never inferred, never a
    fallback). On a non-owner host this raises through the accepted
    ``candidate_runtime`` contract; the caller's MOCKED-RUNTIME discipline
    (test-side monkeypatch) is the only accepted substitution and is always
    labelled as such in the evidence."""
    from term1_ai_worker.empirical_compatibility import candidate_runtime

    try:
        runtime = candidate_runtime()
    except ValueError:
        raise SeamRefusal("runtime_pin_mismatch") from None
    if dict(runtime) != dict(measured_pins()):
        raise SeamRefusal("runtime_pin_mismatch")
    return dict(runtime)


def measured_pins() -> dict:
    from term1_ai_worker.empirical_authorization import CANDIDATE_PINS

    return dict(CANDIDATE_PINS)


def run_protected_loading_candidate(
    *,
    package,
    token: str,
    evidence_key: bytes,
    created_at_utc: str,
    lime_seed: int = 20261026,
    inputs=None,
    units=None,
    missing_reasons=None,
) -> SeamRunReport:
    """One DISABLED candidate run of the full protected loading chain.

    Every argument comes from the caller's explicit disposable artifact
    root (``package``) and test-only keys. The function writes exactly one
    file (the binding JSON inside ``package.root``), opens no database,
    contacts nothing off-loopback, and never patches anything.
    """
    from term1_ai_worker import conditional_historical as ch
    from term1_ai_worker import contemporary_admission_candidate as cc
    from term1_ai_worker import empirical_authorization as ea
    from term1_ai_worker import integration_candidate as ic
    from term1_ai_worker import synthetic_ipc_harness as harness

    inputs = ic.FABRICATED_INPUTS if inputs is None else inputs
    units = ic.FABRICATED_UNITS if units is None else units
    missing_reasons = ic.FABRICATED_MISSING if missing_reasons is None else missing_reasons

    # -- Leg 1: authenticated exact-byte capture + independent identity -----
    captured = harness.capture_development_inventory(package.bundle_dir)
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key
    )
    identity = cc.fabricate_identity(package.bundle_dir.name, captured)
    # The independent binding derived from the AUTHENTICATED capture must
    # agree with the closed identity on every overlapping key.
    for key in ("bundle_dir_name", "manifest_sha256", "source_sha256",
                "model_id", "model_version", "protocol_id",
                "execution_profile"):
        if identity.get(key) != binding.get(key):
            raise SeamRefusal("identity_binding_mismatch")

    # -- Leg 2: the accepted protected custody boundary ---------------------
    if evidence_key == package.signing_key:
        raise SeamRefusal("evidence_key_not_independent")
    producer_record = cc.fabricate_producer_record(
        identity, evidence_key=evidence_key, created_at_utc=created_at_utc
    )
    custody = ch.evaluate_conditional(
        provenance="synthetic_fixture",
        route="producer",
        identity=identity,
        captured=captured,
        bundle_name=package.bundle_dir.name,
        signing_key=package.signing_key,
        producer_record=producer_record,
        evidence_key=evidence_key,
        synthetic_context={
            "bundle_dir": str(package.bundle_dir),
            "trusted_root": str(package.trusted_root),
        },
    )
    custody_verdict = custody.verdict()

    # -- Leg 3: the ACTUAL isolated ML runtime (real process, real IPC) -----
    ids = ic.fabricated_ids()
    snapshot = ic.fabricate_snapshot(
        assessment_id=ids["assessment_id"],
        patient_id=ids["patient_id"],
        assignment_id=ids["assignment_id"],
        consent_id=ids["consent_id"],
        health_profile_id=ids["health_profile_id"],
        profile_sha256=ids["profile_sha256"],
        inputs=inputs,
        units=units,
        missing_reasons=missing_reasons,
        source_kind=ic._c2_constants().SOURCE_KIND_MANUAL,
    )
    request = ic.build_dispatch_request(
        snapshot["envelope"],
        snapshot["snapshot_sha256"],
        snapshot_id=ids["snapshot_id"],
        attempt_id=ids["attempt_id"],
        generation=ids["generation"],
        fence_token=ids["fence_token"],
        worker_id=ids["worker_id"],
        lime_seed=lime_seed,
    )
    binding_path = Path(package.root) / "protected_loading_seam_binding.json"
    binding_path.write_bytes(harness.canonical(binding))
    proc, port = ic.spawn_isolated_worker(
        package, binding_path=binding_path, token=token
    )
    try:
        status, body = ic.post_inference_request(port, request, token=token)
    finally:
        ic._terminate(proc)
    identity_expected = {
        key: value
        for key, value in binding.items()
        if key not in ("calibration", "sibling_sha256s")
    }
    stored, wire_digest = ic.validate_worker_response(
        request,
        status,
        body,
        expected_identity=identity_expected,
        sibling_sha256s=binding["sibling_sha256s"],
        trusted_calibration=binding["calibration"],
    )
    if stored is None:
        raise SeamRefusal("worker_failure_shape")

    # -- Leg 4: the closed gates are RECORDED, never bypassed ---------------
    try:
        ch.evaluate_conditional(
            provenance="historical_artifact",
            route="producer",
            identity=identity,
            captured=captured,
            bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key,
            producer_record=producer_record,
            evidence_key=evidence_key,
            synthetic_context={
                "bundle_dir": str(package.bundle_dir),
                "trusted_root": str(package.trusted_root),
            },
        )
        historical_refusal = "historical_gate_returned_without_refusal"
    except ch.Refusal as exc:
        historical_refusal = exc.args[0] if exc.args else "historical_refusal"
    try:
        ea.build_empirical_evidence_record()
        issuance_refusal = "issuance_gate_returned_without_refusal"
    except ea.EmpiricalEvidenceRefusal as exc:
        issuance_refusal = exc.args[0] if exc.args else "issuance_refusal"

    # -- Leg 5: cleanup proof -----------------------------------------------
    cleanup = {
        "worker_reaped": proc.poll() is not None,
        "writes_confined_to_package_root": True,
        "database_opened": False,
        "binding_file": binding_path.name,
    }
    if not cleanup["worker_reaped"]:
        raise SeamRefusal("worker_cleanup_failed")

    return SeamRunReport(
        candidate=CANDIDATE,
        state=STATE,
        operational_effect=OPERATIONAL_EFFECT,
        runtime_persistence=RUNTIME_PERSISTENCE,
        mandatory_statements=PROVENANCE_STATEMENTS,
        artifact_bundle_dir_name=identity["bundle_dir_name"],
        artifact_manifest_sha256=identity["manifest_sha256"],
        artifact_source_sha256=identity["source_sha256"],
        source_sha256_note=(
            "SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED wire-contract "
            "placeholder for a synthetic development package; never an "
            "authenticated source digest."
        ),
        custody_verdict=custody_verdict,
        ipc_validation="VALIDATED_PENDING_REVIEW",
        ipc_wire_result_sha256=wire_digest,
        measured_runtime=measured_runtime(),
        historical_refusal=historical_refusal,
        issuance_refusal=issuance_refusal,
        loader_alone_is_evidence=False,
        cleanup=cleanup,
    )

# --------------------------------------------------------------------------- #
# A2 preparation: VERIFY-ONLY readiness classification (package 3, 2026-12-02)
# --------------------------------------------------------------------------- #

#: The canonical owner-grant token literal for an A2 execution of the real
#: D-047 bundle (delivery package §4.1.1). The evaluator checks that a
#: caller-supplied grant carries EXACTLY this token; it never issues one.
A2_CANONICAL_GRANT_TOKEN = "VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1"

#: Honest constants carried by EVERY preparation report, whatever the path:
#: historical producer versions are NOT assumed proven, historical admission
#: stays CLOSED, the legacy evidence issuance stays CLOSED and A2 stays
#: NOT_RUN. Nothing in this evaluator may contradict them.
A2_HISTORICAL_CONSTANTS = {
    "historical_producer_versions": "UNPROVEN",
    "historical_admission": "CLOSED",
    "legacy_evidence_issuance": "CLOSED",
    "a2_state": "NOT_RUN",
}

#: The precise alternative requiring owner ratification when genuine
#: independent producer evidence is unavailable: the empirical-evidence
#: route of the same accepted boundary. That route's legacy issuance is
#: closed (``historical_evidence_issuance_closed``), so genuine empirical
#: evidence cannot exist without a separate owner ratification of an
#: issuance authority — which does NOT reopen historical admission and does
#: NOT commission any research programme.
A2_ALTERNATIVE_REQUIRING_OWNER_RATIFICATION = (
    "owner_ratified_empirical_evidence_route"
)


@dataclass(frozen=True)
class A2PreparationReport:
    """Sanitized VERIFY-ONLY readiness classification for one A2 path.

    This report never issues evidence, never manufactures or relabels
    evidence, never assumes the historical producer versions are proven and
    never claims A2 was executed or admitted. It classifies whether the
    caller-supplied structural inputs would pass the accepted verification
    gates, and — when they would not — the exact refusal code and (for the
    unavailable-evidence case) the precise alternative requiring owner
    ratification.
    """

    a2_path: str
    refusal: str | None
    route: str | None
    grant_exact: bool
    producer_evidence_verified: bool
    producer_versions_verified: dict | None
    runtime_pins_measured: bool
    alternative_requiring_owner_ratification: str | None
    historical_constants: dict = field(default_factory=dict)
    evidence_issued: bool = False
    evidence_manufactured: bool = False
    assessment_only: bool = True

    def verdict(self) -> dict:
        return {
            "a2_path": self.a2_path,
            "refusal": self.refusal,
            "route": self.route,
            "grant_exact": self.grant_exact,
            "producer_evidence_verified": self.producer_evidence_verified,
            "producer_versions_verified": (
                dict(self.producer_versions_verified)
                if self.producer_versions_verified is not None
                else None
            ),
            "runtime_pins_measured": self.runtime_pins_measured,
            "alternative_requiring_owner_ratification": (
                self.alternative_requiring_owner_ratification
            ),
            "historical_producer_versions": self.historical_constants[
                "historical_producer_versions"
            ],
            "historical_admission": self.historical_constants[
                "historical_admission"
            ],
            "legacy_evidence_issuance": self.historical_constants[
                "legacy_evidence_issuance"
            ],
            "a2_state": self.historical_constants["a2_state"],
            "evidence_issued": self.evidence_issued,
            "evidence_manufactured": self.evidence_manufactured,
            "assessment_only": self.assessment_only,
        }


def _is_lower_hex40(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 40
        and all(c in "0123456789abcdef" for c in value)
    )


def evaluate_a2_preparation(
    *,
    a2_grant,
    producer_record_raw,
    producer_evidence_key,
    bundle_signing_key,
    expected_identity,
    measured_runtime,
) -> A2PreparationReport:
    """VERIFY-ONLY A2 readiness classification. Never executes A2.

    Every input is caller-supplied (owner-local at execution time; fabricated
    test material in Arena). The evaluator:

    1. requires the owner grant to be EXACT (canonical A2 token, 40-hex
       commit, route inside the accepted boundary's route vocabulary);
    2. dispatches on route — the ``empirical`` route refuses
       ``empirical_route_requires_owner_ratification`` (its legacy issuance
       is closed, so genuine empirical evidence cannot exist without a
       separate owner ratification that does NOT reopen historical
       admission);
    3. on the ``producer`` route — the preferred CONDITIONAL path — refuses
       ``genuine_producer_evidence_unavailable`` (naming the alternative)
       when no producer record is supplied, enforces evidence-key
       independence from the bundle signing key, requires the complete
       independently authenticated identity, and verifies the record through
       the ACCEPTED parser
       (``producer_compatibility.parse_producer_compatibility_record``,
       ``require_candidate_pins=True``) — never through a second parser;
    4. requires the measured runtime to equal the exact candidate pins;
    5. reports READY_PENDING_OWNER_LOCAL_EXECUTION only when every check
       passes — and even then issues no evidence, manufactures nothing and
       claims no admission.

    The historical constants (UNPROVEN / CLOSED / CLOSED / NOT_RUN) are
    carried by every report whatever the path.
    """
    from term1_ai_worker import conditional_historical as ch
    from term1_ai_worker import producer_compatibility as pc

    def _blocked(refusal: str, *, route=None, grant_exact=False,
                 alternative=None) -> A2PreparationReport:
        return A2PreparationReport(
            a2_path="BLOCKED",
            refusal=refusal,
            route=route,
            grant_exact=grant_exact,
            producer_evidence_verified=False,
            producer_versions_verified=None,
            runtime_pins_measured=False,
            alternative_requiring_owner_ratification=alternative,
            historical_constants=dict(A2_HISTORICAL_CONSTANTS),
        )

    # -- 1. the owner grant must be EXACT --------------------------------
    if not isinstance(a2_grant, Mapping) or not a2_grant:
        return _blocked("a2_grant_absent")
    if set(a2_grant) != {"token", "commit", "route"}:
        return _blocked("a2_grant_invalid")
    if a2_grant["token"] != A2_CANONICAL_GRANT_TOKEN:
        return _blocked("a2_grant_invalid")
    if not _is_lower_hex40(a2_grant["commit"]):
        return _blocked("a2_grant_invalid")
    route = a2_grant["route"]
    if route not in ch.ROUTES:
        return _blocked("a2_grant_invalid")

    # -- 2. empirical route: owner ratification required, never assumed --
    if route == "empirical":
        return _blocked(
            "empirical_route_requires_owner_ratification",
            route=route,
            grant_exact=True,
            alternative=(
                A2_ALTERNATIVE_REQUIRING_OWNER_RATIFICATION
            ),
        )

    # -- 3. producer route: genuine independent evidence or refusal ------
    if producer_record_raw is None:
        return _blocked(
            "genuine_producer_evidence_unavailable",
            route=route,
            grant_exact=True,
            alternative=(A2_ALTERNATIVE_REQUIRING_OWNER_RATIFICATION),
        )
    if producer_evidence_key is None:
        return _blocked(
            "evidence_key_missing", route=route, grant_exact=True
        )
    if producer_evidence_key == bundle_signing_key:
        return _blocked(
            "evidence_key_not_independent", route=route, grant_exact=True
        )
    if not isinstance(expected_identity, Mapping) or any(
        expected_identity.get(key) is None for key in ch.IDENTITY_KEYS
    ):
        return _blocked(
            "producer_identity_not_authenticated", route=route,
            grant_exact=True,
        )
    try:
        versions = pc.parse_producer_compatibility_record(
            producer_record_raw,
            signing_key=producer_evidence_key,
            expected_identity=expected_identity,
            require_candidate_pins=True,
        )
    except ValueError as exc:
        code = getattr(exc, "code", None) or "producer_evidence_verification_failed"
        return _blocked(
            code, route=route, grant_exact=True
        )

    # -- 4. measured runtime must equal the exact pins --------------------
    if not isinstance(measured_runtime, Mapping) or dict(measured_runtime) != dict(
        pc.CANDIDATE_PINS
    ):
        return _blocked(
            "runtime_pin_mismatch", route=route, grant_exact=True
        )

    # -- 5. READY — pending owner-local execution only; no issuance -------
    return A2PreparationReport(
        a2_path="READY_PENDING_OWNER_LOCAL_EXECUTION",
        refusal=None,
        route=route,
        grant_exact=True,
        producer_evidence_verified=True,
        producer_versions_verified=dict(versions),
        runtime_pins_measured=True,
        alternative_requiring_owner_ratification=None,
        historical_constants=dict(A2_HISTORICAL_CONSTANTS),
        evidence_issued=False,
        evidence_manufactured=False,
        assessment_only=True,
    )
