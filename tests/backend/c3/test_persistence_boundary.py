from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

# Register the existing C1 mapped table used by the C3 C1 adapter.
import backend.app.term1.models  # noqa: F401
from backend.app.term1.errors import ApiError
from backend.app.term1.timeutil import Clock
from backend.app.term1_c3_doctor_workflow.idempotency import C1IdempotencyGateway

from .fixtures import DOCTOR_USER_ID, TEST_PEPPER, MutableClock


def test_c3_gateway_uses_existing_durable_c1_idempotency_table(c2_safe_scope_database):
    engine = create_engine(c2_safe_scope_database, future=True)
    clock = MutableClock()
    public_fields = {
        "assessment_id": "50000000-0000-4000-8000-000000000001",
        "decision": "ACCEPTED",
        "rationale": "not stored as public response",
    }
    expected_response = {
        "contract_version": "v1",
        "review_id": "50000000-0000-4000-8000-000000000009",
        "assessment_id": "50000000-0000-4000-8000-000000000001",
        "decision": "ACCEPTED",
        "effective_state": "ACCEPTED",
        "review_version": 1,
        "recorded_at": "2026-12-01T10:00:00.000000Z",
    }

    with Session(engine) as session, session.begin():
        gateway = C1IdempotencyGateway(
            session=session, clock=Clock(clock), pepper=TEST_PEPPER
        )
        handle = gateway.begin(
            actor_user_id=DOCTOR_USER_ID,
            operation="C3_D3_REVIEW",
            target_ref=public_fields["assessment_id"],
            raw_key="persisted-replay-key",
            public_fields=public_fields,
        )
        assert not handle.is_replay
        gateway.remember(handle, status_code=201, public_response=expected_response)

    with Session(engine) as session, session.begin():
        gateway = C1IdempotencyGateway(
            session=session, clock=Clock(clock), pepper=TEST_PEPPER
        )
        replay = gateway.begin(
            actor_user_id=DOCTOR_USER_ID,
            operation="C3_D3_REVIEW",
            target_ref=public_fields["assessment_id"],
            raw_key="persisted-replay-key",
            public_fields=public_fields,
        )
        assert replay.is_replay
        assert replay.replay_body == {"idempotent_replay": True, **expected_response}

    with Session(engine) as session, session.begin():
        gateway = C1IdempotencyGateway(
            session=session, clock=Clock(clock), pepper=TEST_PEPPER
        )
        with pytest.raises(ApiError) as changed:
            gateway.begin(
                actor_user_id=DOCTOR_USER_ID,
                operation="C3_D3_REVIEW",
                target_ref=public_fields["assessment_id"],
                raw_key="persisted-replay-key",
                public_fields={**public_fields, "decision": "REJECTED"},
            )
        assert getattr(changed.value, "code", None) == "idempotency_key_conflict"

    # Raw keys, notes/rationales and response text do not enter the durable row.
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT key_hash, request_fingerprint, response_public_json "
            "FROM durable_idempotency"
        ).all()
    assert len(rows) == 1
    key_hash, fingerprint, response_json = rows[0]
    assert len(key_hash) == len(fingerprint) == 64
    assert "persisted-replay-key" not in str(rows)
    assert "rationale" not in response_json
    engine.dispose()


def test_safe_scope_result_publication_trigger_is_not_bypassed(c2_safe_scope_database):
    engine = create_engine(c2_safe_scope_database, future=True)
    with engine.connect() as connection:
        trigger_sql = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master "
            "WHERE type='trigger' AND name='tr_result_insert_forbidden'"
        ).scalar_one()
        assert "inference_result_publication_not_authorized" in trigger_sql
        connection.rollback()
        transaction = connection.begin()
        try:
            with pytest.raises(DBAPIError) as caught:
                connection.exec_driver_sql(
                    "INSERT INTO inference_result DEFAULT VALUES"
                )
            assert "inference_result_publication_not_authorized" in str(caught.value)
        finally:
            transaction.rollback()
    engine.dispose()
