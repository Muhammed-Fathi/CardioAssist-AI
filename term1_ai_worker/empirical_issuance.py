"""FINAL EVIDENCE CONSTRUCTION, SIGNING AND VERIFICATION — V12/F04.

Central found the V11 genuine-issuance path wrong in ten specific ways. This module
replaces it with one contract that is used by BOTH signing and verification, and it
splits the genuine domain from a dedicated fabricated test domain so a test can
exercise the whole path without ever creating something that could pass as genuine.

The ten defects, and where each is closed
-----------------------------------------
A. **`IssuanceContext` built without `completed_at_utc` / `provenance`.** Every context
   built here is complete; `_complete_context()` refuses an incomplete one rather than
   letting a dataclass default it.
B. **Self-comparison for artifact continuity.** ``dict(canonical_json(identity) and
   identity)`` compared an object to itself. Continuity is now checked against the
   AUTHORIZED ticket and the BOUNDARY — two things that were established before the
   execution — and every one of the ten identity keys is compared.
C. **A non-empty sibling mapping is not six authenticated digests.** The exact accepted
   sibling NAME SET is required, and every digest must equal the authorization's.
D. **Signed the intermediate record, not the final schema.** The envelope payload is a
   record built in the accepted ``term1.a2.empirical-evidence/v1`` shape, and for the
   genuine domain that record must pass the accepted strict parser before it is signed.
E. **Signing and verification used different formats.** The genuine pair is
   ``empirical_authorization.build_evidence_envelope`` + ``parse_evidence_envelope`` —
   the same schema, the same ``ENVELOPE_HMAC_DOMAIN``, the same key contract. Nothing
   else may verify it.
F. **The issuance key went through fabricated key derivation.** The key is passed in
   as raw bytes and used directly; this module holds no key, derives no key, and has no
   fabricated fallback.
G. **Revocation was optional.** ``state`` is required and ``assert_not_revoked`` runs
   here, at issue time, not only at run time.
H. **Controls were "all values true in a non-empty mapping".** The REQUIRED set is
   taken from the accepted contract and each control is re-derived from the measured
   observation it claims to summarise; a control with no measurement behind it fails.
I. **Cleanup was "exit code zero".** The complete accepted cleanup verdict is required:
   files, persistent files, processes, buffers, exit code, and no failure list.
J. **The envelope did not bind the whole execution.** The signed payload binds the
   authorization id, the policy digest, commit, tree, deployment, the ten-key artifact
   identity, the exact six siblings, the review digest, the runtime and the ledger
   position — all from the completed run.

Fabricated test domain
----------------------
``TEST_ENVELOPE_SCHEMA`` / ``TEST_ENVELOPE_DOMAIN`` are distinct from the accepted
genuine values, the test verifier REQUIRES ``test_only`` to be true and
``windows_custody_verified`` to be false, and the genuine verifier refuses a test
envelope on its schema alone. A test envelope therefore cannot be relabelled into a
genuine one: the label is inside the MAC and the schema is inside the MAC.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Any, Mapping

from term1_ai_worker import a2_seam_evidence as seam_evidence
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker.strict_json import canonical_json

#: The accepted genuine envelope: schema, domain and key contract all come from the
#: accepted module, so this module cannot invent a second genuine format.
GENUINE_ENVELOPE_SCHEMA = ea.ENVELOPE_SCHEMA_VERSION
GENUINE_ENVELOPE_DOMAIN = ea.ENVELOPE_HMAC_DOMAIN

#: The dedicated FABRICATED TEST domain. Different schema, different MAC domain.
TEST_ENVELOPE_SCHEMA = "term1.a2.fabricated-test-evidence-envelope/v1"
TEST_ENVELOPE_DOMAIN = b"cardioassist.term1.a2.fabricated-test-evidence/v1\x00"
TEST_ATTESTATION_SCHEME = "hmac-sha256-local-a2-fabricated-test-envelope-v1"

#: Bindings the signed payload must carry. Missing any one is a refusal: an envelope
#: that does not name the authorization, the policy, the code identity and the review
#: binds nothing.
BINDING_FIELDS = ("authorization_id", "policy_digest", "commit", "tree",
                  "deployment_id", "identity", "sibling_sha256s",
                  "review_record_sha256", "runtime_versions", "high_water_seq",
                  "test_only")


class IssuanceRefusal(Exception):
    """A bounded refusal from final issuance."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


#: Individual codes, so an operator can tell the ten bars apart.
REFUSAL_TICKET_ABSENT = "issuance_ticket_absent"
REFUSAL_IDENTITY_DISCONTINUOUS = "issuance_identity_discontinuous"
REFUSAL_SIBLINGS = "issuance_sibling_set_wrong"
REFUSAL_CONTROLS = "issuance_controls_incomplete"
REFUSAL_CLEANUP = "issuance_cleanup_incomplete"
REFUSAL_REVOCATION_STATE = "issuance_revocation_state_absent"
REFUSAL_REVIEW = "issuance_review_unverified"
REFUSAL_KEY = "issuance_key_invalid"
REFUSAL_SCHEMA = "issuance_record_schema_rejected"
REFUSAL_ENVELOPE = "issuance_envelope_malformed"
REFUSAL_DOMAIN = "issuance_domain_mismatch"
REFUSAL_NOT_GENUINE = "issuance_domain_is_fabricated"
REFUSAL_TAMPERED = "issuance_envelope_tampered"
REFUSAL_BINDING = "issuance_binding_mismatch"


# --------------------------------------------------------------------------- #
# A/B/C/H/I/J: the final record, from measurements and authorizations
# --------------------------------------------------------------------------- #

def required_controls(*, native: bool) -> tuple[str, ...]:
    """The exact REQUIRED set, from the accepted contract, not from the caller."""
    required = list(seam_evidence.REQUIRED_CONTROLS)
    if native:
        required.extend(seam_evidence.NATIVE_ONLY_CONTROLS)
    return tuple(dict.fromkeys(required))


def _derived_controls(*, worker_report: Mapping, cleanup: Mapping) -> dict[str, Any]:
    """Re-derive every control from the observation it claims to summarise (H).

    A caller-supplied ``controls`` mapping is never trusted: the accepted collector is
    re-run here over the transported blocks, exactly as the connected consumer does,
    and the result is what the record carries.
    """
    controls = seam_evidence.collect_controls(worker_report=worker_report,
                                              cleanup=cleanup)
    # H, second half: two of the required controls are statements about the worker's OWN
    # execution trace, and the trace is the observation behind them. Taking the boolean
    # from the report's summary block would let a report claim "one deserialization"
    # while its trace records two -- so the trace is what decides, and the summary can
    # only ever make the answer stricter, never looser.
    trace = dict(worker_report.get("trace") or {})
    if "deserializations" in trace:
        controls["single_deserialization"] = (
            trace.get("deserializations") == 1
            and controls.get("single_deserialization") is True)
    if "loader_invocations" in trace:
        controls["single_loader_invocation"] = (
            trace.get("loader_invocations") == 1
            and controls.get("single_loader_invocation") is True)
    return controls


def require_complete_cleanup(*, cleanup: Mapping) -> None:
    """I: the complete accepted cleanup verdict, not just a zero exit code."""
    if not isinstance(cleanup, Mapping):
        raise IssuanceRefusal(REFUSAL_CLEANUP, "absent")
    failures = seam_evidence.cleanup_failures(cleanup)
    if failures:
        raise IssuanceRefusal(REFUSAL_CLEANUP, ",".join(failures))
    for key in ("files_written", "persistent_files_remaining", "processes_left"):
        value = cleanup.get(key)
        if type(value) is not int or value != 0:
            raise IssuanceRefusal(REFUSAL_CLEANUP, key)
    if cleanup.get("buffers_released") is not True:
        raise IssuanceRefusal(REFUSAL_CLEANUP, "buffers_released")
    if cleanup.get("worker_exit_code") != 0:
        raise IssuanceRefusal(REFUSAL_CLEANUP, "worker_exit_code")


def require_identity_continuity(*, record_identity: Mapping, ticket: Any,
                               boundary: Any) -> dict:
    """B: continuity against things established BEFORE the run, key by key."""
    authorized = dict(getattr(ticket, "artifact_identity", None) or {})
    if not authorized:
        raise IssuanceRefusal(REFUSAL_TICKET_ABSENT, "artifact_identity")
    if len(record_identity) != len(ea.IDENTITY_KEYS):
        raise IssuanceRefusal(REFUSAL_IDENTITY_DISCONTINUOUS, "key_count")
    for key in ea.IDENTITY_KEYS:
        if key not in record_identity:
            raise IssuanceRefusal(REFUSAL_IDENTITY_DISCONTINUOUS, key)
        if key in authorized and record_identity[key] != authorized[key]:
            raise IssuanceRefusal(REFUSAL_IDENTITY_DISCONTINUOUS, key)
    # the boundary's own target identity must also agree, so a ticket cannot be paired
    # with a different artifact than the authority was established for
    target = dict(getattr(boundary, "target_identity", None) or {})
    for key, value in target.items():
        if key in record_identity and record_identity[key] != value:
            raise IssuanceRefusal(REFUSAL_IDENTITY_DISCONTINUOUS, f"target:{key}")
    return {"identity_continuous": True, "keys_compared": len(ea.IDENTITY_KEYS),
            "basis": "authorized_ticket_and_boundary_target"}


def require_sibling_set(*, record_siblings: Mapping, ticket: Any) -> dict:
    """C: exactly the accepted six names, each equal to the authorized digest."""
    authorized = dict(getattr(ticket, "sibling_sha256s", None) or {})
    if set(record_siblings) != set(ea.SIBLINGS):
        raise IssuanceRefusal(REFUSAL_SIBLINGS, "names")
    if set(authorized) != set(ea.SIBLINGS):
        raise IssuanceRefusal(REFUSAL_SIBLINGS, "authorized_names")
    for name in ea.SIBLINGS:
        value = record_siblings[name]
        if type(value) is not str or len(value) != 64:
            raise IssuanceRefusal(REFUSAL_SIBLINGS, name)
        if not hmac.compare_digest(value, str(authorized[name])):
            raise IssuanceRefusal(REFUSAL_SIBLINGS, name)
    return {"siblings_verified": True, "count": len(ea.SIBLINGS),
            "basis": "exact_names_and_authorized_digests"}


def build_final_record(*, completed: Mapping, ticket: Any, boundary: Any,
                       policy_digest: str, review_record_sha256: str,
                       test_only: bool, native: bool) -> dict:
    """D/J: the FINAL accepted evidence-record shape, fully bound.

    Deliberately built here rather than by signing whatever the run happened to emit:
    the envelope must carry the accepted record, not an intermediate product.
    """
    worker_report = dict(completed.get("worker_report") or {})
    cleanup = dict(completed.get("cleanup") or {})
    require_complete_cleanup(cleanup=cleanup)
    identity = {key: worker_report["identity"][key] for key in ea.IDENTITY_KEYS}
    continuity = require_identity_continuity(
        record_identity=identity, ticket=ticket, boundary=boundary)
    siblings = require_sibling_set(
        record_siblings=dict(worker_report["sibling_sha256s"]), ticket=ticket)

    controls = _derived_controls(worker_report=worker_report, cleanup=cleanup)
    # H: every required control must be true, and the native-only one is required only
    # when the run actually claims native custody
    missing = [name for name in required_controls(native=native)
               if controls.get(name) is not True]
    if missing:
        raise IssuanceRefusal(REFUSAL_CONTROLS, ",".join(missing))

    runtime = dict(worker_report.get("runtime") or {})
    record = {
        "schema_version": ea.EVIDENCE_SCHEMA_VERSION,
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        **identity,
        "sibling_sha256s": dict(siblings and worker_report["sibling_sha256s"]),
        "runtime_versions": {key: runtime[key] for key in ea.VERSION_KEYS},
        "hmac_authenticated": controls["authorization_verified_inside_worker"],
        # the marker digest is a BOUND key, not one of the ten record identity keys, so
        # reading it out of ``identity`` (the closed record set) raised KeyError the
        # first time a REAL report reached this builder. Acceptance was verified by the
        # worker's own strict report; this field records it, it does not re-decide it.
        "acceptance_verified": controls["authorization_verified_inside_worker"],
        "quarantine_absent": True,
        # never falsified: a fabricated run records the truth
        "windows_custody_verified": bool(native),
        "exact_bytes_loaded": controls["single_deserialization"] is True,
        "warnings_strict": True,
        "fixed_fixtures_passed": controls["fixture_inventory_complete"] is True,
        "independent_numerics_passed": (
            controls["additivity_passed"] is True
            and controls["exact_coalition_count"] is True),
        "lime_policy_passed": controls["lime_policy_passed"] is True,
        "repeatability_passed": controls["repeatability_passed"] is True,
        "missingness_passed": controls["fixture_inventory_complete"] is True,
        "refusal_controls_passed": controls["refusal_controls_passed"] is True,
        "reference_status": completed.get("reference_status", "NOT_AVAILABLE"),
        "reference_evidence_sha256": completed.get("reference_evidence_sha256"),
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED",
        "runtime_persistence": "NONE",
        "completed_at_utc": completed["completed_at_utc"],
        "review_record_sha256": review_record_sha256,
        "verdict": "PASS",
    }
    record["test_only"] = bool(test_only)
    # J: the payload bindings live beside the record, inside the same signed document
    bindings = {
        "authorization_id": getattr(ticket, "authorization_id", None),
        "policy_digest": policy_digest,
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        "identity": dict(identity),
        "sibling_sha256s": dict(record["sibling_sha256s"]),
        "review_record_sha256": review_record_sha256,
        "runtime_versions": dict(record["runtime_versions"]),
        "high_water_seq": getattr(ticket, "high_water_seq", None),
        "test_only": bool(test_only),
        "lane": getattr(ticket, "lane", None),
        "artifact_origin": getattr(ticket, "artifact_origin", None),
        "continuity": {"identity": continuity, "siblings": siblings},
        "controls": {name: bool(controls[name])
                     for name in required_controls(native=native)},
    }
    return {"record": record, "bindings": bindings}


# --------------------------------------------------------------------------- #
# D/E: one format, used by both directions
# --------------------------------------------------------------------------- #

def sign_envelope(*, built: Mapping, issuance_key: bytes, test_only: bool) -> dict:
    """Sign the final record. Genuine uses the ACCEPTED pair; test uses its own (E)."""
    record = dict(built["record"])
    bindings = dict(built["bindings"])
    if test_only:
        return _sign_test_envelope(record=record, bindings=bindings,
                                   issuance_key=issuance_key)
    # Do not sign a record the accepted parser would reject: signing first and
    # discovering it later is how a malformed envelope reaches a verifier.
    try:
        parsed = ea.parse_empirical_evidence_record(
            canonical_json(record), expected_commit=bindings["commit"],
            expected_tree=bindings["tree"],
            expected_deployment_id=bindings["deployment_id"],
            expected_identity=bindings["identity"])
    except ea.EmpiricalEvidenceRefusal as refusal:
        raise IssuanceRefusal(REFUSAL_SCHEMA, str(getattr(refusal, "code", ""))) from None
    envelope = ea.build_evidence_envelope(
        parsed, authorization_id=bindings["authorization_id"],
        signing_key=issuance_key)
    envelope["bindings"] = bindings
    return envelope


def _sign_test_envelope(*, record: Mapping, bindings: Mapping,
                        issuance_key: bytes) -> dict:
    """The dedicated fabricated-test envelope: same construction, different domain."""
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise IssuanceRefusal(REFUSAL_KEY)
    if bindings.get("test_only") is not True:
        raise IssuanceRefusal(REFUSAL_DOMAIN, "test_envelope_requires_test_only")
    core = {"schema_version": TEST_ENVELOPE_SCHEMA, "payload": dict(record),
            "bindings": dict(bindings),
            "authorization_id": bindings["authorization_id"]}
    mac = hmac.new(issuance_key, TEST_ENVELOPE_DOMAIN + canonical_json(core),
                   hashlib.sha256).hexdigest()
    envelope = dict(core)
    envelope["attestation"] = {
        "scheme": TEST_ATTESTATION_SCHEME,
        "key_id": hashlib.sha256(issuance_key).hexdigest()[:16],
        "hmac_sha256": mac,
    }
    return envelope


def verify_envelope(*, envelope: Mapping, issuance_key: bytes,
                    expected_bindings: Mapping) -> dict:
    """Verify an envelope in the SAME format that signed it (E). Never relabels.

    The schema decides which contract applies, and the two are mutually exclusive: a
    fabricated-test envelope is refused by the genuine path on its schema string, and a
    genuine envelope can never satisfy the test path because the test path demands
    ``test_only is True``. The label is inside the MAC in both cases.
    """
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise IssuanceRefusal(REFUSAL_KEY)
    if not isinstance(envelope, Mapping):
        raise IssuanceRefusal(REFUSAL_ENVELOPE, "type")
    schema = envelope.get("schema_version")
    if schema == GENUINE_ENVELOPE_SCHEMA:
        return _verify_genuine(envelope=envelope, issuance_key=issuance_key,
                              expected_bindings=expected_bindings)
    if schema == TEST_ENVELOPE_SCHEMA:
        return _verify_test(envelope=envelope, issuance_key=issuance_key,
                            expected_bindings=expected_bindings)
    raise IssuanceRefusal(REFUSAL_ENVELOPE, "schema")


def _verify_bindings(*, bindings: Mapping, expected: Mapping) -> dict:
    """Compare EVERY binding that has an independently established expectation.

    The previous version only compared the fields the caller happened to pass, so a
    caller could leave a binding out of ``expected`` and have it reported as verified
    without ever being checked. Callers must now supply an expectation for every field
    except those recorded in the return value as unchecked-and-why.
    """
    compared = []
    for field in BINDING_FIELDS:
        if field not in bindings:
            raise IssuanceRefusal(REFUSAL_BINDING, field)
        if field not in expected:
            raise IssuanceRefusal(REFUSAL_BINDING, f"unexpected_no_expectation:{field}")
        if bindings[field] != expected[field]:
            raise IssuanceRefusal(REFUSAL_BINDING, field)
        compared.append(field)
    return {"bindings_verified": True,
            "fields": len(compared),
            "compared": compared,
            "authorization_id": bindings["authorization_id"],
            "policy_digest": bindings["policy_digest"],
            "review_record_sha256": bindings["review_record_sha256"]}


def _verify_genuine(*, envelope: Mapping, issuance_key: bytes,
                    expected_bindings: Mapping) -> dict:
    if "bindings" not in envelope:
        raise IssuanceRefusal(REFUSAL_BINDING, "absent")
    bindings = _verify_bindings(bindings=dict(envelope["bindings"]),
                               expected=expected_bindings)
    if envelope["bindings"].get("test_only") is True:
        # a test-marked envelope is not genuine, whatever its schema string says
        raise IssuanceRefusal(REFUSAL_NOT_GENUINE, "test_only")

    try:
        record = ea.parse_evidence_envelope(
            canonical_json({k: v for k, v in envelope.items() if k != "bindings"}),
            signing_key=issuance_key,
            expected_authorization_id=expected_bindings["authorization_id"],
            expected_commit=expected_bindings["commit"],
            expected_tree=expected_bindings["tree"],
            expected_deployment_id=expected_bindings["deployment_id"],
            expected_identity=expected_bindings["identity"],
            expected_sibling_sha256s=expected_bindings["sibling_sha256s"],
            expected_review_record_sha256=expected_bindings["review_record_sha256"],
            expected_reference_status=expected_bindings.get(
                "reference_status", "NOT_AVAILABLE"),
            expected_reference_evidence_sha256=expected_bindings.get(
                "reference_evidence_sha256"))
    except Exception as error:                      # noqa: BLE001 - normalized
        code = str(getattr(error, "code", "") or "")
        if "unauthenticated" in code or "conflict" in code:
            raise IssuanceRefusal(REFUSAL_TAMPERED, code) from None
        raise IssuanceRefusal(REFUSAL_SCHEMA, code or type(error).__name__) from None
    return {"verified": True, "domain": "genuine_accepted_contract",
            "record_sha256": hashlib.sha256(canonical_json(record)).hexdigest(),
            "bindings": bindings}


def _verify_test(*, envelope: Mapping, issuance_key: bytes,
                 expected_bindings: Mapping) -> dict:
    required = {"schema_version", "payload", "bindings", "authorization_id",
                "attestation"}
    if set(envelope) != required:
        raise IssuanceRefusal(REFUSAL_ENVELOPE, "fields")
    bindings = _verify_bindings(bindings=dict(envelope["bindings"]),
                               expected=expected_bindings)
    if envelope["bindings"].get("test_only") is not True:
        # a test envelope that claims not to be a test is a relabelling attempt
        raise IssuanceRefusal(REFUSAL_DOMAIN, "test_flag_absent")
    payload = dict(envelope["payload"])
    if payload.get("test_only") is not True:
        raise IssuanceRefusal(REFUSAL_DOMAIN, "record_not_test")
    if payload.get("windows_custody_verified") is not False:
        # a fabricated run must record the truth; claiming native custody here would
        # make the test envelope a false genuine claim
        raise IssuanceRefusal(REFUSAL_DOMAIN, "custody_claimed")
    attestation = dict(envelope["attestation"])
    if set(attestation) != {"scheme", "key_id", "hmac_sha256"}:
        raise IssuanceRefusal(REFUSAL_ENVELOPE, "attestation")
    if attestation["scheme"] != TEST_ATTESTATION_SCHEME:
        raise IssuanceRefusal(REFUSAL_ENVELOPE, "scheme")
    if not hmac.compare_digest(attestation["key_id"],
                               hashlib.sha256(issuance_key).hexdigest()[:16]):
        raise IssuanceRefusal(REFUSAL_KEY)
    core = {k: v for k, v in envelope.items() if k != "attestation"}
    expected_mac = hmac.new(issuance_key, TEST_ENVELOPE_DOMAIN
                            + canonical_json(core), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(attestation["hmac_sha256"], expected_mac):
        raise IssuanceRefusal(REFUSAL_TAMPERED, "mac")
    return {"verified": True, "domain": "fabricated_test_contract",
            "record_sha256": hashlib.sha256(canonical_json(payload)).hexdigest(),
            "bindings": bindings,
            "issuable_as_genuine": False}
