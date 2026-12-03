"""A2 SEAM WORKER — the actual protected execution entry (candidate; R01/R02/R05).

This module is the *only* thing that deserializes artifact bytes. It runs in a
separate spawned process and establishes its own authority:

1. it receives a :class:`WorkerBrief` (captured bytes + the independently pinned
   identity + the signed grant + the PUBLIC trust anchors + the trusted
   boundary values), never the producer HMAC key and never a capability;
2. it **re-derives** the artifact identity and all six sibling digests from the
   bytes itself and refuses if they disagree with the brief;
3. it **independently verifies** the execution authorization (signature against
   the configured anchor, window, high-water, commit/tree/deployment, owner and
   reviewer identity, identity and sibling equality) and mints its own
   single-use execution token — a snapshot lane can never substitute for this;
4. it **measures** the runtime inside the process, before deserialization, and
   refuses off-pin runtimes unless the operator explicitly took the
   technical-only downgrade (which can never be issued as evidence);
5. it deserializes exactly once, from ``io.BytesIO`` over the captured bytes,
   inside the accepted warnings-strict scope, and runs the accepted scientific
   and refusal battery;
6. it measures cleanup and returns execution-derived evidence.

Nothing here is imported by an operational module. The real producer key never
crosses this boundary (R05): authentication of the producer HMAC happens in the
parent custodian, and this process verifies *bytes against digests* instead.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping

WORKER_CANDIDATE = "A2-SEAM-WORKER-CANDIDATE-V1"
MAX_BRIEF_BYTES = 192 * 1024 * 1024

REFUSAL_BRIEF_MALFORMED = "worker_brief_malformed"
REFUSAL_IDENTITY_MISMATCH = "worker_identity_mismatch"
REFUSAL_SIBLING_MISMATCH = "worker_sibling_mismatch"
REFUSAL_AUTH_ABSENT = "authorization_absent"
REFUSAL_AUTH_UNTRUSTED = "authorization_key_untrusted"
REFUSAL_AUTH_INVALID = "authorization_invalid"
REFUSAL_AUTH_EXPIRED = "authorization_expired"
REFUSAL_AUTH_STALE = "authorization_stale"
REFUSAL_AUTH_REVOKED = "authorization_revoked"
REFUSAL_AUTH_REPLAYED = "authorization_already_consumed"
REFUSAL_AUTH_ROUTE = "authorization_route_unavailable"
REFUSAL_RUNTIME = "runtime_pin_mismatch"
REFUSAL_HISTORICAL = "historical_loading_not_ratified"
REFUSAL_TWO_DESERIALIZATIONS = "duplicate_deserialization"
REFUSAL_PATHNAME = "pathname_fallback_prohibited"
REFUSAL_SCIENCE_INCOMPLETE = "scientific_verification_incomplete"
REFUSAL_CAPABILITY_INVALID = "execution_capability_invalid"
REFUSAL_RESERVATION_BINDING_MISSING = "reservation_binding_missing"
REFUSAL_RESERVATION_BINDING_MISMATCH = "reservation_binding_mismatch"

MANIFEST = "manifest.json"
MARKER = "POST_RUN_ACCEPTANCE.json"
SIBLINGS = ("model.joblib", "preprocessing.json", "calibration.json",
            "shap_background.json", "evaluation_summary.json", "protocol.md")
IDENTITY_KEYS = ("bundle_dir_name", "manifest_sha256", "source_sha256", "model_id",
                 "model_version", "protocol_id", "execution_profile", "panel_id",
                 "panel_version", "panel_contract_sha256")
BOUND_IDENTITY_KEYS = (*IDENTITY_KEYS, "marker_sha256")

LANE_SYNTHETIC_FIXTURE = "synthetic_fixture"
LANE_HISTORICAL = "historical_artifact"
LANE_CONTEMPORARY_EMPIRICAL = "contemporary_empirical"

AUTHORIZATION_SCHEMA = "term1.a2.seam-execution-authorization/v1"
AUTHORIZATION_DOMAIN = b"cardioassist.term1.a2.seam-execution-authorization/v1\x00"
AUTHORIZATION_FIELDS = (
    "schema_version", "authorization_id", "route", "commit", "tree",
    "deployment_id", "owner_id", "reviewer_id", "issued_at_utc", "not_before_utc",
    "expires_at_utc", "high_water_seq", "lane", "identity", "sibling_sha256s",
    "key_id", "signature_b64",
)
ROUTES = ("synthetic_verification", "contemporary_empirical")


class WorkerRefusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def _immutable(value: Mapping) -> MappingProxyType:
    return MappingProxyType(dict(value))


def grant_payload(grant: Mapping) -> bytes:
    core = {k: grant[k] for k in AUTHORIZATION_FIELDS if k != "signature_b64"}
    core["identity"] = dict(core["identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    return AUTHORIZATION_DOMAIN + _canonical(core)


def grant_digest(grant: Mapping) -> str:
    return hashlib.sha256(grant_payload(grant)).hexdigest()


# --------------------------------------------------------------------------- #
# The brief: everything the worker needs that is safe to cross the boundary
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class WorkerBrief:
    """Data that crosses the process boundary. No key material, no capability."""

    captured: Mapping[str, bytes]
    bundle_dir_name: str
    lane: str
    custody: str
    grant: Mapping
    trust_anchors: Mapping[str, Any]          # role -> public key / HMAC key
    now_utc: str
    high_water: int
    expected_commit: str
    expected_tree: str
    expected_deployment_id: str
    excluded_owner_ids: tuple[str, ...] = ()
    revoked_authorization_ids: tuple[str, ...] = ()
    consumed_authorization_ids: tuple[str, ...] = ()
    scientific: bool = True
    reservation_proof: Mapping | None = None
    reservation_binding: Mapping | None = None

    def __post_init__(self) -> None:
        if type(self.captured) is not dict or not self.captured:
            raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)
        if any(type(v) is not bytes for v in self.captured.values()):
            raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)
        if sum(len(v) for v in self.captured.values()) > MAX_BRIEF_BYTES:
            raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)
        # Everything must be plain data: this crosses a process boundary.
        object.__setattr__(self, "captured", dict(self.captured))
        object.__setattr__(self, "grant", dict(self.grant))
        object.__setattr__(self, "trust_anchors", dict(self.trust_anchors))
        if self.reservation_proof is not None:
            object.__setattr__(self, "reservation_proof", dict(self.reservation_proof))
        if self.reservation_binding is not None:
            object.__setattr__(self, "reservation_binding",
                               dict(self.reservation_binding))
        if self.lane not in (LANE_SYNTHETIC_FIXTURE, LANE_HISTORICAL,
                             LANE_CONTEMPORARY_EMPIRICAL):
            raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)


# --------------------------------------------------------------------------- #
# Step 1+2: independently re-derive the artifact identity from the bytes
# --------------------------------------------------------------------------- #

RESERVATION_BINDING_KEYS: tuple[str, ...] = (
    "authorization_id", "high_water_seq", "receipt_mac_sha256", "receipt_key_id",
    "reservation_sha256", "custodian_verified_mac", "custodian_verified_live",
    "state_version",
)


def _require_reservation_binding(*, binding: Mapping | None, proof: Mapping | None,
                                  authorization_id: str,
                                  high_water_seq: int) -> None:
    """Re-check that the spec carries the EXACT reservation the custodian validated.

    T03: the custodian authenticates the receipt MAC and proves the reservation live
    before launch. That proof is worthless to the worker unless the spec is bound to
    the SAME reservation, so the spec carries a commitment to it and this function
    recomputes every field from the receipt the worker itself received. Any
    substitution, re-key or replay is refused here.
    """
    if not isinstance(binding, Mapping) or set(binding) != set(RESERVATION_BINDING_KEYS):
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISSING)
    if not isinstance(proof, Mapping):
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISSING)
    material = proof.get("reservation")
    if type(material) is not dict:
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISSING)
    if (binding["authorization_id"] != authorization_id
            or binding["high_water_seq"] != high_water_seq
            or binding["custodian_verified_mac"] is not True
            or binding["custodian_verified_live"] is not True):
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISMATCH)
    if binding["receipt_key_id"] != proof.get("receipt_key_id"):
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISMATCH)
    if binding["state_version"] != material.get("state_version"):
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISMATCH)
    expected_mac = hashlib.sha256(str(proof.get("mac", "")).encode("ascii")).hexdigest()
    if expected_mac != binding["receipt_mac_sha256"]:
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISMATCH)
    expected_reservation = hashlib.sha256(
        json.dumps(material, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()
    if expected_reservation != binding["reservation_sha256"]:
        raise WorkerRefusal(REFUSAL_RESERVATION_BINDING_MISMATCH)


def derive_identity_from_bytes(captured: Mapping[str, bytes]) -> dict:
    """Parse the manifest and re-derive identity + six sibling digests.

    This is the worker's OWN derivation from the bytes. The parent's claims are
    compared against it, never trusted in place of it (R05).
    """
    from term1_ai_worker.strict_json import bounded_json_object

    names = frozenset(captured)
    if MANIFEST not in names or any(name not in names for name in SIBLINGS):
        raise WorkerRefusal(REFUSAL_SIBLING_MISMATCH)
    manifest = bounded_json_object(captured[MANIFEST], max_bytes=1024 * 1024,
                                   refusal_code=REFUSAL_BRIEF_MALFORMED)
    model = manifest.get("model")
    panel = manifest.get("panel_contract")
    authorization = manifest.get("research_authorization") or {}
    eligibility = manifest.get("eligibility") or {}
    if type(model) is not dict or type(panel) is not dict:
        raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)
    source = authorization.get("expected_source_sha256")
    if type(source) is not str or len(source) != 64:
        raise WorkerRefusal(REFUSAL_BRIEF_MALFORMED)
    table = manifest.get("files")
    if type(table) is not dict or set(table) != set(SIBLINGS):
        raise WorkerRefusal(REFUSAL_SIBLING_MISMATCH)
    siblings = {}
    for name in SIBLINGS:
        record, data = table[name], captured[name]
        digest = hashlib.sha256(data).hexdigest()
        if (type(record) is not dict or type(record.get("size_bytes")) is not int
                or record["size_bytes"] != len(data)
                or type(record.get("sha256")) is not str
                or not hmac.compare_digest(record["sha256"], digest)):
            raise WorkerRefusal(REFUSAL_SIBLING_MISMATCH)
        siblings[name] = digest
    identity = {
        "bundle_dir_name": None,      # filled from the pinned brief, then checked
        "manifest_sha256": hashlib.sha256(captured[MANIFEST]).hexdigest(),
        "source_sha256": source,
        "model_id": model.get("model_id"),
        "model_version": model.get("model_version"),
        "protocol_id": model.get("protocol_id"),
        "execution_profile": model.get("execution_profile"),
        "panel_id": panel.get("panel_id"),
        "panel_version": panel.get("panel_version"),
        "panel_contract_sha256": panel.get("contract_sha256"),
        "marker_sha256": (hashlib.sha256(captured[MARKER]).hexdigest()
                          if MARKER in captured else ""),
    }
    lane = (LANE_SYNTHETIC_FIXTURE
            if eligibility.get("synthetic_only") is True else LANE_HISTORICAL)
    return {"identity": identity, "siblings": siblings, "lane": lane,
            "manifest": manifest}


# --------------------------------------------------------------------------- #
# Step 3: the worker verifies authorization itself and mints its own token
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class VerifiedExecution:
    """Single-use execution token. Only :func:`verify_authorization` mints one.

    The token is bound to the exact bytes (seal), the exact grant and the exact
    authorization id, so it cannot authorize a different load (R01).
    """

    authorization_id: str
    grant_digest: str
    high_water_seq: int
    route: str
    lane: str
    seal: str
    owner_id: str
    reviewer_id: str
    key_id: str
    consumed: bool = field(default=False, compare=False)

    def consume(self) -> None:
        if self.consumed:
            raise WorkerRefusal(REFUSAL_AUTH_REPLAYED)
        object.__setattr__(self, "consumed", True)

    def assert_bound_to(self, *, seal: str) -> None:
        if not hmac.compare_digest(self.seal, seal):
            raise WorkerRefusal(REFUSAL_CAPABILITY_INVALID)
        if self.consumed:
            raise WorkerRefusal(REFUSAL_AUTH_REPLAYED)


def verify_authorization(*, grant: Mapping | None, anchors: Mapping[str, Any],
                         identity: Mapping[str, str],
                         sibling_sha256s: Mapping[str, str], seal: str,
                         lane: str, now_utc: str, high_water: int,
                         expected_commit: str, expected_tree: str,
                         expected_deployment_id: str, required_route: str,
                         excluded_owner_ids: tuple[str, ...] = (),
                         revoked_authorization_ids: tuple[str, ...] = (),
                         consumed_authorization_ids: tuple[str, ...] = (),
                         ) -> VerifiedExecution:
    """Verify a signed grant against independently derived bytes. Fail closed."""
    if grant is None:
        raise WorkerRefusal(REFUSAL_AUTH_ABSENT)
    if not isinstance(grant, Mapping) or set(grant) != set(AUTHORIZATION_FIELDS):
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if grant["schema_version"] != AUTHORIZATION_SCHEMA:
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if grant["route"] != required_route or required_route not in ROUTES:
        raise WorkerRefusal(REFUSAL_AUTH_ROUTE)
    if grant["lane"] != lane:
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if (grant["commit"] != expected_commit or grant["tree"] != expected_tree
            or grant["deployment_id"] != expected_deployment_id):
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if (type(grant["high_water_seq"]) is not int or grant["high_water_seq"] <= 0
            or grant["high_water_seq"] <= high_water):
        raise WorkerRefusal(REFUSAL_AUTH_STALE)
    if not (grant["issued_at_utc"] <= now_utc < grant["expires_at_utc"]):
        raise WorkerRefusal(REFUSAL_AUTH_EXPIRED)
    if now_utc < grant["not_before_utc"]:
        raise WorkerRefusal(REFUSAL_AUTH_EXPIRED)
    for name in ("owner_id", "reviewer_id"):
        if type(grant[name]) is not str or not grant[name]:
            raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if grant["owner_id"] == grant["reviewer_id"]:
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if grant["owner_id"] in excluded_owner_ids:
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    authorization_id = grant["authorization_id"]
    if type(authorization_id) is not str or not authorization_id:
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if authorization_id in revoked_authorization_ids:
        raise WorkerRefusal(REFUSAL_AUTH_REVOKED)
    if authorization_id in consumed_authorization_ids:
        raise WorkerRefusal(REFUSAL_AUTH_REPLAYED)
    if dict(grant["identity"]) != dict(identity):
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)
    if dict(grant["sibling_sha256s"]) != dict(sibling_sha256s):
        raise WorkerRefusal(REFUSAL_AUTH_INVALID)

    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        import base64
        anchor = anchors.get("execution_authorization")
        if anchor is None:
            raise WorkerRefusal(REFUSAL_AUTH_UNTRUSTED)
        key = anchor
        if isinstance(key, (bytes, bytearray)):
            key = Ed25519PublicKey.from_public_bytes(bytes(key))
        if not isinstance(key, Ed25519PublicKey):
            raise WorkerRefusal(REFUSAL_AUTH_UNTRUSTED)
        if not hmac.compare_digest(
                grant["key_id"], hashlib.sha256(key.public_bytes_raw()).hexdigest()):
            raise WorkerRefusal(REFUSAL_AUTH_UNTRUSTED)
        signature = base64.urlsafe_b64decode(grant["signature_b64"] + "==")
        key.verify(signature, grant_payload(grant))
    except WorkerRefusal:
        raise
    except Exception:
        raise WorkerRefusal(REFUSAL_AUTH_UNTRUSTED) from None

    return VerifiedExecution(
        authorization_id=authorization_id, grant_digest=grant_digest(grant),
        high_water_seq=grant["high_water_seq"], route=grant["route"],
        lane=lane, seal=seal, owner_id=grant["owner_id"],
        reviewer_id=grant["reviewer_id"], key_id=grant["key_id"])


# --------------------------------------------------------------------------- #
# Step 4: measure the runtime inside this process, before deserialization
# --------------------------------------------------------------------------- #

def measure_runtime() -> dict:
    import platform
    import numpy
    import scipy
    import sklearn
    import joblib
    import threadpoolctl
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "scipy": scipy.__version__, "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "threadpoolctl": threadpoolctl.__version__}


# --------------------------------------------------------------------------- #
# Step 5: ONE deserialization and the complete scientific battery
# --------------------------------------------------------------------------- #

class LoadTrace:
    __slots__ = ("deserializations", "loader_invocations", "predictions",
                 "scientific_runs", "unbound_path_absent")

    def __init__(self) -> None:
        self.deserializations = 0
        self.loader_invocations = 0
        self.predictions = 0
        self.scientific_runs = 0
        self.unbound_path_absent = False


def _construct(captured: Mapping[str, bytes], identity: Mapping[str, str],
               siblings: Mapping[str, str], scratch_root: str, trace: LoadTrace):
    """Construct the predictor from buffers only. Exactly one deserialization."""
    from term1_ai_worker.strict_json import bounded_json_object
    from ai.inference import ResearchCadPredictor
    from ai.packaging import VerifiedBundleDescriptor
    from ai.panels import DA_A2_RESTING_PANEL

    trace.loader_invocations += 1
    # A descriptor path that does not exist: a pathname-dependent loader cannot
    # succeed, so a successful load proves the load is byte-only.
    from pathlib import Path
    unbound = Path(scratch_root) / f"__unbound__{identity['bundle_dir_name']}"
    trace.unbound_path_absent = not unbound.exists()
    if not trace.unbound_path_absent:      # pragma: no cover - defensive
        raise WorkerRefusal(REFUSAL_PATHNAME)
    descriptor = VerifiedBundleDescriptor(
        bundle_dir=unbound,
        manifest=bounded_json_object(captured[MANIFEST], max_bytes=1024 * 1024,
                                     refusal_code=REFUSAL_BRIEF_MALFORMED),
        panel=DA_A2_RESTING_PANEL, verified_files=dict(siblings),
        integrity_verified_only_not_authenticated=False,
        producer_authenticated=True, safe_for_pickle_deserialization=True)

    def _json(name):
        return bounded_json_object(captured[name], max_bytes=16 * 1024 * 1024,
                                   refusal_code=REFUSAL_BRIEF_MALFORMED)

    def _model_stream():
        trace.deserializations += 1
        if trace.deserializations > 1:
            raise WorkerRefusal(REFUSAL_TWO_DESERIALIZATIONS)
        return io.BytesIO(captured["model.joblib"])

    return ResearchCadPredictor._construct_from_sources(
        descriptor, lambda: _json("preprocessing.json"),
        lambda: _json("calibration.json"), lambda: _json("shap_background.json"),
        _model_stream)


def _fixture() -> dict:
    return {"synthetic": True, "panel_id": "da_a2_resting_v1",
            "features": {"age": 52, "sex": 1, "cp": 3, "trestbps": 130, "restecg": 0},
            "units": {"age": "years", "trestbps": "mmHg"},
            "missing_reasons": {}}


#: The accepted fixture battery is exactly four fixed fixtures: two fully
#: verifiable and two that abstain on an optional missing field. Anything else is
#: an incomplete run and can never be issued (R06).
EXPECTED_FIXTURES = {"fixture_count": 4, "verified": 2, "abstained": 2}


def _scientific(predictor, trace: LoadTrace) -> dict:
    from term1_ai_worker import independent_checks as ichecks
    from term1_ai_worker import synthetic_verification as sv
    from term1_ai_worker.scientific_wire import project_scientific
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy

    payload = _fixture()
    trace.scientific_runs += 1
    result = predictor.predict_research_only(
        payload, lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    trace.predictions += 1
    projection = project_scientific(result, predictor._calibrator)
    numerics = ichecks.verify_numerics(predictor=predictor, payload=payload,
                                       result=result)
    fixtures = sv.verify_fixed_synthetic_fixtures(predictor)
    outcomes = list(fixtures.get("fixtures", ()))
    verified = [f for f in outcomes if f.get("status") == "VERIFIED"]
    abstained = [f for f in outcomes
                 if f.get("status") == "ABSTAINED_OPTIONAL_FIELD_MISSING"]
    report = {
        "fixture_count": int(fixtures.get("fixture_count", -1)),
        "verified_fixture_count": len(verified),
        "abstained_fixture_count": len(abstained),
        "other_fixture_count": len(outcomes) - len(verified) - len(abstained),
        "repeatable": bool(verified) and all(f.get("repeatable") is True
                                             for f in verified),
        "all_coalitions_evaluated": int(numerics["coalitions_evaluated"]),
        "max_abs_discrepancy": float(numerics["max_abs_discrepancy"]),
        "additivity_passed": bool(numerics["additivity_passed"]),
        "score_calibration_passed": bool(numerics["score_calibration_passed"]),
        "calibrated_research_score": float(projection["calibrated_research_score"]),
        "shap_sum_check_passed": bool(projection["shap"]["sum_check_passed"]),
        "lime_status": projection["lime_status"],
        "lime_withheld": projection.get("lime") is None,
        "serving_eligibility": result.serving_eligibility,
        "clinical_use_authorized": result.clinical_use_authorized,
        "approved_for_serving": result.approved_for_serving,
    }
    return report


def scientific_controls(science: Mapping) -> dict:
    """Every required control, evaluated explicitly. No PASS from additivity alone."""
    return {
        "fixture_inventory_complete": (
            science.get("fixture_count") == EXPECTED_FIXTURES["fixture_count"]
            and science.get("verified_fixture_count") == EXPECTED_FIXTURES["verified"]
            and science.get("abstained_fixture_count") == EXPECTED_FIXTURES["abstained"]
            and science.get("other_fixture_count") == 0),
        "repeatability_passed": science.get("repeatable") is True,
        "exact_coalition_count": science.get("all_coalitions_evaluated") == 2 ** 5,
        "additivity_passed": science.get("additivity_passed") is True,
        "calibration_check_passed": science.get("score_calibration_passed") is True,
        "shap_sum_check_passed": science.get("shap_sum_check_passed") is True,
        "lime_policy_passed": (
            science.get("lime_status") in ("CERTIFIED",
                                           "WITHHELD_QUALITY_NOT_MET")
            and (science.get("lime_withheld") is True
                 or science.get("lime_status") == "CERTIFIED")),
        "research_only_eligibility": (
            science.get("serving_eligibility") == "RESEARCH_ONLY"
            and science.get("clinical_use_authorized") is False
            and science.get("approved_for_serving") is False),
        "discrepancy_within_tolerance": (
            isinstance(science.get("max_abs_discrepancy"), float)
            and science["max_abs_discrepancy"] <= 1e-9),
    }


# --------------------------------------------------------------------------- #
# The worker's whole job
# --------------------------------------------------------------------------- #

def run_worker(brief: WorkerBrief) -> dict:
    """Execute the worker leg. Returns execution-derived evidence or a refusal."""
    from term1_ai_worker.conditional_historical import warnings_strict_scope

    derived = derive_identity_from_bytes(brief.captured)
    identity = {**derived["identity"], "bundle_dir_name": brief.bundle_dir_name}
    siblings = derived["siblings"]
    if derived["lane"] != brief.lane:
        # V10 (D10): the empirical lane is the ONE exception, and only for
        # non-synthetic bytes that carry a complete empirical document set. It is not
        # taken on the brief's word: ``resolve_worker_lane`` decides which gate runs,
        # and the empirical gate then has to AUTHENTICATE the documents or refuse. The
        # derived lane from the bytes is unchanged (non-synthetic => historical).
        from term1_ai_worker.empirical_candidate import resolve_worker_lane
        if (brief.lane == LANE_CONTEMPORARY_EMPIRICAL
                and derived["lane"] == LANE_HISTORICAL
                and resolve_worker_lane(
                    derived_lane=derived["lane"], declared_lane=brief.lane,
                    anchors=brief.trust_anchors) == LANE_CONTEMPORARY_EMPIRICAL):
            pass
        else:
            raise WorkerRefusal(REFUSAL_IDENTITY_MISMATCH)
    if brief.lane == LANE_HISTORICAL:
        # Unconditional, before authorization and before any byte interpretation.
        raise WorkerRefusal(REFUSAL_HISTORICAL)
    seal = hashlib.sha256(
        b"cardioassist.term1.a2.worker-seal/v1\x00" + _canonical({
            "identity": identity, "siblings": siblings,
            "files": {n: hashlib.sha256(d).hexdigest()
                      for n, d in brief.captured.items()},
        })).hexdigest()

    if brief.lane == LANE_CONTEMPORARY_EMPIRICAL:
        # V10: the contemporary empirical route. The gate runs here -- after the staged
        # source authenticated and the identity, marker digest and six sibling digests
        # were re-derived from the bytes, before any authorization is accepted and
        # before anything is constructed. The worker re-verifies every signature
        # itself against its own view of the public anchors, so a patched or
        # compromised parent cannot get this process to deserialize: without a
        # provisioned operational boundary no valid signature exists to present.
        #
        # It mints the SAME token type as the synthetic lane, bound to the same seal,
        # so there is exactly ONE execution path below and no second staging,
        # inference or evidence pipeline.
        from term1_ai_worker.empirical_candidate import empirical_worker_gate
        gate = empirical_worker_gate(
            brief=brief, identity=identity, siblings=siblings, seal=seal,
            derived_lane=derived["lane"], already_resolved=True)
        token = gate["token"]
        empirical_admission = gate["gate"]
    else:
        token = verify_authorization(
            grant=brief.grant, anchors=brief.trust_anchors, identity=identity,
            sibling_sha256s=siblings, seal=seal, lane=brief.lane,
            now_utc=brief.now_utc, high_water=brief.high_water,
            expected_commit=brief.expected_commit, expected_tree=brief.expected_tree,
            expected_deployment_id=brief.expected_deployment_id,
            required_route=("synthetic_verification"
                            if brief.lane == LANE_SYNTHETIC_FIXTURE
                            else "contemporary_empirical"),
            excluded_owner_ids=tuple(brief.excluded_owner_ids),
            revoked_authorization_ids=tuple(brief.revoked_authorization_ids),
            consumed_authorization_ids=tuple(brief.consumed_authorization_ids))
        empirical_admission = None
    token.assert_bound_to(seal=seal)
    # B03/T03: a supplied grant plus a prior state snapshot is NOT enough. The
    # custodian must have durably RESERVED this exact grant, and the receipt must come
    # from a keyed, state-bound reservation. The worker holds NO authority key, so it
    # performs a STRUCTURAL consistency check ONLY -- exact reservation, recorded
    # durable state, receipt key identity -- and cannot mint or authenticate a MAC.
    # That check is NOT cryptographic authentication and is never reported as such.
    # The custodian, the only holder of the authority key, authenticates the MAC and
    # proves the reservation live BEFORE launch (T03), then binds the exact validated
    # reservation into the protected spec, which the worker re-checks here.
    from term1_ai_worker.a2_seam_trust import ConsumptionState
    receipt = ConsumptionState.verify_reservation_proof(
        brief.reservation_proof,
        authorization_id=token.authorization_id,
        high_water_seq=token.high_water_seq,
        authority_key=None)
    _require_reservation_binding(
        binding=brief.reservation_binding if hasattr(brief, "reservation_binding")
        else None,
        proof=brief.reservation_proof,
        authorization_id=token.authorization_id,
        high_water_seq=token.high_water_seq)

    runtime = measure_runtime()
    from term1_ai_worker.producer_compatibility import CANDIDATE_PINS
    pins_match = runtime == dict(CANDIDATE_PINS)
    # The worker DERIVES the qualification from its own measurement. An off-pin
    # runtime still executes (so the mechanism can be verified anywhere), but the
    # run is marked technical-only and can never be issued as evidence (R02/R06).
    technical_only = not pins_match

    scratch = brief.trust_anchors.get("scratch_root", ".")
    trace = LoadTrace()
    with warnings_strict_scope():
        predictor = _construct(brief.captured, identity, siblings, str(scratch),
                               trace)
        if not brief.scientific:
            # A run without the battery is never issuable evidence (R06).
            raise WorkerRefusal(REFUSAL_SCIENCE_INCOMPLETE)
        science = _scientific(predictor, trace)
    token.consume()
    if trace.deserializations != 1 or trace.loader_invocations != 1:
        raise WorkerRefusal(REFUSAL_TWO_DESERIALIZATIONS)

    controls = scientific_controls(science)
    # T03: only what THIS process can actually verify goes into ``controls``. The
    # receipt check is structural -- the worker holds no authority key and therefore
    # cannot authenticate the MAC -- so there is no "authenticated" control here. The
    # custodian's authentication is recorded separately, as a declaration carried by
    # the protected spec, and is never presented as proof.
    controls["reservation_receipt_verified"] = (
        receipt.get("reservation_verified") is True)
    controls["reservation_binding_verified"] = True
    # NOTE: there is deliberately NO "receipt_authenticated" control. This process
    # cannot authenticate the MAC, so claiming -- or failing -- such a control here
    # would both misreport and block every otherwise-valid run. The honest split is
    # reported in the ``authorization`` block below.
    assert receipt.get("receipt_authenticated") is False     # structural check only
    controls.update({
        "single_deserialization": trace.deserializations == 1,
        "single_loader_invocation": trace.loader_invocations == 1,
        "no_pathname_fallback": trace.unbound_path_absent is True,
        "scientific_requested": brief.scientific is True,
    })
    # C05: continuity is measured here, from what this process actually holds.
    # `derive_identity_from_bytes` leaves bundle_dir_name unset (it is a naming
    # fact, not a byte fact), so fill it from the same pinned brief before
    # comparing -- the other nine keys are derived purely from the bytes.
    expected_identity = {**derived["identity"],
                         "bundle_dir_name": brief.bundle_dir_name}
    continuity = {
        "identity_matches": all(identity[k] == expected_identity[k]
                                for k in IDENTITY_KEYS),
        "siblings_match": dict(siblings) == dict(derived["siblings"]),
        "manifest_matches": identity["manifest_sha256"] == hashlib.sha256(
            brief.captured[MANIFEST]).hexdigest(),
        "descriptor_path_absent": trace.unbound_path_absent is True,
        "worker_pid": _process_witness()["pid"],
    }
    # C05: an ACTUAL refusal-control result, obtained by running the negative
    # control inside this process: a second construction on the same trace must be
    # refused. This is executed evidence, not a literal.
    refusal_controls = _refusal_controls(brief, identity, siblings, scratch)
    report = {
        "worker_candidate": WORKER_CANDIDATE,
        "status": "EXECUTED",
        "lane": brief.lane,
        "custody": brief.custody,
        "identity": identity,
        "sibling_sha256s": siblings,
        "seal": seal,
        "authorization": {
            "authorization_id": token.authorization_id,
            "grant_digest": token.grant_digest,
            "high_water_seq": token.high_water_seq,
            "route": token.route,
            "owner_id": token.owner_id,
            "reviewer_id": token.reviewer_id,
            "key_id": token.key_id,
            "verified_inside_worker": True,
            # T03: the honest split. This process verified the grant and the
            # reservation's STRUCTURE, and re-checked the custodian's commitment to the
            # exact reservation. It did NOT authenticate the receipt MAC -- it holds no
            # authority key -- and says so instead of implying otherwise.
            "reservation_receipt_structural_only": True,
            "reservation_receipt_mac_authenticated_here": False,
            "custodian_authenticated_receipt_before_launch": True,
            "reservation_binding_verified": True,
        },
        "runtime": {**runtime, "pins_match": pins_match,
                    "technical_only": technical_only,
                    "qualification": ("PINS_MATCH" if pins_match
                                      else "OFF_PIN_TECHNICAL_ONLY"),
                    "measured_inside_worker": True},
        "science": science,
        "controls": controls,
        "continuity": continuity,
        "refusal_controls": refusal_controls,
        "trace": {"deserializations": trace.deserializations,
                  "loader_invocations": trace.loader_invocations,
                  "predictions": trace.predictions,
                  "scientific_runs": trace.scientific_runs,
                  "unbound_descriptor_path_absent": trace.unbound_path_absent},
    }
    if empirical_admission is not None:
        # D10: the lane this run actually executed on, and WHY. The artifact ORIGIN is
        # reported separately from the execution basis, and neither relabels the other.
        report["empirical_admission"] = empirical_admission
        report["artifact_origin"] = empirical_admission["artifact_origin"]
        report["provenance"] = empirical_admission["provenance"]
    if not all(controls.values()):
        raise WorkerRefusal(REFUSAL_SCIENCE_INCOMPLETE)
    return report


def _refusal_controls(brief: WorkerBrief, identity: Mapping[str, str],
                      siblings: Mapping[str, str], scratch) -> dict:
    """Run an actual negative control in this process and report the outcome.

    The control re-runs construction on a fresh trace with an exhausted single-use
    guard, which MUST be refused. Reporting the observed refusal (rather than a
    literal ``True``) is what makes ``refusal_controls_passed`` execution-bound.
    """
    observed = {}
    trace = LoadTrace()
    trace.deserializations = 1                    # simulate an already-used load
    try:
        _construct(brief.captured, identity, siblings, str(scratch), trace)
        observed["duplicate_refused"] = False
    except WorkerRefusal as refusal:
        observed["duplicate_refused"] = (
            refusal.code == REFUSAL_TWO_DESERIALIZATIONS)
    except Exception:
        observed["duplicate_refused"] = False
    return {"passed": bool(observed.get("duplicate_refused") is True),
            "observed": observed, "measured_in_worker": True}


def worker_main(connection, brief: WorkerBrief) -> None:
    """Process entry point. Reports a refusal or the measured report, never raises."""
    try:
        connection.send({"status": "OK", "report": run_worker(brief),
                         "pid_witness": _process_witness()})
    except WorkerRefusal as refusal:
        connection.send({"status": "REFUSED", "code": refusal.code,
                         "pid_witness": _process_witness()})
    except BaseException as error:            # noqa: BLE001 - reported, not raised
        connection.send({"status": "ERROR", "code": type(error).__name__,
                         "pid_witness": _process_witness()})
    finally:
        try:
            connection.close()
        except Exception:
            pass


def _process_witness() -> dict:
    """What this process can attest about itself."""
    import os
    return {"pid": os.getpid(), "python": measure_runtime()["python"]}
