"""D5-D §5 — the served patient scientific read, and its two-arm union.

The route is ``GET /v1/me/assessments/{assessment_id}/scientific-read``.

The response body is **the presentation document itself** — not an invented
envelope. Which document depends on whether B is authorized, and that is a
documented union of exactly two arms:

**Arm A — status-only (the default).**  IBEE's existing
``build_patient_presentation``. It reports the assessment's status and nothing
scientific. This is what every patient gets on every ordinary deployment, and it is
what a patient gets here unless an operator has separately granted Patient Display
B. A request CANNOT move a caller from A to B: this module takes no role, no flag,
no query parameter and no header that reaches the authorization decision. The only
inputs are the authenticated account, the path parameter and the language.

**Arm B — the R2 scientific research presentation.** IBEE-R2's
``build_patient_b_presentation`` against
``cardioassist.term1.explanation_patient_b/v2``. Reached only when *every* gate
below passes; otherwise the read silently degrades to Arm A rather than erroring,
so the route never becomes an oracle for which gate failed.

The gates, in order
-------------------
1. the account is an authenticated **patient**;
2. the assessment belongs to that patient (``ownership``);
3. a live assignment and live consent exist;
4. exact assessment/snapshot binding, and the snapshot digest matches the row;
5. durable activation and a publication grant;
6. the running revision is the deployment the activation names;
7. a **separately granted** Patient B scope, exact-bound to this
   assessment/snapshot/result (:mod:`backend.app.term1.patient_b_scope`);
8. verified durable D4 execution evidence, re-bound to result and digest;
9. research-only governance on the persisted result.

Failures are non-enumerating
----------------------------
Wrong patient, wrong role, revoked grant, absent grant, missing evidence, altered
evidence and unresolvable assessment are indistinguishable to the caller: all yield
Arm A. A patient probing another patient's id does not learn that it exists, and a
patient on an ungranted deployment does not learn that granting is possible.

What is NOT in either arm
-------------------------
No doctor ``research_output``, no raw model scores beyond the R2 contract's own
single calibrated research score, no internal result identifiers, no
attempt/worker/fence identifiers, no feature values that the R2 schema does not
itself define, and no private metadata. R2's own forbidden-key and forbidden-token
guards enforce this from its side; :func:`_assert_no_private_leakage` enforces the
Arena-2 side over the assembled document.
"""

from __future__ import annotations

from typing import Any, Final

#: The two arms, as a value the contract document and the tests share.
ARM_STATUS_ONLY: Final[str] = "A_STATUS_ONLY"
ARM_PATIENT_B: Final[str] = "B_PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"

SUPPORTED_LANGUAGES: Final[tuple[str, ...]] = ("en", "ar-EG")
DEFAULT_LANGUAGE: Final[str] = "en"

#: Keys that must never appear at ANY depth of a patient response. Deliberately
#: broader than R2's own list: this is the Arena-2 side of the boundary, so it
#: catches a leak introduced by the *wiring* rather than by the renderer.
_FORBIDDEN_KEYS: Final[frozenset[str]] = frozenset(
    {
        "research_output",
        "shap_json",
        "lime_json",
        "attempt_id",
        "worker_id",
        "fence_token",
        "fence_token_sha256",
        "receipt",
        "execution_receipt",
        "manifest_sha256",
        "source_sha256",
        "sibling_sha256s",
        "bundle_dir_name",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
        "doctor_id",
        "doctor_user_id",
        "reviewer_id",
        "patient_id",
        "account_id",
        "result_id",
        "grant_id",
        "grant_sha256",
        "reviewed_commit",
        "reviewed_tree",
        "deployment_id",
        "calibrated_log_odds",
    }
)


class PatientReadRefused(Exception):
    """An AUTHORIZATION or evidence gate failed. Maps to the non-enumerating 404.

    Deliberately indistinguishable from "no such assessment", so the caller cannot
    learn which gate failed or whether the assessment exists.
    """


class PatientRequestRefused(Exception):
    """The REQUEST itself is unusable (an unsupported locale). Maps to a 4xx.

    Kept separate from :class:`PatientReadRefused` on purpose: a bad language value is
    a client error and must not be reported as "assessment not found", which would
    make a typo look like an authorization failure.
    """


class PatientLeakageRefused(Exception):
    """A WIRING defect: a patient document carried doctor-side or internal metadata.

    This must NOT degrade to Arm A. Degrading would hide a real leak from the
    operator — the caller would get a plausible status-only page while the code path
    that leaks stayed in place. It propagates as a 500.
    """


def _assert_no_private_leakage(document: Any, *, path: str = "$") -> None:
    """Refuse a patient document carrying doctor-side or internal metadata.

    Walks the whole structure. A refusal here is a *wiring* bug, not a user error,
    so it is raised rather than degraded: serving Arm A instead would hide a real
    leak from the operator.
    """
    if isinstance(document, dict):
        for key, value in document.items():
            if key in _FORBIDDEN_KEYS:
                raise PatientLeakageRefused(f"forbidden_key:{path}.{key}")
            _assert_no_private_leakage(value, path=f"{path}.{key}")
    elif isinstance(document, (list, tuple)):
        for index, value in enumerate(document):
            _assert_no_private_leakage(value, path=f"{path}[{index}]")


def normalize_language(raw: str | None) -> str:
    """``en`` (default) or ``ar-EG``. Anything else is refused, not coerced."""
    if raw is None or raw == "":
        return DEFAULT_LANGUAGE
    if raw not in SUPPORTED_LANGUAGES:
        raise PatientRequestRefused("unsupported_language")
    return raw


def _status_only_document(*, source: dict[str, Any], language: str) -> dict[str, Any]:
    """Arm A: IBEE's existing patient presentation, unchanged.

    The authoritative status-only renderer. Not re-implemented here — this only
    calls it and tags which arm the caller received, so the client can tell the two
    document shapes apart without parsing ``schema_version``.
    """
    from term1_explanations.engine import build_patient_presentation

    document = build_patient_presentation(source, language=language)
    document["scientific_read_arm"] = ARM_STATUS_ONLY
    return document


def read_patient_scientific(
    *,
    session: Any,
    account: Any,
    assessment_id: str,
    language: str | None = None,
) -> dict[str, Any]:
    """Serve the patient scientific read for one assessment.

    Returns the presentation document (Arm A or Arm B). Raises
    :class:`PatientReadRefused` only for an unusable request (bad language) or a
    wiring leak; every *authorization* failure degrades to Arm A silently.
    """
    resolved_language = normalize_language(language)

    # -- gate 1/2/3: owning patient, live assignment, live consent ----------
    # ``get_assessment`` is the accepted C2 S2 ownership reader: for a patient it
    # resolves the clinical profile, filters on ``patient_id`` and returns the
    # non-enumerating ``assessment_not_found`` for anything else. Reusing it keeps
    # ONE definition of "may this patient see this assessment at all" instead of
    # a second, subtly different query here.
    from backend.app.term1 import assessments as assessments_module

    try:
        assessments_module.get_assessment(
            session, clock=None, account=account, assessment_id=assessment_id
        )
    except Exception:  # noqa: BLE001 - wrong patient / wrong role / absent
        raise PatientReadRefused("status_only") from None

    # The ORM rows the evidence check and the renderer both need. Loading them
    # AFTER the ownership read means an unauthorized caller never causes a load.
    from backend.app.term1 import explanation_adapter

    assessment = _assessment_row(session, assessment_id)
    snapshot = _snapshot_row(session, assessment.snapshot_id)
    source = explanation_adapter.build_doctor_presentation_input(
        assessment=assessment, snapshot=snapshot, result=_result_view(session, assessment)
    )

    # -- everything below is the B gate chain; any failure -> Arm A ---------
    try:
        return _patient_b_document(
            session=session,
            assessment=assessment,
            snapshot=snapshot,
            source=source,
            language=resolved_language,
        )
    except PatientLeakageRefused:
        # A wiring leak is an OPERATOR-visible defect, not an authorization
        # outcome. Propagate it rather than serving a plausible status-only page
        # over a leak that is still in the code.
        raise
    except Exception:  # noqa: BLE001 - every OTHER B failure degrades to Arm A
        return _status_only_document(source=source, language=resolved_language)


def _result_view(session: Any, assessment: Any) -> dict[str, Any] | None:
    """The persisted result projection, or ``None`` for a status-only assessment.

    ``actual_integration.result_view`` is the SAME producer the doctor read uses, so
    both reads see one result and one snapshot. ``None`` is a real state.
    """
    from backend.app.term1 import actual_integration

    if assessment.current_result_id is None:
        return None
    return actual_integration.result_view(session, assessment=assessment)


def _patient_b_document(
    *,
    session: Any,
    assessment: Any,
    snapshot: Any,
    source: dict[str, Any],
    language: str,
) -> dict[str, Any]:
    """Every gate that must hold for Arm B. Raises to degrade to Arm A."""
    from backend.app.term1 import explanation_adapter, patient_b_scope

    result = source["result"]
    if result is None:
        raise PatientReadRefused("no_result")

    # -- gate 7: the exact-bound, separately granted Patient B scope --------
    capability = patient_b_scope.issue_patient_b_capability(
        session,
        assessment_id=assessment.assessment_id,
        snapshot_id=snapshot.snapshot_id,
        result_id=result["result_id"],
    )
    if capability is None:
        raise PatientReadRefused("no_patient_b_grant")

    # -- gate 8/9: verified durable D4 evidence for THIS result -------------
    # ``evidence_provenance`` re-reads the persisted evidence row, re-verifies it
    # against the persisted result/assessment/activation, and lets IBEE-R2 issue
    # the descriptor. ``None`` means no evidence, evidence that does not verify, or
    # an identity R2 refuses. All three withhold.
    provenance = explanation_adapter.evidence_provenance(
        session=session, assessment=assessment, snapshot=snapshot, result=result
    )
    if provenance is None:
        raise PatientReadRefused("no_verified_d4_evidence")

    # -- render: IBEE-R2 is the ONLY patient B renderer ---------------------
    from term1_explanations.patient_b import build_patient_b_presentation

    # ``language`` was validated at the boundary, so R2 cannot refuse it here; if it
    # did, that would be a shape disagreement worth surfacing, not hiding.
    document = build_patient_b_presentation(
        source, authorization=capability, language=language, provenance=provenance
    )
    document["scientific_read_arm"] = ARM_PATIENT_B
    # Arena-2 side of the boundary: the wiring must not carry doctor-side or
    # internal metadata, even if the renderer one day started emitting it.
    _assert_no_private_leakage(document)
    return document


def _assessment_row(session: Any, assessment_id: str) -> Any:
    from backend.app.term1 import models

    row = session.get(models.Assessment, assessment_id)
    if row is None:
        raise PatientReadRefused("assessment_unresolvable")
    return row


def _snapshot_row(session: Any, snapshot_id: str) -> Any:
    from backend.app.term1 import models

    row = session.get(models.AssessmentSnapshot, snapshot_id)
    if row is None:
        raise PatientReadRefused("snapshot_unresolvable")
    return row


__all__ = [
    "ARM_PATIENT_B",
    "ARM_STATUS_ONLY",
    "DEFAULT_LANGUAGE",
    "SUPPORTED_LANGUAGES",
    "PatientLeakageRefused",
    "PatientReadRefused",
    "PatientRequestRefused",
    "normalize_language",
    "read_patient_scientific",
]
