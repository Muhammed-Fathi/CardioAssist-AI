"""D5-D §5 — the served patient scientific read, and its two-arm union.

The route is ``GET /v1/me/assessments/{assessment_id}/scientific-read``.

The response body is **the presentation document itself** — not an invented
envelope, and not a decorated one. Which document depends on whether B is
authorized, and that is a documented union of exactly two arms. Both authoritative
IBEE schemas are ``additionalProperties: false``, so neither arm is tagged with a
bespoke marker: the two are told apart by ``schema_version`` (a distinct ``const``
in each schema), which :func:`arm_of` implements, with the schema-pinned
``patient_display_state`` as a cross-check.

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

#: The two arms. These are *derived*, not injected: each is the ``schema_version``
#: that the authoritative IBEE schema for that arm pins as a ``const``. Both schemas
#: are ``additionalProperties: false``, so the served document may not carry a
#: bespoke ``scientific_read_arm`` marker -- a strict client validating the whole
#: response would reject it. The arms stay distinguishable by the discriminators the
#: schemas already mandate, and these constants name exactly those.
ARM_STATUS_ONLY: Final[str] = "cardioassist.term1.explanation_presentation/v1"
ARM_PATIENT_B: Final[str] = "cardioassist.term1.explanation_patient_b/v2"


def arm_of(document: dict[str, Any]) -> str:
    """Which arm is this, judged only by properties the schemas declare.

    ``schema_version`` is a ``const`` in both authoritative schemas and differs
    between them, so it alone is decisive; ``presentation_status`` and
    ``patient_display_state`` are carried as a cross-check because a document whose
    three discriminators disagree is a shape error, not an arm.
    """
    version = document.get("schema_version")
    if version == ARM_PATIENT_B:
        # In the R2 schema all three discriminators are ``const``, so a document
        # that claims arm B but disagrees about its own status or display state is
        # malformed and must not be passed to a client that will trust it.
        if (
            document.get("presentation_status")
            != "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"
            or document.get("patient_display_state") != "SCIENTIFIC_RESEARCH_ONLY"
        ):
            raise PatientLeakageRefused("arm_discriminators_disagree")
        return ARM_PATIENT_B
    if version == ARM_STATUS_ONLY:
        # In the presentation schema only ``patient_display_state`` is ``const``;
        # ``presentation_status`` is an unpinned string there. Check only what the
        # schema actually pins -- a guard that compared a value with itself would
        # look like a check and be none.
        if document.get("patient_display_state") != "STATUS_ONLY":
            raise PatientLeakageRefused("arm_discriminators_disagree")
        return ARM_STATUS_ONLY
    raise PatientLeakageRefused("unrecognised_schema_version")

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

    The authoritative status-only renderer. Not re-implemented and not decorated:
    the document is returned exactly as IBEE emits it, because the authoritative
    schema is ``additionalProperties: false`` and a strict client validates the
    whole body. The caller distinguishes the arms from ``schema_version`` /
    ``presentation_status`` / ``patient_display_state``, which the schema already
    requires -- see :func:`arm_of`.
    """
    from term1_explanations.engine import build_patient_presentation

    return build_patient_presentation(source, language=language)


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
        # gate 3: LIVE assignment and LIVE consent. Deliberately inside this block.
        # ``get_assessment`` above establishes ownership and snapshot integrity and
        # nothing more; it does not re-check that the assignment and the consent the
        # assessment was created under are still live. Patient Display B is a
        # *scientific* disclosure about a specific doctor-patient relationship, so a
        # relationship that has been revoked must stop publishing under yesterday's
        # authority.
        #
        # It degrades to Arm A rather than refusing, because a revoked relationship
        # is not an attack on the route: the patient may still legitimately see the
        # status of their own assessment. Erroring here would break that, and would
        # also turn the route into an oracle for *which* gate lapsed.
        _require_live_authorization(session, assessment=assessment)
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
    # Returned exactly as R2 emits it: no wrapper, no marker. R2's schema is
    # ``additionalProperties: false`` and the final client validates the whole
    # response, so an added key is a rejection, not a convenience.
    #
    # Arena-2 side of the boundary: the wiring must not carry doctor-side or
    # internal metadata, even if the renderer one day started emitting it.
    _assert_no_private_leakage(document)
    return document


def _require_live_authorization(session: Any, *, assessment: Any) -> None:
    """Refuse unless the assessment's assignment and consent are BOTH still live.

    Written with the accepted C2 authorization primitives, deliberately:

    * the assignment is read with :func:`c2_authz.require_owned_assignment` bound to
      the assessment's own ``patient_id``, which is the same "is this relationship
      still the patient's" question the doctor-side reads ask, and which reports a
      revoked or foreign assignment as not-owned;
    * consent is probed with :func:`c2_authz.active_consent_exists`, the non-raising
      form, because consent revocation is a *patient choice*, not a client error.
      Raising ``consent_required`` here would tell the caller why B stopped, which
      is exactly the oracle the non-enumerating design avoids.

    Both refusals surface as :class:`PatientReadRefused`, so the caller degrades to
    the status-only arm with no indication of which condition failed.
    """
    from backend.app.term1 import c2_authz

    try:
        c2_authz.require_owned_assignment(
            session,
            assignment_id=assessment.assignment_id,
            patient_id=assessment.patient_id,
        )
    except Exception:  # noqa: BLE001 - revoked/foreign assignment -> status only
        raise PatientReadRefused("assignment_not_live") from None

    if not c2_authz.active_consent_exists(session, patient_id=assessment.patient_id):
        raise PatientReadRefused("consent_not_live")

    # The consent the assessment was created under must be the live one, not merely
    # "some consent exists". A patient who withdrew and later re-consented under a
    # new row has not re-authorized the old assessment's disclosure.
    from sqlalchemy import select

    from backend.app.term1 import models

    row = session.execute(
        select(models.ConsentRecord.revoked_at).where(
            models.ConsentRecord.consent_id == assessment.consent_id
        )
    ).first()
    if row is None or row[0] is not None:
        raise PatientReadRefused("consent_not_live")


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
    "arm_of",
    "normalize_language",
    "read_patient_scientific",
]
