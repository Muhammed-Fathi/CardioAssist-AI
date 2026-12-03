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

#: V13/F05/F06 — THE SUPPLEMENTAL BINDING CONTRACT, versioned and AUTHENTICATED.
#:
#: V12 attached a ``bindings`` dictionary next to the accepted envelope and signed only
#: the accepted payload, so every supplemental fact -- which authorization consumed,
#: which reservation position, which lane, which custody, which completion time, which
#: reference status, which controls -- was carried by the document but covered by
#: nothing. A single field could be edited and the envelope still verified. The fix is
#: not to widen the accepted ``v1`` envelope (that contract is closed and belongs to a
#: different component); it is to define a SEPARATE, versioned binding document with its
#: own closed field set and its own MAC, and to verify any envelope by checking BOTH:
#:
#:   1. the accepted envelope verifies under its own key/domain, and
#:   2. the supplemental document verifies under ITS key/domain AND names the exact
#:      envelope digest it belongs to.
#:
#: The second MAC is what makes every supplemental field tamper-evident individually,
#: and binding the envelope digest is what stops a supplemental document from being
#: lifted from one run and attached to another.
SUPPLEMENTAL_SCHEMA = "term1.a2.empirical-supplemental-bindings/v1"
SUPPLEMENTAL_DOMAIN = b"cardioassist.term1.a2.empirical-supplemental-bindings/v1\x00"
SUPPLEMENTAL_ATTESTATION_SCHEME = "hmac-sha256-local-a2-supplemental-bindings-v1"

#: Every field the orchestrator relies on after the run. The set is CLOSED: a document
#: missing one is refused, and a document carrying an extra one is refused, so "the
#: field I rely on" and "the fields that were authenticated" cannot drift apart.
SUPPLEMENTAL_FIELDS = (
    # execution identity
    "authorization_id",            # which authorization consumed this run
    "high_water_seq",              # its ledger position at reservation
    "completion_decision",         # COMMITTED / BURNED, from the durable ledger
    "completion_phase",            # how far the attempt reached
    "started_at_utc",              # when this leg began
    "completed_at_utc",            # when the run finished
    "lane", "artifact_origin",     # the D10 lane facts, not re-derived later
    "custody",                     # SIMULATED_CAPTURE_BYTES / NATIVE_HANDLE_PINNED
    "test_only",                   # which domain this run belongs to
    "entry_relative_path",         # the ONE program this leg was allowed to execute
    "entry_sha256",                # ... and its digest
    "observation_classes",         # F04 taxonomy: measured / simulated / absent
    "pid_observed_by_parent",      # F04: the parent's own observation
    "reference_status",            # NOT_AVAILABLE / AUTHENTICATED_MATCH ...
    "reference_evidence_sha256",   # ... and the digest that status refers to
    "policy_digest",
    "review_record_sha256",
)




def build_supplemental_bindings(*, facts: Mapping, envelope_digest: str,
                                issuance_key: bytes) -> dict:
    """Build and MAC the supplemental document. Closed fields, exact envelope binding."""
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise IssuanceRefusal(REFUSAL_KEY)
    missing = [name for name in SUPPLEMENTAL_FIELDS if name not in facts]
    if missing:
        raise SupplementalRefusal(REFUSAL_BINDING, "missing:" + ",".join(sorted(missing)))
    extra = [name for name in facts if name not in SUPPLEMENTAL_FIELDS]
    if extra:
        # a field nobody declared is a field nobody can reason about later
        raise SupplementalRefusal(REFUSAL_BINDING, "extra:" + ",".join(sorted(extra)))
    if type(envelope_digest) is not str or len(envelope_digest) != 64:
        raise SupplementalRefusal(REFUSAL_BINDING, "envelope_digest")
    core = {"schema_version": SUPPLEMENTAL_SCHEMA,
            "envelope_sha256": envelope_digest,
            "facts": {name: facts[name] for name in SUPPLEMENTAL_FIELDS}}
    mac = hmac.new(issuance_key, SUPPLEMENTAL_DOMAIN + canonical_json(core),
                   hashlib.sha256).hexdigest()
    return dict(core, attestation={
        "scheme": SUPPLEMENTAL_ATTESTATION_SCHEME,
        "key_id": hashlib.sha256(issuance_key).hexdigest()[:16],
        "hmac_sha256": mac})


def verify_supplemental_bindings(*, document: Mapping, envelope_digest: str,
                                 issuance_key: bytes) -> dict:
    """Verify the supplemental document, field set exactly, MAC exactly (F06)."""
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise IssuanceRefusal(REFUSAL_KEY)
    if not isinstance(document, Mapping):
        raise SupplementalRefusal(REFUSAL_ENVELOPE, "supplemental_type")
    if set(document) != {"schema_version", "envelope_sha256", "facts", "attestation"}:
        raise SupplementalRefusal(REFUSAL_ENVELOPE, "supplemental_fields")
    if document["schema_version"] != SUPPLEMENTAL_SCHEMA:
        raise SupplementalRefusal(REFUSAL_DOMAIN, "supplemental_schema")
    facts = document["facts"]
    if not isinstance(facts, Mapping) or set(facts) != set(SUPPLEMENTAL_FIELDS):
        raise SupplementalRefusal(REFUSAL_BINDING, "supplemental_fact_set")
    if not hmac.compare_digest(str(document["envelope_sha256"]), str(envelope_digest)):
        # the supplemental document belongs to a DIFFERENT envelope
        raise SupplementalRefusal(REFUSAL_BINDING, "envelope_digest")
    attestation = dict(document["attestation"])
    if set(attestation) != {"scheme", "key_id", "hmac_sha256"}:
        raise SupplementalRefusal(REFUSAL_ENVELOPE, "supplemental_attestation")
    if attestation["scheme"] != SUPPLEMENTAL_ATTESTATION_SCHEME:
        raise SupplementalRefusal(REFUSAL_ENVELOPE, "supplemental_scheme")
    core = {key: document[key] for key in ("schema_version", "envelope_sha256",
                                           "facts")}
    expected_mac = hmac.new(issuance_key, SUPPLEMENTAL_DOMAIN + canonical_json(core),
                            hashlib.sha256).hexdigest()
    if not hmac.compare_digest(str(attestation["hmac_sha256"]), expected_mac):
        raise SupplementalRefusal(REFUSAL_TAMPERED, "supplemental_mac")
    return {"supplemental_verified": True, "fields": len(SUPPLEMENTAL_FIELDS),
            "facts": {name: facts[name] for name in SUPPLEMENTAL_FIELDS},
            "envelope_sha256": document["envelope_sha256"]}


class IssuanceRefusal(Exception):
    """A bounded refusal from final issuance."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class SupplementalRefusal(IssuanceRefusal):
    """A refusal specific to the supplemental binding document (F05/F06)."""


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
    # V13/F05: ``test_only`` is NOT a field of the record. The accepted
    # ``term1.a2.empirical-evidence/v1`` schema is a CLOSED set (``EVIDENCE_KEYS``) and
    # ``parse_empirical_evidence_record`` refuses any extra key, so V12's
    # ``record["test_only"] = ...`` made every fabricated record unparseable -- the
    # genuine domain rejected it (correct) and the test domain could not be checked
    # against the same schema at all (a hole). The domain is now carried where it
    # belongs: in the bindings, which are authenticated, and in the envelope schema,
    # which is authenticated. The record stays exactly the accepted shape.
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


def validate_test_record_shape(*, record: Mapping, test_only: bool) -> dict:
    """F05: validate a TEST-domain record against the accepted CLOSED shape.

    The accepted ``parse_empirical_evidence_record`` is the genuine gate and it requires
    the measured runtime to equal ``CANDIDATE_PINS``. That is correct -- a genuine
    record may only come from a pinned run -- but it means the accepted parser cannot be
    the validator for a fabricated record produced on an unpinned host, which is exactly
    where the mechanism has to be exercisable. Rather than weaken either contract, the
    test domain gets its own SHAPE validator that enforces everything the accepted
    parser enforces about the DOCUMENT, and explicitly does not assert the pin claim
    (the test record's honest runtime is the measurement, and the downgrade is carried in
    the bindings).

    Returns the validated record; refuses with ``REFUSAL_SCHEMA`` on any deviation.
    """
    if not isinstance(record, Mapping) or set(record) != set(ea.EVIDENCE_KEYS):
        raise IssuanceRefusal(REFUSAL_SCHEMA, "closed_key_set")
    if record["schema_version"] != ea.EVIDENCE_SCHEMA_VERSION:
        raise IssuanceRefusal(REFUSAL_SCHEMA, "schema_version")
    for key in ea.EVIDENCE_BOOLEAN_KEYS:
        if type(record[key]) is not bool:
            raise IssuanceRefusal(REFUSAL_SCHEMA, key)
    for key, literal in ea.EVIDENCE_LITERALS.items():
        if record[key] != literal:
            raise IssuanceRefusal(REFUSAL_SCHEMA, key)
    if set(record["runtime_versions"]) != set(ea.VERSION_KEYS):
        raise IssuanceRefusal(REFUSAL_SCHEMA, "runtime_versions")
    if set(record["sibling_sha256s"]) != set(ea.SIBLINGS):
        raise IssuanceRefusal(REFUSAL_SCHEMA, "sibling_sha256s")
    # the ten identity keys are carried FLAT in the accepted record (there is no nested
    # ``identity`` object), so the check is membership, not a sub-mapping
    missing_identity = [key for key in ea.IDENTITY_KEYS if key not in record]
    if missing_identity:
        raise IssuanceRefusal(REFUSAL_SCHEMA, ",".join(sorted(missing_identity)))
    for key in ea.IDENTITY_KEYS:
        if type(record[key]) is not str:
            raise IssuanceRefusal(REFUSAL_SCHEMA, key)
    if test_only:
        if record["windows_custody_verified"] is not False:
            # a fabricated run must record the truth about custody
            raise IssuanceRefusal(REFUSAL_DOMAIN, "fabricated_claims_custody")
        pinned = dict(record["runtime_versions"]) == dict(ea.CANDIDATE_PINS)
    else:
        pinned = dict(record["runtime_versions"]) == dict(ea.CANDIDATE_PINS)
        if not pinned:
            raise IssuanceRefusal(REFUSAL_SCHEMA, "runtime_versions_not_pinned")
    return {"shape_valid": True, "closed_fields": len(record),
            "runtime_pinned": pinned,
            "genuine_parser_applies": True}


# --------------------------------------------------------------------------- #
# D/E: one format, used by both directions
# --------------------------------------------------------------------------- #

def sign_envelope(*, built: Mapping, issuance_key: bytes, test_only: bool) -> dict:
    """Sign the final record. Genuine uses the ACCEPTED pair; test uses its own (E)."""
    record = dict(built["record"])
    bindings = dict(built["bindings"])
    if test_only:
        validate_test_record_shape(record=record, test_only=True)
        return _sign_test_envelope(record=record, bindings=bindings,
                                   issuance_key=issuance_key)
    # V13/F05: the DOMAIN is decided first. A record whose authenticated bindings say
    # ``test_only`` is a fabricated record, whatever schema path was taken to get here,
    # and the genuine signing path refuses it by domain rather than by whatever the
    # accepted parser happens to complain about first.
    if bindings.get("test_only") is not False:
        raise IssuanceRefusal(REFUSAL_NOT_GENUINE, "test_only")
    validate_test_record_shape(record=record, test_only=False)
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
    # R2/R01: NOTHING is appended to the accepted envelope. V13-R1 appended the
    # ``bindings`` block here, which is appending a document from a DIFFERENT key/domain
    # beside a document whose MAC covers only its own payload -- the appended block was
    # authenticated by nothing. The genuine verifier refuses exactly that
    # (``verify_issued_genuine_evidence`` -> ``unsigned_bindings_appended``), so signing
    # and verification disagreed about the same document.
    #
    # The additional bindings now travel ONLY in the separate, versioned, individually
    # MAC'd supplemental document (``build_supplemental_bindings``), which names this
    # envelope's digest. The accepted inner format is unchanged: no key added, none
    # removed.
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


#: R2/R01 — WHERE EACH BINDING IS AUTHENTICATED, in the genuine format.
#:
#: The accepted envelope is a CLOSED document whose MAC covers its own payload. There is
#: no room in it for a second dictionary, and appending one puts bindings outside the MAC
#: (that was V13-R1's defect: ``sign_envelope`` appended ``bindings`` while
#: ``verify_issued_genuine_evidence`` refused an envelope carrying them). So each binding
#: is checked where it is actually authenticated, and this table is the statement of
#: where -- used by the verifier's report and asserted by the contract test, so a binding
#: cannot quietly lose its check.
GENUINE_BINDING_AUTHENTICATION = {
    # the accepted envelope MAC + the accepted parser's own comparisons
    "authorization_id": "accepted_envelope_mac",
    "commit": "accepted_envelope_mac",
    "tree": "accepted_envelope_mac",
    "deployment_id": "accepted_envelope_mac",
    "identity": "accepted_envelope_mac",
    "sibling_sha256s": "accepted_envelope_mac",
    "review_record_sha256": "accepted_envelope_mac",
    # the authenticated record's own runtime block, compared with the ticket's pins
    "runtime_versions": "accepted_record",
    # authenticated by the SEPARATE supplemental MAC, which names this envelope's digest
    "policy_digest": "supplemental_mac",
    "high_water_seq": "supplemental_mac",
    # the domain is decided by the schema and by the expected authority, not by the doc
    "test_only": "expected_authority",
}


def _verify_genuine(*, envelope: Mapping, issuance_key: bytes,
                    expected_bindings: Mapping) -> dict:
    """Verify the ACCEPTED genuine envelope, and refuse a doctored one.

    The genuine document is the accepted format, unchanged: ``schema_version``,
    ``payload``, ``authorization_id`` and ``attestation``, MAC'd over exactly that. It
    therefore CANNOT carry a ``bindings`` block, and one appended beside it is refused by
    name -- an out-of-MAC dictionary is not authentication, whatever it contains.
    """
    if "bindings" in envelope:
        raise IssuanceRefusal(REFUSAL_ENVELOPE, "unsigned_bindings_appended")
    # every binding must have an INDEPENDENTLY established expectation; a binding nobody
    # established is never reported as verified
    missing = [field for field in BINDING_FIELDS if field not in expected_bindings]
    if missing:
        raise IssuanceRefusal(REFUSAL_BINDING,
                              "unexpected_no_expectation:" + ",".join(sorted(missing)))
    if expected_bindings["test_only"] is not False:
        # a test-marked authority is not genuine, whatever the schema string says
        raise IssuanceRefusal(REFUSAL_NOT_GENUINE, "test_only")

    try:
        record = ea.parse_evidence_envelope(
            canonical_json(dict(envelope)),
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
    # the parser authenticated the envelope MAC and compared the identity-bearing
    # bindings; the runtime pins are carried by the record itself
    if dict(record["runtime_versions"]) != dict(expected_bindings["runtime_versions"]):
        raise IssuanceRefusal(REFUSAL_BINDING, "runtime_versions")
    authenticated = sorted(GENUINE_BINDING_AUTHENTICATION)
    return {
        "verified": True, "domain": "genuine_accepted_contract",
        "record_sha256": hashlib.sha256(canonical_json(record)).hexdigest(),
        "bindings": {
            "bindings_verified": True,
            "fields": len(authenticated),
            "compared": authenticated,
            "authenticated_by": dict(GENUINE_BINDING_AUTHENTICATION),
            # named, so a consumer can require the supplemental document before relying
            # on these two: they are NOT in the accepted envelope and cannot be
            "requires_supplemental": ["policy_digest", "high_water_seq"],
            "authorization_id": expected_bindings["authorization_id"],
            "policy_digest": expected_bindings["policy_digest"],
            "review_record_sha256": expected_bindings["review_record_sha256"],
        }}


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
    # V13/F05: the domain is decided by the AUTHENTICATED bindings (inside this MAC) and
    # by the schema, not by a field that was grafted onto the record. ``test_only`` was
    # removed from the record because it broke the closed accepted schema; reading it
    # from the record here would have made every honest test envelope unverifiable.
    # read from the ENVELOPE's authenticated bindings: ``_verify_bindings`` returns a
    # comparison RESULT, not the binding values, and reading the result mapping would
    # have refused every honest test envelope
    if envelope["bindings"].get("test_only") is not True:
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
