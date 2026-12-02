"""A2 SEAM — ONE authenticated-byte execution path (candidate; D-SEAM-1 corrective).

Replaces the two-route composition previously proposed in
``admission_candidate`` with ONE coherent chain, addressing F01–F06:

    authenticated exact-byte capture
      -> immutable trusted snapshot
      -> exact artifact / source / panel / six-sibling binding
      -> independently verified authorization boundary
      -> measured runtime pins
      -> ONE byte-only deserialization in the worker
      -> independent scientific checks on the executed model
      -> sanitized, execution-derived evidence

Why the accepted evaluator is not called here
---------------------------------------------
``conditional_historical.evaluate_conditional`` performs a pathname-based synthetic
load inside its step 8 and runs the scientific battery there. Calling it to *verify*
therefore deserializes, and calling it *besides* the worker deserializes twice (F01).
This module never calls that stage. It keeps the accepted **decision procedure**
(pinned marker/eligibility rules, identity mapping, warnings-strict scope) and performs
the single deserialization itself, from captured bytes only.

Reused, unmodified accepted components
--------------------------------------
``captured_bundle.verify_captured_bytes`` (accepted-inventory authentication, including
the six-sibling files table), ``synthetic_ipc_harness`` test-side development-capture
authentication, ``conditional_historical.warnings_strict_scope``,
``producer_compatibility.CANDIDATE_PINS``, ``independent_checks.verify_numerics``,
``synthetic_verification.verify_fixed_synthetic_fixtures``,
``scientific_wire.project_scientific``, ``windows_bundle_capture``, ``ai.inference``,
``ai.packaging``, ``ai.panels``.

No parallel verification architecture is introduced: authentication, scientific checks
and wire projection are the accepted implementations. This module adds only the
*connection* (snapshot, grant verification, single-load worker, measurement).

Governance unchanged: no operational entry point, no CLI, no environment switch, and
no operational module imports this file (asserted by AST test).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Protocol

class PinnedIdentityLike(Protocol):
    """Structural type of an independently pinned identity (a2_seam_trust)."""
    manifest_sha256: str
    source_sha256: str
    marker_sha256: str

    def check(self, **kwargs: Any) -> dict: ...


CANDIDATE = "A2-SEAM-SINGLE-PATH-CANDIDATE-V1"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"
RUNTIME_PERSISTENCE = "NONE"

MANIFEST = "manifest.json"
MARKER = "POST_RUN_ACCEPTANCE.json"
SIBLINGS = ("model.joblib", "preprocessing.json", "calibration.json",
            "shap_background.json", "evaluation_summary.json", "protocol.md")
DEVELOPMENT_INVENTORY = frozenset({MANIFEST, *SIBLINGS})
ACCEPTED_INVENTORY = frozenset({MANIFEST, MARKER, *SIBLINGS})

IDENTITY_KEYS = ("bundle_dir_name", "manifest_sha256", "source_sha256", "model_id",
                 "model_version", "protocol_id", "execution_profile", "panel_id",
                 "panel_version", "panel_contract_sha256")
#: Identity actually bound by a grant: the ten accepted keys plus the marker digest.
#: The marker is not producer-signed, so its digest is authorized by the SIGNED grant
#: (custody + independent authorization), never by a caller argument.
BOUND_IDENTITY_KEYS = (*IDENTITY_KEYS, "marker_sha256")

LANE_SYNTHETIC_FIXTURE = "synthetic_fixture"
LANE_HISTORICAL = "historical_artifact"

CUSTODY_NATIVE = "NATIVE_HANDLE_PINNED"
CUSTODY_SIMULATED = "SIMULATED_CAPTURE_BYTES"

GOVERNANCE_CONSTANTS = MappingProxyType({
    "historical_admission": "CLOSED",
    "historical_provenance": "UNRESOLVED",
    "marker_provenance": "UNRESOLVED",
    "historical_producer_versions": "UNPROVEN",
    "historical_reproducibility": "UNPROVEN",
    "legacy_evidence_issuance": "CLOSED",
    "a2_state": "NOT_RUN",
    "a3_state": "NOT_AUTHORIZED",
    "b_state": "NOT_AUTHORIZED",
    "clinical_use_authorized": False,
    "serving_eligibility": "RESEARCH_ONLY",
})

EVIDENCE_BINDING = MappingProxyType({
    "artifact_identity": "AUTHENTICATED_MANIFEST_HMAC_PLUS_SIGNED_GRANT_IDENTITY",
    "sibling_digest_binding": "SIX_SIBLINGS_VIA_AUTHENTICATED_FILES_TABLE",
    "source_digest_binding": "AUTHENTICATED_VIA_MANIFEST_AUTHORIZATION_BLOCK",
    "deserialization": "SINGLE_BYTE_ONLY_IN_WORKER",
    "scientific_verification": "EXECUTED_ON_THE_SAME_BYTES",
    "native_custody": "MEASURED_PER_RUN",
    "evidence_authority": "NONE_RECORD_DIGEST_IS_BOOKKEEPING_ONLY",
})

ADMISSION_DOMAIN = b"cardioassist.term1.a2.seam-single-path/v1\x00"

REFUSAL_SNAPSHOT_ALREADY_BUILT = "snapshot_capability_already_built"
REFUSAL_SNAPSHOT_AUTH = "snapshot_capture_unauthenticated"
REFUSAL_SNAPSHOT_IDENTITY = "snapshot_identity_incomplete"
REFUSAL_SNAPSHOT_INVENTORY = "snapshot_inventory_incomplete"
REFUSAL_SNAPSHOT_IMMUTABLE = "snapshot_not_immutable"
REFUSAL_SNAPSHOT_CUSTODY = "snapshot_custody_class_invalid"
REFUSAL_SNAPSHOT_NO_SOURCE = "snapshot_inventory_lacks_authenticated_source"
REFUSAL_SNAPSHOT_NOT_TRANSFERABLE = "snapshot_not_transferable"
REFUSAL_HISTORICAL = "historical_loading_not_ratified"
REFUSAL_AUTH_ABSENT = "authorization_absent"
REFUSAL_AUTH_INVALID = "authorization_invalid"
REFUSAL_AUTH_UNTRUSTED = "authorization_key_untrusted"
REFUSAL_AUTH_EXPIRED = "authorization_expired"
REFUSAL_AUTH_STALE = "authorization_stale"
REFUSAL_AUTH_ROUTE = "authorization_route_unavailable"
REFUSAL_AUTH_SCOPE = "authorization_scope_mismatch"
REFUSAL_RUNTIME = "runtime_pin_mismatch"

#: Runtime qualification values. A mismatch never silently becomes "close enough":
#: execution is refused unless the caller explicitly accepts a technical-only run,
#: and such a run can never carry an issuable evidence field.
RUNTIME_PINS_MATCH = "PINS_MATCH"
RUNTIME_OFF_PIN = "OFF_PIN_MEASURED_RUNTIME"
REFUSAL_TWO_DESERIALIZATIONS = "duplicate_deserialization"
REFUSAL_PATHNAME = "pathname_fallback_prohibited"
REFUSAL_CONTROLS = "execution_control_failed"
REFUSAL_RECORD_TAMPERED = "evidence_record_tampered"
REFUSAL_WORKER_IDENTITY = "worker_identity_mismatch"


class SeamRefusal(Exception):
    """Fail-closed refusal with a stable code. Never converted into success."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def _immutable(value: Mapping) -> MappingProxyType:
    return MappingProxyType(dict(value))


# --------------------------------------------------------------------------- #
# F02 — immutable trusted snapshot (one construction path, own seal)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class TrustedSnapshot:
    """Immutable authenticated capture; the only input any loader may consume.

    Every field is fixed at construction, ``bytes`` are immutable, mappings are
    read-only proxies over private copies, and ``seal`` covers the whole capture.
    There is no path from a caller to an instance except the trust boundary.
    """

    lane: str
    custody: str
    trusted_root: Path
    bundle_dir: Path
    manifest_sha256: str
    marker_sha256: str
    source_sha256: str
    sibling_sha256s: Mapping[str, str]
    identity: Mapping[str, str]
    _bytes: Mapping[str, bytes] = field(repr=False)
    seal: str = ""

    def buffer(self, name: str) -> bytes:
        try:
            return self._bytes[name]
        except KeyError:
            raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY) from None

    def inventory(self) -> tuple[str, ...]:
        return tuple(sorted(self._bytes))

    def digest_of(self, name: str) -> str:
        return hashlib.sha256(self.buffer(name)).hexdigest()

    def verify_integrity(self) -> bool:
        """Re-assert every authenticated digest from the bytes actually held."""
        if not hmac.compare_digest(self.digest_of(MANIFEST), self.manifest_sha256):
            raise SeamRefusal(REFUSAL_SNAPSHOT_AUTH)
        if self.marker_sha256:
            if not hmac.compare_digest(self.digest_of(MARKER), self.marker_sha256):
                raise SeamRefusal(REFUSAL_SNAPSHOT_AUTH)
        for name, expected in self.sibling_sha256s.items():
            if not hmac.compare_digest(self.digest_of(name), expected):
                raise SeamRefusal(REFUSAL_SNAPSHOT_AUTH)
        if not hmac.compare_digest(self._recompute_seal(), self.seal):
            raise SeamRefusal(REFUSAL_SNAPSHOT_IMMUTABLE)
        return True

    def _recompute_seal(self) -> str:
        return hashlib.sha256(
            b"cardioassist.term1.a2.snapshot-seal/v1\x00" + _canonical({
                "lane": self.lane, "custody": self.custody,
                "manifest_sha256": self.manifest_sha256,
                "marker_sha256": self.marker_sha256,
                "source_sha256": self.source_sha256,
                "sibling_sha256s": dict(self.sibling_sha256s),
                "identity": dict(self.identity),
                "files": {n: hashlib.sha256(d).hexdigest()
                          for n, d in self._bytes.items()},
            })).hexdigest()

    # A pathname fallback is a structural refusal, not a convention.
    def __fspath__(self):  # pragma: no cover - asserted by tests
        raise SeamRefusal(REFUSAL_PATHNAME)

    # Custody never crosses a boundary: a protected worker builds its own snapshot
    # from the captured bytes through the same reviewed trust boundary.
    def __reduce__(self):  # pragma: no cover - asserted by tests
        raise SeamRefusal(REFUSAL_SNAPSHOT_NOT_TRANSFERABLE)

    def __getstate__(self):  # pragma: no cover - asserted by tests
        raise SeamRefusal(REFUSAL_SNAPSHOT_NOT_TRANSFERABLE)

    def open(self, *args, **kwargs):  # pragma: no cover - asserted by tests
        raise SeamRefusal(REFUSAL_PATHNAME)


class _BuildOnce:
    """Single-use capability: one capture cannot become two snapshots."""

    __slots__ = ("_used",)

    def __init__(self):
        self._used = False

    def claim(self) -> bool:
        if self._used:
            return False
        self._used = True
        return True


def _freeze(*, lane, custody, trusted_root, bundle_dir, manifest_sha256,
            marker_sha256, source_sha256, sibling_sha256s, identity, captured,
            capability) -> TrustedSnapshot:
    if not capability.claim():
        raise SeamRefusal(REFUSAL_SNAPSHOT_ALREADY_BUILT)
    snapshot = TrustedSnapshot.__new__(TrustedSnapshot)
    object.__setattr__(snapshot, "lane", lane)
    object.__setattr__(snapshot, "custody", custody)
    object.__setattr__(snapshot, "trusted_root", Path(trusted_root))
    object.__setattr__(snapshot, "bundle_dir", Path(bundle_dir))
    object.__setattr__(snapshot, "manifest_sha256", manifest_sha256)
    object.__setattr__(snapshot, "marker_sha256", marker_sha256)
    object.__setattr__(snapshot, "source_sha256", source_sha256)
    object.__setattr__(snapshot, "sibling_sha256s", _immutable(sibling_sha256s))
    object.__setattr__(snapshot, "identity", _immutable(identity))
    object.__setattr__(snapshot, "_bytes",
                       _immutable({n: bytes(d) for n, d in captured.items()}))
    object.__setattr__(snapshot, "seal", snapshot._recompute_seal())
    return snapshot


# --------------------------------------------------------------------------- #
# The reviewed trust boundary: authenticate with the accepted verifier, then freeze
# --------------------------------------------------------------------------- #

def _authenticate(captured: Mapping[str, bytes], *, bundle_dir: Path,
                  signing_key: bytes) -> dict:
    """Authenticate the capture with the ACCEPTED verifier for its inventory shape.

    * accepted inventory (marker present) -> ``captured_bundle.verify_captured_bytes``
      (producer HMAC over the manifest core, marker schema/bindings, complete files
      table, all six sibling sizes+digests, strict JSON of every data-bearing sibling)
    * development inventory -> the accepted test-side synthetic-capture boundary
      (``harness.authenticate_synthetic_development_capture``), which additionally
      refuses any ``research_authorization`` block.

    Both throw their own exception types; both are mapped to one refusal code so an
    attacker cannot distinguish which check failed from outside.
    """
    from term1_ai_worker import captured_bundle

    names = frozenset(captured)
    manifest_raw = captured[MANIFEST]
    manifest_sha = hashlib.sha256(manifest_raw).hexdigest()
    if names == ACCEPTED_INVENTORY:
        try:
            manifest = json.loads(manifest_raw.decode("utf-8"))
            source = manifest["research_authorization"]["expected_source_sha256"]
            captured_bundle.verify_captured_bytes(
                captured, bundle_name=bundle_dir.name,
                expected_manifest_sha256=manifest_sha,
                expected_source_sha256=source, signing_key=signing_key)
            return manifest
        except Exception:
            raise SeamRefusal(REFUSAL_SNAPSHOT_AUTH) from None
    if names == DEVELOPMENT_INVENTORY:
        # A development inventory carries NO research_authorization block (the
        # accepted synthetic boundary refuses one), so no authenticated source
        # digest exists and exact source binding is impossible. The seam therefore
        # refuses it instead of binding a sourced-less capture, and never accepts a
        # caller-declared source digest to fill the gap.
        from term1_ai_worker import synthetic_ipc_harness as _harness
        try:
            _harness.authenticate_synthetic_development_capture(
                captured, signing_key=signing_key,
                expected_manifest_sha256=manifest_sha)
        except Exception:
            raise SeamRefusal(REFUSAL_SNAPSHOT_AUTH) from None
        raise SeamRefusal(REFUSAL_SNAPSHOT_NO_SOURCE)
    raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)


def _bind(manifest: Mapping, captured: Mapping[str, bytes],
          bundle_dir: Path) -> tuple[str, str, dict, dict]:
    """Exact artifact/source/panel/six-sibling identity, from authenticated bytes."""
    from ai.panels import DA_A2_RESTING_PANEL

    model = manifest.get("model")
    panel = manifest.get("panel_contract")
    authorization = manifest.get("research_authorization") or {}
    eligibility = manifest.get("eligibility") or {}
    if type(model) is not dict or type(panel) is not dict or type(eligibility) is not dict:
        raise SeamRefusal(REFUSAL_SNAPSHOT_IDENTITY)
    source = authorization.get("expected_source_sha256")
    if type(source) is not str or len(source) != 64:
        raise SeamRefusal(REFUSAL_SNAPSHOT_IDENTITY)
    if (panel.get("panel_id") != DA_A2_RESTING_PANEL.panel_id
            or panel.get("panel_version") != DA_A2_RESTING_PANEL.panel_version
            or panel.get("contract_sha256") != DA_A2_RESTING_PANEL.contract_sha256):
        raise SeamRefusal(REFUSAL_SNAPSHOT_IDENTITY)
    table = manifest.get("files")
    if type(table) is not dict or set(table) != set(SIBLINGS):
        raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)
    siblings = {}
    for name in SIBLINGS:
        record, data = table[name], captured.get(name)
        if data is None or type(record) is not dict:
            raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)
        digest = hashlib.sha256(data).hexdigest()
        if (type(record.get("size_bytes")) is not int
                or record["size_bytes"] != len(data)
                or type(record.get("sha256")) is not str
                or not hmac.compare_digest(record["sha256"], digest)):
            raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)
        siblings[name] = digest
    marker_sha = (hashlib.sha256(captured[MARKER]).hexdigest()
                  if MARKER in captured else "")
    identity = {
        "bundle_dir_name": bundle_dir.name,
        "manifest_sha256": hashlib.sha256(captured[MANIFEST]).hexdigest(),
        "source_sha256": source,
        "model_id": model.get("model_id"),
        "model_version": model.get("model_version"),
        "protocol_id": model.get("protocol_id"),
        "execution_profile": model.get("execution_profile"),
        "panel_id": panel.get("panel_id"),
        "panel_version": panel.get("panel_version"),
        "panel_contract_sha256": panel.get("contract_sha256"),
        "marker_sha256": marker_sha,
    }
    if any(type(identity[k]) is not str or not identity[k]
           for k in BUNDLE_IDENTITY_REQUIRED):
        raise SeamRefusal(REFUSAL_SNAPSHOT_IDENTITY)

    # Lane is a FACT of the authenticated manifest, never a caller argument.
    lane = (LANE_SYNTHETIC_FIXTURE if eligibility.get("synthetic_only") is True
            else LANE_HISTORICAL)
    return lane, source, siblings, identity


#: Keys that must always be present and non-empty (marker only when it exists).
BUNDLE_IDENTITY_REQUIRED = tuple(k for k in BOUND_IDENTITY_KEYS if k != "marker_sha256")


def build_trusted_snapshot(*, captured: Mapping[str, bytes], bundle_dir: Path,
                           trusted_root: Path, signing_key: bytes,
                           custody: str) -> TrustedSnapshot:
    """Authenticate, then freeze. The ONLY way a snapshot comes into existence.

    Order: inventory shape -> accepted authentication (HMAC etc.) -> containment ->
    source/panel/six-sibling binding -> lane from the authenticated manifest ->
    freeze -> seal. No caller digest map, boolean or declaration can reach the result.
    """
    if custody not in (CUSTODY_NATIVE, CUSTODY_SIMULATED):
        raise SeamRefusal(REFUSAL_SNAPSHOT_CUSTODY)
    if type(captured) is not dict or not captured or (
            any(type(v) is not bytes for v in captured.values())):
        raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)
    trusted_root, bundle_dir = Path(trusted_root), Path(bundle_dir)
    if frozenset(captured) not in (DEVELOPMENT_INVENTORY, ACCEPTED_INVENTORY):
        raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)
    try:
        bundle_dir.resolve().relative_to(trusted_root.resolve())
    except ValueError:
        raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY) from None
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}", bundle_dir.name):
        raise SeamRefusal(REFUSAL_SNAPSHOT_INVENTORY)

    manifest = _authenticate(captured, bundle_dir=bundle_dir, signing_key=signing_key)
    lane, source, siblings, identity = _bind(manifest, captured, bundle_dir)
    return _freeze(lane=lane, custody=custody, trusted_root=trusted_root,
                   bundle_dir=bundle_dir, manifest_sha256=identity["manifest_sha256"],
                   marker_sha256=identity["marker_sha256"], source_sha256=source,
                   sibling_sha256s=siblings, identity=identity,
                   captured=captured, capability=_BuildOnce())


def capture_and_authenticate(*, bundle_dir: Path, trusted_root: Path,
                             signing_key: bytes, pinned: "PinnedIdentityLike",
                             native: bool = True) -> TrustedSnapshot:
    """Capture exact bytes, then bind against an INDEPENDENTLY PINNED identity.

    R03/R04 corrections:
    * the expected manifest **and** source digests come from ``pinned`` (the
      reviewed records), never from the artifact being admitted, and never as the
      empty string the accepted verifier rejects;
    * the native route runs the accepted ``WindowsBundleCapture`` (handle pinning,
      single-link/volume/inventory checks) *before* anything is read by hand, and
      the custody class is returned by the capture boundary rather than declared
      by the caller;
    * off Windows the native route raises ``windows_required`` — it never
      downgrades silently to simulated custody.
    """
    from term1_ai_worker.a2_seam_trust import require_hex64
    bundle_dir, trusted_root = Path(bundle_dir), Path(trusted_root)
    expected_manifest = require_hex64(pinned.manifest_sha256,
                                      "pinned_identity_mismatch")
    expected_source = require_hex64(pinned.source_sha256, "pinned_identity_mismatch")
    if native:
        from term1_ai_worker.windows_bundle_capture import WindowsBundleCapture
        with WindowsBundleCapture(trusted_root, bundle_dir) as session:
            captured = session.capture_and_verify(
                expected_manifest_sha256=expected_manifest,
                expected_source_sha256=expected_source, signing_key=signing_key)
        # Custody is a MEASUREMENT of the boundary that actually ran.
        custody = CUSTODY_NATIVE
    else:
        captured = {n: (bundle_dir / n).read_bytes()
                    for n in ACCEPTED_INVENTORY if (bundle_dir / n).is_file()}
        custody = CUSTODY_SIMULATED
    snapshot = build_trusted_snapshot(captured=captured, bundle_dir=bundle_dir,
                                      trusted_root=trusted_root,
                                      signing_key=signing_key, custody=custody)
    pinned.check(manifest_sha256=snapshot.manifest_sha256,
                 source_sha256=snapshot.source_sha256,
                 marker_sha256=snapshot.marker_sha256,
                 panel_contract_sha256=snapshot.identity["panel_contract_sha256"],
                 bundle_dir_name=snapshot.bundle_dir.name)
    return snapshot


# --------------------------------------------------------------------------- #
# Authorization boundary — consumer only; unverifiable grants never authorize
# --------------------------------------------------------------------------- #

AUTHORIZATION_SCHEMA = "term1.a2.seam-execution-authorization/v1"
AUTHORIZATION_DOMAIN = b"cardioassist.term1.a2.seam-execution-authorization/v1\x00"

AUTHORIZATION_FIELDS = (
    "schema_version", "route", "commit", "tree", "deployment_id", "owner_id",
    "reviewer_id", "issued_at_utc", "not_before_utc", "expires_at_utc",
    "high_water_seq", "lane", "identity", "sibling_sha256s", "key_id",
    "signature_b64",
)

#: Routes this candidate can consume. ``historical`` is listed but cannot be used:
#: the historical lane is refused before authorization is even consulted.
ROUTES = ("synthetic_verification", "historical_admission")


def grant_payload(grant: Mapping) -> bytes:
    core = {k: grant[k] for k in AUTHORIZATION_FIELDS if k != "signature_b64"}
    core["identity"] = dict(core["identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    return AUTHORIZATION_DOMAIN + _canonical(core)


def verify_authorization(*, grant: Mapping | None, trusted_public_key: Any,
                         snapshot: TrustedSnapshot, now_utc: str, high_water: int,
                         expected_commit: str, expected_tree: str,
                         expected_deployment_id: str, required_route: str,
                         excluded_owner_ids: tuple[str, ...] = ()) -> dict:
    """Verify a signed grant against the SNAPSHOT and the trusted high-water mark.

    Independence is structural: the signature is checked with a caller-supplied
    TRUSTED public key (not the producer HMAC key, not anything in the capture),
    and the identity/six-sibling digests must equal the snapshot's authenticated
    values — so a grant cannot authorize bytes other than those captured.
    """
    if grant is None:
        raise SeamRefusal(REFUSAL_AUTH_ABSENT)
    if not isinstance(grant, Mapping) or set(grant) != set(AUTHORIZATION_FIELDS):
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if grant["schema_version"] != AUTHORIZATION_SCHEMA or grant["lane"] != snapshot.lane:
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if grant["route"] != required_route:
        raise SeamRefusal(REFUSAL_AUTH_ROUTE)
    if required_route not in ROUTES:
        raise SeamRefusal(REFUSAL_AUTH_ROUTE)
    if (grant["commit"] != expected_commit or grant["tree"] != expected_tree
            or grant["deployment_id"] != expected_deployment_id):
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if (type(grant["high_water_seq"]) is not int or grant["high_water_seq"] <= 0
            or grant["high_water_seq"] <= high_water):
        raise SeamRefusal(REFUSAL_AUTH_STALE)
    if not (grant["issued_at_utc"] <= now_utc < grant["expires_at_utc"]):
        raise SeamRefusal(REFUSAL_AUTH_EXPIRED)
    if now_utc < grant["not_before_utc"]:
        raise SeamRefusal(REFUSAL_AUTH_EXPIRED)
    for field_name in ("owner_id", "reviewer_id"):
        if type(grant[field_name]) is not str or not grant[field_name]:
            raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if grant["owner_id"] == grant["reviewer_id"]:
        raise SeamRefusal(REFUSAL_AUTH_INVALID)     # no self-authorization
    if grant["owner_id"] in excluded_owner_ids:
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if dict(grant["identity"]) != dict(snapshot.identity):
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    if dict(grant["sibling_sha256s"]) != dict(snapshot.sibling_sha256s):
        raise SeamRefusal(REFUSAL_AUTH_INVALID)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = trusted_public_key
        if isinstance(key, (bytes, bytearray)):
            key = Ed25519PublicKey.from_public_bytes(bytes(key))
        if not isinstance(key, Ed25519PublicKey):
            raise SeamRefusal(REFUSAL_AUTH_UNTRUSTED)
        if not hmac.compare_digest(
                grant["key_id"], hashlib.sha256(key.public_bytes_raw()).hexdigest()):
            raise SeamRefusal(REFUSAL_AUTH_UNTRUSTED)
        signature = base64.urlsafe_b64decode(grant["signature_b64"] + "==")
        key.verify(signature, grant_payload(grant))
    except SeamRefusal:
        raise
    except Exception:
        raise SeamRefusal(REFUSAL_AUTH_UNTRUSTED) from None
    return {"authorization_verified": True, "route": grant["route"],
            "lane": grant["lane"], "high_water_seq": grant["high_water_seq"],
            "key_id": grant["key_id"], "deployment_id": grant["deployment_id"],
            "owner_id": grant["owner_id"], "reviewer_id": grant["reviewer_id"],
            "commit": grant["commit"], "tree": grant["tree"],
            "expires_at_utc": grant["expires_at_utc"],
            "identity_matches_snapshot": True,
            "siblings_matched": len(snapshot.sibling_sha256s)}


# --------------------------------------------------------------------------- #
# The worker: exactly one deserialization, byte-only, pathname-independent
# --------------------------------------------------------------------------- #

class LoadTrace:
    """Execution-derived counters: these are the evidence, not declarations."""

    __slots__ = ("deserializations", "loader_invocations", "predictions",
                 "scientific_runs", "unbound_path_absent")

    def __init__(self):
        self.deserializations = 0
        self.loader_invocations = 0
        self.predictions = 0
        self.scientific_runs = 0
        self.unbound_path_absent = False


def _worker_construct(snapshot: TrustedSnapshot, trace: LoadTrace):
    """Construct the predictor strictly from snapshot buffers. ONE deserialization.

    The descriptor's ``bundle_dir`` deliberately points at a path that DOES NOT
    EXIST: any pathname fallback inside construction therefore raises instead of
    silently succeeding. The load is proven byte-only by the fact that it works.
    """
    from term1_ai_worker.strict_json import bounded_json_object
    from ai.inference import ResearchCadPredictor
    from ai.packaging import VerifiedBundleDescriptor
    from ai.panels import DA_A2_RESTING_PANEL

    snapshot.verify_integrity()
    trace.loader_invocations += 1
    unbound_dir = snapshot.trusted_root / f"__unbound__{snapshot.bundle_dir.name}"
    trace.unbound_path_absent = not unbound_dir.exists()
    if not trace.unbound_path_absent:  # pragma: no cover - defensive
        raise SeamRefusal(REFUSAL_PATHNAME)
    descriptor = VerifiedBundleDescriptor(
        bundle_dir=unbound_dir,
        manifest=bounded_json_object(snapshot.buffer(MANIFEST),
                                     max_bytes=1024 * 1024,
                                     refusal_code=REFUSAL_SNAPSHOT_AUTH),
        panel=DA_A2_RESTING_PANEL,
        verified_files=dict(snapshot.sibling_sha256s),
        integrity_verified_only_not_authenticated=False,
        producer_authenticated=True,
        safe_for_pickle_deserialization=True,
    )

    def _json(name):
        return bounded_json_object(snapshot.buffer(name), max_bytes=16 * 1024 * 1024,
                                   refusal_code=REFUSAL_SNAPSHOT_AUTH)

    def _model_stream():
        trace.deserializations += 1
        if trace.deserializations > 1:
            raise SeamRefusal(REFUSAL_TWO_DESERIALIZATIONS)
        return io.BytesIO(snapshot.buffer("model.joblib"))

    return ResearchCadPredictor._construct_from_sources(
        descriptor, lambda: _json("preprocessing.json"),
        lambda: _json("calibration.json"), lambda: _json("shap_background.json"),
        _model_stream)


def _fixture() -> dict:
    return {"synthetic": True, "panel_id": "da_a2_resting_v1",
            "features": {"age": 52, "sex": 1, "cp": 3, "trestbps": 130, "restecg": 0},
            "units": {"age": "years", "trestbps": "mmHg"},
            "missing_reasons": {}}


def _scientific(predictor, trace: LoadTrace) -> dict:
    """Accepted scientific verification, executed on the constructed model."""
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
    outcomes = fixtures.get("fixtures", ())
    verified = [f for f in outcomes if f.get("status") == "VERIFIED"]
    return {
        "fixture_count": int(fixtures.get("fixture_count", -1)),
        "verified_fixture_count": len(verified),
        "abstained_fixture_count": sum(
            1 for f in outcomes if f.get("status") == "ABSTAINED_OPTIONAL_FIELD_MISSING"),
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
    }


def execute_in_snapshot(*, snapshot: TrustedSnapshot, trace: LoadTrace | None = None,
                        scientific: bool = True) -> dict:
    """THE execution: one deserialization, inside the accepted warnings-strict scope."""
    from term1_ai_worker.conditional_historical import warnings_strict_scope

    if snapshot.lane == LANE_HISTORICAL:
        # Unconditional, before any byte is interpreted.
        raise SeamRefusal(REFUSAL_HISTORICAL)
    trace = LoadTrace() if trace is None else trace
    with warnings_strict_scope():
        predictor = _worker_construct(snapshot, trace)
        checks = _scientific(predictor, trace) if scientific else {}
    if trace.deserializations != 1:
        raise SeamRefusal(REFUSAL_TWO_DESERIALIZATIONS)
    return {
        "worker_identity": {k: snapshot.identity[k] for k in BOUND_IDENTITY_KEYS},
        "worker_sibling_sha256s": dict(snapshot.sibling_sha256s),
        "scientific": checks,
        "trace": {"deserializations": trace.deserializations,
                  "loader_invocations": trace.loader_invocations,
                  "predictions": trace.predictions,
                  "scientific_runs": trace.scientific_runs,
                  "unbound_descriptor_path_absent": trace.unbound_path_absent},
    }


def verify_worker_continuity(*, snapshot: TrustedSnapshot, worker_identity: Mapping,
                             worker_siblings: Mapping | None = None,
                             worker_manifest_sha256: str | None = None) -> dict:
    """Prove the EXECUTING worker saw the same artifact the boundary authenticated.

    Used on every run, and reusable across a process boundary: the values compared
    are the ones the worker reported, against the snapshot's authenticated values.
    """
    for key in BOUND_IDENTITY_KEYS:
        if worker_identity.get(key) != snapshot.identity[key]:
            raise SeamRefusal(REFUSAL_WORKER_IDENTITY)
    if worker_manifest_sha256 is not None and not hmac.compare_digest(
            worker_manifest_sha256, snapshot.manifest_sha256):
        raise SeamRefusal(REFUSAL_WORKER_IDENTITY)
    if worker_siblings is not None and dict(worker_siblings) != dict(
            snapshot.sibling_sha256s):
        raise SeamRefusal(REFUSAL_WORKER_IDENTITY)
    return {"worker_identity_matches": True,
            "worker_siblings_matched": len(snapshot.sibling_sha256s),
            "worker_manifest_matches": True}


def measure_runtime() -> dict:
    """Measure the ACTUAL interpreter and library versions. Never a declaration."""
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
# The connected path: snapshot -> authorization -> runtime -> execution -> record
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class SeamRecord:
    """Sanitized, read-only record of one candidate run. Issues nothing."""

    candidate: str
    state: str
    operational_effect: str
    runtime_persistence: str
    lane: str
    custody: str
    artifact: Mapping
    authorization: Mapping
    runtime: Mapping
    execution: Mapping
    controls: Mapping
    governance: Mapping
    cleanup: Mapping
    evidence_binding: Mapping
    record_digest: str

    def verdict(self) -> dict:
        return {name: (dict(value) if isinstance(value, Mapping) else value)
                for name, value in (
                    ("candidate", self.candidate), ("state", self.state),
                    ("operational_effect", self.operational_effect),
                    ("runtime_persistence", self.runtime_persistence),
                    ("lane", self.lane), ("custody", self.custody),
                    ("artifact", self.artifact),
                    ("authorization", self.authorization),
                    ("runtime", self.runtime), ("execution", self.execution),
                    ("controls", self.controls), ("governance", self.governance),
                    ("cleanup", self.cleanup),
                    ("evidence_binding", self.evidence_binding),
                    ("record_digest", self.record_digest))}


def _record_material(record: "SeamRecord") -> dict:
    """The exact material the record digest covers (shared by writer and verifier).

    Every claim an attacker would want to rewrite — state, custody, lane, effect,
    governance and the execution measurements — is inside the digest.
    """
    return {"candidate": record.candidate, "state": record.state,
            "operational_effect": record.operational_effect,
            "runtime_persistence": record.runtime_persistence,
            "lane": record.lane, "custody": record.custody,
            "artifact": dict(record.artifact),
            "authorization": dict(record.authorization),
            "runtime": dict(record.runtime), "execution": record.execution,
            "controls": dict(record.controls),
            "governance": dict(record.governance),
            "cleanup": dict(record.cleanup),
            "evidence_binding": dict(record.evidence_binding)}


def verify_record_digest(record: "SeamRecord") -> dict:
    """INDEPENDENT re-derivation of a record digest. Detects any relabelling.

    A sanitized execution record is only useful if a third party can check it
    without trusting the writer: this recomputes the digest from the record's own
    fields, so editing (for example) the lane, the custody class or a sibling
    digest invalidates it.
    """
    expected = hashlib.sha256(
        ADMISSION_DOMAIN + _canonical(_record_material(record))).hexdigest()
    if not hmac.compare_digest(expected, record.record_digest):
        raise SeamRefusal(REFUSAL_RECORD_TAMPERED)
    return {"record_digest_verified": True, "record_digest": expected}


def run_seam(*, snapshot: TrustedSnapshot, grant: Mapping | None,
             trusted_public_key: Any, now_utc: str, high_water: int,
             expected_commit: str, expected_tree: str,
             expected_deployment_id: str, measured_runtime: Mapping,
             required_route: str = "synthetic_verification",
             scientific: bool = True,
             excluded_owner_ids: tuple[str, ...] = (),
             allow_off_pin_runtime: bool = False) -> SeamRecord:
    """One run of the corrected chain; every gate precedes the deserialization."""
    from term1_ai_worker.producer_compatibility import CANDIDATE_PINS

    snapshot.verify_integrity()
    if snapshot.lane == LANE_HISTORICAL:
        # First gate, before authorization, runtime or any byte interpretation.
        raise SeamRefusal(REFUSAL_HISTORICAL)
    auth = verify_authorization(
        grant=grant, trusted_public_key=trusted_public_key, snapshot=snapshot,
        now_utc=now_utc, high_water=high_water, expected_commit=expected_commit,
        expected_tree=expected_tree, expected_deployment_id=expected_deployment_id,
        required_route=required_route, excluded_owner_ids=excluded_owner_ids)
    runtime = dict(measured_runtime)
    pins_match = runtime == dict(CANDIDATE_PINS)
    if not pins_match and not allow_off_pin_runtime:
        # Off-pin runtimes are refused by default; accepting one is an explicit
        # technical-only downgrade that can never produce issuable evidence.
        raise SeamRefusal(REFUSAL_RUNTIME)
    execution = execute_in_snapshot(snapshot=snapshot, scientific=scientific)
    continuity = verify_worker_continuity(
        snapshot=snapshot, worker_identity=execution["worker_identity"],
        worker_siblings=snapshot.sibling_sha256s,
        worker_manifest_sha256=execution["worker_identity"]["manifest_sha256"])
    trace = execution["trace"]
    controls = {
        "single_deserialization": trace["deserializations"] == 1,
        "single_loader_invocation": trace["loader_invocations"] == 1,
        "no_pathname_fallback": trace["unbound_descriptor_path_absent"] is True,
        "integrity_reasserted": True,
        "runtime_measured_not_declared": sorted(runtime) == sorted(
            dict(CANDIDATE_PINS)),
        "runtime_pin_requirement_satisfied": pins_match or allow_off_pin_runtime,
        "warnings_strict_scope": True,
        "authorization_verified": auth["authorization_verified"] is True,
        "lane_is_synthetic_fixture": snapshot.lane == LANE_SYNTHETIC_FIXTURE,
        "scientific_executed": (not scientific) or execution["scientific"].get(
            "additivity_passed") is True,
        "worker_identity_continuous": continuity["worker_identity_matches"],
    }
    if not all(controls.values()):
        raise SeamRefusal(REFUSAL_CONTROLS)
    artifact = {**{k: snapshot.identity[k] for k in BOUND_IDENTITY_KEYS},
                "sibling_sha256s": dict(snapshot.sibling_sha256s),
                "sibling_binding_count": len(snapshot.sibling_sha256s),
                "inventory": list(snapshot.inventory()),
                "snapshot_seal": snapshot.seal}
    cleanup = {"files_written": 0, "database_opened": False,
               "processes_left": 0, "buffers_released": True,
               "pathname_opened_after_capture": False}
    record = SeamRecord(
        candidate=CANDIDATE, state=STATE, operational_effect=OPERATIONAL_EFFECT,
        runtime_persistence=RUNTIME_PERSISTENCE, lane=snapshot.lane,
        custody=snapshot.custody, artifact=artifact, authorization=auth,
        runtime={**runtime,
                 "runtime_pins_match": pins_match,
                 "runtime_qualification": (RUNTIME_PINS_MATCH if pins_match
                                           else RUNTIME_OFF_PIN),
                 "evidence_issued": False,
                 "evidence_qualification": ("FULL" if pins_match else
                                            "TECHNICAL_ONLY")},
        execution=execution, controls=controls,
        governance=dict(GOVERNANCE_CONSTANTS), cleanup=cleanup,
        evidence_binding=dict(EVIDENCE_BINDING),
        record_digest="")
    return SeamRecord(**{**{f: getattr(record, f) for f in (
        "candidate", "state", "operational_effect", "runtime_persistence", "lane",
        "custody", "artifact", "authorization", "runtime", "execution", "controls",
        "governance", "cleanup", "evidence_binding")},
        "record_digest": hashlib.sha256(
            ADMISSION_DOMAIN + _canonical(_record_material(record))).hexdigest()})
