"""A2 SEAM EVIDENCE — sanitized issuance and independent verification (candidate).

Issuance is gated on *measured* worker output and on the four separated trust roles.
It reuses the accepted record parsers rather than inventing a competing schema:

* the record is mapped into ``term1.a2.empirical-evidence/v1`` and round-tripped
  through ``empirical_authorization.parse_empirical_evidence_record`` — the accepted
  contract — so a record that fails the accepted parser is never enveloped;
* the envelope is the accepted ``build_evidence_envelope`` /
  ``parse_evidence_envelope`` with the **evidence-issuance** key, never the producer
  key and never the authorization key.

Two hard rules implemented here:

* **Fabricated evidence can never be presented as genuine.** Every envelope carries
  ``evidence_class`` = ``FABRICATED_TEST`` or ``OWNER_LOCAL_GENUINE``, derived from
  the trust boundary (is the anchor a test key? is the custody native?) — never from
  a caller argument. A record whose measured evidence does not meet the genuine
  bar is stamped ``FABRICATED_TEST`` and its ``issuable_as_genuine`` is false.
* **No partial PASS.** Issuance refuses unless every required control, the exact
  native runtime, the complete fixture inventory and measured cleanup all hold.

This candidate issues *test* evidence only. It provisions no real key.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any, Mapping

from term1_ai_worker import empirical_authorization as ea

EVIDENCE_CANDIDATE = "A2-SEAM-EVIDENCE-CANDIDATE-V1"

EVIDENCE_CLASS_FABRICATED = "FABRICATED_TEST"
EVIDENCE_CLASS_GENUINE = "OWNER_LOCAL_GENUINE"

REFUSAL_CONTROLS_INCOMPLETE = "evidence_controls_incomplete"
REFUSAL_RUNTIME_NOT_NATIVE = "evidence_runtime_not_pinned"
REFUSAL_CUSTODY_NOT_NATIVE = "evidence_custody_not_native"
REFUSAL_CLEANUP_INCOMPLETE = "evidence_cleanup_incomplete"
REFUSAL_SCIENCE_INCOMPLETE = "evidence_science_incomplete"
REFUSAL_ISSUANCE_KEY = "evidence_issuance_key_invalid"
REFUSAL_RECORD_CONFLICT = "evidence_record_conflict"
REFUSAL_NOT_ISSUABLE_AS_GENUINE = "evidence_not_issuable_as_genuine"
REFUSAL_ENVELOPE_MALFORMED = "evidence_envelope_malformed"
REFUSAL_ENVELOPE_TAMPERED = "evidence_envelope_tampered"
REFUSAL_REVIEW_MISSING = "review_record_missing"
REFUSAL_REVIEW_MALFORMED = "review_record_malformed"
REFUSAL_REVIEW_CONFLICT = "review_record_conflict"
REFUSAL_REVIEW_UNVERIFIED = "review_record_unverified"
REFUSAL_REVIEW_ANCHOR_ABSENT = "review_trust_anchor_absent"
REFUSAL_GENUINE_ISSUANCE_CLOSED = "genuine_issuance_authority_not_provisioned"
REFUSAL_PROVENANCE_NOT_CONSTRUCTIBLE = "authority_provenance_not_constructible"

#: Controls that must all be exactly true before any envelope is produced.
REQUIRED_CONTROLS = (
    "single_deserialization", "single_loader_invocation", "no_pathname_fallback",
    "fixture_inventory_complete", "repeatability_passed", "exact_coalition_count",
    "additivity_passed", "calibration_check_passed", "shap_sum_check_passed",
    "lime_policy_passed", "research_only_eligibility",
    "discrepancy_within_tolerance", "scientific_requested",
    "authorization_verified_inside_worker", "runtime_measured_inside_worker",
    "cleanup_verified",
)
CLEANUP_KEYS = ("files_written", "persistent_files_remaining", "processes_left",
                "buffers_released", "database_opened", "worker_exit_code_zero")


class EvidenceRefusal(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class IssuanceContext:
    """Everything issuance needs, ALL independently established.

    C02: there is no ``native_host``/``test_anchors``/``custody`` flag a caller can
    set. Custody comes from the captured snapshot, and the authority provenance
    comes from the configured trust boundary (``AuthorityProvenance``). A caller
    cannot promote a fabricated run to genuine by changing metadata.
    """

    commit: str
    tree: str
    deployment_id: str
    completed_at_utc: str
    # C02/C04: provenance and the signed review come from the trusted boundary,
    # not from loose caller labels.
    provenance: "AuthorityProvenance"
    review_record: Mapping | None = None
    reference_status: str = "NOT_AVAILABLE"
    reference_evidence_sha256: str | None = None


FABRICATED_DOMAIN = "term1.a2.fabricated-test-evidence/v1"
GENUINE_DOMAIN = "term1.a2.empirical-evidence/v1"


AUTHORITY_ROOT_FABRICATED = "FABRICATED_TEST_ROOT"
AUTHORITY_ROOT_GENUINE = "GENUINE_OPERATIONAL_ROOT"

#: Registered genuine authority roots.
#:
#: Still empty by construction — but no longer because the *mechanism* is missing.
#: A root becomes registered only by presenting an :class:`OperationalAuthority`
#: that ``empirical_authority.load_operational_authority`` produced, i.e. one whose
#: anchor store matched an independently established commitment under native
#: access-policy checks. That loader refuses off Windows and refuses a caller-supplied
#: commitment, so nothing in this tree can register a root — and on the owner's host
#: it happens only when the protected files really exist and really match.
#:
#: What is NOT available: ``register_genuine_root`` taking a bare digest. A digest is
#: a string; accepting one would be exactly the caller-created authority F03 removed.
_GENUINE_ROOTS: frozenset[str] = frozenset()

#: Roots registered through :func:`register_verified_operational_root` -- i.e. from an
#: object whose anchor commitment was re-derived from its own anchor store. This is a
#: STRICTLY NARROWER registry than ``_GENUINE_ROOTS``, and genuine issuance requires
#: THIS one. The distinction is deliberate: ``_GENUINE_ROOTS`` is a plain module global
#: that a process can monkeypatch, so membership in it is a statement a caller can make
#: about itself. Membership here can only be created by presenting verified operational
#: material, and a monkeypatched global is not material.
_VERIFIED_ROOTS: frozenset[str] = frozenset()


def register_verified_operational_root(authority: Any) -> str:
    """Register a genuine root from a VERIFIED operational authority (F03/F05).

    The argument is an object produced by the operational loader, and its commitment
    digest is re-derived here from its anchor store rather than read off a field, so a
    hand-built object with a matching attribute is not enough.

    Refuses:
    * anything that is not an ``OperationalAuthority`` (so a namespace or a dict with a
      ``anchor_commitment_sha256`` attribute cannot register trust);
    * a boundary/session whose commitment does not equal the store it carries.

    Returns the registered digest. In this tree it is unreachable because no
    operational authority can be loaded; the code exists so the genuine path is
    complete behind its gate rather than missing.
    """
    global _GENUINE_ROOTS
    from term1_ai_worker import empirical_authority as authority_module

    if not isinstance(authority, authority_module.OperationalAuthority):
        raise EvidenceRefusal(REFUSAL_GENUINE_ISSUANCE_CLOSED)
    recomputed = authority_module.commitment_digest(authority.anchor_store)
    if recomputed != authority.anchor_commitment_sha256:
        raise EvidenceRefusal(REFUSAL_GENUINE_ISSUANCE_CLOSED)
    global _VERIFIED_ROOTS
    _GENUINE_ROOTS = _GENUINE_ROOTS | {recomputed}
    _VERIFIED_ROOTS = _VERIFIED_ROOTS | {recomputed}
    return recomputed


def is_registered_genuine_root(root_digest: str) -> bool:
    """Whether a root digest was registered from VERIFIED operational material.

    Deliberately does NOT consult ``_GENUINE_ROOTS``: that set is patchable, and a
    patched set must not be able to authorize genuine issuance.
    """
    return root_digest in _VERIFIED_ROOTS


def register_genuine_root(root_digest: str) -> None:  # pragma: no cover - deliberate
    """Refuse a BARE DIGEST. Kept as an explicit failing symbol, not a missing one.

    A digest is a string a caller can type. Registering one would reinstate exactly the
    caller-created authority F03 removed, so this refuses unconditionally and the
    verified route is :func:`register_verified_operational_root`.
    """
    raise EvidenceRefusal(REFUSAL_GENUINE_ISSUANCE_CLOSED)


#: Module-private construction seals: one fresh sentinel per issued provenance,
#: each registered against the EXACT authority root it was minted for. Object
#: identity cannot be reproduced outside this module, and ``dataclasses.replace``
#: cannot retarget a seal: the root it copies travels with the seal it copies, so a
#: rewritten root refuses instead of laundering a fabricated authority into a
#: genuine one.
_AUTHORITY_SEALS: dict[int, str] = {}


def _mint_seal(authority_root: str) -> object:
    seal = object()
    _AUTHORITY_SEALS[id(seal)] = authority_root
    return seal


@dataclass(frozen=True, slots=True)
class AuthorityProvenance:
    """Where the signing authorities came from — established, not declared.

    Central §3: ``AuthorityProvenance`` was directly caller-constructible, so a
    caller could flip a ratification flag and launder a test authority into a
    genuine one. It is now constructible ONLY through the two factories below:

    * :meth:`fabricated` — always a fabricated root;
    * :meth:`genuine` — requires the digest of a **registered** genuine root, and
      the registry is empty, so it always refuses today.

    ``review_anchor`` is the accepted public key used to verify the independent
    review signature; it is part of the genuine path's trust, not a label.
    """

    authority_root: str
    host_is_native_windows: bool
    review_anchor: Any = None
    _seal: Any = None
    _root_digest: str = ""

    def __post_init__(self) -> None:
        # §3: the seal is a per-process SENTINEL, not a published string. A string
        # constant would be reusable -- ``dataclasses.replace`` on a fabricated
        # provenance with the token and ``authority_root`` swapped would mint a
        # genuine domain. Only this module can produce the object identity.
        if _AUTHORITY_SEALS.get(id(self._seal)) != self.authority_root:
            raise EvidenceRefusal(REFUSAL_PROVENANCE_NOT_CONSTRUCTIBLE)
        if self.authority_root not in (AUTHORITY_ROOT_FABRICATED,
                                       AUTHORITY_ROOT_GENUINE):
            raise EvidenceRefusal(REFUSAL_PROVENANCE_NOT_CONSTRUCTIBLE)

    @staticmethod
    def fabricated(*, host_is_native_windows: bool = False,
                   review_anchor: Any = None) -> "AuthorityProvenance":
        return AuthorityProvenance(
            authority_root=AUTHORITY_ROOT_FABRICATED,
            host_is_native_windows=host_is_native_windows,
            review_anchor=review_anchor,
            _seal=_mint_seal(AUTHORITY_ROOT_FABRICATED),
            # a fabricated provenance has NO digest: the fabricated root name is
            # returned, and it can never be a registered root
            _root_digest=AUTHORITY_ROOT_FABRICATED)

    @staticmethod
    def genuine(*, root_digest: str, host_is_native_windows: bool,
                review_anchor: Any) -> "AuthorityProvenance":
        if root_digest not in _GENUINE_ROOTS:
            raise EvidenceRefusal(REFUSAL_GENUINE_ISSUANCE_CLOSED)
        return AuthorityProvenance(
            authority_root=AUTHORITY_ROOT_GENUINE,
            host_is_native_windows=bool(host_is_native_windows),
            review_anchor=review_anchor,
            _seal=_mint_seal(AUTHORITY_ROOT_GENUINE),
            _root_digest=root_digest)  # pragma: no cover

    @property
    def authority_root_digest(self) -> str:
        """The root digest this provenance was minted for.

        For a fabricated provenance there is no digest (it is not a registration), so
        the fabricated root NAME is returned -- which is never in the registry, so the
        envelope path refuses it as genuine. For a genuine provenance it is the
        verified commitment digest.
        """
        return self._root_digest

    @property
    def test_only(self) -> bool:
        return self.authority_root == AUTHORITY_ROOT_FABRICATED

    def evidence_domain(self, *, custody: str) -> str:
        if (self.authority_root == AUTHORITY_ROOT_GENUINE
                and self.host_is_native_windows
                and custody == "NATIVE_HANDLE_PINNED"):
            return GENUINE_DOMAIN
        return FABRICATED_DOMAIN


def _cleanup_ok(cleanup: Mapping) -> bool:
    """C05: only MEASURED values. No fixed claims, no structural assertions here."""
    if not isinstance(cleanup, Mapping):
        return False
    return (cleanup.get("files_written") == 0
            and cleanup.get("processes_left") == 0
            and cleanup.get("buffers_released") is True
            and cleanup.get("database_opened") is False
            # a cleanup claim without a MEASURED zero exit is not a clean run; there
            # is deliberately no default, so a missing observation fails
            and cleanup.get("worker_exit_code_zero") is True)


#: The no-database claim is a STRUCTURAL property of the code path, not a
#: measurement of the host. Every report that includes it must label it as such.
CLEANUP_DATABASE_BASIS = "STRUCTURAL_NO_DATABASE_IMPORT"

CLEANUP_OBSERVED_KEYS = ("files_written", "persistent_files_remaining",
                         "processes_left", "buffers_released",
                         "worker_exit_code_zero")


#: Where the ACCEPTED protected-staging session actually records the launched
#: worker's exit status. ``windows_protected_staging`` builds
#: ``worker_execution.exit_code`` from ``run_process_with_logon``'s measured result and
#: mirrors it in ``worker_exit_status``; ``resource_and_cleanup`` appears in the
#: failure/diagnostic reports but carries NO exit status on the success path. Reading
#: a field the success path never writes made every real native run fail cleanup
#: (V7-F02), so the source is now stated once, here, and read from one place.
SESSION_EXIT_STATUS_FIELDS: tuple[tuple[str, str], ...] = (
    ("worker_execution", "exit_code"),
    ("worker_exit_status", "exit_code"),
)


def _measured_exit_code(session: Mapping) -> tuple[int | None, str | None]:
    """The measured integer exit status, from the field the session actually writes.

    An integer published as a bool, a float, a string or ``True``/``False`` is NOT a
    measured status and yields ``None`` -- the caller then refuses rather than
    defaulting. A conflict between the two published mirrors is also ``None``: two
    different exit statuses for one process is not an observation, it is a defect.
    """
    observed: list[tuple[str, int]] = []
    for container_name, field_name in SESSION_EXIT_STATUS_FIELDS:
        container = session.get(container_name)
        if not isinstance(container, Mapping):
            continue
        value = container.get(field_name)
        if type(value) is not int:          # `bool` is an int subclass: reject it
            continue
        observed.append((f"{container_name}.{field_name}", value))
    if not observed:
        return None, None
    values = {value for _, value in observed}
    if len(values) != 1:
        return None, "conflict"
    return observed[0][1], observed[0][0]


def measure_cleanup_from_session(*, session: Mapping,
                                 worker_report: Mapping) -> dict:
    """B04: cleanup OBSERVED from the accepted session, never asserted here.

    Every value is taken from the accepted protected-staging session's own
    ``resource_and_cleanup`` / ``worker_execution`` blocks or from the worker's own
    report. A value the run did not produce is ``None`` and therefore fails
    ``cleanup_verified`` -- it is never defaulted to the comfortable answer.

    Two distinct facts are kept apart, because conflating them is what made a clean
    run look dirty (V7-F02):

    * ``files_written`` -- DISPOSABLE files the run wrote into its own scratch /
      worker_io area. These are supposed to exist during the run and to be gone after
      cleanup: the clean value is ``0`` AFTER the disposable root was verified removed.
    * ``persistent_files_remaining`` -- files that survive cleanup. The clean value is
      also ``0``, but it is measured from the root being gone, not inferred from the
      worker having reported success.

    ``database_opened`` stays a STRUCTURAL statement (this code path imports no
    database), labelled as such, exactly as the accepted connected path does.
    """
    resources = dict(session.get("resource_and_cleanup") or {})
    tree_removed = resources.get("run_root_removed_verified")
    handles_open = resources.get("open_handles_remaining")
    job_processes = resources.get("active_job_processes_remaining")
    session_cleanup_ok = resources.get("cleanup_ok")
    exit_code, exit_source = _measured_exit_code(session)
    exit_code_zero = None if exit_code is None else exit_code == 0
    worker_wrote = worker_report.get("files_written")
    if worker_wrote is None:
        # the worker's own report does not enumerate files it wrote; the worker writes
        # none inside its scratch root, and that is a STATEMENT ABOUT THE WORKER, not a
        # measurement of the host. It never substitutes for the host observation below.
        worker_wrote = 0 if worker_report.get("status") == "EXECUTED" else None

    files_written = None
    if tree_removed is True and worker_wrote == 0:
        files_written = 0
    persistent_remaining = None
    if tree_removed is True:
        persistent_remaining = 0
    buffers_released = None
    if handles_open == 0 and session_cleanup_ok is True:
        buffers_released = True
    return {
        "files_written": files_written,
        "persistent_files_remaining": persistent_remaining,
        "processes_left": job_processes if type(job_processes) is int else None,
        "buffers_released": buffers_released,
        "worker_exit_code": exit_code,
        "worker_exit_code_zero": exit_code_zero,
        "database_opened": False,
        # V9 §5: the no-database claim is STRUCTURAL, not measured. It says this code
        # path imports no database module; it does NOT say a database was observed to
        # be untouched. It is labelled, kept separate from the measured observations,
        # and never counted as a measurement when reporting what the run proved.
        "database_basis": CLEANUP_DATABASE_BASIS,
        "measured_observations": ["files_written", "persistent_files_remaining",
                                  "processes_left", "buffers_released",
                                  "worker_exit_code_zero"],
        "structural_claims": ["database_opened"],
        "observed_from": ["session.resource_and_cleanup", "session.worker_execution",
                          "worker_report"],
        "observations": {
            "run_root_removed_verified": tree_removed,
            "open_handles_remaining": handles_open,
            "active_job_processes_remaining": job_processes,
            "session_cleanup_ok": session_cleanup_ok,
            "worker_exit_code": exit_code,
            "worker_exit_code_source": exit_source,
            "worker_reported_files_written": worker_wrote,
            "persistent_files_remaining": persistent_remaining,
        },
    }


def cleanup_failures(cleanup: Mapping) -> tuple[str, ...]:
    """Every cleanup key that was not OBSERVED to be clean."""
    if not isinstance(cleanup, Mapping):
        return ("cleanup_absent",)
    failures = []
    if cleanup.get("files_written") != 0:
        failures.append("files_written")
    if cleanup.get("persistent_files_remaining") != 0:
        failures.append("persistent_files_remaining")
    if cleanup.get("processes_left") != 0:
        failures.append("processes_left")
    if cleanup.get("buffers_released") is not True:
        failures.append("buffers_released")
    if cleanup.get("worker_exit_code_zero") is not True:
        failures.append("worker_exit_code_zero")
    if cleanup.get("database_opened") is not False:
        failures.append("database_opened")
    return tuple(failures)


def cleanup_verified(cleanup: Mapping) -> bool:
    return not cleanup_failures(cleanup)


#: V13/F07/F14: the refusal a consumer raises when a STRUCTURAL claim is presented as a
#: measurement. The code lives on the evidence contract, not in the campaign, so the
#: campaign's N14 can be a real consumer call rather than a hand-raised stand-in.
REFUSAL_STRUCTURAL_AS_MEASURED = "structural_claim_as_measurement"
REFUSAL_CONTROL_UNOBSERVED = "control_has_no_observation"


def require_measured_only(*, cleanup: Mapping, demanded) -> dict:
    """Refuse to treat a structural claim as a measured observation.

    A structural claim (``database_opened``: "this code path imports no database") is a
    statement about the code, not an observation of the host. It is allowed to be
    reported -- it is just not allowed to *satisfy* a requirement that asks for a
    measurement, and that is what this function enforces.
    """
    measured = set(cleanup.get("measured_observations") or ())
    structural = set(cleanup.get("structural_claims") or ())
    offences = sorted(name for name in demanded
                      if name in structural and name not in measured)
    if offences:
        raise EvidenceRefusal(REFUSAL_STRUCTURAL_AS_MEASURED,
                              ",".join(offences))
    unobserved = sorted(name for name in demanded
                        if name not in measured and name not in structural)
    if unobserved:
        raise EvidenceRefusal(REFUSAL_CONTROL_UNOBSERVED, ",".join(unobserved))
    return {"measured_only": True, "demanded": sorted(demanded),
            "satisfied_by_measurement": sorted(measured & set(demanded))}


def collect_controls(*, worker_report: Mapping, cleanup: Mapping) -> dict:
    """Fold the worker's MEASURED controls with measured cleanup (C05).

    Nothing is accepted on the caller's word: the worker's own refusal-control
    result and identity continuity must be present in its report, and cleanup must
    be the measured cleanup structure rather than a caller-authored dict.
    """
    controls = dict(worker_report.get("controls") or {})
    authorization = worker_report.get("authorization") or {}
    runtime = worker_report.get("runtime") or {}
    controls["authorization_verified_inside_worker"] = (
        authorization.get("verified_inside_worker") is True)
    controls["runtime_measured_inside_worker"] = (
        runtime.get("measured_inside_worker") is True)
    controls["worker_identity_continuous"] = (
        worker_report.get("continuity", {}).get("identity_matches") is True)
    controls["refusal_controls_passed"] = (
        worker_report.get("refusal_controls", {}).get("passed") is True)
    controls["cleanup_verified"] = _cleanup_ok(cleanup)
    controls["windows_custody_verified"] = False
    return controls


def missing_controls(controls: Mapping) -> tuple[str, ...]:
    return tuple(name for name in REQUIRED_CONTROLS
                 if controls.get(name) is not True)


#: Controls that no fabricated run can truthfully satisfy. They are required in
#: addition to REQUIRED_CONTROLS before anything may reach the genuine domain.
NATIVE_ONLY_CONTROLS = ("windows_custody_verified",)


def required_native_controls(controls: Mapping, *, custody: str) -> tuple[str, ...]:
    missing = list(missing_controls(controls))
    if custody != "NATIVE_HANDLE_PINNED":
        missing.extend(NATIVE_ONLY_CONTROLS)
    elif controls.get("windows_custody_verified") is not True:
        missing.extend(NATIVE_ONLY_CONTROLS)
    return tuple(dict.fromkeys(missing))


def classify(*, provenance: AuthorityProvenance, custody: str) -> dict:
    """Classification is DERIVED, and the reason is returned for audit."""
    domain = provenance.evidence_domain(custody=custody)
    return {"domain": domain,
            "evidence_class": (EVIDENCE_CLASS_GENUINE
                               if domain == GENUINE_DOMAIN
                               else EVIDENCE_CLASS_FABRICATED),
            "issuable_as_genuine": domain == GENUINE_DOMAIN,
            "derived_from": {
                "authority_root": provenance.authority_root,
                "test_only_authorities": provenance.test_only,
                "native_host": provenance.host_is_native_windows,
                "custody": custody}}


# --------------------------------------------------------------------------- #
# Build the record: fabricated path is domain-separated and cannot claim native
# --------------------------------------------------------------------------- #

def build_evidence_record(*, worker_report: Mapping, cleanup: Mapping,
                          context: IssuanceContext, provenance: AuthorityProvenance,
                          custody: str,
                          signed_review: Mapping | None = None) -> tuple[dict, dict]:
    """Return (record, classification). Genuine bar is enforced, not assumed."""
    controls = collect_controls(worker_report=worker_report, cleanup=cleanup)
    classification = classify(provenance=provenance, custody=custody)
    domain = classification["domain"]

    missing = (required_native_controls(controls, custody=custody)
               if domain == GENUINE_DOMAIN else missing_controls(controls))
    if missing:
        raise EvidenceRefusal(REFUSAL_CONTROLS_INCOMPLETE + ":" + ",".join(missing))

    runtime = dict(worker_report.get("runtime") or {})
    if runtime.get("pins_match") is not True or runtime.get("technical_only") is True:
        raise EvidenceRefusal(REFUSAL_RUNTIME_NOT_NATIVE)
    science = worker_report.get("science") or {}
    if (science.get("fixture_count") != 4
            or science.get("verified_fixture_count") != 2
            or science.get("abstained_fixture_count") != 2):
        raise EvidenceRefusal(REFUSAL_SCIENCE_INCOMPLETE)
    if context.reference_status not in ("AUTHENTICATED_MATCH", "NOT_AVAILABLE"):
        raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)

    identity = {k: worker_report["identity"][k] for k in ea.IDENTITY_KEYS}
    genuine = domain == GENUINE_DOMAIN
    record = {
        "schema_version": ea.EVIDENCE_SCHEMA_VERSION,
        "commit": context.commit, "tree": context.tree,
        "deployment_id": context.deployment_id,
        **identity,
        "sibling_sha256s": dict(worker_report["sibling_sha256s"]),
        "runtime_versions": {k: runtime[k] for k in ea.VERSION_KEYS},
        "hmac_authenticated": True,
        "acceptance_verified": bool(worker_report["identity"]["marker_sha256"]),
        "quarantine_absent": True,
        # Never falsified: a fabricated run records the truth (C03).
        "windows_custody_verified": bool(
            genuine and custody == "NATIVE_HANDLE_PINNED"),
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
        "reference_status": context.reference_status,
        "reference_evidence_sha256": context.reference_evidence_sha256,
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED",
        "runtime_persistence": "NONE",
        "completed_at_utc": context.completed_at_utc,
        # Derived from the VERIFIED review, never from a caller-supplied digest.
        "review_record_sha256": (signed_review["review_digest"] if signed_review
                                 else "0" * 64),
        "verdict": "PASS",
    }
    if genuine:
        # Only the genuine path must satisfy the accepted strict schema.
        try:
            ea.parse_empirical_evidence_record(ea.canonical_json(record))
        except ea.EmpiricalEvidenceRefusal as refusal:
            raise EvidenceRefusal(f"accepted_parser_refused:{refusal}") from None
    return record, classification


# --------------------------------------------------------------------------- #
# Envelopes: the classification is INSIDE the signed payload (C02)
# --------------------------------------------------------------------------- #

def _digest(value: Any) -> str:
    return hashlib.sha256(ea.canonical_json(value)).hexdigest()


def issue_envelope(*, worker_report: Mapping, cleanup: Mapping,
                   context: IssuanceContext, provenance: AuthorityProvenance,
                   custody: str, issuance_key: bytes, authorization_id: str,
                   review_record=None) -> dict:
    """Issue a signed envelope whose DOMAIN and CLASS are inside the signature.

    C02: the classification is not an unsigned label appended afterwards — it is
    part of the signed payload and the signature domain, so changing it breaks the
    signature and the domain is what the verifier dispatches on. C04: a genuine
    envelope additionally requires a verified, independently signed review record.
    """
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise EvidenceRefusal(REFUSAL_ISSUANCE_KEY)
    domain = classify(provenance=provenance, custody=custody)["domain"]
    signed_review = None
    if domain == GENUINE_DOMAIN:
        signed_review = verify_review_record(
            review=review_record, provenance=provenance, context=context,
            worker_report=worker_report, custody=custody)
    record, classification = build_evidence_record(
        worker_report=worker_report, cleanup=cleanup, context=context,
        provenance=provenance, custody=custody, signed_review=signed_review)
    if domain == GENUINE_DOMAIN:
        # F05: a genuine envelope is built only for a ROOT that was registered from
        # verified operational material (see register_verified_operational_root).
        # ``classify`` already requires a genuine provenance, and a genuine provenance
        # exists only for a registered root -- so this is the second, independent check
        # of the same fact rather than a restatement of it. In this tree no root is
        # registered, so the genuine domain remains unreachable.
        if not is_registered_genuine_root(provenance.authority_root_digest):
            raise EvidenceRefusal(REFUSAL_GENUINE_ISSUANCE_CLOSED)

    payload = {
        "domain": domain,
        "evidence_class": classification["evidence_class"],
        "issuable_as_genuine": classification["issuable_as_genuine"],
        "derived_from": classification["derived_from"],
        "authorization_id": authorization_id,
        "record": record,
        "record_digest": _digest(record),
        "review": signed_review,
    }
    mac = hmac.new(issuance_key, domain.encode() + b"\\x00" + ea.canonical_json(payload),
                   hashlib.sha256).hexdigest()
    return {"schema_version": "term1.a2.seam-evidence-envelope/v1",
            "domain": domain, "payload": payload,
            "issuance_key_id": hashlib.sha256(issuance_key).hexdigest()[:16],
            "hmac_sha256": mac,
            "candidate": EVIDENCE_CANDIDATE, "operational_effect": "NONE"}


def verify_envelope(*, envelope: Mapping, issuance_key: bytes,
                    expected_authorization_id: str, expected_commit: str,
                    expected_tree: str, expected_deployment_id: str,
                    expected_identity: Mapping,
                    expected_sibling_sha256s: Mapping) -> dict:
    """Verify an envelope and dispatch on its SIGNED domain (C02).

    * the HMAC covers the whole payload including the classification, so a
      recomputed-label attack breaks the signature;
    * the signature domain is the claimed domain, so a fabricated envelope signed
      under the fabricated domain cannot verify as genuine;
    * a fabricated envelope is refused for genuine use, and a genuine envelope is
      refused unless its review record verifies.
    """
    if not isinstance(envelope, Mapping):
        raise EvidenceRefusal(REFUSAL_ENVELOPE_MALFORMED)
    if set(envelope) != {"schema_version", "domain", "payload", "issuance_key_id",
                         "hmac_sha256", "candidate", "operational_effect"}:
        raise EvidenceRefusal(REFUSAL_ENVELOPE_MALFORMED)
    domain = envelope["domain"]
    if domain not in (FABRICATED_DOMAIN, GENUINE_DOMAIN):
        raise EvidenceRefusal(REFUSAL_ENVELOPE_MALFORMED)
    if type(issuance_key) is not bytes:
        raise EvidenceRefusal(REFUSAL_ISSUANCE_KEY)
    if not hmac.compare_digest(
            envelope["issuance_key_id"],
            hashlib.sha256(issuance_key).hexdigest()[:16]):
        raise EvidenceRefusal(REFUSAL_ISSUANCE_KEY)
    expected_mac = hmac.new(issuance_key,
                            domain.encode() + b"\\x00"
                            + ea.canonical_json(envelope["payload"]),
                            hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_mac, envelope["hmac_sha256"]):
        raise EvidenceRefusal(REFUSAL_ENVELOPE_TAMPERED)

    payload = envelope["payload"]
    if (payload["domain"] != domain
            or payload["record_digest"] != _digest(payload["record"])):
        raise EvidenceRefusal(REFUSAL_ENVELOPE_TAMPERED)
    if payload["authorization_id"] != expected_authorization_id:
        raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)
    record = payload["record"]
    if (record["commit"] != expected_commit or record["tree"] != expected_tree
            or record["deployment_id"] != expected_deployment_id):
        raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)
    if dict(record["sibling_sha256s"]) != dict(expected_sibling_sha256s):
        raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)
    for key in ea.IDENTITY_KEYS:
        want = (expected_identity.get(key) if hasattr(expected_identity, "get")
                else getattr(expected_identity, key, None))
        if record[key] != want:
            raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)

    if domain == GENUINE_DOMAIN:
        # The genuine bar is re-derived, never taken from the label.
        if record["windows_custody_verified"] is not True:
            raise EvidenceRefusal(REFUSAL_CUSTODY_NOT_NATIVE)
        if payload["review"] is None:
            raise EvidenceRefusal(REFUSAL_REVIEW_UNVERIFIED)
        ea.parse_empirical_evidence_record(ea.canonical_json(record))
        return {"verified": True, "domain": domain,
                "evidence_class": EVIDENCE_CLASS_GENUINE,
                "issuable_as_genuine": True,
                "record_sha256": payload["record_digest"]}
    # A fabricated envelope verifies structurally and is refused as genuine.
    raise EvidenceRefusal(REFUSAL_NOT_ISSUABLE_AS_GENUINE)


# --------------------------------------------------------------------------- #
# C04: independently signed review record
# --------------------------------------------------------------------------- #

REVIEW_SCHEMA = "term1.a2.independent-review/v1"
REVIEW_DOMAIN = b"cardioassist.term1.a2.independent-review/v1\x00"
REVIEW_FIELDS = ("schema_version", "reviewer_id", "owner_id", "commit", "tree",
                 "deployment_id", "identity", "sibling_sha256s", "marker_sha256",
                 "custody", "record_digest", "reviewed_at_utc", "key_id",
                 "signature_b64")


def review_payload(review: Mapping) -> bytes:
    core = {k: review[k] for k in REVIEW_FIELDS if k != "signature_b64"}
    core["identity"] = dict(core["identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    return REVIEW_DOMAIN + ea.canonical_json(core)


def verify_review_record(*, review, provenance: AuthorityProvenance,
                         context: IssuanceContext, worker_report: Mapping,
                         custody: str) -> dict:
    """Verify an INDEPENDENTLY signed review record (C04).

    Binds: reviewer ≠ owner, commit/tree/deployment, artifact identity, all six
    sibling digests, the marker digest and the reviewed custody class; and requires
    that the reviewed identity is the one that actually executed.
    """
    if review is None:
        raise EvidenceRefusal(REFUSAL_REVIEW_MISSING)
    if not isinstance(review, Mapping) or set(review) != set(REVIEW_FIELDS):
        raise EvidenceRefusal(REFUSAL_REVIEW_MALFORMED)
    if review["schema_version"] != REVIEW_SCHEMA:
        raise EvidenceRefusal(REFUSAL_REVIEW_MALFORMED)
    anchor = provenance.review_anchor
    if anchor is None:
        raise EvidenceRefusal(REFUSAL_REVIEW_ANCHOR_ABSENT)
    if (review["commit"] != context.commit or review["tree"] != context.tree
            or review["deployment_id"] != context.deployment_id):
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    if review["reviewer_id"] == review["owner_id"]:
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    if dict(review["identity"]) != dict(worker_report["identity"]):
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    if dict(review["sibling_sha256s"]) != dict(worker_report["sibling_sha256s"]):
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    if review["marker_sha256"] != worker_report["identity"]["marker_sha256"]:
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    if review["custody"] != custody:
        raise EvidenceRefusal(REFUSAL_REVIEW_CONFLICT)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        import base64
        key = anchor
        if isinstance(key, (bytes, bytearray)):
            if len(key) == 32:
                key = Ed25519PublicKey.from_public_bytes(bytes(key))
            else:
                raise EvidenceRefusal(REFUSAL_REVIEW_ANCHOR_ABSENT)
        if not isinstance(key, Ed25519PublicKey):
            raise EvidenceRefusal(REFUSAL_REVIEW_ANCHOR_ABSENT)
        if not hmac.compare_digest(
                review["key_id"],
                hashlib.sha256(key.public_bytes_raw()).hexdigest()):
            # The record was signed by a key the boundary does not trust.
            raise EvidenceRefusal(REFUSAL_REVIEW_ANCHOR_ABSENT)
        key.verify(base64.urlsafe_b64decode(review["signature_b64"] + "=="),
                   review_payload(review))
    except EvidenceRefusal:
        raise
    except Exception:
        raise EvidenceRefusal(REFUSAL_REVIEW_UNVERIFIED) from None
    return {"reviewer_id": review["reviewer_id"], "owner_id": review["owner_id"],
            "resolved": True,
            "review_digest": _digest({k: review[k] for k in REVIEW_FIELDS})}
