from __future__ import annotations

from dataclasses import dataclass

import pytest

from backend.app.term1_c3_doctor_workflow import constants as C
from backend.app.term1_c3_doctor_workflow.errors import C3WorkflowError
from backend.app.term1_c3_doctor_workflow.pagination import CursorCodec, page_rows
from backend.app.term1_c3_doctor_workflow.validation import (
    parse_page,
    validate_acknowledgement_body,
    validate_follow_up_body,
    validate_mark_read_body,
    validate_review_body,
)

KEY = b"c3-test-cursor-key-material-at-least-32-bytes"


def raises_code(code: str, fn) -> None:
    with pytest.raises(C3WorkflowError) as caught:
        fn()
    assert caught.value.code == code


def test_cursor_is_fixed_width_canonical_and_bound_to_actor_route_and_filter():
    codec = CursorCodec(KEY)
    token = codec.encode(
        endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
        actor_binding="doctor:10000000-0000-4000-8000-000000000001",
        filters={"assignment_id": "40000000-0000-4000-8000-000000000001"},
        event_time="2026-12-01T10:00:00.123456Z",
        kind_rank=10,
        resource_id="50000000-0000-4000-8000-000000000001",
    )
    assert len(token) == 54
    cursor = codec.decode(
        token,
        endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
        actor_binding="doctor:10000000-0000-4000-8000-000000000001",
        filters={"assignment_id": "40000000-0000-4000-8000-000000000001"},
    )
    assert cursor.event_time == "2026-12-01T10:00:00.123456Z"
    assert cursor.kind_rank == 10
    raises_code(
        "malformed_request",
        lambda: codec.decode(
            token,
            endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
            actor_binding="doctor:10000000-0000-4000-8000-000000000099",
            filters={"assignment_id": "40000000-0000-4000-8000-000000000001"},
        ),
    )
    raises_code(
        "malformed_request",
        lambda: codec.decode(
            token,
            endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
            actor_binding="doctor:10000000-0000-4000-8000-000000000001",
            filters={"assignment_id": "40000000-0000-4000-8000-000000000002"},
        ),
    )
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    raises_code(
        "malformed_request",
        lambda: codec.decode(
            tampered,
            endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
            actor_binding="doctor:10000000-0000-4000-8000-000000000001",
            filters={"assignment_id": "40000000-0000-4000-8000-000000000001"},
        ),
    )


def test_pagination_timestamp_desc_rank_asc_uuid_asc_and_cursor_continuation():
    @dataclass(frozen=True)
    class Row:
        id: str
        time: str
        rank: int

    rows = [
        Row("50000000-0000-4000-8000-000000000003", "2026-12-01T10:00:00.000000Z", 20),
        Row("50000000-0000-4000-8000-000000000002", "2026-12-01T10:00:00.000000Z", 10),
        Row("50000000-0000-4000-8000-000000000001", "2026-12-01T10:00:00.000000Z", 10),
        Row("50000000-0000-4000-8000-000000000004", "2026-11-30T10:00:00.000000Z", 10),
    ]
    first, next_row = page_rows(
        rows,
        limit=2,
        cursor=None,
        event_time_of=lambda row: row.time,
        kind_rank_of=lambda row: row.rank,
        resource_id_of=lambda row: row.id,
    )
    assert [row.id for row in first] == [
        "50000000-0000-4000-8000-000000000001",
        "50000000-0000-4000-8000-000000000002",
    ]
    assert next_row == first[-1]
    codec = CursorCodec(KEY)
    token = codec.encode(
        endpoint="/v1/me/history",
        actor_binding="patient:10000000-0000-4000-8000-000000000003",
        filters={},
        event_time=next_row.time,
        kind_rank=next_row.rank,
        resource_id=next_row.id,
    )
    position = codec.decode(
        token,
        endpoint="/v1/me/history",
        actor_binding="patient:10000000-0000-4000-8000-000000000003",
        filters={},
    )
    second, no_next = page_rows(
        rows,
        limit=2,
        cursor=position,
        event_time_of=lambda row: row.time,
        kind_rank_of=lambda row: row.rank,
        resource_id_of=lambda row: row.id,
    )
    assert [row.id for row in second] == [
        "50000000-0000-4000-8000-000000000003",
        "50000000-0000-4000-8000-000000000004",
    ]
    assert no_next is None


def test_strict_candidate_request_schemas_and_demo_vocabularies():
    review = validate_review_body(
        {
            "contract_version": "v1",
            "expected_review_state": "NOT_REVIEWED",
            "expected_review_version": 0,
            "decision": "REJECTED",
            "reason_code": "OUT_OF_SCOPE",
            "rationale": "Bounded doctor-authored rationale.",
        }
    )
    assert review["decision"] == "REJECTED"
    raises_code(
        "validation_failed",
        lambda: validate_review_body(
            {
                "contract_version": "v1",
                "expected_review_state": "NOT_REVIEWED",
                "expected_review_version": 0,
                "decision": "ACCEPTED",
                "reason_code": "OUT_OF_SCOPE",
                "rationale": "wrong decision/reason pair",
            }
        ),
    )
    raises_code(
        "malformed_request",
        lambda: validate_review_body(
            {
                "contract_version": "v1",
                "expected_review_state": "NOT_REVIEWED",
                "expected_review_version": 0,
                "decision": "ACCEPTED",
                "reason_code": "REVIEW_COMPLETE",
                "rationale": "ok",
                "private_field": "not permitted",
            }
        ),
    )

    valid = validate_follow_up_body(
        {
            "contract_version": "v1",
            "review_id": "50000000-0000-4000-8000-000000000001",
            "note": "Doctor-authored educational demo note.",
            "prescription_json": {
                "kind": "EDUCATIONAL_DEMO",
                "items": ["PRACTICE_INPUT_COMPLETENESS"],
            },
        }
    )
    assert valid["prescription_json"]["kind"] == C.EDUCATIONAL_DEMO_KIND
    for invalid in (
        {"kind": "EDUCATIONAL_DEMO", "items": ["DIAGNOSE_HEART_DISEASE"]},
        {
            "kind": "EDUCATIONAL_DEMO",
            "items": ["PRACTICE_INPUT_COMPLETENESS"],
            "extra": True,
        },
        {"kind": "PRESCRIPTION", "items": ["REVIEW_FABRICATED_REPORT"]},
    ):
        raises_code(
            "validation_failed",
            lambda invalid=invalid: validate_follow_up_body(
                {
                    "contract_version": "v1",
                    "review_id": "50000000-0000-4000-8000-000000000001",
                    "note": "A bounded test note.",
                    "prescription_json": invalid,
                }
            ),
        )


def test_m3_doc9_and_pagination_field_bounds():
    assert (
        validate_mark_read_body({"contract_version": "v1", "expected_version": 2})[
            "expected_version"
        ]
        == 2
    )
    raises_code(
        "validation_failed",
        lambda: validate_mark_read_body(
            {"contract_version": "v1", "expected_version": True}
        ),
    )
    assert (
        validate_acknowledgement_body(
            {
                "contract_version": "v1",
                "binding_id": "90000000-0000-4000-8000-000000000001",
                "extraction_id": None,
                "extraction_version": None,
            }
        )["extraction_id"]
        is None
    )
    raises_code(
        "malformed_request",
        lambda: validate_acknowledgement_body(
            {
                "contract_version": "v1",
                "binding_id": "90000000-0000-4000-8000-000000000001",
                "extraction_id": "90000000-0000-4000-8000-000000000002",
                "extraction_version": None,
            }
        ),
    )
    raises_code("malformed_request", lambda: parse_page("0", None))
    raises_code("malformed_request", lambda: parse_page("1000", None))
    raises_code("malformed_request", lambda: parse_page(None, ""))
