"""The patient scientific read: strict, fail-closed, nothing computed.

These tests are contract tests, not rendering tests. They pin the two permitted
shapes, every refusal path, and the two absences that matter most: the client
computes no science, and no client state can upgrade a status-only answer.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DASH = ROOT / "delivery" / "term1-dashboard"
sys.path.insert(0, str(DASH))
sys.path.insert(0, str(ROOT / "tests" / "term1_dashboard"))

import mock_d5c  # noqa: E402
from term1_dashboard.transport import CAPABILITIES  # noqa: E402
from term1_dashboard.views import patient_science as ps  # noqa: E402

SCHEMA_DIR = DASH / "term1_dashboard" / "data" / "ibee" / "patient_b_v2"


def _r2(language: str = "en") -> dict:
    return json.loads(json.dumps(mock_d5c._patient_b_document(language)))


# ------------------------------------------------------------------ the pin
def test_vendored_schema_is_the_pinned_ibee_r2_blob():
    """The schema must be a byte-identical copy of IBEE-R2's blob."""

    sources = json.loads((SCHEMA_DIR / "SOURCES.json").read_text(encoding="utf-8"))
    raw = (SCHEMA_DIR / "patient_b.schema.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sources["sha256"]
    assert sources["pin_commit"] == "7cc7e50782b8ea90198fa4d765d3bdf761ac51f8"
    assert sources["verbatim"] is True
    document = json.loads(raw)
    assert document["$id"] == sources["schema_id"]
    assert document["properties"]["schema_version"]["const"] == ps.PATIENT_B_SCHEMA_VERSION


def test_schema_pins_five_cards_and_the_two_states():
    document = ps.patient_b_schema()
    cards = document["properties"]["feature_cards"]
    assert cards["minItems"] == cards["maxItems"] == 5
    assert document["properties"]["patient_display_state"]["const"] == "SCIENTIFIC_RESEARCH_ONLY"
    assert (document["properties"]["presentation_status"]["const"]
            == "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION")
    assert document["$defs"]["limeStatus"]["properties"]["weights_exposed"]["const"] is False


# ------------------------------------------------------------ the two shapes
def test_a_valid_r2_document_is_accepted_in_both_languages():
    for language in ("en", "ar-EG"):
        result = ps.classify(_r2(language), language=language)
        assert result.kind == ps.KIND_SCIENTIFIC_R2, result.detail
        assert result.renders_science
        assert len(result.document["feature_cards"]) == 5


def test_the_status_only_shape_is_accepted_and_renders_no_science():
    result = ps.classify(mock_d5c._status_only_document("a" * 8, "en"), language="en")
    assert result.kind == ps.KIND_STATUS_ONLY
    assert not result.renders_science
    document = result.document or {}
    assert document["schema_version"] == ps.PRESENTATION_SCHEMA_VERSION
    assert document["patient_display_state"] == "STATUS_ONLY"
    # the schema forces the redaction, so these are structurally absent
    assert document["binding"] == {}
    assert document["feature_explanations"] == []
    assert document["scientific"] is None and document["overall_explanation"] is None
    assert document["result_binding"] is None
    assert "research_score" not in document


def test_the_vendored_presentation_schema_is_the_pinned_blob():
    sources = json.loads((SCHEMA_DIR / "SOURCES.json").read_text(encoding="utf-8"))
    extra = sources["additional_schemas"][0]
    raw = (SCHEMA_DIR / "presentation.schema.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == extra["sha256"]
    assert extra["git_blob"] == "92e5957b12b41a258a7ee69796ec86dae0439798"
    assert ps.presentation_schema()["$id"] == extra["schema_id"]
    # the patient branch is the redaction, enforced by the schema itself
    patient_branch = ps.presentation_schema()["allOf"][0]["then"]
    assert patient_branch["properties"]["presentation_status"]["const"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert patient_branch["properties"]["feature_explanations"]["maxItems"] == 0


@pytest.mark.parametrize("smuggle", [
    ("scientific", {"score": 0.9}),
    ("feature_explanations", [{"feature_id": "age"}]),
    ("binding", {"assessment_id": "a1000000-0000-4000-8000-000000000001"}),
    ("result_binding", {"result_id": "x"}),
    ("raw_model_score", 0.9),
])
def test_a_status_only_document_that_smuggles_content_is_refused(smuggle):
    key, value = smuggle
    document = mock_d5c._status_only_document("a" * 8, "en")
    document[key] = value
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "schema_invalid"


def test_a_doctor_projection_is_never_rendered_as_a_patient_view():
    """The same schema's doctor branch carries identifiers; it is refused."""

    document = mock_d5c._status_only_document("a" * 8, "en")
    document["role"] = "doctor"
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "unexpected_presentation"


def test_a_patient_b_document_is_never_downgraded_to_status_only():
    document = _r2()
    del document["research_score"]
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "schema_invalid"


def test_the_mock_fixtures_are_schema_valid_not_merely_parseable():
    """A near-miss must be refused; only the real fixture passes."""

    validator = ps._validator()
    assert validator is not None
    assert list(validator.iter_errors(_r2("en"))) == []
    broken = _r2("en")
    broken["feature_cards"] = broken["feature_cards"][:4]
    assert list(validator.iter_errors(broken))


# -------------------------------------------------------------- refusals
@pytest.mark.parametrize(
    "document, refusal",
    [
        (["not", "a", "document"], "not_an_object"),
        ("a string", "not_an_object"),
        (None, "not_an_object"),
        ({"schema_version": "cardioassist.term1.explanation_patient_b/v3"}, "unknown_schema_version"),
        ({"schema_version": "cardioassist.term1.doctor_presentation/v1"}, "unexpected_presentation"),
        ({"schema_version": "v1", "patient_display_state": "SOMETHING_ELSE"},
         "unexpected_presentation"),
    ],
)
def test_every_unpermitted_body_is_refused(document, refusal):
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == refusal
    assert result.document is None


def test_an_r2_flagged_document_with_the_wrong_presentation_is_refused():
    document = _r2()
    document["presentation_status"] = "PATIENT_DISPLAY_UNAUTHORIZED"
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "unexpected_presentation"


def test_an_r2_document_missing_one_card_is_refused_not_trimmed():
    document = _r2()
    del document["feature_cards"][4]
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "schema_invalid"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d.pop("limitations"),
        lambda d: d["research_score"].__setitem__("value", 1.4),
        lambda d: d["feature_cards"][0].__setitem__("model_contribution", {}),
        lambda d: d["lime"].__setitem__("weights_exposed", True),
        lambda d: d["provenance"].__setitem__("clinical_use_status", "APPROVED"),
        lambda d: d["feature_cards"][0].__setitem__("raw_model_score", 0.9),
        lambda d: d.__setitem__("extra_member", "smuggled"),
    ],
)
def test_schema_violations_are_refused(mutation):
    document = _r2()
    mutation(document)
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "schema_invalid"


def test_a_patient_document_carrying_a_doctor_identifier_is_refused():
    """Doctor-only identifiers must never reach a patient surface."""

    document = _r2()
    document["feature_cards"][0]["model_contribution"]["shap_value"] = 0.31
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_REFUSED
    assert result.refusal == "schema_invalid"


# ------------------------------------------------ no client-side science
def test_the_client_never_recomputes_a_direction_or_a_share():
    """Changing only served numbers must change only what is printed."""

    document = _r2()
    document["feature_cards"][0]["model_contribution"]["direction"] = "negative"
    document["feature_cards"][0]["model_contribution"]["relative_magnitude"] = 0.0123
    result = ps.classify(document, language="en")
    assert result.kind == ps.KIND_SCIENTIFIC_R2
    card = result.document["feature_cards"][0]
    assert card["model_contribution"]["direction"] == "negative"
    text, bits = ps._contribution_line(card["model_contribution"])
    assert "0.0123" in bits
    assert "negative" in bits


def test_the_screen_module_references_no_threshold_or_probability_vocabulary():
    """The patient renderer must not contain risk-band thresholds at all."""

    source = (DASH / "term1_dashboard" / "views" / "patient_science.py").read_text(encoding="utf-8")
    for forbidden in ("risk_band", "personal_risk_percentage", "diagnostic_threshold",
                      "future_event_probability", "calibration_meta"):
        assert forbidden not in source, forbidden


def test_score_formatting_preserves_the_served_digits():
    assert ps._format_score(0.7314) == "0.7314"
    assert ps._format_score(0.5) == "0.5"
    assert ps._format_score(0) == "0"


# ------------------------------------------------------- capability state
def test_the_patient_route_is_now_served():
    """URC §6: the route EXISTS on the unified candidate.

    Route existence is the only claim this makes. It is deliberately separate from
    ``test_disclosure_is_still_blocked_by_scope`` below, because a served route that
    silently implied authorized science is exactly what the inventory must not do.
    """
    capability = CAPABILITIES["patient.scientific_read"]
    assert capability.state == "SERVED"
    assert capability.method == "GET"
    assert capability.path == "/v1/me/assessments/{assessment_id}/scientific-read"
    assert capability.available


def test_disclosure_is_still_blocked_by_scope_even_though_the_route_is_served():
    """The four facts Central said to keep apart, asserted as separate states.

    Route existence (SERVED) does not imply Patient B authorization
    (BLOCKED_BY_SCOPE), OCR authorization, or genuine evidence.
    """
    assert CAPABILITIES["patient.scientific_read"].state == "SERVED"
    assert CAPABILITIES["patient.scientific_disclosure"].state == "BLOCKED_BY_SCOPE"
    assert CAPABILITIES["patient_b.display"].state == "PENDING_D5C"
    assert CAPABILITIES["ocr.to_inference"].state == "PENDING_D5C"
    assert not CAPABILITIES["patient.scientific_disclosure"].available


def test_the_served_route_is_actually_requested_and_the_answer_is_passed_through():
    """A served route must be SENT, not pre-emptively refused.

    Refusing client-side would hide the backend's real behaviour, including its
    refusals. The transport sends the request and hands back whatever arrives; the
    consumer then validates it. Nothing here enables science.
    """
    from term1_dashboard.transport import HttpTransport, UpstreamUnavailable

    client = HttpTransport(base_url="http://127.0.0.1:9", enabled=True)
    # Port 9 is closed, so the request is genuinely attempted and fails at the
    # network, which is proof it was not short-circuited by a capability guard.
    with pytest.raises(UpstreamUnavailable):
        client.patient_scientific_read("a1000000-0000-4000-8000-000000000001", "en")
    assert client.calls, "the request must have been attempted"


def test_no_client_setting_can_grant_patient_science():
    """Grep the dashboard's own state surface for a patient-science override."""

    views = DASH / "term1_dashboard"
    offenders = []
    for path in views.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for needle in ("allow_patient_science", "patient_science_enabled",
                       "grant_patient_b", "force_scientific_read", "show_science"):
            if needle in text:
                offenders.append((path.name, needle))
    assert offenders == []
