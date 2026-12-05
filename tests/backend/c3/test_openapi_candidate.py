"""Contract-conformance tests for the proposed C3 OpenAPI composition.

The served document of the active application must stay unchanged (C3 is not
registered there). The *candidate* document is composed from the real served
document plus :func:`merge_c3_openapi` and then validated structurally, against
the C1/C2 contract invariants, and against the live route/response shapes that
the isolated C3 route tests observed.
"""

from __future__ import annotations

import copy
import json
import uuid

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from backend.app.contracts import ContractFiles
from backend.app.term1.openapi import compose_openapi
from backend.app.term1_c3_doctor_workflow.api import (
    OP_D1,
    OP_D2,
    OP_D3,
    OP_D4,
    OP_D5A1,
    OP_DOC8,
    OP_DOC9,
    OP_H2,
    OP_H3,
    OP_M1,
    OP_M2,
    OP_M3,
)
from backend.app.term1_c3_doctor_workflow.openapi_candidate import (
    C3_OPERATIONS,
    C3_SCHEMAS,
    merge_c3_openapi,
)

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
OP_IDS = {
    OP_D1,
    OP_D2,
    OP_D3,
    OP_D4,
    OP_M1,
    OP_M2,
    OP_M3,
    OP_H2,
    OP_H3,
    OP_DOC8,
    OP_DOC9,
    OP_D5A1,
}


@pytest.fixture(scope="module")
def served_document():
    return compose_openapi(ContractFiles())()


@pytest.fixture(scope="module")
def candidate_document(served_document):
    return merge_c3_openapi(served_document)


def _walk_refs(node, *, trail="$"):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield trail, value
            else:
                yield from _walk_refs(value, trail=f"{trail}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk_refs(value, trail=f"{trail}/{index}")


def test_active_served_document_is_unchanged_by_the_candidate(
    served_document, candidate_document
):
    """Merging is a pure function: the served document is never mutated."""
    paths = served_document["paths"]
    assert "/v1/doctor/patients" not in paths
    assert "/v1/me/notifications" not in paths
    assert "/v1/me/history" not in paths
    assert "/v1/assessments/{assessment_id}/reviews" not in paths
    # 33: the accepted C1/C2 paths (+2 legacy) plus D5-D §5's patient scientific
    # read, which is additive to the served surface like the doctor read was.
    assert len(paths) == 33

    candidate_paths = candidate_document["paths"]
    assert set(candidate_paths) - set(paths) == {path for _m, path in C3_OPERATIONS}
    for path, item in paths.items():
        for method, operation in item.items():
            assert candidate_paths[path][method] == operation

    # C3 schemas are namespaced and additive.
    served_schemas = served_document["components"]["schemas"]
    candidate_schemas = candidate_document["components"]["schemas"]
    for name, schema in served_schemas.items():
        assert candidate_schemas[name] == schema
    assert set(candidate_schemas) - set(served_schemas) == set(C3_SCHEMAS)
    assert all(name.startswith("term1_c3_") for name in C3_SCHEMAS)


def test_candidate_declares_the_eleven_c3_operations_plus_the_d5a1_additive_read(
    candidate_document,
):
    declared = {
        (method, path)
        for path, item in candidate_document["paths"].items()
        for method in item
        if method in HTTP_METHODS
        and item[method].get("x-term1-stage") == "C3-CANDIDATE"
    }
    assert declared == set(C3_OPERATIONS)
    # The eleven accepted C3 operations plus the single D5-A01 additive doctor
    # scientific read. Nothing else is added, and no accepted operation changes.
    assert len(declared) == 12
    assert ("get", "/v1/doctor/assessments/{assessment_id}/scientific-read") in declared
    ids = {
        candidate_document["paths"][path][method]["x-op-id"]
        for method, path in declared
    }
    assert ids == OP_IDS
    operation_ids = [
        candidate_document["paths"][path][method]["operationId"]
        for method, path in declared
    ]
    assert len(set(operation_ids)) == 12


def test_every_reference_resolves_inside_the_candidate_document(candidate_document):
    unresolved = []
    for trail, ref in _walk_refs(candidate_document):
        if not ref.startswith("#/"):
            unresolved.append((trail, ref))
            continue
        node = candidate_document
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if not isinstance(node, dict) or part not in node:
                unresolved.append((trail, ref))
                break
            node = node[part]
    assert unresolved == []


def test_every_c3_schema_is_a_valid_draft_2020_12_schema():
    for name, schema in C3_SCHEMAS.items():
        Draft202012Validator.check_schema(schema)
        assert schema.get("type") in {"object", "array"} or "oneOf" in schema, name


def test_c3_operations_carry_auth_and_closed_error_catalogues(candidate_document):
    paged = {
        ("get", "/v1/doctor/patients"),
        ("get", "/v1/doctor/assignments/{assignment_id}/assessments"),
        ("get", "/v1/me/messages"),
        ("get", "/v1/me/notifications"),
        ("get", "/v1/me/history"),
        ("get", "/v1/doctor/assignments/{assignment_id}/history"),
    }
    paged_schemas = {
        "term1_c3_d1_response",
        "term1_c3_d2_response",
        "term1_c3_timeline_response",
    }
    for method, path in C3_OPERATIONS:
        operation = candidate_document["paths"][path][method]
        parameter_names = {param["name"] for param in operation["parameters"]}
        if method == "post":
            assert "Idempotency-Key" in parameter_names, path
        else:
            assert "Idempotency-Key" not in parameter_names, path
        if (method, path) in paged:
            assert {"limit", "cursor"} <= parameter_names, path
            reference = operation["responses"]["200"]["content"]["application/json"][
                "schema"
            ]["$ref"]
            assert reference.rsplit("/", 1)[-1] in paged_schemas, path
        else:
            assert not ({"limit", "cursor"} & parameter_names), path
        for placeholder in [part for part in path.split("/") if part.startswith("{")]:
            assert placeholder[1:-1] in parameter_names, (path, placeholder)
            schema = next(
                param["schema"]
                for param in operation["parameters"]
                if param["name"] == placeholder[1:-1]
            )
            assert schema == {"type": "string", "format": "uuid"}
        statuses = set(operation["responses"])
        assert {"400", "401", "403", "404", "409", "422", "500"} <= statuses, path
        assert "503" in statuses
        for status, response in operation["responses"].items():
            if int(status) >= 400:
                assert response["content"]["application/json"]["schema"] == {
                    "$ref": "#/components/schemas/term1_c3_error"
                }
        if method == "post":
            success = next(s for s in statuses if s.startswith("2"))
            assert len(operation["responses"][success]["content"]) == 1


def test_doc8_declares_only_verified_binary_content(candidate_document):
    operation = candidate_document["paths"][
        "/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content"
    ]["get"]
    success = operation["responses"]["200"]["content"]
    assert set(success) == {"application/pdf", "image/png", "image/jpeg"}
    assert "requestBody" not in operation
    assert "Idempotency-Key" not in {p["name"] for p in operation["parameters"]}
    for media in success.values():
        assert media["schema"] == {"type": "string", "format": "binary"}


def test_strict_request_schemas_reject_undeclared_properties():
    validator = Draft202012Validator(C3_SCHEMAS["term1_c3_d3_request"])
    validator.validate(
        {
            "contract_version": "v1",
            "expected_review_state": "NOT_REVIEWED",
            "expected_review_version": 0,
            "decision": "ACCEPTED",
            "reason_code": "REVIEW_COMPLETE",
            "rationale": "Reviewed.",
        }
    )
    assert list(
        validator.iter_errors(
            {
                "contract_version": "v1",
                "expected_review_state": "NOT_REVIEWED",
                "expected_review_version": 0,
                "decision": "ACCEPTED",
                "reason_code": "REVIEW_COMPLETE",
                "rationale": "Reviewed.",
                "extra": 1,
            }
        )
    )
    follow = Draft202012Validator(C3_SCHEMAS["term1_c3_d4_request"])
    assert list(
        follow.iter_errors(
            {
                "contract_version": "v1",
                "review_id": str(uuid.uuid4()),
                "note": "x",
                "prescription_json": {"kind": "MEDICATION", "items": ["X"]},
            }
        )
    )


def test_observed_route_responses_conform_to_the_candidate_schemas(
    c2_app, client, reviewable
):
    """Validate real served bodies against the candidate JSON Schemas."""
    from tests.backend.c3.test_routes_database import (
        _acknowledge,
        _auth,
        _binding_id,
        _follow_up,
        _review,
    )

    # Validate exactly as a client would: the schema lives in the document's
    # ``components/schemas`` and cross-schema ``$ref`` values resolve there.
    document = {
        "$id": "urn:cardioassist:c3-candidate",
        "components": {"schemas": C3_SCHEMAS},
    }
    registry = Registry().with_resource(
        "urn:cardioassist:c3-candidate",
        Resource.from_contents(document, default_specification=DRAFT202012),
    )

    def validate(name: str, body) -> None:
        Draft202012Validator(
            {"$ref": f"urn:cardioassist:c3-candidate#/components/schemas/{name}"},
            registry=registry,
        ).validate(json.loads(json.dumps(body)))

    patients = client.get(
        "/v1/doctor/patients", headers=_auth(reviewable["doctor_token"])
    )
    assert patients.status_code == 200
    validate("term1_c3_d1_response", patients.json())

    queue = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/assessments",
        headers=_auth(reviewable["doctor_token"]),
    )
    assert queue.status_code == 200
    validate("term1_c3_d2_response", queue.json())

    review = _review(client, reviewable, f"review-{uuid.uuid4()}")
    assert review.status_code == 201, review.text
    validate("term1_c3_d3_response", review.json())

    follow = _follow_up(
        client, reviewable, review.json()["review_id"], f"follow-{uuid.uuid4()}"
    )
    assert follow.status_code == 201, follow.text
    validate("term1_c3_d4_response", follow.json())

    messages = client.get("/v1/me/messages", headers=_auth(reviewable["patient_token"]))
    assert messages.status_code == 200
    for item in messages.json()["items"]:
        validate("term1_c3_message", item)

    notifications = client.get(
        "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
    )
    assert notifications.status_code == 200
    for item in notifications.json()["items"]:
        validate("term1_c3_notification", item)
    target = notifications.json()["items"][0]
    read = client.post(
        f"/v1/me/notifications/{target['notification_id']}/read",
        headers={
            "Authorization": f"Bearer {reviewable['patient_token']}",
            "Idempotency-Key": f"read-{uuid.uuid4()}",
        },
        json={"contract_version": "v1", "expected_version": target["version"]},
    )
    assert read.status_code == 200, read.text
    validate("term1_c3_m3_response", read.json())

    history = client.get("/v1/me/history", headers=_auth(reviewable["patient_token"]))
    assert history.status_code == 200
    validate("term1_c3_timeline_response", history.json())
    doctor_history = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
    )
    validate("term1_c3_timeline_response", doctor_history.json())

    ack = _acknowledge(
        client, reviewable, _binding_id(client, reviewable), f"ack-{uuid.uuid4()}"
    )
    assert ack.status_code == 200, ack.text
    validate("term1_c3_doc9_response", ack.json())

    error = client.get("/v1/doctor/patients")
    assert error.status_code == 401
    validate("term1_c3_error", error.json())

    # Replay variants validate against the ``idempotent_replay`` branch.
    replay = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers={
            "Authorization": f"Bearer {reviewable['doctor_token']}",
            "Idempotency-Key": "not-the-same-key",
        },
        json={
            "contract_version": "v1",
            "expected_review_state": "NOT_REVIEWED",
            "expected_review_version": 0,
            "decision": "ACCEPTED",
            "reason_code": "REVIEW_COMPLETE",
            "rationale": "Reviewed.",
        },
    )
    assert replay.status_code == 409  # reviewed already: not a replay success
    validate("term1_c3_error", replay.json())


def test_candidate_merge_is_deterministic(served_document):
    first = merge_c3_openapi(copy.deepcopy(served_document))
    second = merge_c3_openapi(copy.deepcopy(served_document))
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
