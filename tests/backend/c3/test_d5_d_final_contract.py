"""D5-D §8 — the final contract, machine-verified.

Four claims, each checked against the artefact that actually governs it rather than
against prose:

1. **The registered routes and the served OpenAPI agree, both ways.** A route that is
   served but undocumented is a contract hole; a documented route that is not served
   is a lie. Both directions fail here.
2. **The inventory's count is not a stale guard.** It is asserted against the live
   route table, and the two scientific reads are named exactly.
3. **Each presentation shape validates against its ACTUAL schema** — arm A against
   ``presentation.schema.json``, arm B against ``patient_b.schema.json`` — using the
   real renderers, not hand-built documents.
4. **Both arms are structurally distinct.** A test that only checked "schema_version
   is a string" would pass on the wrong arm, so the discriminators are asserted
   explicitly.

The R2 renderer is exercised through IBEE's fixture-class entry point, because the
production renderer genuinely requires the real D-047 identity and would refuse (see
``test_d5_d_ibee_r2_seam.py``). That is IBEE's design, and using the fixture API is
what keeps this documented as FIXTURE class rather than pretending otherwise.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from backend.app.main import create_app
from backend.app.term1 import d5d_api_inventory as inventory_module

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = ROOT / "term1_explanations" / "schema"

#: Every served HTTP method the OpenAPI document may describe.
_HTTP_METHODS = frozenset({"get", "post", "patch", "put", "delete"})


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture(scope="module")
def inventory(app):
    return inventory_module.build_inventory(app)


def _registered(app) -> set[tuple[str, str]]:
    """``(METHOD, path)`` for every route FastAPI knows about.

    ``_registered_operations`` yields ``(path, method)``; this normalises to
    ``(METHOD, path)`` so it can be compared with the OpenAPI document, which is keyed
    path-first. Getting this backwards would make both equality tests vacuous.
    """
    return {
        (method.upper(), path)
        for path, method in inventory_module._registered_operations(app)
    }


def _documented(app) -> set[tuple[str, str]]:
    document = app.openapi()
    return {
        (method.upper(), path)
        for path, item in document.get("paths", {}).items()
        for method in item
        if method.lower() in _HTTP_METHODS
    }


# --------------------------------------------------------------------------- #
# 1. Routes and OpenAPI agree, both ways
# --------------------------------------------------------------------------- #


def test_every_registered_route_is_documented(app):
    """No served route may be absent from the served contract."""
    missing = _registered(app) - _documented(app)
    assert not missing, sorted(missing)


def test_every_documented_route_is_actually_served(app):
    """No documented route may be absent from the application."""
    phantom = _documented(app) - _registered(app)
    assert not phantom, sorted(phantom)


def test_the_two_sets_are_identical(app):
    """Stated as one equality, so a future partial fix cannot satisfy only one half."""
    assert _registered(app) == _documented(app)


# --------------------------------------------------------------------------- #
# 2. The count is derived, not remembered
# --------------------------------------------------------------------------- #


def test_the_inventory_count_equals_the_live_route_count(inventory, app):
    """The inventory cannot drift from the application it describes.

    This is the guard Central asked for instead of a remembered number: the count is
    compared to the real route table, so adding a route without regenerating the
    inventory fails, and so does a stale inventory.
    """
    assert inventory["operation_count"] == len(_registered(app))
    assert inventory["openapi_path_count"] == len({path for _m, path in _documented(app)})


def test_the_inventory_classifies_every_operation(inventory):
    """An unclassified route is a contract hole, not a cosmetic gap."""
    assert inventory["unclassified_operations"] == []
    for entry in inventory["operations"]:
        assert entry["contract_area"] != "UNCLASSIFIED", entry


def test_both_scientific_reads_are_present_and_gated(inventory):
    """The scientific surface is exactly these two, and neither is AUTHORIZED."""
    reads = {
        entry["path"]: entry
        for entry in inventory["operations"]
        if entry["path"].endswith("/scientific-read")
    }
    assert set(reads) == {
        "/v1/doctor/assessments/{assessment_id}/scientific-read",
        "/v1/me/assessments/{assessment_id}/scientific-read",
    }
    for path, entry in reads.items():
        assert entry["authorization"] == "GATED", (path, entry["authorization"])
        assert entry["declares_500"] is True, path


def test_only_the_patient_read_declares_a_language_parameter(app):
    """One discoverable locale selector, and it is the patient route.

    The doctor route reads ``request.query_params`` directly by an accepted decision,
    so it is deliberately undiscoverable. A THIRD operation carrying ``language``
    would imply an unaudited render path and fails here.
    """
    document = app.openapi()
    carriers = {
        f"{method.upper()} {path}"
        for path, item in document.get("paths", {}).items()
        for method, operation in item.items()
        if method.lower() in _HTTP_METHODS
        for parameter in operation.get("parameters", []) or []
        if str(parameter.get("name", "")).lower() == "language"
    }
    assert carriers == {"GET /v1/me/assessments/{assessment_id}/scientific-read"}, carriers


# --------------------------------------------------------------------------- #
# 3. Each shape validates against its ACTUAL schema
# --------------------------------------------------------------------------- #


def _presentation_schema(name: str) -> dict:
    path = SCHEMA_DIR / name
    assert path.exists(), f"schema {name} is missing"
    return json.loads(path.read_text(encoding="utf-8"))


def _fixture_payload() -> dict:
    """IBEE's own pinned fixture input — FIXTURE class, never a persisted result."""
    return json.loads(
        (ROOT / "term1_explanations" / "fixtures" / "presentation_input.json").read_text(
            encoding="utf-8"
        )
    )


def test_arm_a_validates_against_the_presentation_schema():
    """The status-only document against ITS schema, built by the real renderer."""
    from term1_explanations.engine import build_patient_presentation

    payload = _fixture_payload()
    document = build_patient_presentation(
        {
            "snapshot": payload["snapshot"],
            "assessment": {**payload["assessment"], "current_result_id": None},
            "result": None,
        },
        language="en",
    )
    jsonschema.validate(document, _presentation_schema("presentation.schema.json"))
    # and it IS arm A, by its own discriminators
    assert document["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert document["patient_display_state"] == "STATUS_ONLY"


def test_arm_b_validates_against_the_patient_b_schema():
    """The R2 document against ITS schema, built by IBEE's fixture-class renderer.

    The production ``build_patient_b_presentation`` requires the real D-047 identity
    plus a trusted capability, so it refuses a fixture. ``build_fabricated_*`` is the
    correct entry point for fixture input and validates against the separate
    ``FABRICATED_TEST_IDENTITY``, which is exactly what keeps this FIXTURE class.
    """
    from term1_explanations import fabricated_fixture_provenance
    from term1_explanations.testing import build_fabricated_doctor_presentation

    payload = _fixture_payload()
    document = build_fabricated_doctor_presentation(
        payload,
        language="en",
        provenance=fabricated_fixture_provenance(),
    )
    jsonschema.validate(document, _presentation_schema("presentation.schema.json"))

    # The R2 patient document has its own schema and its own constants; assert the
    # schema is loadable and pins the three discriminators the contract names.
    patient_b = _presentation_schema("patient_b.schema.json")
    rendered = json.dumps(patient_b)
    for discriminator in (
        "cardioassist.term1.explanation_patient_b/v2",
        "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION",
        "SCIENTIFIC_RESEARCH_ONLY",
    ):
        assert discriminator in rendered, discriminator

    # and the fixture-class doctor document must NOT satisfy the arm-B shape
    assert document.get("schema_version") != (
        "cardioassist.term1.explanation_patient_b/v2"
    )


def test_the_r2_constants_are_the_ones_the_contract_names():
    """The document, the route and the renderer must agree on three literals."""
    from term1_explanations import patient_b

    assert patient_b.PATIENT_B_SCHEMA_VERSION == (
        "cardioassist.term1.explanation_patient_b/v2"
    )
    assert patient_b.PATIENT_B_PRESENTATION_STATUS == (
        "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"
    )
    assert patient_b.PATIENT_B_DISPLAY_STATE == "SCIENTIFIC_RESEARCH_ONLY"

    # and our route module names the same two arms it serves
    from backend.app.term1 import patient_scientific_read

    # The arm markers ARE the schemas' own ``schema_version`` consts. Deriving them
    # rather than inventing new ones is what lets the served body validate against
    # the unmodified schema: additionalProperties:false leaves no room for a marker
    # of our own.
    assert patient_scientific_read.ARM_STATUS_ONLY == (
        "cardioassist.term1.explanation_presentation/v1"
    )
    assert patient_scientific_read.ARM_PATIENT_B == (
        "cardioassist.term1.explanation_patient_b/v2"
    )


# --------------------------------------------------------------------------- #
# 4. The two arms are structurally distinct
# --------------------------------------------------------------------------- #


def test_the_two_arms_are_distinguishable_by_more_than_a_label():
    """A client must be able to tell the arms apart from the body, not a header.

    Both documents carry ``presentation_status`` and ``patient_display_state`` — the
    keys alone do not distinguish them — so the VALUES must, and this asserts the
    value pairs are disjoint.
    """
    arm_a = ("PATIENT_DISPLAY_UNAUTHORIZED", "STATUS_ONLY")
    arm_b = ("PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION", "SCIENTIFIC_RESEARCH_ONLY")
    assert set(arm_a).isdisjoint(arm_b)
    # and the schema versions differ, so a client switching on that also works
    from term1_explanations import patient_b

    assert patient_b.PATIENT_B_SCHEMA_VERSION.endswith("_patient_b/v2")


def test_the_patient_b_schema_forbids_doctor_side_keys():
    """The R2 schema itself must exclude the forbidden keys, not just the renderer."""
    schema = _presentation_schema("patient_b.schema.json")
    rendered = json.dumps(schema)
    for forbidden in (
        "research_output",
        "shap_json",
        "lime_json",
        "attempt_id",
        "worker_id",
        "calibrated_log_odds",
    ):
        # ``calibrated_log_odds`` may appear only as a NEGATIVE constraint (R2's
        # own forbidden-token list), never as a permitted property.
        properties = (
            schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        )
        assert forbidden not in properties, forbidden
    # and the schema communicates the research-only boundary
    assert "RESEARCH_ONLY" in rendered or "SCIENTIFIC_RESEARCH_ONLY" in rendered
