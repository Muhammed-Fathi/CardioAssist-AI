"""SIX INDEPENDENT FACTS, ONE CLOSED BINDING — V13-R1/R04.

Central's R04 is one sentence: *a test-only authority domain and actual native
containment are independent properties*, and V13 conflated them by deriving custody
from ``boundary.test_only`` alone. The consequence was concrete and wrong: a fabricated
run inside the accepted protected session -- restricted logon, Job Object, kernel-held
handles -- was forced to declare ``SIMULATED_CAPTURE_BYTES``, so the one thing it really
did (native containment) could not be reported, and the one thing it did not do
(evidence about the owner's artifact) was the only thing that was distinguishable.

The six facts
-------------
========================  ==========================================================
``authority_domain``      TEST_ONLY_FABRICATED / OPERATIONAL — whose authority was used
``artifact_origin``       SYNTHETIC_ORIGIN / HISTORICAL_ORIGIN — where the bytes came from
``execution_mode``        PORTABLE_STAGED / NATIVE_PROTECTED_SESSION — how it ran
``measured_custody``      SIMULATED_CAPTURE_BYTES / NATIVE_HANDLE_PINNED — what the
                          session actually measured about its own custody
``staged_program``        which reviewed entry ran, and its digest
``report_identity``       the digest of the report bytes the leg produced
========================  ==========================================================

They are related but NOT reducible to each other, and this module says exactly how:

* ``execution_mode`` and ``measured_custody`` must AGREE — a native session that
  measures no native custody is a contradiction, and so is a portable run claiming it.
  This is the one hard equality, because it is the one pair that describes the same
  thing from two sides.
* ``artifact_origin`` and ``authority_domain`` must agree about *genuineness*: an
  operational domain may only be pointed at the historical artifact. A test-only domain
  may point at either -- the synthetic fixture, or a fabricated route over synthetic
  bytes labelled as such.
* ``authority_domain`` does NOT constrain ``execution_mode``. That is the whole point:
  a fabricated domain may execute natively, and this module allows it while keeping the
  result structurally disqualified from genuine evidence.

What a declaration can never do
-------------------------------
It cannot make anything genuine. ``genuine_eligible`` is derived, and it requires the
operational domain, native custody, a native execution mode AND the absence of any
simulated observation. A fabricated native run reports ``genuine_eligible: False`` with
the reasons attached, and the genuine gates elsewhere re-derive the same answer from the
boundary rather than trusting this document.
"""
from __future__ import annotations

import hashlib
from typing import Any, Mapping

DECLARATION_SCHEMA = "term1.a2.empirical-execution-declaration/v1"

AUTHORITY_TEST_ONLY = "TEST_ONLY_FABRICATED"
AUTHORITY_OPERATIONAL = "OPERATIONAL"
AUTHORITY_DOMAINS = (AUTHORITY_TEST_ONLY, AUTHORITY_OPERATIONAL)

ORIGIN_SYNTHETIC = "SYNTHETIC_ORIGIN"
ORIGIN_HISTORICAL = "HISTORICAL_ORIGIN"
ARTIFACT_ORIGINS = (ORIGIN_SYNTHETIC, ORIGIN_HISTORICAL)

MODE_PORTABLE = "PORTABLE_STAGED"
MODE_NATIVE = "NATIVE_PROTECTED_SESSION"
EXECUTION_MODES = (MODE_PORTABLE, MODE_NATIVE)

CUSTODY_SIMULATED = "SIMULATED_CAPTURE_BYTES"
CUSTODY_NATIVE = "NATIVE_HANDLE_PINNED"
CUSTODY_CLASSES = (CUSTODY_SIMULATED, CUSTODY_NATIVE)

FIELDS = ("authority_domain", "artifact_origin", "execution_mode",
          "measured_custody", "staged_program", "report_identity")

REFUSAL_DECLARATION = "execution_declaration_invalid"
REFUSAL_CUSTODY_MODE = "execution_custody_mode_contradiction"
REFUSAL_ORIGIN_DOMAIN = "execution_origin_domain_contradiction"
REFUSAL_SIMULATION = "execution_simulation_in_native_declaration"


class DeclarationRefusal(Exception):
    """A bounded refusal from the declaration contract."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


#: F01/V13-R3 — THE SESSION BLOCKS this module reads, and why each one is required.
#:
#: The first revision of this reader looked for a ``custody_class`` field on the session.
#: ``windows_protected_staging.execute_protected_stage_session`` has never published one
#: (its caller-staged-program return is the block set below), so the real owner run
#: refused with ``custody_unmeasured`` *after* the protected session had already
#: executed -- a producer/consumer mismatch that only the fabricated double, which
#: injected the field, could hide. These are the accepted blocks, named by contract.
SESSION_CUSTODY_BLOCKS = ("status", "stage_protection", "identity_separation",
                          "worker_execution", "report_transport",
                          "caller_program_report_contract", "post_worker_custodian_verification",
                          "resource_and_cleanup", "report_kind")

#: F01: every clause that must be POSITIVELY measured before native custody may be
#: claimed, with the block it lives in. A clause that is absent, ``None`` or false
#: refuses -- an unmeasured custody is never rounded up to native.
STAGE_PROTECTION_CUSTODY_CLAUSES = (
    "ntfs_persistent_acls_verified", "created_fresh_with_security_descriptor",
    "populated_under_custodian_only_dacl", "handle_bound_sd_verified",
    "dacl_protected_against_inheritance", "trusted_owner_verified",
    "custodian_effective_access_check_worker_readonly",
    "worker_live_effective_access_check_readonly",
)
POST_WORKER_CUSTODY_CLAUSES = (
    "inventory_unchanged", "file_indices_unchanged", "hardlink_counts_all_one",
    "bytes_unchanged_sha256_verified", "security_descriptors_unchanged",
)
IDENTITY_CUSTODY_CLAUSES = ("custodian_and_worker_distinct_sids",)

#: F01: the simulation-label fields a session may use to say a value is a stand-in.
#: BOTH are read: ``simulated_labels`` (portable leg) and
#: ``simulated_session_observations`` (the labelled Windows substitutes). A producer that
#: labels a value in either one cannot have that value counted as a measurement.
SIMULATION_LABEL_FIELDS = ("simulated_labels", "simulated_session_observations")

CUSTODY_NATIVE_REFUSAL = {
    "native_custody_blocks_absent": "the session is not a caller-staged-program return",
    "native_custody_labelled_simulated": "the session labelled its values as stand-ins",
    "native_custody_stage_unprotected": "the stage-protection clauses were not measured",
    "native_custody_identity_not_distinct": "custodian and worker were not distinct",
    "native_custody_handle_pinning_unmeasured": "pinned handles were not measured",
    "native_custody_report_transport_unbound": "the report did not arrive bound",
    "native_custody_post_check_unverified": "the post-worker verification was not measured",
    "native_custody_worker_not_contained": "the worker's containment was not measured",
}

#: the exact refusal codes this reader may raise about native custody
REFUSAL_CUSTODY_ABSENT = "native_custody_blocks_absent"
REFUSAL_CUSTODY_SIMULATED = "native_custody_labelled_simulated"
REFUSAL_CUSTODY_STAGE = "native_custody_stage_unprotected"
REFUSAL_CUSTODY_IDENTITY = "native_custody_identity_not_distinct"
REFUSAL_CUSTODY_HANDLES = "native_custody_handle_pinning_unmeasured"
REFUSAL_CUSTODY_TRANSPORT = "native_custody_report_transport_unbound"
REFUSAL_CUSTODY_POST = "native_custody_post_check_unverified"
REFUSAL_CUSTODY_CONTAINED = "native_custody_worker_not_contained"


def _simulation_labels(*sources: Mapping | None) -> dict:
    """Every simulation label a session declares, from EITHER label field.

    Both spellings are read because two producers exist: the portable leg publishes
    ``simulated_labels`` and the labelled Windows substitutes publish
    ``simulated_session_observations``. Reading only one of them was the F02 bypass.
    """
    merged: dict = {}
    for source in sources:
        if not isinstance(source, Mapping):
            continue
        for field in SIMULATION_LABEL_FIELDS:
            values = source.get(field)
            if isinstance(values, Mapping):
                merged.update({str(key): str(value) for key, value in values.items()})
    return merged


def native_custody_measurement(*, session: Mapping) -> dict:
    """F01: native custody, derived from the ACTUAL protected-session measurements.

    This is a narrow empirical adapter over the accepted producer's published blocks --
    ``execute_protected_stage_session`` is not modified, and no accepted V8 security
    primitive is changed. It answers one question: *did this session MEASURE the
    conditions that make its custody native?* and it answers it only from the session's
    own measurements.

    Never inferred from: the platform, ``execution_mode``, ``test_only``, ``status``.
    ``status == "PASS"`` is a consequence of the session completing, not a custody
    measurement, so it is not consulted at all.

    Returns ``{"custody_class": ..., "basis": ..., "measured": {...}}`` and refuses with a
    distinct code for every way the measurement can fall short.
    """
    if not isinstance(session, Mapping):
        raise DeclarationRefusal(REFUSAL_CUSTODY_ABSENT, "session_type")
    missing = [name for name in SESSION_CUSTODY_BLOCKS if name not in session]
    if missing:
        # a session without the caller-staged-program blocks is not that contract
        raise DeclarationRefusal(REFUSAL_CUSTODY_ABSENT, ",".join(missing))
    if session.get("report_kind") != "caller_staged_program":
        # the probe session's return is a different contract and cannot be read as this
        raise DeclarationRefusal(REFUSAL_CUSTODY_ABSENT,
                                 f"report_kind:{session.get('report_kind')!r}")
    labels = _simulation_labels(session)
    if labels:
        # the producer said these values are stand-ins; custody is not native
        raise DeclarationRefusal(REFUSAL_CUSTODY_SIMULATED,
                                 ",".join(sorted(labels)[:5]))

    stage = dict(session.get("stage_protection") or {})
    unmeasured = [name for name in STAGE_PROTECTION_CUSTODY_CLAUSES
                  if stage.get(name) is not True]
    if unmeasured:
        raise DeclarationRefusal(REFUSAL_CUSTODY_STAGE, ",".join(unmeasured))

    identity = dict(session.get("identity_separation") or {})
    if any(identity.get(name) is not True for name in IDENTITY_CUSTODY_CLAUSES):
        raise DeclarationRefusal(REFUSAL_CUSTODY_IDENTITY)

    resources = dict(session.get("resource_and_cleanup") or {})
    opened = resources.get("pinned_handles_opened")
    remaining = resources.get("open_handles_remaining")
    if type(opened) is not int or opened <= 0 or type(remaining) is not int:
        # a session that pinned nothing has no pinned-handle custody to report
        raise DeclarationRefusal(REFUSAL_CUSTODY_HANDLES,
                                 f"opened={opened!r} remaining={remaining!r}")

    transport = dict(session.get("report_transport") or {})
    contract = dict(session.get("caller_program_report_contract") or {})
    bound = dict(contract.get("transport") or {})
    if (transport.get("source") != "protected_worker_io"
            or bound.get("source") != "protected_worker_io"):
        raise DeclarationRefusal(REFUSAL_CUSTODY_TRANSPORT,
                                 str(transport.get("source")))
    if transport.get("report_present") is not True:
        raise DeclarationRefusal(REFUSAL_CUSTODY_TRANSPORT, "report_present")
    raw = session.get("caller_program_report_raw")
    if type(raw) is not bytes or not raw:
        raise DeclarationRefusal(REFUSAL_CUSTODY_TRANSPORT, "raw_bytes_absent")
    measured_digest = hashlib.sha256(raw).hexdigest()
    for label, claimed in (("report_transport", transport.get("report_bytes_sha256")),
                           ("caller_program_report_contract",
                            bound.get("report_bytes_sha256"))):
        if claimed != measured_digest:
            # the transport commitment must describe the bytes actually published
            raise DeclarationRefusal(REFUSAL_CUSTODY_TRANSPORT,
                                     f"{label}:digest_disagrees")

    post = dict(session.get("post_worker_custodian_verification") or {})
    unmeasured_post = [name for name in POST_WORKER_CUSTODY_CLAUSES
                       if post.get(name) is not True]
    if unmeasured_post:
        raise DeclarationRefusal(REFUSAL_CUSTODY_POST, ",".join(unmeasured_post))

    execution = dict(session.get("worker_execution") or {})
    contained = {
        "created_suspended": execution.get("created_suspended"),
        "job_bound": execution.get("job_bound"),
        "job_bound_before_resume": execution.get("job_bound_before_resume"),
        "descendants_terminated_verified": execution.get(
            "descendants_terminated_verified"),
        "active_job_processes_remaining": execution.get(
            "active_job_processes_remaining"),
    }
    failed = sorted(name for name, value in contained.items()
                    if (value != 0 if name == "active_job_processes_remaining"
                        else value is not True))
    if failed:
        raise DeclarationRefusal(REFUSAL_CUSTODY_CONTAINED, ",".join(failed))
    if type(execution.get("worker_pid")) is not int or execution["worker_pid"] <= 0:
        raise DeclarationRefusal(REFUSAL_CUSTODY_CONTAINED, "worker_pid")

    return {
        "custody_class": CUSTODY_NATIVE,
        "basis": "accepted_protected_session_measurement",
        "measured": {
            "stage_protection_clauses": len(STAGE_PROTECTION_CUSTODY_CLAUSES),
            "pinned_handles_opened": opened,
            "open_handles_remaining": remaining,
            "report_bytes_sha256": measured_digest,
            "worker_pid": execution["worker_pid"],
            "post_worker_clauses": len(POST_WORKER_CUSTODY_CLAUSES),
        },
    }


def custody_from_session(*, session: Mapping, simulated_labels: Mapping | None,
                         mode: str) -> str:
    """The custody the SESSION measured — never the mode's convenience.

    V13-R3/F01: the session does not publish a convenience ``custody_class``. Native
    custody is DERIVED from the accepted protected-session measurements by
    :func:`native_custody_measurement`; a session that carries simulation labels, or
    whose measurements are absent or contradictory, cannot yield native custody.

    A ``custody_class`` field is still honoured for the PORTABLE leg's own session shape,
    but a NATIVE mode never accepts it: a label is not a measurement, and the one path
    that used to supply it was the test double.
    """
    if not isinstance(session, Mapping):
        raise DeclarationRefusal(REFUSAL_DECLARATION, f"session_type:{mode}")
    labelled = _simulation_labels(session, simulated_labels)
    published = session.get("custody_class")
    if mode == MODE_NATIVE:
        if labelled:
            raise DeclarationRefusal(REFUSAL_CUSTODY_SIMULATED,
                                     ",".join(sorted(labelled)[:5]))
        return native_custody_measurement(session=session)["custody_class"]
    if labelled:
        # the portable leg says its custody values are stand-ins
        return CUSTODY_SIMULATED
    if published == CUSTODY_SIMULATED:
        return CUSTODY_SIMULATED
    if published == CUSTODY_NATIVE:
        # a portable-mode session claiming native custody is a contradiction: the mode
        # and the measurement describe the same thing from two sides
        raise DeclarationRefusal(REFUSAL_CUSTODY_MODE,
                                 "portable_session_claimed_native")
    raise DeclarationRefusal(REFUSAL_DECLARATION,
                             f"custody_unmeasured:{mode}:{published!r}")


def build_declaration(*, authority_domain: str, artifact_origin: str,
                      execution_mode: str, measured_custody: str,
                      staged_program: str, staged_program_sha256: str,
                      report_bytes: bytes | None,
                      simulated_observations: Mapping | None = None) -> dict:
    """Assemble and VALIDATE the closed binding. Every field is required."""
    if authority_domain not in AUTHORITY_DOMAINS:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "authority_domain")
    if artifact_origin not in ARTIFACT_ORIGINS:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "artifact_origin")
    if execution_mode not in EXECUTION_MODES:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "execution_mode")
    if measured_custody not in CUSTODY_CLASSES:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "measured_custody")
    if type(staged_program) is not str or not staged_program:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "staged_program")
    if type(staged_program_sha256) is not str or len(staged_program_sha256) != 64:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "staged_program_sha256")
    if type(report_bytes) is not bytes or not report_bytes:
        # a declaration without a report is a statement about no run
        raise DeclarationRefusal(REFUSAL_DECLARATION, "report_bytes_absent")

    # ---- the one equality: how it ran == what it measured -------------------- #
    if execution_mode == MODE_NATIVE and measured_custody != CUSTODY_NATIVE:
        raise DeclarationRefusal(
            REFUSAL_CUSTODY_MODE, f"native_session_measured:{measured_custody}")
    if execution_mode == MODE_PORTABLE and measured_custody != CUSTODY_SIMULATED:
        raise DeclarationRefusal(
            REFUSAL_CUSTODY_MODE, f"portable_leg_claimed:{measured_custody}")
    # a native leg whose values are stand-ins is claiming a session it did not run
    if execution_mode == MODE_NATIVE and simulated_observations:
        raise DeclarationRefusal(
            REFUSAL_SIMULATION,
            ",".join(sorted(dict(simulated_observations))[:5]))

    # ---- genuineness: origin and domain must not disagree -------------------- #
    if authority_domain == AUTHORITY_OPERATIONAL and artifact_origin != ORIGIN_HISTORICAL:
        raise DeclarationRefusal(REFUSAL_ORIGIN_DOMAIN,
                                 "operational_authority_on_synthetic_origin")

    genuine_eligible = (
        authority_domain == AUTHORITY_OPERATIONAL
        and artifact_origin == ORIGIN_HISTORICAL
        and execution_mode == MODE_NATIVE
        and measured_custody == CUSTODY_NATIVE
        and not simulated_observations)
    disqualifiers = []
    if authority_domain != AUTHORITY_OPERATIONAL:
        disqualifiers.append("fabricated_authority_domain")
    if artifact_origin != ORIGIN_HISTORICAL:
        disqualifiers.append("synthetic_artifact_origin")
    if execution_mode != MODE_NATIVE:
        disqualifiers.append("portable_execution")
    if measured_custody != CUSTODY_NATIVE:
        disqualifiers.append("simulated_custody")
    if simulated_observations:
        disqualifiers.append("simulated_observations_present")

    declaration = {
        "schema_version": DECLARATION_SCHEMA,
        "authority_domain": authority_domain,
        "artifact_origin": artifact_origin,
        "execution_mode": execution_mode,
        "measured_custody": measured_custody,
        "staged_program": staged_program,
        "staged_program_sha256": staged_program_sha256,
        "report_identity": {
            "report_bytes_len": len(report_bytes),
            "report_bytes_sha256": hashlib.sha256(report_bytes).hexdigest(),
        },
        "simulated_observations": sorted(dict(simulated_observations or {})),
        "genuine_eligible": genuine_eligible,
        "genuine_disqualifiers": disqualifiers,
        "independence_note": (
            "authority domain and native containment are independent: this run may "
            "have real protected custody and must still be structurally unable to "
            "qualify as genuine evidence"),
    }
    return declaration


def verify_declaration(*, declaration: Mapping, expected: Mapping) -> dict:
    """Re-check a declaration against facts established OUTSIDE it.

    A declaration is not evidence of itself. Every field the caller relies on must have
    an independent expectation, and the derived ``genuine_eligible`` is recomputed
    rather than read.
    """
    if not isinstance(declaration, Mapping):
        raise DeclarationRefusal(REFUSAL_DECLARATION, "type")
    required = set(FIELDS) | {"schema_version", "staged_program_sha256",
                              "report_identity", "simulated_observations",
                              "genuine_eligible", "genuine_disqualifiers",
                              "independence_note"}
    if set(declaration) != required:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "fields")
    if declaration["schema_version"] != DECLARATION_SCHEMA:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "schema_version")
    for field in FIELDS:
        if field not in expected:
            raise DeclarationRefusal(REFUSAL_DECLARATION, f"no_expectation:{field}")
        if declaration[field] != expected[field]:
            raise DeclarationRefusal(REFUSAL_DECLARATION, field)
    report = dict(declaration["report_identity"] or {})
    if expected.get("report_bytes_sha256") is not None:
        if report.get("report_bytes_sha256") != expected["report_bytes_sha256"]:
            raise DeclarationRefusal(REFUSAL_DECLARATION, "report_identity")
    recomputed = (
        declaration["authority_domain"] == AUTHORITY_OPERATIONAL
        and declaration["artifact_origin"] == ORIGIN_HISTORICAL
        and declaration["execution_mode"] == MODE_NATIVE
        and declaration["measured_custody"] == CUSTODY_NATIVE
        and not declaration["simulated_observations"])
    if declaration["genuine_eligible"] is not recomputed:
        raise DeclarationRefusal(REFUSAL_DECLARATION, "genuine_eligible")
    return {"declaration_verified": True, "genuine_eligible": recomputed,
            "fields_compared": len(FIELDS),
            # two DIFFERENT questions, answered separately on purpose
            "custody_native": declaration["measured_custody"] == CUSTODY_NATIVE,
            "qualifies_as_genuine_evidence": recomputed}
