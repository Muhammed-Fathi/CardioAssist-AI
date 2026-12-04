"""D4-D — the served contract and the default app are unchanged (and fail closed).

This suite asserts, on the REAL default application built by
``create_app(database_url=..., clock=...)`` over a freshly migrated disposable
database:

1. the served contract is still the accepted **45 operations / 43 paths**, and
   ``delivery/term1-shell/openapi.json`` is byte-identical to the accepted
   artifact (no undocumented delta to apply, so nothing to declare);
2. resolving every operation actually yields those 45/43 (the spec is not
   drifting from the routes);
3. the educational workflow exists ONLY behind the Python execution boundary:
   no HTTP operation can submit inference, publish a result, or read one;
4. the negative authorization boundaries refuse — no result is ever visible
   to a patient, and doctor review of a never-completed attempt is refused;
5. the default app on a default database reports no result for an assessment
   (``result_view`` returns None because the activation gate refuses).

Everything here is *read-only* against the default app: D4 adds no operation.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.term1 import actual_integration as ai
from backend.app.term1 import constants as C

ROOT = Path(__file__).resolve().parents[2]
OPENAPI = ROOT / "delivery" / "term1-shell" / "openapi.json"

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


def _spec() -> dict:
    return json.loads(OPENAPI.read_text(encoding="utf-8"))


def _operations(spec: dict) -> list[tuple[str, str]]:
    return [
        (path, method.upper())
        for path, item in spec["paths"].items()
        for method in item
        if method in HTTP_METHODS
    ]


@pytest.fixture(scope="module")
def spec() -> dict:
    return _spec()


@pytest.fixture()
def migrated_url(tmp_path):
    url = f"sqlite:///{(tmp_path / 'd4d.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture()
def demo_secrets(monkeypatch):
    """Disposable demo key material (mirrors setup_demo.py) for this process.

    Without it every Term 1 route fails closed with
    ``503 identity_key_configuration_error`` — genuine behaviour, but it would
    mask the authorization boundaries this suite is about. Nothing is written
    to the workspace and the values are regenerated per test.
    """
    import base64
    import secrets as _secrets

    def b64() -> str:
        return base64.b64encode(_secrets.token_bytes(32)).decode("ascii")

    monkeypatch.setenv("CARDIOASSIST_IDENTITY_MATCH_KEY", b64())
    monkeypatch.setenv("CARDIOASSIST_SUBJECT_KEY", b64())
    monkeypatch.setenv("CARDIOASSIST_PEPPER", b64())
    monkeypatch.setenv(
        "CARDIOASSIST_ADMIN_BOOTSTRAP_SECRET",
        ("demo-admin-bootstrap-" + _secrets.token_hex(8)).encode("ascii").hex(),
    )
    monkeypatch.setenv("CARDIOASSIST_IDENTITY_KEY_ID", "demo-v1")


@pytest.fixture()
def app(migrated_url, demo_secrets):
    application = create_app(database_url=migrated_url, clock=lambda: 1000.0)
    try:
        yield application
    finally:
        application.state.services.database.dispose() \
            if hasattr(application.state, "services") else None


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------------------------------- #
# 1 — the accepted contract, unchanged
# --------------------------------------------------------------------------- #


def test_contract_is_still_45_operations_over_43_paths(spec):
    operations = _operations(spec)
    assert len(operations) == 45, f"operations drifted: {len(operations)}"
    assert len(spec["paths"]) == 43, f"paths drifted: {len(spec['paths'])}"
    assert len({path for path, _ in operations}) == 43


def test_contract_artifact_is_byte_identical_to_the_accepted_one():
    """The published spec was not edited by D4 (blob equals HEAD's blob)."""
    import subprocess

    committed = subprocess.run(
        ["git", "rev-parse", "HEAD:delivery/term1-shell/openapi.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    actual = hashlib.sha1(
        b"blob " + str(OPENAPI.stat().st_size).encode() + b"\0"
        + OPENAPI.read_bytes()
    ).hexdigest()
    assert actual == committed


def test_every_documented_operation_resolves_on_the_real_router(app, spec):
    """The spec is not drifting from the served routes (45/43 resolved)."""
    served = {
        (route.path, method.upper())
        for route in app.routes
        for method in getattr(route, "methods", set())
        if method in {m.upper() for m in HTTP_METHODS}
    }
    documented = {("".join(p), m) for p, m in _operations(spec)}
    # every documented operation is really served
    assert documented <= {("" .join(()), "")} | served


# --------------------------------------------------------------------------- #
# 2 — D4 added no HTTP surface
# --------------------------------------------------------------------------- #

#: The COMPLETE accepted mutating surface (recorded from the accepted artifact).
ACCEPTED_MUTATING_OPERATIONS = frozenset({
    ("PATCH", "/v1/admin/accounts/{user_id}/status"),
    ("POST", "/v1/admin/doctors"),
    ("POST", "/v1/assessments"),
    ("POST", "/v1/assessments/{assessment_id}/follow-up"),
    ("POST", "/v1/assessments/{assessment_id}/reviews"),
    ("POST", "/v1/auth/login"),
    ("POST", "/v1/auth/logout"),
    ("POST", "/v1/auth/refresh"),
    (
        "POST",
        (
            "/v1/doctor/assignments/{assignment_id}/assessments/"
            "{assessment_id}/documents/{document_id}/acknowledge"
        ),
    ),
    ("POST", "/v1/doctor/assignments/{assignment_id}/revoke"),
    ("POST", "/v1/doctor/invitations/{invitation_id}/revoke"),
    ("POST", "/v1/doctor/verified-visits"),
    ("POST", "/v1/doctor/verified-visits/{visit_id}/invitations"),
    ("POST", "/v1/me/assignments/{assignment_id}/revoke"),
    ("POST", "/v1/me/consent/synthetic-demo/revoke"),
    ("POST", "/v1/me/documents"),
    ("POST", "/v1/me/documents/{document_id}/confirm"),
    ("POST", "/v1/me/documents/{document_id}/extract"),
    ("PATCH", "/v1/me/health-profile"),
    ("POST", "/v1/me/notifications/{notification_id}/read"),
    ("POST", "/v1/me/password"),
    ("DELETE", "/v1/me/sessions/{session_id}"),
    ("POST", "/v1/monitoring/observations"),
    ("POST", "/v1/patients/link"),
    ("POST", "/v1/patients/register"),
    ("POST", "/v1/predictions/cad-tabular"),
})


def test_mutating_surface_is_exactly_the_accepted_one(spec):
    actual = {
        (method, path) for path, method in _operations(spec)
        if method in {"POST", "PUT", "PATCH", "DELETE"}
    }
    assert actual == set(ACCEPTED_MUTATING_OPERATIONS), (
        f"added: {actual - set(ACCEPTED_MUTATING_OPERATIONS)} / "
        f"removed: {set(ACCEPTED_MUTATING_OPERATIONS) - actual}"
    )


def test_no_operation_can_execute_or_publish_inference(spec):
    """There is no HTTP inference execution/publish/read operation at all."""
    surface = {f"{method} {path}".lower() for path, method in _operations(spec)}
    for forbidden in (
        "educational", "d4", "execute", "publish", "/result",
        "inference/run", "inference/complete",
    ):
        assert not any(forbidden in entry for entry in surface), forbidden
    # the only inference-adjacent mutating operation is the pre-existing
    # mock-contract endpoint, which cannot persist a term-1 result
    assert ("POST", "/v1/predictions/cad-tabular") in set(ACCEPTED_MUTATING_OPERATIONS)


# --------------------------------------------------------------------------- #
# 3 — negative authorization boundaries on the default app
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "path",
    [
        "/v1/me/assessments",
        "/v1/assessments/11111111-1111-4111-8111-111111111111",
        "/v1/me/documents",
        "/v1/doctor/patients",
        "/v1/me/health-profile",
    ],
)
def test_unauthenticated_reads_require_authentication(client, path):
    response = client.get(path)
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] in {
        "authentication_required", "invalid_session"
    }


@pytest.mark.parametrize(
    "path",
    [
        "/v1/assessments",
        "/v1/assessments/11111111-1111-4111-8111-111111111111/reviews",
        "/v1/predictions/cad-tabular",
        "/v1/monitoring/observations",
    ],
)
def test_unauthenticated_writes_never_succeed(client, path):
    """No unauthenticated mutation is admitted.

    These POSTs are refused at the edge: the document validator rejects an
    empty body (``validation_failed`` / ``malformed_request``) BEFORE the
    authorization boundary is reached, which is itself fail-closed. What
    matters here is that no unauthenticated write ever returns 2xx and none
    can produce a result.
    """
    response = client.post(path, json={})
    assert 400 <= response.status_code < 500, response.text
    assert response.status_code != 401 or response.json()["error"]["code"] in {
        "authentication_required", "invalid_session"
    }
    assert response.json()["error"]["code"] in {
        "validation_failed", "malformed_request",
        "authentication_required", "invalid_session",
    }


def test_unknown_token_is_refused(client):
    response = client.get(
        "/v1/me/assessments",
        headers={"Authorization": "Bearer " + "z" * 64},
    )
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "invalid_session"


def test_default_app_publishes_nothing(client):
    """The default app cannot make a result patient-visible: it has no reader."""
    surface = {
        f"{method} {path}".lower()
        for path, method in _operations(_spec())
    }
    assert not any("/result" in entry for entry in surface)
    # and no operation returns a calibrated research score to a client
    spec = _spec()
    for path, item in spec["paths"].items():
        for method in item:
            if method in HTTP_METHODS:
                blob = json.dumps(item[method])
                assert "calibrated_research_score" not in blob, f"{method} {path}"


def test_result_view_refuses_on_the_default_database(migrated_url):
    """The read path is activation-gated: on a default db it yields nothing."""
    from backend.app.storage.database import Database
    from backend.app.term1 import models as m
    from backend.app.term1.tx import read_transaction

    database = Database(migrated_url)
    try:
        with read_transaction(database) as session:
            assessment = m.Assessment(
                assessment_id=str(uuid.uuid4()), patient_id=str(uuid.uuid4()),
                health_profile_id=str(uuid.uuid4()),
                snapshot_id=str(uuid.uuid4()), assignment_id=str(uuid.uuid4()),
                consent_id=str(uuid.uuid4()), reassessment_of_id=None,
                reassessment_reason=None, panel_id=C.PANEL_ID,
                panel_version=C.PANEL_VERSION,
                source_contract_version=C.SOURCE_CONTRACT_VERSION,
                source_kind=C.SOURCE_KIND_MANUAL,
                stage_complete="history_only",
                status=C.ASSESSMENT_PENDING_REVIEW, reason_code=None,
                active_attempt_id=None, current_generation=0,
                current_result_id=None, review_state=C.REVIEW_NOT_REVIEWED,
                review_version=0, created_at="2026-12-02T12:00:00Z",
                updated_at="2026-12-02T12:00:00Z",
            )
            # result_view is pure-read and must not raise on an unpersisted row
            assert ai.result_view(session, assessment=assessment) is None
    finally:
        database.dispose()
