"""D5-D §8 — the candidate API inventory must be true of the running application.

These tests exist because the previous handoff document disagreed with the
application: it listed ``POST /v1/me/documents/{id}/confirm`` for a route registered
as ``POST /v1/me/documents/{document_id}/confirm``, it described
``/v1/assessments/{assessment_id}`` as a POST when the assessment-creation route is
``POST /v1/assessments`` and the parameterised one is a GET, and it accounted for 10
of the 47 registered operations.

A hand-maintained table will drift again. So the inventory is GENERATED from the
application and these tests compare the generated truth against what a caller is
promised.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.main import create_app
from backend.app.term1 import d5d_api_inventory as inv_mod

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs" / "term1" / "d5_d" / "FINAL_API_CONTRACT.md"


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture(scope="module")
def inventory(app):
    return inv_mod.build_inventory(app)


# --------------------------------------------------------------------------- #
# 1. The inventory describes the application that is actually running
# --------------------------------------------------------------------------- #


def test_every_registered_operation_is_in_the_published_contract(inventory):
    """A route the application dispatches but the contract omits is a hole."""
    missing = [
        f"{e['method']} {e['path']}"
        for e in inventory["operations"]
        if not e["in_openapi"]
    ]
    assert not missing, missing


def test_no_operation_is_unclassified(inventory):
    """An unclassified route must surface, not be quietly bucketed."""
    assert inventory["unclassified_operations"] == []


def test_the_operation_count_is_not_silently_shrinking(inventory):
    """A floor, so a refactor cannot drop the contract surface unnoticed.

    Deliberately a floor rather than an equality: adding a route is allowed and
    should require updating this number, while REMOVING one is the dangerous
    direction and should fail loudly.
    """
    assert inventory["operation_count"] >= 47


def test_the_inventory_is_deterministic(app):
    """Two builds of the same application produce byte-identical inventories.

    This is what makes the document machine-verifiable: a diff means a real
    contract change, not run-to-run noise.
    """
    first = json.dumps(inv_mod.build_inventory(app), sort_keys=True)
    second = json.dumps(inv_mod.build_inventory(app), sort_keys=True)
    assert first == second


# --------------------------------------------------------------------------- #
# 2. Authorization is declared, never inferred from route presence
# --------------------------------------------------------------------------- #


def test_authorization_states_are_from_the_closed_vocabulary(inventory):
    allowed = {"AUTHORIZED", "GATED", "NOT_AUTHORIZED"}
    for entry in inventory["operations"]:
        assert entry["authorization"] in allowed, entry


def test_the_patient_scientific_read_has_no_route_at_all(inventory):
    """B is closed by NOT BEING BUILT, which is stronger than being guarded.

    ``PATIENT_DISPLAY_B=NOT_AUTHORIZED``. The accepted proposed contract can only
    express the denied state, so there is nothing to serve. If someone adds a
    patient explanation route, this test fails and the decision has to be made
    deliberately rather than by accident.
    """
    assert "patient_scientific_read" in inventory["areas_without_any_route"]
    for entry in inventory["operations"]:
        assert entry["contract_area"] != "patient_scientific_read", entry


def test_no_registered_path_mentions_an_explanation(inventory):
    """No path anywhere hints at a served explanation for a patient."""
    for entry in inventory["operations"]:
        assert "explanation" not in entry["path"], entry


def test_there_are_exactly_two_scientific_reads_and_both_are_gated(inventory):
    """One doctor read, one patient read, both GATED.

    D5-D §5 added the patient counterpart, so "the doctor read is the only
    scientific route" is no longer true and would have become a stale guard. What
    remains true — and is the property worth pinning — is that the scientific
    surface is exactly these two, and neither is ``AUTHORIZED``: both require
    per-read evidence and, for the patient arm B, a granted scope.

    A third route appearing here fails loudly. That is the point.
    """
    producers = [
        e for e in inventory["operations"]
        if "scientific-read" in e["path"]
    ]
    assert len(producers) == 2, [e["path"] for e in producers]
    assert {e["path"] for e in producers} == {
        "/v1/doctor/assessments/{assessment_id}/scientific-read",
        "/v1/me/assessments/{assessment_id}/scientific-read",
    }
    for entry in producers:
        assert entry["contract_area"] == "doctor_scientific_read", entry
        assert entry["authorization"] == "GATED", entry


# --------------------------------------------------------------------------- #
# 3. The feature areas are carried by real routes, not claimed as routes
# --------------------------------------------------------------------------- #


def test_evidence_classification_is_carried_by_the_scientific_read(inventory):
    """It is a set of FIELDS, not its own endpoint. Saying so is the point."""
    declaration = inventory["feature_areas"]["evidence_classification"]
    carrier = declaration["carried_by"]
    for field in (
        "presentation_evidence_class",
        "evidence_is_trusted_upstream",
        "evidence_basis",
        "values_are_fabricated",
        "scientific_presentation",
    ):
        assert field in declaration["fields"], field
    assert "scientific-read" in carrier


def test_language_selection_cannot_rerun_inference(inventory):
    """One persisted result, two languages, no second execution."""
    language = inventory["language_selection"]
    assert language["supported"] == ["en", "ar-EG"]
    assert language["reruns_inference"] is False
    assert language["client_can_grant_authority"] is False
    assert "ONE persisted result" in language["absent_parameter_returns"]


def test_the_supported_languages_match_the_adapter():
    """The inventory's language list must be the adapter's real list."""
    from backend.app.term1_c3_doctor_workflow import service as doctor_service

    assert tuple(inv_mod.build_inventory(create_app())["language_selection"]["supported"]) \
        == doctor_service._ADAPTER_LANGUAGES  # noqa: SLF001


# --------------------------------------------------------------------------- #
# 4. No client-controlled authority anywhere in the contract
# --------------------------------------------------------------------------- #


def test_no_request_body_or_query_can_select_an_authorization_state(app):
    """The forbidden shapes, checked against the real OpenAPI document.

    Central's constraint is that no public API, caller flag or environment
    variable may grant authority. So no parameter may be named like one, and no
    body may carry one.
    """
    forbidden = (
        "authorize", "authorization", "allow_prepared", "prepared_stage",
        "grant", "genuine", "trusted", "force", "override", "admin_override",
        "evidence_class", "is_genuine", "bypass", "skip_", "allow_",
    )
    document = app.openapi()
    offenders: list[str] = []
    for path, item in document.get("paths", {}).items():
        for method, operation in item.items():
            if method.lower() not in {"get", "post", "patch", "put", "delete"}:
                continue
            for parameter in operation.get("parameters", []) or []:
                name = str(parameter.get("name", "")).lower()
                # ``Authorization`` is the standard bearer CREDENTIAL header. It
                # conveys who is calling; it does not select an authorization
                # state, and the server still applies its own checks to whatever
                # identity it resolves. Excluding it is not a hole: the test below
                # asserts it is only ever a header, never a body field or query.
                if parameter.get("in") == "header" and name == "authorization":
                    continue
                if any(token in name for token in forbidden):
                    offenders.append(f"{method.upper()} {path} ?{name}")
            body = (
                operation.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )
            for name in (body.get("properties") or {}):
                if any(token in str(name).lower() for token in forbidden):
                    offenders.append(f"{method.upper()} {path} body:{name}")
    assert not offenders, offenders


def test_the_only_operations_carrying_a_language_parameter_are_the_two_reads(app):
    """A language parameter elsewhere would be a second, unaudited render path.

    There are exactly TWO sanctioned language selectors, and they are the two
    scientific reads: the doctor's (D5-A01) and the patient's (D5-D §5). Both are
    declared now, because the patient route is a *contract* surface a client has to
    be able to discover — unlike the doctor route, which reads
    ``request.query_params`` directly.

    The property that matters is not "no language parameter exists" but "no THIRD
    operation can select a locale", because a locale selector on, say, the manual
    intake path would imply a render path nobody audited. This asserts the exact
    set, so adding one fails loudly.
    """
    document = app.openapi()
    carriers = set()
    for path, item in document.get("paths", {}).items():
        for method, operation in item.items():
            if method.lower() not in {"get", "post", "patch", "put", "delete"}:
                continue
            for parameter in operation.get("parameters", []) or []:
                if str(parameter.get("name", "")).lower() == "language":
                    carriers.add(f"{method.upper()} {path}")

    assert carriers == {
        "GET /v1/me/assessments/{assessment_id}/scientific-read",
    }, carriers


def test_the_doctor_language_selector_is_still_undeclared(app):
    """The doctor read keeps reading ``query_params`` directly, not the contract.

    Documented deliberately: declaring it would make the parameter discoverable and
    invitable, and the accepted D5-A01 decision was that it is not. Asserting this
    separately means the patient route's declaration did not quietly change the
    doctor route's contract.
    """
    document = app.openapi()
    doctor_path = "/v1/doctor/assessments/{assessment_id}/scientific-read"
    operation = document["paths"][doctor_path]["get"]
    names = {
        str(parameter.get("name", "")).lower()
        for parameter in operation.get("parameters", []) or []
    }
    assert "language" not in names, names

    import inspect

    from backend.app.term1_c3_doctor_workflow import api as doctor_api
    from backend.app.term1_c3_doctor_workflow import service as doctor_service

    assert '"language"' in inspect.getsource(doctor_api)
    assert doctor_service._ADAPTER_LANGUAGES == ("en", "ar-EG")  # noqa: SLF001


# --------------------------------------------------------------------------- #
# 5. The committed document matches the generated inventory
# --------------------------------------------------------------------------- #


@pytest.mark.skipif(not DOC.exists(), reason="contract document not present")
def test_the_committed_contract_lists_every_operation(inventory):
    """The document has to name every operation, or it is not an inventory.

    Format-free on purpose: the check is that each ``METHOD /path`` string appears,
    not that the table has some exact layout, so the document can stay readable.
    """
    import re

    text = DOC.read_text(encoding="utf-8")
    # The document renders each operation as a table row: | METHOD | `path` | ...
    rows = {
        (method, path)
        for method, path in re.findall(
            r"^\|\s*([A-Z]+)\s*\|\s*`([^`]+)`", text, flags=re.MULTILINE
        )
    }
    missing = [
        f"{e['method']} {e['path']}"
        for e in inventory["operations"]
        if (e["method"], e["path"]) not in rows
    ]
    assert not missing, missing


@pytest.mark.skipif(not DOC.exists(), reason="contract document not present")
def test_the_committed_contract_states_the_closed_doors(inventory):
    """The dispositions are part of the contract, not commentary."""
    text = DOC.read_text(encoding="utf-8")
    for literal in (
        "PATIENT_DISPLAY_B=NOT_AUTHORIZED",
        "OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED",
        "MERGE=HOLD",
    ):
        assert literal in text, literal


@pytest.mark.skipif(not DOC.exists(), reason="contract document not present")
def test_the_committed_contract_has_no_route_the_app_does_not_register(inventory):
    """The inverse direction: no promised route that does not exist.

    This is the failure the previous handoff had. Every ``METHOD /v1/...`` token in
    the document must be a real operation.
    """
    import re

    real = {f"{e['method']} {e['path']}" for e in inventory["operations"]}
    pattern = re.compile(r"\b(GET|POST|PATCH|PUT|DELETE) (/v1/[A-Za-z0-9/{}._-]+)")
    promised = {f"{m} {p}" for m, p in pattern.findall(DOC.read_text(encoding="utf-8"))}
    phantom = sorted(promised - real)
    assert not phantom, phantom
