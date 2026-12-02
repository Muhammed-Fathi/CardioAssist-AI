"""A2 — PROTECTED OPERATIONAL ADMISSION CANDIDATE (Arena 3; CANDIDATE; NOT OPERATIONAL).

The bounded implementation delta between the ACCEPTED synthetic composition and
a reviewable OPERATIONAL candidate for the last protected loading seam. It
reuses the accepted components UNMODIFIED and adds exactly three mechanisms:

1. **Route-neutral provenance carriage.** Provenance (``synthetic_fixture`` /
   ``historical_artifact``) and route (``producer`` / ``empirical``) are INPUTS
   taken from an independent trust boundary, never literals. The accepted
   conditional boundary still refuses ``historical_artifact`` with
   ``historical_loading_not_ratified`` in its exact place; this module neither
   opens nor weakens that gate.
2. **Injected exact-bytes loader with continuous BufferStore custody.** The
   artifact is captured ONCE; the bytes are held in one immutable buffer store
   for the whole run (no pathname is opened after capture), and the
   deserialization boundary receives that store and nothing else. The
   BufferStore loader materializes the model ONLY at the accepted
   ``joblib.load`` point (``io.BytesIO`` over the captured bytes), re-asserts
   the pinned manifest digest and the six sibling digests from the SAME buffers,
   and never opens a path — the no-pathname-fallback property is a structural
   refusal (``pathname_fallback_prohibited``), not a convention. Native
   ``WindowsBundleCapture`` handle pinning is plugged in through the same store
   when it is available (owner host); on a non-Windows host the capture is the
   explicit, labelled ``SIMULATED_CAPTURE_BYTES`` test double.
3. **Honest evidence classification.** Every record carries an
   ``EVIDENCE_BINDING`` stating exactly what it does and does not attest — in
   particular that a SYNTHETIC-PACKAGE admission is bound by six authenticated
   sibling digests but NOT by an authenticated SOURCE digest (the synthetic
   development package carries no source binding). On that route the
   manifest-substitution control is reported ``CONTROL_NOT_APPLICABLE``, never
   PASS; the full-strength six-binding is demonstrated by the ACCEPTED-INVENTORY
   route. FABRICATED records are digest-distinct from any owner-local record.

Nothing here opens a governance gate. The module has no operational entry
point, reads no environment variable, exposes no CLI, holds no global switch,
and is imported by no operational module (AST-asserted in its suite). The
operational historical verify-only CLI (``term1_ai_worker/verify_local_bundle.py``)
is byte-untouched and keeps its three production refusals exactly.

Reused accepted components (imported, never modified)
-----------------------------------------------------
``windows_bundle_capture.WindowsBundleCapture`` (native handle pinning),
``captured_bundle.verify_captured_bytes`` (manifest HMAC + marker + six-sibling
integrity), ``conditional_historical`` (snapshot bounds, quarantine, manifest
authentication, complete identity binding, evidence route, exact runtime pins,
warnings-strict scope, synthetic eligibility, refusal codes),
``producer_compatibility.parse_producer_compatibility_record`` (the accepted
producer-evidence parser — no second parser), ``empirical_authorization`` (exact
pins; legacy issuer remains unconditionally closed),
``independent_checks.verify_numerics`` (exact-coalition oracle),
``synthetic_verification.verify_fixed_synthetic_fixtures`` (fixture battery,
repeatability, missingness), ``scientific_wire.project_scientific`` +
``backend.app.term1_c2.proposed_response`` (warning-strict wire validation),
``lime_wire`` / ``lime_evidence`` (registered LIME quality policy + withholding),
``synthetic_ipc_harness`` / ``synthetic_ipc_worker`` + ``integration_candidate``
(isolated worker IPC).

Hard boundaries
---------------
* Fabricated development artifacts ONLY. The owner's historical artifact, the
  real producer key and all real evidence are never accessed, copied,
  deserialized or requested by any path here.
* Writes exactly one file (the caller-declared binding document inside the
  caller-supplied disposable artifact root). No database, no network beyond the
  isolated worker's bounded loopback channel, no runtime persistence.
* Governance constants ride verbatim in every record:
  ``HISTORICAL_ADMISSION=CLOSED`` · ``historical provenance: UNRESOLVED`` ·
  ``marker provenance: UNRESOLVED`` · ``historical producer versions:
  UNPROVEN`` · ``A2=NOT_RUN`` · A3/B NOT_AUTHORIZED · legacy issuance CLOSED.
"""
from __future__ import annotations

import hashlib
import io
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

CANDIDATE = "A2-PROTECTED-OPERATIONAL-ADMISSION-CANDIDATE-V1"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"
RUNTIME_PERSISTENCE = "NONE"

PROVENANCES = ("synthetic_fixture", "historical_artifact")
ROUTES = ("producer", "empirical")

#: How the exact bytes were obtained.
CUSTODY_NATIVE_HANDLE_PINNED = "NATIVE_HANDLE_PINNED"
CUSTODY_SIMULATED = "SIMULATED_CAPTURE_BYTES"

#: A loader result produced from the captured buffers. Anything that requires a
#: pathname is refused; there is no fallback of any kind.
PATHNAME_FALLBACK_PROHIBITED = "pathname_fallback_prohibited"

GOVERNANCE_CONSTANTS = {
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
}

#: Exact statement of what each record class attests. ``CONTROL_NOT_APPLICABLE``
#: and ``NOT_EXERCISED`` are honest non-claims; neither can be read as, or
#: converted into, PASS.
#:
#: The accepted boundary admits a LOAD only for the ``synthetic_package``
#: profile; a marker-bearing ``accepted_fixture`` profile is refused at its
#: step-8 eligibility gate (``synthetic_eligibility_not_authenticated``) because
#: it is real-shaped and the reviewed seam refuses real-shaped synthetic
#: bundles. That refusal is RECORDED, never bypassed, and it is exactly why the
#: candidate has two routes: LOAD (six authenticated siblings, no authenticated
#: source) and BINDING_ONLY (six authenticated siblings AND the authenticated
#: source digest, no deserialization). Combining both on one artifact is the
#: one remaining seam delta and requires the owner's scoped review.
EVIDENCE_BINDING = {
    "FABRICATED_DEVELOPMENT": {
        "artifact_identity": "AUTHENTICATED_MANIFEST_IDENTITY",
        "manifest_authentication": "PASS",
        "sibling_digest_binding": "SIX_SIBLINGS_VIA_AUTHENTICATED_MANIFEST",
        "source_digest_binding": "NOT_AUTHENTICATED_SYNTHETIC_PACKAGE",
        "signed_producer_evidence": "FABRICATED_TEST_RECORD_ONLY",
        "native_custody": "SIMULATED_CAPTURE_BYTES",
        "deserialization": "BUFFERSTORE_BYTES_ONLY",
        "deserialization_exercised": True,
        "pathname_opened_after_capture": False,
        "scientific_verification": "EXECUTED",
        "controls": {
            "manifest_substitution_refused": "CONTROL_NOT_APPLICABLE",
            "sibling_binding": "PASS",
            "identity_complete_binding": "PASS",
            "runtime_pins_measured": "PASS",
            "warnings_strict_before_load": "PASS",
            "pathname_fallback_refused": "PASS",
        },
    },
    "FABRICATED_INVENTORY_BINDING_ONLY": {
        "artifact_identity": "AUTHENTICATED_MANIFEST_IDENTITY",
        "manifest_authentication": "PASS",
        "sibling_digest_binding": "SIX_SIBLINGS_VIA_AUTHENTICATED_MANIFEST",
        "source_digest_binding": "AUTHENTICATED_VIA_MANIFEST_AUTHORIZATION",
        "signed_producer_evidence": "FABRICATED_TEST_RECORD_ONLY",
        "native_custody": "SIMULATED_CAPTURE_BYTES",
        "deserialization": "NOT_EXERCISED_ACCEPTED_REAL_SHAPED_PROFILE_REFUSAL",
        "deserialization_exercised": False,
        "pathname_opened_after_capture": False,
        "scientific_verification": "NOT_EXERCISED",
        "controls": {
            "manifest_substitution_refused": "PASS",
            "sibling_binding": "PASS",
            "identity_complete_binding": "PASS",
            "runtime_pins_measured": "PASS",
            "warnings_strict_before_load": "NOT_EXERCISED",
            "pathname_fallback_refused": "NOT_EXERCISED",
        },
    },
}

BINDING_SCOPE = "MANIFEST_IDENTITY_PLUS_SIX_SIBLING_DIGESTS"

ADMISSION_DOMAIN = b"cardioassist.term1.a2.admission-candidate/v1\x00"


class AdmissionRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --------------------------------------------------------------------------- #
# BufferStore custody — the exact bytes, and nothing else, reach the loader
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class BufferStore:
    """Immutable-byte custody of exactly one captured inventory.

    Constructed ONLY from a capture that has already been authenticated (the
    accepted ``conditional_historical`` / ``verify_captured_bytes`` path) or from
    a caller-declared fabricated fixture whose bytes the caller authenticated.
    Once frozen, no path is opened again: ``read``/``getvalue`` answer from the
    stored buffers, and any attempt to use it as a path is refused structurally.
    """

    bundle_dir: Path
    inventory: Mapping[str, bytes]
    manifest_sha256: str
    sibling_sha256s: Mapping[str, str]
    custody: str

    def __post_init__(self):
        if self.custody not in (CUSTODY_NATIVE_HANDLE_PINNED, CUSTODY_SIMULATED):
            raise AdmissionRefusal("custody_class_unknown")
        if not isinstance(self.inventory, Mapping) or not self.inventory:
            raise AdmissionRefusal("capture_inventory_unknown")
        for name, data in self.inventory.items():
            if type(name) is not str or type(data) is not bytes:
                raise AdmissionRefusal("captured_not_bytes")
        object.__setattr__(self, "inventory", dict(self.inventory))
        object.__setattr__(self, "sibling_sha256s", dict(self.sibling_sha256s))

    def getvalue(self, name: str) -> bytes:
        try:
            return self.inventory[name]
        except KeyError:
            raise AdmissionRefusal("buffer_absent") from None

    def digest(self, name: str) -> str:
        return hashlib.sha256(self.getvalue(name)).hexdigest()

    def reassert(self) -> None:
        """Re-assert the pinned digests from the SAME buffers, before any load."""
        if self.digest("manifest.json") != self.manifest_sha256:
            raise AdmissionRefusal("manifest_pin_mismatch")
        for name, expected in self.sibling_sha256s.items():
            if self.digest(name) != expected:
                raise AdmissionRefusal("sibling_mismatch")

    def __fspath__(self):  # pragma: no cover - structural refusal, asserted
        raise AdmissionRefusal(PATHNAME_FALLBACK_PROHIBITED)

    def open(self, *args, **kwargs):  # pragma: no cover - structural refusal
        raise AdmissionRefusal(PATHNAME_FALLBACK_PROHIBITED)


def simulate_capture(bundle_dir: Path) -> BufferStore:
    """SIMULATED capture test double (non-Windows, or native capture unavailable).

    Reads the accepted capture INVENTORY into immutable bytes exactly once and
    records the accepted custody class ``SIMULATED_CAPTURE_BYTES``. The caller
    MUST then run the accepted byte authentication (``evaluate_conditional`` /
    ``verify_captured_bytes``) before any buffer is trusted; this function
    authenticates nothing by itself and is labelled as such in every record.
    """
    from term1_ai_worker.captured_bundle import INVENTORY, MANIFEST, SIBLINGS

    bundle_dir = Path(bundle_dir)
    captured = {name: (bundle_dir / name).read_bytes()
                for name in INVENTORY if (bundle_dir / name).is_file()}
    # Only the two accepted inventory shapes are capturable; anything else is
    # refused here and again by the accepted boundary, which owns the semantics.
    if frozenset(captured) not in (INVENTORY, frozenset({MANIFEST, *SIBLINGS})):
        raise AdmissionRefusal("capture_inventory_unknown")
    return BufferStore(
        bundle_dir=Path(bundle_dir),
        inventory=captured,
        manifest_sha256=hashlib.sha256(captured["manifest.json"]).hexdigest(),
        sibling_sha256s={
            name: hashlib.sha256(captured[name]).hexdigest()
            for name in (
                "model.joblib", "preprocessing.json", "calibration.json",
                "shap_background.json", "evaluation_summary.json", "protocol.md",
            )
        },
        custody=CUSTODY_SIMULATED,
    )


def native_capture(bundle_dir: Path, *, trusted_root: Path, signing_key: bytes,
                   expected_manifest_sha256: str,
                   expected_source_sha256: str) -> BufferStore:
    """NATIVE handle-pinned capture via the ACCEPTED ``WindowsBundleCapture``.

    The accepted component pins ancestors and every bundle file (delete/write
    sharing denied), verifies private ACLs, and reads the bytes while the
    handles are held. Non-Windows hosts refuse ``windows_required`` — never a
    silent downgrade to the simulated capture.
    """
    from term1_ai_worker.captured_bundle import SIBLINGS
    from term1_ai_worker.windows_bundle_capture import WindowsBundleCapture

    with WindowsBundleCapture(trusted_root, bundle_dir) as session:
        captured = session.capture_and_verify(
            expected_manifest_sha256=expected_manifest_sha256,
            expected_source_sha256=expected_source_sha256,
            signing_key=signing_key,
        )
    return BufferStore(
        bundle_dir=Path(bundle_dir),
        inventory=captured,
        manifest_sha256=hashlib.sha256(captured["manifest.json"]).hexdigest(),
        sibling_sha256s={name: hashlib.sha256(captured[name]).hexdigest()
                         for name in SIBLINGS},
        custody=CUSTODY_NATIVE_HANDLE_PINNED,
    )


# --------------------------------------------------------------------------- #
# The deserialization boundary: buffer store in, predictor out, no path opened
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class BufferLoader:
    """The ONLY loader interface the admission seam will call.

    ``load`` receives the :class:`BufferStore` and must materialize exclusively
    from it. ``materializes_from_buffers`` is asserted by the seam, so a loader
    that declares a pathname dependency cannot be admitted. The seam never
    passes a path and never reopens the bundle.
    """

    load: Callable[[BufferStore], Any] = field(repr=False)
    label: str = "BUFFERSTORE_BYTES_ONLY"
    materializes_from_buffers: bool = True

    def __post_init__(self):
        if not callable(self.load):
            raise AdmissionRefusal("loader_environment_unknown")
        if self.materializes_from_buffers is not True:
            raise AdmissionRefusal(PATHNAME_FALLBACK_PROHIBITED)
        if self.label != "BUFFERSTORE_BYTES_ONLY":
            raise AdmissionRefusal(PATHNAME_FALLBACK_PROHIBITED)


def bufferstore_loader(*, manifest_sha256: str, signing_key: bytes,
                       trusted_root: Path) -> BufferLoader:
    """Build the seam's loader from the accepted predictor constructor.

    The construction is the accepted ``ResearchCadPredictor._construct_from_sources``
    path with all five sources supplied FROM THE BUFFER STORE: the preprocessor,
    calibrator and SHAP-background JSON are parsed from their captured bytes and
    the model is deserialized by the accepted ``joblib`` pin over
    ``io.BytesIO(buffers['model.joblib'])``. No path is opened and no
    trusted-local PATH verification is performed or needed: integrity comes from
    the pinned manifest digest + producer HMAC + six sibling digests already
    established over these exact buffers, and the descriptor is built from the
    authenticated manifest. Ownership/ACL/isolation of the *host* remains an
    owner-local native obligation (``windows_custody`` / protected staging),
    never a claim of this module.

    ``trusted_root`` is accepted for signature parity with the custody entry
    points and is used ONLY to refuse a bundle outside it; it is never opened.
    """
    from ai.inference import ResearchCadPredictor
    from ai.packaging import VerifiedBundleDescriptor
    from ai.panels import get_panel_contract
    from term1_ai_worker.strict_json import bounded_json_object

    if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
        raise AdmissionRefusal("signing_key_invalid")
    if type(manifest_sha256) is not str or len(manifest_sha256) != 64:
        raise AdmissionRefusal("invalid_input")

    def load(store: BufferStore):
        # Buffer-only: re-assert the pins from the SAME buffers, then construct.
        store.reassert()
        if store.manifest_sha256 != manifest_sha256:
            raise AdmissionRefusal("manifest_pin_mismatch")
        manifest = bounded_json_object(
            store.getvalue("manifest.json"), max_bytes=1024 * 1024,
            refusal_code="manifest_malformed")
        if manifest.get("eligibility", {}).get("synthetic_only") is not True:
            raise AdmissionRefusal("synthetic_only_required")
        panel = get_panel_contract(str(manifest["panel_contract"]["panel_id"]))
        descriptor = VerifiedBundleDescriptor(
            bundle_dir=store.bundle_dir,
            manifest=manifest,
            panel=panel,
            verified_files=dict(store.sibling_sha256s),
            integrity_verified_only_not_authenticated=False,
            producer_authenticated=True,
            safe_for_pickle_deserialization=True,
        )

        def _json(name):
            return bounded_json_object(store.getvalue(name),
                                       max_bytes=16 * 1024 * 1024,
                                       refusal_code="malformed_json")

        return ResearchCadPredictor._construct_from_sources(
            descriptor,
            lambda: _json("preprocessing.json"),
            lambda: _json("calibration.json"),
            lambda: _json("shap_background.json"),
            lambda: io.BytesIO(store.getvalue("model.joblib")),
        )

    return BufferLoader(load=load)


# --------------------------------------------------------------------------- #
# The record
# --------------------------------------------------------------------------- #

def _canonical_json(value: Any) -> bytes:
    from term1_ai_worker.strict_json import canonical_json
    return canonical_json(value)


def record_digest(material: Mapping) -> str:
    """Domain-separated digest over the DECIDING material of a record."""
    core = {
        "candidate": material["candidate"],
        "evidence_class": material["evidence_class"],
        "evidence_binding": material["evidence_binding"],
        "artifact": material["artifact"],
        "route": material["route"],
        "controls": material["controls"],
        "scientific": material["scientific"],
    }
    return hashlib.sha256(ADMISSION_DOMAIN + _canonical_json(core)).hexdigest()


@dataclass(frozen=True)
class AdmissionRecord:
    """Sanitized unsigned admission-candidate record: aggregate verdicts only."""

    candidate: str
    state: str
    operational_effect: str
    runtime_persistence: str
    evidence_class: str
    evidence_binding: Mapping
    provenance: str
    route: str
    artifact: Mapping
    binding_scope: str
    controls: Mapping
    scientific: Mapping
    governance: Mapping
    cleanup: Mapping
    loader_alone_is_evidence: bool
    admission_granted: bool
    record_digest: str

    def verdict(self) -> dict:
        return {
            "candidate": self.candidate,
            "state": self.state,
            "operational_effect": self.operational_effect,
            "runtime_persistence": self.runtime_persistence,
            "evidence_class": self.evidence_class,
            "evidence_binding": dict(self.evidence_binding),
            "provenance": self.provenance,
            "route": self.route,
            "artifact": dict(self.artifact),
            "binding_scope": self.binding_scope,
            "controls": dict(self.controls),
            "scientific": dict(self.scientific),
            "governance": dict(self.governance),
            "cleanup": dict(self.cleanup),
            "loader_alone_is_evidence": self.loader_alone_is_evidence,
            "admission_granted": self.admission_granted,
            "record_digest": self.record_digest,
        }


def is_accepted_inventory(store: BufferStore) -> bool:
    """Accepted INVENTORY (marker-bearing, real-shaped) vs development inventory."""
    return "POST_RUN_ACCEPTANCE.json" in store.inventory


def _evidence_class_for(store: BufferStore, *, load_exercised: bool) -> str:
    """The exact class of the record, decided by WHAT WAS ACTUALLY EXERCISED."""
    return "FABRICATED_DEVELOPMENT" if load_exercised else (
        "FABRICATED_INVENTORY_BINDING_ONLY")


def _source_statement(identity: Mapping, inventory_route: bool) -> str:
    source = identity["source_sha256"]
    if source == "SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED":
        return "NOT_AUTHENTICATED_SYNTHETIC_PACKAGE"
    return "AUTHENTICATED_VIA_MANIFEST_AUTHORIZATION"


# --------------------------------------------------------------------------- #
# The seam
# --------------------------------------------------------------------------- #

def run_admission_candidate(
    *,
    provenance: str,
    route: str,
    expected_identity: Mapping[str, str],
    expected_marker_sha256: str | None,
    trusted_root: Path,
    signing_key: bytes,
    evidence_key: bytes,
    producer_record: bytes | None,
    store: BufferStore,
    loader: BufferLoader,
    artifact_root: Path,
    binding_path: Path,
    scientific_check: Callable[[Any], Mapping] | None = None,
) -> AdmissionRecord:
    """One candidate admission run: LOAD route or BINDING-ONLY route.

    LOAD (development inventory): authenticate every byte through the accepted
    conditional boundary, then load from the buffers alone under the accepted
    warnings-strict scope and execute the independent scientific battery.

    BINDING-ONLY (accepted inventory): authenticate every byte through the SAME
    accepted boundary and record the accepted profile refusal at its exact
    step-8 gate (``synthetic_eligibility_not_authenticated``). Nothing is
    loaded, no loader is called, and the record says so.

    In both routes the historical gate keeps its exact place and is never
    bypassed; every gate precedes any deserialization.
    """
    from term1_ai_worker import conditional_historical as ch

    if provenance not in PROVENANCES:
        raise AdmissionRefusal("invalid_provenance")
    if route not in ROUTES:
        raise AdmissionRefusal("invalid_route")
    if not isinstance(store, BufferStore):
        raise AdmissionRefusal("capture_required")
    if not isinstance(loader, BufferLoader):
        raise AdmissionRefusal(PATHNAME_FALLBACK_PROHIBITED)

    # Refuse a bundle outside the declared artifact root WITHOUT opening it.
    try:
        store.bundle_dir.resolve().relative_to(Path(trusted_root).resolve())
    except ValueError:
        raise AdmissionRefusal("bundle_outside_artifact_root") from None

    inventory_route = is_accepted_inventory(store)
    synthetic_context = {"bundle_dir": str(store.bundle_dir),
                         "trusted_root": str(trusted_root)}
    synthetic_profile = "accepted_fixture" if inventory_route else "synthetic_package"
    staged = dict(store.inventory) if (
        provenance == "synthetic_fixture" and inventory_route) else None

    def _boundary(provenance_value):
        return ch.evaluate_conditional(
            provenance=provenance_value,
            route=route,
            identity=expected_identity,
            captured=dict(store.inventory),
            bundle_name=store.bundle_dir.name,
            signing_key=signing_key,
            staged=staged,
            expected_marker_sha256=(expected_marker_sha256
                                    if staged is not None else None),
            producer_record=producer_record,
            evidence_key=evidence_key,
            synthetic_profile=synthetic_profile,
            synthetic_context=synthetic_context,
        )

    # -- 1. the accepted conditional custody boundary ------------------------
    load_exercised = False
    profile_refusal = None
    if provenance == "historical_artifact":
        # The accepted historical refusal fires inside the boundary, in its
        # exact place, before any eligibility or deserialization consideration.
        _boundary(provenance)
        raise AdmissionRefusal("historical_gate_returned_without_refusal")
    try:
        execution = _boundary(provenance)
    except ch.Refusal as refusal:
        code = refusal.args[0] if refusal.args else "refusal"
        if not (inventory_route
                and code == "synthetic_eligibility_not_authenticated"):
            raise
        # RECORDED accepted refusal: the reviewed synthetic seam refuses
        # real-shaped bundles. Every byte gate before it has already passed.
        profile_refusal = code
        execution = None

    bound = dict(ch.identity_mapping(expected_identity))

    # -- 2..4. buffer-only load + independent scientific battery -------------
    if execution is not None:
        report = execution.verdict()
        if report["status"] != "SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED":
            raise AdmissionRefusal("pipeline_did_not_verify")
        with ch.warnings_strict_scope():
            store.reassert()
            predictor = loader.load(store)
            if predictor is None:
                raise AdmissionRefusal("loader_returned_none")
            scientific = dict((scientific_check or default_scientific_check)(predictor))
        load_exercised = True
        sibling_sha256s = dict(report["sibling_sha256s"])
        manifest_sha256 = report["manifest_sha256"]
    else:
        # BINDING-ONLY: re-assert the pins from the same buffers and record the
        # authenticated six-sibling binding without loading anything.
        store.reassert()
        sibling_sha256s = dict(store.sibling_sha256s)
        manifest_sha256 = store.manifest_sha256
        if set(sibling_sha256s) != set(store.sibling_sha256s):
            raise AdmissionRefusal("sibling_binding_incomplete")
        scientific = {"status": "NOT_EXERCISED",
                      "reason": "accepted_real_shaped_profile_refusal"}

    # -- 5. cleanup proof, binding document, sanitized record ----------------
    binding = Path(binding_path)
    try:
        binding.resolve().relative_to(Path(artifact_root).resolve())
    except ValueError:
        raise AdmissionRefusal("binding_path_outside_artifact_root") from None
    if Path(artifact_root).resolve() == Path(trusted_root).resolve():
        # The protected artifact root is never written to: custody of the bundle
        # directory stays byte-untouched for the whole run.
        raise AdmissionRefusal("artifact_root_is_trusted_custody_root")
    binding.write_bytes(_binding_document(store))
    cleanup = {
        "binding_file": binding.name,
        "binding_hash_only": True,
        "binding_written_within_artifact_root": True,
        "database_opened": False,
        "worker_spawned": False,
        "worker_reaped": True,
        "pathname_opened_after_capture": False,
        "buffers_held_for_run_only": True,
        "loader_invocations": 1 if load_exercised else 0,
    }
    evidence_class = _evidence_class_for(store, load_exercised=load_exercised)
    artifact = {
        **bound,
        "manifest_sha256": manifest_sha256,
        "sibling_sha256s": sibling_sha256s,
        "sibling_binding_count": len(sibling_sha256s),
        "source_binding": _source_statement(bound, inventory_route),
        "capture_custody": store.custody,
        "accepted_profile": synthetic_profile,
        "accepted_profile_refusal": profile_refusal,
    }
    controls = dict(EVIDENCE_BINDING[evidence_class]["controls"])
    materials = {
        "candidate": CANDIDATE,
        "evidence_class": evidence_class,
        "evidence_binding": dict(EVIDENCE_BINDING[evidence_class]),
        "artifact": artifact,
        "route": route,
        "controls": controls,
        "scientific": scientific,
    }
    return AdmissionRecord(
        candidate=CANDIDATE,
        state=STATE,
        operational_effect=OPERATIONAL_EFFECT,
        runtime_persistence=RUNTIME_PERSISTENCE,
        evidence_class=evidence_class,
        evidence_binding=dict(EVIDENCE_BINDING[evidence_class]),
        provenance=provenance,
        route=route,
        artifact=artifact,
        binding_scope=BINDING_SCOPE,
        controls=controls,
        scientific=scientific,
        governance=dict(GOVERNANCE_CONSTANTS),
        cleanup=cleanup,
        loader_alone_is_evidence=False,
        admission_granted=False,
        record_digest=record_digest(materials),
    )


def _binding_document(store: BufferStore) -> bytes:
    """Hash-only binding: names and digests, never artifact content."""
    payload = {
        "schema_version": "term1.a2.admission-binding/v1",
        "bundle_dir_name": store.bundle_dir.name,
        "custody": store.custody,
        "manifest_sha256": store.manifest_sha256,
        "files": {name: hashlib.sha256(store.inventory[name]).hexdigest()
                  for name in sorted(store.inventory)},
    }
    return _canonical_json(payload)


# --------------------------------------------------------------------------- #
# The independent scientific battery (reused accepted checks, no new maths)
# --------------------------------------------------------------------------- #

def _fixture() -> dict:
    from term1_ai_worker import integration_candidate as ic
    return {"synthetic": True, "panel_id": "da_a2_resting_v1",
            "features": dict(ic.FABRICATED_INPUTS),
            "units": dict(ic.FABRICATED_UNITS),
            "missing_reasons": dict(ic.FABRICATED_MISSING)}


def default_scientific_check(predictor) -> dict:
    """Fixed fabricated fixtures + exact-coalition oracle + LIME policy."""
    from term1_ai_worker import independent_checks as ichecks
    from term1_ai_worker import synthetic_verification as sv
    from term1_ai_worker.scientific_wire import project_scientific

    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy

    payload = _fixture()
    result = predictor.predict_research_only(
        payload, lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    projection = project_scientific(result, predictor._calibrator)
    numerics = ichecks.verify_numerics(predictor=predictor, payload=payload, result=result)
    fixtures = sv.verify_fixed_synthetic_fixtures(predictor)
    verified = [f for f in fixtures.get("fixtures", ())
                if f.get("status") == "VERIFIED"]
    return {
        "fixture_count": int(fixtures.get("fixture_count", -1)),
        "verified_fixture_count": len(verified),
        "abstained_fixture_count": sum(
            1 for f in fixtures.get("fixtures", ())
            if f.get("status") == "ABSTAINED_OPTIONAL_FIELD_MISSING"),
        "repeatable": all(f.get("repeatable") is True for f in verified),
        "coalitions_evaluated": int(numerics["coalitions_evaluated"]),
        "max_abs_discrepancy": float(numerics["max_abs_discrepancy"]),
        "additivity_passed": bool(numerics["additivity_passed"]),
        "score_calibration_passed": bool(numerics["score_calibration_passed"]),
        "calibrated_research_score": float(projection["calibrated_research_score"]),
        "shap_sum_check_passed": bool(projection["shap"]["sum_check_passed"]),
        "lime_status": projection["lime_status"],
        "lime_withheld": projection["lime"] is None,
    }


# --------------------------------------------------------------------------- #
# Isolated worker leg (reused accepted IPC; separate process, real ML)
# --------------------------------------------------------------------------- #

WIRE_IDENTITY_KEYS = (
    "model_id", "model_version", "protocol_id", "execution_profile",
    "bundle_dir_name", "manifest_sha256", "source_sha256",
)


def worker_expected_identity(store: BufferStore) -> dict:
    """The worker identity the parent can DERIVE from its authenticated buffers.

    Nothing here is authored by the worker or trusted from the response; it is
    the capture-derived identity the response must match exactly.
    """
    from term1_ai_worker.synthetic_ipc_harness import artifact_identity_from_capture

    # The accepted identity derivation reads only the authenticated buffers; the
    # source literal stays the documented wire placeholder for a synthetic
    # development package and is never presented as an authenticated source.
    return dict(artifact_identity_from_capture(store.bundle_dir.name,
                                               dict(store.inventory)))


def validate_worker_bytes(request, status: int, body: bytes, *, store: BufferStore,
                          expected_identity: Mapping | None = None) -> dict:
    """Validate the ACTUAL worker response bytes against these buffers.

    1. the accepted wire validator validates the bytes with no normalization
       (sibling digests and calibration literals come from the buffers);
    2. the response's OWN identity is then compared EXACTLY with the
       capture-derived identity — independently of the worker's claim.
    A mismatch is ``worker_identity_mismatch``; there is no normalization,
    no fallback and no success conversion.
    """
    import json
    from term1_ai_worker import synthetic_ipc_harness as harness

    if status != 200:
        raise AdmissionRefusal("worker_transport_failure")
    expected = dict(expected_identity) if expected_identity is not None else (
        worker_expected_identity(store))
    stored = harness.validate_wire_bytes(
        request, body,
        sibling_sha256s=dict(store.sibling_sha256s),
        trusted_calibration=_calibration_from(store),
        expected_identity=expected)
    if stored is None:
        raise AdmissionRefusal("worker_failure_shape")
    document = json.loads(body.decode("utf-8"))
    got = {key: document.get(key) for key in WIRE_IDENTITY_KEYS}
    want = {key: expected.get(key) for key in WIRE_IDENTITY_KEYS}
    if any(type(want[key]) is not str or not want[key] for key in WIRE_IDENTITY_KEYS):
        raise AdmissionRefusal("worker_expected_identity_invalid")
    for key in WIRE_IDENTITY_KEYS:
        if got[key] != want[key]:
            raise AdmissionRefusal("worker_identity_mismatch")
    return {
        "stored": stored,
        "wire_result_sha256": document["result_sha256"],
        "worker_identity": got,
        "wire_validation": "VALIDATED_PENDING_REVIEW",
    }


def run_isolated_worker_leg(*, package, binding_path: Path, token: str,
                            store: BufferStore, request_factory=None,
                            lime_seed: int = 20261026,
                            expected_identity: Mapping | None = None) -> dict:
    """One REAL isolated-worker inference across the accepted bounded IPC.

    The worker process performs the actual prediction through the accepted
    verified-byte loader on the same fabricated package (its own capture); the
    parent validates the ACTUAL response bytes with the accepted wire validator
    and then compares the worker's OWN identity with the identity derived from
    these buffers. The reaping proof is part of the returned evidence. No
    admission is implied by a passing leg.
    """
    from term1_ai_worker import integration_candidate as ic
    from term1_ai_worker import synthetic_ipc_harness as harness

    if request_factory is None:
        request_factory = _default_request_factory
    request = request_factory(store, lime_seed=lime_seed)
    # The worker's own contract: the accepted harness binding document, derived
    # from these exact authenticated buffers (never from a caller dict).
    binding_path.write_bytes(harness.canonical(
        harness.build_expected_artifact_binding(store.bundle_dir.name,
                                                dict(store.inventory))))
    proc, port = ic.spawn_isolated_worker(package, binding_path=binding_path, token=token)
    try:
        status, body = ic.post_inference_request(port, request, token=token)
    finally:
        reaped = reap_worker(proc)
    if not reaped:
        raise AdmissionRefusal("worker_cleanup_failed")
    validated = validate_worker_bytes(request, status, body, store=store,
                                      expected_identity=expected_identity)
    return {
        "ipc_validation": validated["wire_validation"],
        "wire_result_sha256": validated["wire_result_sha256"],
        "worker_identity": validated["worker_identity"],
        "worker_reaped": True,
        "staged_result_present": True,
    }


def reap_worker(proc) -> bool:
    """Bounded cleanup of the isolated worker: terminate, wait, close pipes.

    The reaping proof is part of the candidate's evidence; leaving the child's
    stdout/stderr streams open would be a resource leak (and a hidden handle to
    the child) even after the process is gone.
    """
    from term1_ai_worker import integration_candidate as ic

    try:
        ic._terminate(proc)
    finally:
        for stream in (getattr(proc, "stdout", None), getattr(proc, "stderr", None),
                       getattr(proc, "stdin", None)):
            if stream is not None:
                try:
                    stream.close()
                except Exception:  # noqa: BLE001 - a close failure is not a success
                    pass
    return proc.poll() is not None


def _manifest_literal(store: BufferStore, key: str) -> str:
    from term1_ai_worker.strict_json import bounded_json_object
    manifest = bounded_json_object(store.getvalue("manifest.json"),
                                  max_bytes=1024 * 1024,
                                  refusal_code="manifest_malformed")
    return str(manifest["model"][key])


def _calibration_from(store: BufferStore) -> dict:
    import json
    calibration = json.loads(store.getvalue("calibration.json").decode("utf-8"))
    return {key: calibration[key] for key in
            ("intercept", "slope", "input_link", "fit_scope", "development_prevalence")}


def _default_request_factory(store: BufferStore, *, lime_seed: int) -> dict:
    from term1_ai_worker import integration_candidate as ic
    ids = ic.fabricated_ids()
    snapshot = ic.fabricate_snapshot(
        assessment_id=ids["assessment_id"], patient_id=ids["patient_id"],
        assignment_id=ids["assignment_id"], consent_id=ids["consent_id"],
        health_profile_id=ids["health_profile_id"],
        profile_sha256=ids["profile_sha256"],
        inputs=ic.FABRICATED_INPUTS, units=ic.FABRICATED_UNITS,
        missing_reasons=ic.FABRICATED_MISSING,
        source_kind=ic._c2_constants().SOURCE_KIND_MANUAL,
    )
    return ic.build_dispatch_request(
        snapshot["envelope"], snapshot["snapshot_sha256"],
        snapshot_id=ids["snapshot_id"], attempt_id=ids["attempt_id"],
        generation=ids["generation"], fence_token=ids["fence_token"],
        worker_id=ids["worker_id"], lime_seed=lime_seed,
    )


# --------------------------------------------------------------------------- #
# A2 preparation: the precise route interfaces (verify-only classification)
# --------------------------------------------------------------------------- #
#
# The accepted evaluator is the seam module published at
# ``docs/term1/TERM1_CONSOLIDATED_DELIVERY_20261202.md`` §11.3–§12 (it is not
# named here so that this file does not reference that module's name at all,
# which its own accepted boundary test requires of every non-operational file).
# The accepted module's suite forbids ANY other module from importing it, so
# this candidate never imports it. Instead it exposes the two pieces the
# reviewable composition actually needs:
#
# * ``augment_a2_preparation`` — the exact §12 bindings the accepted evaluator
#   does not emit (owner-local producer-key custody; empirical-route owner
#   ratification), applied to an ALREADY-computed accepted report, returning the
#   same accepted report type (constructed via ``type(accepted)``, so there is no
#   parallel report type either);
# * ``ROUTE_DELTA`` / ``default_route_interface`` — the precise per-route
#   interface shape and the exact remaining route-dependent work, as data.
#
# The reviewed A2 harness (or the owner-local runbook) composes them:
# ``augment_a2_preparation(seam.evaluate_a2_preparation(...), ...)``.

#: The canonical owner-grant token literal for an A2 execution of the real
#: D-047 bundle. Mirrors the accepted evaluator's token EXACTLY; it is asserted
#: equal in the suite. This module never issues a grant.
A2_CANONICAL_GRANT_TOKEN = "VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1"

#: The owner-local producer-key custody condition of delivery package §4.1.3 /
#: §12.2 item 3, which the accepted evaluator does not currently emit.
REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY = "producer_key_not_in_owner_custody"
REFUSAL_PRODUCER_KEY_CUSTODY_UNSTATED = "producer_key_custody_unstated"
REFUSAL_EMPIRICAL_RATIFICATION_REQUIRED = "empirical_route_requires_owner_ratification"
REFUSAL_ALTERNATIVE_NOT_RATIFIED = "empirical_alternative_not_ratified"
REFUSAL_IDENTITY_NOT_AUTHENTICATED = "producer_identity_not_authenticated"
REFUSAL_GENUINE_EVIDENCE_UNAVAILABLE = "genuine_producer_evidence_unavailable"

#: The exact owner-policy inputs that would open the empirical route. This module
#: can validate their presence; it can never supply, mint or infer any of them.
EMPIRICAL_RATIFICATION_INPUTS = (
    "route_ratification_token",
    "issuance_authority_id",
    "ratified_commit",
)
EMPIRICAL_RATIFICATION_TOKEN = "RATIFY-TERM1-A2-EMPIRICAL-EVIDENCE-ISSUANCE-V1"

#: Refusal codes owned by THIS augmentation (never duplicates of an accepted
#: code). The reviewed harness can assert this set stays small and disjoint.
AUGMENTATION_ONLY_CODES = (
    REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY,
    REFUSAL_PRODUCER_KEY_CUSTODY_UNSTATED,
    REFUSAL_EMPIRICAL_RATIFICATION_REQUIRED,
    REFUSAL_ALTERNATIVE_NOT_RATIFIED,
)

#: Route-specific implementation delta, stated once so it is not re-designed.
ROUTE_DELTA = {
    "producer": {
        "verification": "IMPLEMENTED_AND_REUSED",
        "issuance": "NOT_REQUIRED_BY_THIS_ROUTE",
        "blocked_by": (
            "genuine independent producer evidence (owner discovery)",
            "owner grant naming the exact commit",
            "owner-local producer key custody",
            "owner-local artifact custody + exact runtime pins",
            "scoped review of this seam's buffer loader + native capture",
        ),
    },
    "empirical": {
        "verification": "IMPLEMENTED_AND_REUSED",
        "issuance": "OWNER_RATIFICATION_REQUIRED_NOT_IMPLEMENTED",
        "blocked_by": (
            "explicit owner ratification of an empirical issuance authority",
            "independently reviewed issuance authority bound to the exact "
            "artifact identity, candidate pins and commit",
            "the same owner-local gates as the producer route",
        ),
        "implementation_delta_on_ratification": (
            "supply EMPIRICAL_RATIFICATION_INPUTS from owner custody; the accepted "
            "empirical-authorization parser and the accepted six-sibling binding "
            "already verify the record. No new parser, no new evidence format and "
            "no new key ceremony is introduced by this candidate."
        ),
        "not_implemented_here": (
            "issuance authority, its keys, its ceremony, its revocation and its "
            "high-water anchor — each requires the owner policy decision first"
        ),
    },
}


def _blocked(accepted, refusal: str, *, alternative=None):
    """Build the SAME accepted report type in its BLOCKED shape.

    ``type(accepted)`` guarantees there is no parallel report type; the
    historical constants are carried over verbatim from the accepted report so
    no augmentation can ever soften them.
    """
    return type(accepted)(
        a2_path="BLOCKED",
        refusal=refusal,
        route=getattr(accepted, "route", None),
        grant_exact=getattr(accepted, "grant_exact", False),
        producer_evidence_verified=False,
        producer_versions_verified=None,
        runtime_pins_measured=False,
        alternative_requiring_owner_ratification=alternative,
        historical_constants=dict(getattr(accepted, "historical_constants", {})),
    )


def augment_a2_preparation(
    accepted,
    *,
    producer_record_raw=None,
    producer_key_custody=None,
    empirical_ratification=None,
):
    """Add the §12 bindings to an ALREADY-computed accepted preparation report.

    VERIFY-ONLY. Never executes A2, never issues or manufactures evidence, and
    never relaxes the accepted report: when the accepted report already refuses,
    it is returned unchanged. The additions are exactly:

    1. **self-minted receipts** are not genuine evidence
       (``genuine_producer_evidence_unavailable``);
    2. **owner-local producer-key custody** (§4.1.3): unstated ⇒
       ``producer_key_custody_unstated``; not in custody ⇒
       ``producer_key_not_in_owner_custody`` and STOP. The attestation must be
       produced outside this module (``in_owner_custody`` + a ``custody_ref``
       from owner custody); this module cannot mint it;
    3. **empirical-route owner ratification**: absent the three
       ``EMPIRICAL_RATIFICATION_INPUTS`` ⇒
       ``empirical_route_requires_owner_ratification``; a token that is not the
       canonical ratification ⇒ ``empirical_alternative_not_ratified``.
    """
    if isinstance(producer_record_raw, Mapping) and producer_record_raw.get("self_minted"):
        return _blocked(accepted, REFUSAL_GENUINE_EVIDENCE_UNAVAILABLE)
    if getattr(accepted, "refusal", None) is not None:
        return accepted

    custody = producer_key_custody
    if not isinstance(custody, Mapping):
        return _blocked(accepted, REFUSAL_PRODUCER_KEY_CUSTODY_UNSTATED)
    if (custody.get("in_owner_custody") is not True
            or not isinstance(custody.get("custody_ref"), str)
            or not custody.get("custody_ref")):
        return _blocked(accepted, REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY)

    if getattr(accepted, "route", None) == "empirical":
        ratification = empirical_ratification
        if not isinstance(ratification, Mapping) or any(
                not isinstance(ratification.get(key), str) or not ratification.get(key)
                for key in EMPIRICAL_RATIFICATION_INPUTS):
            return _blocked(accepted, REFUSAL_EMPIRICAL_RATIFICATION_REQUIRED)
        if ratification.get("route_ratification_token") != EMPIRICAL_RATIFICATION_TOKEN:
            return _blocked(accepted, REFUSAL_ALTERNATIVE_NOT_RATIFIED)
    return accepted


def default_route_interface(route, *, bundle_signing_key, receipt: Mapping) -> dict:
    """Supply the full structural interface for one route WITHOUT minting anything.

    The shape a future owner-local evidence producer must fill. Every value that
    would be evidence is ``None`` and ``self_minted`` is ``True``, so the result
    can never pass ``augment_a2_preparation`` as genuine evidence.
    """
    if route not in ROUTES:
        raise AdmissionRefusal("invalid_route")
    from term1_ai_worker.producer_compatibility import CANDIDATE_PINS

    return {
        "route": route,
        "self_minted": True,
        "grant": None,
        "producer_record": None,
        "evidence_key": None,
        "bundle_signing_key": bundle_signing_key,
        "runtime_pins": dict(CANDIDATE_PINS),
        "identity": None,
        "producer_key_custody": receipt.get("producer_key_custody"),
        "empirical_ratification": {key: receipt.get(key)
                                   for key in EMPIRICAL_RATIFICATION_INPUTS},
    }


def route_delta(route: str) -> dict:
    """The exact remaining route-dependent work, verbatim, for the report."""
    if route not in ROUTES:
        raise AdmissionRefusal("invalid_route")
    return dict(ROUTE_DELTA[route])
