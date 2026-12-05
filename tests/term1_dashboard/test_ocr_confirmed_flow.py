"""The OCR-confirmed client flow: identities in, values never substituted.

The contract is a strict XOR. ``manual`` carries ``panel_input`` and a null
``ocr_source``; ``ocr_confirmed`` carries an identity-only ``ocr_source`` and no
``panel_input`` at all, because the backend re-reads the five values from the
confirmed extraction. These tests pin both halves, and pin the refusal that the
ordinary (unscoped) deployment still returns.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "delivery" / "term1-dashboard"))
sys.path.insert(0, str(ROOT / "tests" / "term1_dashboard"))

from term1_dashboard.transport import contract as c  # noqa: E402

ASSIGNMENT_ID = "50000000-0000-4000-8000-000000000001"
PROFILE_ID = "90000000-0000-4000-8000-0000000000aa"
DOCUMENT_ID = "60000000-0000-4000-8000-000000000001"
EXTRACTION_ID = "70000000-0000-4000-8000-000000000001"

PATIENT = ("patient@cardioassist.local", "demo-patient-passphrase")


def _source(**overrides):
    source = {"document_id": DOCUMENT_ID, "extraction_id": EXTRACTION_ID,
              "extraction_version": 1}
    source.update(overrides)
    return source


# ----------------------------------------------------------------- manual
def test_manual_body_carries_panel_input_and_a_null_ocr_source():
    body = c.assessment_body(ASSIGNMENT_ID, PROFILE_ID,
                             {"age": 58, "sex": 1, "cp": 3}, {"age": "years"},
                             {"trestbps": "not_measured"})
    assert body["input_mode"] == "manual"
    assert body["panel_input"]["inputs"] == {"age": 58, "sex": 1, "cp": 3}
    assert body["panel_input"]["units"] == {"age": "years"}
    assert body["panel_input"]["missing_reasons"] == {"trestbps": "not_measured"}
    assert "ocr_source" not in body


def test_manual_body_refuses_to_carry_an_ocr_source():
    with pytest.raises(c.RequestShapeError):
        c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                          input_mode="manual", ocr_source=_source())


# --------------------------------------------------------------- ocr path
def test_ocr_confirmed_body_is_the_served_xor_shape():
    body = c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                             input_mode="ocr_confirmed", ocr_source=_source())
    assert body["input_mode"] == "ocr_confirmed"
    assert body["ocr_source"] == _source()
    assert "panel_input" not in body
    # exactly the members the served create request documents
    assert set(body) == {"contract_version", "assignment_id", "health_profile_id", "panel_id",
                         "panel_version", "input_mode", "ocr_source"}


def test_ocr_confirmed_body_never_carries_caller_values():
    """Even if a caller passes values, they must not reach the wire."""

    body = c.assessment_body(ASSIGNMENT_ID, PROFILE_ID,
                             {"age": 58, "sex": 1, "cp": 3, "trestbps": 130, "restecg": 1},
                             {"age": "years"}, {},
                             input_mode="ocr_confirmed", ocr_source=_source())
    assert "panel_input" not in body
    assert "age" not in str(body)


def test_ocr_source_refuses_feature_values_smuggled_beside_identities():
    with pytest.raises(c.RequestShapeError, match="identities only"):
        c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                          input_mode="ocr_confirmed", ocr_source=_source(age=58))


@pytest.mark.parametrize("bad", [
    {"document_id": DOCUMENT_ID, "extraction_id": EXTRACTION_ID},
    {"document_id": DOCUMENT_ID, "extraction_version": 1},
    _source(extraction_version=0),
    _source(extraction_version="1"),
    _source(extraction_version=True),
    _source(document_id="not-a-uuid"),
])
def test_an_incomplete_or_invalid_extraction_identity_is_refused(bad):
    with pytest.raises(c.RequestShapeError):
        c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                          input_mode="ocr_confirmed", ocr_source=bad)


def test_ocr_confirmed_without_an_identity_is_refused():
    with pytest.raises(c.RequestShapeError):
        c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {}, input_mode="ocr_confirmed")


def test_the_extraction_version_is_forwarded_verbatim():
    body = c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                             input_mode="ocr_confirmed",
                             ocr_source=_source(extraction_version=7))
    assert body["ocr_source"]["extraction_version"] == 7


# ------------------------------------------------------- against the mock
def test_the_mock_refuses_ocr_inference_until_scope_is_granted():
    from term1_dashboard.transport import HttpTransport, Refused

    from mock_d5c import MockServer

    with MockServer() as server:
        http = HttpTransport(server.base_url, enabled=True, timeout=5)
        http.login(*PATIENT)
        body = c.assessment_body(ASSIGNMENT_ID, PROFILE_ID, {}, {}, {},
                                 input_mode="ocr_confirmed", ocr_source=_source())
        with pytest.raises(Refused) as caught:
            http.create_assessment_with_body(key="assessments.create_ocr", body=body)
        assert caught.value.code == "ocr_inference_not_authorized"
        assert caught.value.status == 403
        sent = [row for row in server.state.requests if row.get("method") == "POST"
                and row.get("path") == "/v1/assessments"]
        assert sent, "the request must actually have been sent to be refused"
        # the refusal is about authorization, not about the body being malformed
        assert caught.value.details is None or isinstance(caught.value.details, dict)
