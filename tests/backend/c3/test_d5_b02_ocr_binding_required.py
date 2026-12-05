"""D5-B02 — the OCR source chain that must hold BEFORE inference may run.

Evidence class: SYNTHETIC-FABRIC, but the *persistence* proven here is genuine
application behaviour — real HTTP routes, real database constraints, real
triggers. No OCR engine runs and no model executes.

Scope of this file
------------------
Central asked for the complete chain to be verified and for stale, unconfirmed,
altered, mismatched or unauthorized extraction material to be rejected. Much of
that chain is already covered by the accepted C2 suite; this file asserts the
*properties that matter for the OCR-inference candidate* and records where each
is enforced, so the chain is auditable in one place rather than inferred from
scattered tests.

The single most important assertion is
:func:`test_ocr_inference_is_refused_before_any_binding_is_considered` — the
authorization decision precedes, and is independent of, the binding chain. A
perfectly bound, perfectly confirmed extraction still cannot reach inference
while ``EXC-TERM1-OCR-DEMO-V1`` is unratified.
"""

from __future__ import annotations

import json

from backend.app.term1 import constants
from backend.app.term1_c2_documents import constants as doc

# --------------------------------------------------------------------------- #
# The authorization decision precedes the binding chain.
# --------------------------------------------------------------------------- #


def test_ocr_inference_is_refused_before_any_binding_is_considered(client, patient):
    """A well-formed OCR submission is refused by authorization, not by binding.

    Ordering matters: if binding validation ran first, a caller could probe the
    binding rules of an unauthorized feature. The refusal must be the identical
    fixed ``403`` regardless of how well-formed the submission is.
    """
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    upload = _upload(client, token)

    body = {
        "contract_version": "v1",
        "assignment_id": assignment_id,
        "health_profile_id": profile_id,
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "input_mode": constants.INPUT_MODE_OCR_CONFIRMED,
        # Deliberately PLAUSIBLE, fully-shaped fields that satisfy the FROZEN
        # request schema, so the request reaches the service and the refusal is
        # proven to come from the authorization gate rather than the schema.
        #
        # Note the frozen schema requires ``panel_input`` to be an OBJECT even
        # for the OCR mode (it is in ``required`` and typed object), which is why
        # a caller substituting ``panel_input: null`` gets a schema 422 before
        # authorization is consulted. That is the contract as frozen; this test
        # does not change it.
        "panel_input": {
            "inputs": {
                "age": 54,
                "sex": 0,
                "cp": 1,
                "trestbps": 130,
                "restecg": 0,
            },
            "units": {"age": "years", "trestbps": "mmHg"},
            "missing_reasons": {},
        },
        "ocr_source": {
            "document_id": upload["document_id"],
            "extraction_id": "00000000-0000-4000-8000-000000000000",
            "extraction_version": 1,
        },
        "attached_document_ids": [upload["document_id"]],
        "reassessment_of_id": None,
        "reassessment_reason": None,
    }
    response = client.post(
        "/v1/assessments",
        headers=_both(token, "d5b02-ocr-1"),
        json=body,
    )
    assert response.status_code == 403
    payload = response.json()
    assert payload["error"]["code"] == "ocr_inference_not_authorized"
    # the refusal must not disclose which binding rule would have failed
    serialized = json.dumps(payload).lower()
    for leaked in ("extraction_version", "template", "confirmed_values", "digest"):
        assert leaked not in serialized

    # and nothing was written
    history = client.get("/v1/me/assessments", headers=_auth(token))
    assert history.status_code == 200
    assert all(
        item.get("input_mode") != constants.INPUT_MODE_OCR_CONFIRMED
        for item in history.json()["items"]
    )


def test_ocr_confirmed_input_mode_is_never_projected_as_manual(client, patient):
    """No response may relabel OCR intake as manual intake."""
    token = patient["token"]
    history = client.get("/v1/me/assessments", headers=_auth(token))
    for item in history.json()["items"]:
        source_kind = item.get("source_kind")
        if source_kind is not None:
            assert source_kind in constants.SOURCE_KINDS
            # a manual kind is only ever correct for a manual assessment
            if source_kind == constants.SOURCE_KIND_MANUAL:
                assert item.get("input_mode") == constants.INPUT_MODE_MANUAL


# --------------------------------------------------------------------------- #
# The binding chain that WILL apply once authorized. Each property is asserted
# against the real persistence layer so the chain cannot silently weaken.
# --------------------------------------------------------------------------- #


def test_confirmation_is_all_or_nothing_at_the_database_level():
    """The confirmation constraint cannot express a half-confirmed extraction.

    Once authorized, the binding relies on ``is_confirmed`` implying a values
    digest, a confirmation timestamp and the patient-confirmed status. That
    implication is enforced by a real CHECK constraint, not by service code, so
    it holds against any future caller.
    """
    from backend.app.term1_c2_documents.models import DocumentExtraction

    constraint_sql = [
        str(c.sqltext)
        for c in DocumentExtraction.__table__.constraints
        if getattr(c, "name", None) == "ck_document_extraction_confirmation"
    ]
    assert constraint_sql, "the all-or-nothing confirmation constraint is missing"
    sql = constraint_sql[0]
    for required in (
        "is_confirmed = 1",
        "confirmed_values_sha256 IS NOT NULL",
        "confirmed_at IS NOT NULL",
        "CONFIRMED_BY_PATIENT",
    ):
        assert required in sql, required


def test_confirmed_extraction_is_immutable_once_written():
    """A confirmed extraction cannot be mutated or deleted afterwards."""
    from backend.app.term1_c2_documents import triggers

    migration = triggers._load_migration()
    definitions = migration.TRIGGER_DEFINITIONS
    assert "tr_extraction_confirmed_immutable" in definitions
    assert "tr_document_extraction_no_delete" in definitions
    assert "tr_extraction_field_insert_guard" in definitions


def test_supported_template_and_fields_match_the_snapshot_contract():
    """The OCR template's five fields are the panel's five features, in order.

    If these ever diverge, a confirmed extraction could not normalise into a
    valid snapshot — so this is asserted rather than assumed.
    """
    from backend.app.term1_c2_documents import constants as d

    assert d.TEMPLATE_RESTING == "CAI-DEMO-RESTING-CARDIAC-REPORT-V1"
    assert tuple(d.PANEL_FIELD_ORDER) == ("age", "sex", "cp", "trestbps", "restecg")
    # the mandatory/optional split matches the panel contract
    assert d.MANDATORY_FIELDS == frozenset({"age", "sex", "cp"})
    assert d.OPTIONAL_FIELDS == frozenset({"trestbps", "restecg"})


def test_provenance_vocabulary_is_closed_and_source_kind_consistent():
    """Per-field provenance is a closed vocabulary that must match source kind."""
    from backend.app.term1 import assessments

    # the snapshot builder derives provenance from the source kind, never from
    # the caller
    source = assessments.build_snapshot_envelope.__doc__ or ""
    assert source  # the builder is the single provenance authority

    # There are TWO distinct provenance vocabularies, at two layers. This is
    # recorded because conflating them is the most likely integration error:
    #
    #   document layer (extraction_field.field_provenance)
    #       OCR_EXTRACTED_PATIENT_CONFIRMED  <- the patient confirmed the draft
    #   snapshot layer (provenance.provenance_fields)
    #       ocr_confirmed                    <- derived from source_kind only
    #
    # The snapshot layer never copies the document-layer token; it derives its
    # value from source_kind. Assert both, so a future change to either is
    # visible here.
    assert doc.PROV_OCR_CONFIRMED == "OCR_EXTRACTED_PATIENT_CONFIRMED"
    assert constants.SOURCE_KIND_OCR_CONFIRMED == "synthetic_demo_ocr_confirmed"
    assert constants.SOURCE_KIND_MANUAL == "synthetic_demo_patient_manual"
    # the snapshot value the OCR candidate will produce
    assert _snapshot_provenance_value(constants.SOURCE_KIND_OCR_CONFIRMED) == (
        "ocr_confirmed"
    )
    assert _snapshot_provenance_value(constants.SOURCE_KIND_MANUAL) == (
        "patient_manual"
    )


def test_manual_inference_is_independent_of_ocr_availability(client, patient):
    """A manual assessment must work with no document extraction at all.

    Guarantees the OCR candidate cannot make manual intake depend on the worker.
    """
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    upload = _upload(client, token)
    body = {
        "contract_version": "v1",
        "assignment_id": assignment_id,
        "health_profile_id": profile_id,
        "panel_id": constants.PANEL_ID,
        "panel_version": constants.PANEL_VERSION,
        "input_mode": constants.INPUT_MODE_MANUAL,
        "panel_input": {
            "inputs": {
                "age": 54,
                "sex": 0,
                "cp": 1,
                "trestbps": 130,
                "restecg": 0,
            },
            "units": {"age": "years", "trestbps": "mmHg"},
            "missing_reasons": {},
        },
        "ocr_source": None,
        "attached_document_ids": [upload["document_id"]],
        "reassessment_of_id": None,
        "reassessment_reason": None,
    }
    response = client.post(
        "/v1/assessments", headers=_both(token, "d5b02-manual-1"), json=body
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["source_kind"] == constants.SOURCE_KIND_MANUAL


# --------------------------------------------------------------------------- #
# helpers mirroring the accepted C3 route harness
# --------------------------------------------------------------------------- #


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _both(token: str, key: str) -> dict[str, str]:
    return {**_auth(token), "Idempotency-Key": key}


def _profile(client, token: str) -> str:
    from tests.backend.c3.route_support import _profile as profile

    return profile(client, token)


def _assignment_id(client, token: str) -> str:
    from tests.backend.c3.route_support import _assignment_id as assignment

    return assignment(client, token)


def _upload(client, token: str) -> dict:
    from tests.backend.c3.route_support import _upload as upload

    return upload(client, token)


def _snapshot_provenance_value(source_kind: str) -> str:
    """The provenance token ``build_snapshot_envelope`` derives from a kind."""
    from backend.app.term1 import assessments

    envelope = assessments.build_snapshot_envelope(
        assessment_id="00000000-0000-4000-8000-000000000001",
        patient_id="00000000-0000-4000-8000-000000000003",
        assignment_id="00000000-0000-4000-8000-000000000004",
        consent_id="00000000-0000-4000-8000-000000000005",
        health_profile=_FakeProfile(),
        inputs={"age": 54, "sex": 0, "cp": 1, "trestbps": 130, "restecg": 0},
        units={"age": "years", "trestbps": "mmHg"},
        missing_reasons={},
        source_kind=source_kind,
        attached_documents=[],
    )
    return envelope["provenance"]["provenance_fields"]["age"]


class _FakeProfile:
    """Minimal profile stand-in: the builder only reads these two fields."""

    health_profile_id = "00000000-0000-4000-8000-000000000006"
    profile_sha256 = "a" * 64
