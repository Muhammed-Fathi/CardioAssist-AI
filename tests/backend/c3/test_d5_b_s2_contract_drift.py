"""D5-B — pin the measured S2 contract drift so the correction is deliberate.

The frozen S2 response schema cannot describe an assessment that has landed at
``PENDING_REVIEW``, which is the completion lifecycle's real terminal state. This
is a PRE-EXISTING defect: D5-A deliberately did not amend the frozen contract,
and added a separate scientific-read path instead.

These tests do not fix it (the fix needs a numbered contract revision and is
proposed in ``docs/term1/d5_b/S2_CONTRACT_CORRECTION_PROPOSAL.md``). They pin the
current facts so that:

* the drift cannot change silently in either direction; and
* when the amendment lands, exactly these assertions must be updated, which makes
  the change REVIEWABLE rather than incidental.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from backend.app.term1 import constants

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = (
    ROOT
    / "shared"
    / "contracts"
    / "term1"
    / "schemas"
    / "term1_assessment_get_response.schema.json"
)


def _schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def test_status_enum_now_describes_the_landing_state():
    """D5-C §9: the amendment landed; the tripwire has flipped as intended.

    D5-B pinned the drift (PENDING_REVIEW absent). Central accepted the minimal
    documented correction, so this test now asserts the corrected contract and
    fails if the member is ever removed again.
    """
    enum = _schema()["properties"]["status"]["enum"]
    assert constants.ASSESSMENT_PENDING_REVIEW == "PENDING_REVIEW"
    assert "PENDING_REVIEW" in enum
    # the correction is strictly additive: nothing was removed
    assert "INPUT_VALIDATED" in enum
    assert "INFERENCE_UNAVAILABLE" in enum


def test_the_rest_of_the_contract_does_not_drift():
    """Only the enum is stale; every other element matches live behaviour.

    Central's directive listed several suspects. Measuring them shows one real
    drift, which keeps the proposed correction to a single line.
    """
    schema = _schema()
    properties = schema["properties"]

    # research_output is genuinely always null on the S2 route
    assert properties["research_output"] == {"type": "null"}
    assert "research_output" in schema["required"]

    # review_version is non-nullable and live behaviour always supplies an int
    assert properties["review_version"]["type"] == "integer"
    assert properties["review_version"]["minimum"] == 0
    assert constants.REVIEW_NOT_REVIEWED == "NOT_REVIEWED"

    # the contract stays closed
    assert schema["additionalProperties"] is False
    assert len(properties) == 21


def test_live_doctor_projection_keys_match_the_frozen_property_set():
    """The live S2 doctor projection has exactly the frozen property set.

    Enumerated by CALLING the real builder, so it cannot rot. The important
    consequence: the drift is a VALUE problem (one missing enum member), never a
    shape problem -- which is why D5-A could add a separate scientific-read path
    without touching the frozen contract.
    """
    from backend.app.term1 import assessments

    snapshot = SimpleNamespace(
        snapshot_json={
            "inputs": {},
            "units": {},
            "missing_reasons": {},
            "attached_documents": [],
        },
        snapshot_sha256="a" * 64,
    )
    live = set(assessments._doctor_projection(_FakeAssessment(), snapshot))
    schema_keys = set(_schema()["properties"])
    assert live == schema_keys, sorted(live ^ schema_keys)


class _FakeAssessment:
    """Minimal row so the real projection builder can be enumerated."""

    assessment_id = "00000000-0000-4000-8000-000000000001"
    assignment_id = "00000000-0000-4000-8000-000000000002"
    health_profile_id = "00000000-0000-4000-8000-000000000005"
    snapshot_id = "00000000-0000-4000-8000-000000000004"
    panel_id = "da_a2_resting_v1"
    panel_version = "1.0.0"
    source_kind = "synthetic_demo_patient_manual"
    source_contract_version = "term1.snapshot/v1"
    status = "PENDING_REVIEW"
    reason_code = None
    review_state = "NOT_REVIEWED"
    review_version = 0
    created_at = "2026-12-05T00:00:00Z"
    updated_at = "2026-12-05T00:00:00Z"


def test_the_frozen_contract_file_is_unmodified_by_d5():
    """D5 must not have edited the accepted contract or the served document."""
    import hashlib

    openapi = ROOT / "delivery" / "term1-shell" / "openapi.json"
    digest = hashlib.sha1(openapi.read_bytes()).hexdigest()
    assert digest == "553b4a405c8914029768835760852d75b9060017"
