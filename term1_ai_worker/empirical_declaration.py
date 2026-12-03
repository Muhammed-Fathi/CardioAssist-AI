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


def custody_from_session(*, session: Mapping, simulated_labels: Mapping | None,
                         mode: str) -> str:
    """The custody the SESSION measured — never the mode's convenience.

    The protected session publishes ``custody_class`` when it measured native custody
    (kernel-held, pinned handles). A portable leg publishes ``simulated_labels`` and no
    custody class. Neither is inferred from the platform, and a native-mode leg that
    measured nothing is an ABSENCE, not an assumption: it refuses.
    """
    published = session.get("custody_class")
    labelled = dict(simulated_labels or {})
    if published == CUSTODY_NATIVE:
        return CUSTODY_NATIVE
    if labelled:
        # the session says its custody values are stand-ins
        return CUSTODY_SIMULATED
    if published == CUSTODY_SIMULATED:
        return CUSTODY_SIMULATED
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
