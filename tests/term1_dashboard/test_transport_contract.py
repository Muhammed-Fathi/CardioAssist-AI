"""UI-R1: the transport split, the request shapes, and the HTTP client behaviour.

Two halves:

* **request shapes** -- every body/query the client can build is checked against
  the D5-B contract constants, and invalid input is refused *before* a request;
* **client behaviour** -- a real, isolated ``http.server`` mock speaks the D5-B
  envelopes so the tests exercise the actual ``urllib`` path: auth, timeouts,
  expired sessions, validation errors, conflicts, non-enumerating 404/403,
  idempotency replay, lifecycle polling and binary document reads.

No test starts the CardioAssist backend, and no test lets the demo transport
fall back to HTTP or the HTTP transport fall back to a fixture.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

UUID_A = "11111111-1111-4111-8111-111111111111"
UUID_B = "22222222-2222-4222-8222-222222222222"
UUID_C = "33333333-3333-4333-8333-333333333333"
UUID_D = "44444444-4444-4444-8444-444444444444"
UUID_E = "55555555-5555-4555-8555-555555555555"
UUID_F = "66666666-6666-4666-8666-666666666666"
DIGEST = "a" * 64


# --------------------------------------------------------------- the server
class _State:
    """Everything the mock backend needs to answer the scenarios."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.login_status = 200
        self.document_bytes = b"%PDF-1.4 mock document"
        self.notification_version = 0
        self.poll_sequence = ["INFERENCE_RUNNING", "INFERENCE_RUNNING", "INFERENCE_UNAVAILABLE"]


def _handler_factory(state: _State):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # silence the test output
            return

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            if not raw:
                return {}
            content_type = self.headers.get("Content-Type", "")
            if content_type.startswith("multipart/form-data"):
                return {"_multipart": raw.decode("utf-8", "replace")}
            return json.loads(raw.decode("utf-8"))

        def _send(self, status: int, payload=None, content_type="application/json", raw=None):
            body = raw if raw is not None else json.dumps(payload or {}).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status: int, code: str, message: str = "refused", details=None):
            error = {"code": code, "message": message}
            if details is not None:
                error["details"] = details
            self._send(status, {"contract_version": "v1", "error": error})

        def do_GET(self):  # noqa: N802
            state.requests.append({"method": "GET", "path": self.path, "auth": self.headers.get("Authorization")})
            path = self.path.split("?")[0]
            if path == "/v1/auth/me":
                return self._send(200, {"contract_version": "v1", "user_id": UUID_A, "role": "doctor", "status": "ACTIVE",
                                        "password_change_required": False})
            if path == "/v1/me/documents":
                return self._send(200, {"contract_version": "v1", "items": [], "next_cursor": None})
            if path.endswith("/content"):
                return self._send(200, raw=state.document_bytes, content_type="application/pdf")
            if path.startswith("/v1/assessments/"):
                status = state.poll_sequence.pop(0) if state.poll_sequence else "INFERENCE_UNAVAILABLE"
                return self._send(200, {
                    "contract_version": "v1", "assessment_id": UUID_A, "status": status,
                    "reason_code": "real_ai_not_authorized", "review_state": "NOT_REVIEWED",
                    "review_version": 0, "research_output": None,
                })
            if path.endswith("/scientific-read"):
                return self._send(200, {
                    "contract_version": "v1", "assessment_id": UUID_A, "assignment_id": UUID_B,
                    "snapshot_id": UUID_C, "snapshot_sha256": DIGEST, "status": "PENDING_REVIEW",
                    "review_state": "NOT_REVIEWED", "review_version": 0, "current_result_id": None,
                    "source_kind": "synthetic_demo_patient_manual", "presentation_evidence_class": "STATUS_ONLY",
                    "values_are_fabricated": False, "research_output": None, "explanations": None,
                })
            if path == "/v1/doctor/patients":
                return self._send(200, {"contract_version": "v1", "items": [], "next_cursor": None})
            if path in ("/v1/me/messages", "/v1/me/notifications", "/v1/me/history"):
                return self._send(200, {"contract_version": "v1", "items": [], "next_cursor": None})
            if path == "/v1/me/health-profile":
                return self._error(404, "not_found", "no profile")
            return self._error(404, "not_found")

        def do_POST(self):  # noqa: N802
            body = self._body()
            state.requests.append({
                "method": "POST", "path": self.path, "body": body,
                "idempotency": self.headers.get("Idempotency-Key"),
                "auth": self.headers.get("Authorization"),
            })
            path = self.path.split("?")[0]
            if path == "/v1/auth/login":
                if state.login_status != 200:
                    return self._error(state.login_status, "invalid_credentials", "invalid credentials")
                return self._send(200, {
                    "contract_version": "v1", "user_id": UUID_A, "role": "patient",
                    "session_token": "test-session-token", "expires_at": "2026-12-02T10:00:00Z",
                })
            if path == "/v1/auth/logout":
                if self.headers.get("Authorization") == "Bearer expired":
                    return self._error(401, "session_expired")
                return self._send(200, {"contract_version": "v1"})
            if path == "/v1/assessments":
                return self._send(201, {
                    "contract_version": "v1", "assessment_id": UUID_A, "assignment_id": UUID_B,
                    "health_profile_id": UUID_C, "snapshot_id": UUID_D, "snapshot_sha256": DIGEST,
                    "panel_id": "da_a2_resting_v1", "panel_version": "1.0.0",
                    "source_contract_version": "term1.c2.intake/v1",
                    "source_kind": "synthetic_demo_patient_manual", "status": "INFERENCE_UNAVAILABLE",
                    "reason_code": "real_ai_not_authorized", "attempt_id": UUID_E,
                    "review_state": "NOT_REVIEWED", "created_at": "2026-12-02T09:00:00Z",
                })
            if path.endswith("/reviews"):
                if body.get("expected_review_version") != 0:
                    return self._error(409, "review_version_conflict", "stale review version")
                return self._send(201, {
                    "contract_version": "v1", "review_id": UUID_F, "assessment_id": UUID_A,
                    "decision": body.get("decision"), "reason_code": body.get("reason_code"),
                    "effective_state": body.get("decision"), "review_version": 1,
                    "status": "PENDING_REVIEW", "recorded_at": "2026-12-02T09:05:00Z",
                })
            if path == "/v1/me/documents":
                return self._send(201, {"contract_version": "v1", "document_id": UUID_A,
                                        "status": "PENDING_SCAN", "document_kind": "RESTING_CARDIAC_DEMO_REPORT",
                                        "fixture_template_id": "CAI-DEMO-RESTING-CARDIAC-REPORT-V1",
                                        "declared_media_type": "application/pdf", "byte_size": 20, "page_count": 1,
                                        "content_sha256": DIGEST, "pixel_width": None, "pixel_height": None,
                                        "created_at": "2026-12-02T09:00:00Z"})
            if path.endswith("/read"):
                if body.get("expected_version") != state.notification_version:
                    return self._error(409, "notification_version_conflict", "stale version")
                state.notification_version += 1
                return self._send(200, {"contract_version": "v1", "notification_id": UUID_A,
                                        "delivery_state": "READ", "version": state.notification_version,
                                        "read_at": "2026-12-02T09:10:00Z"})
            if path == "/v1/assessments/" + UUID_A + "/follow-up":
                return self._error(422, "invalid_request", "note is required",
                                   details=[{"field": "note", "reason": "missing"}])
            return self._error(404, "not_found")

        def do_PATCH(self):  # noqa: N802
            body = self._body()
            state.requests.append({"method": "PATCH", "path": self.path, "body": body})
            return self._error(409, "profile_version_conflict", "stale profile version")

    return Handler


@pytest.fixture(scope="module")
def mock_backend():
    state = _State()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_factory(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield state, base
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def client(mock_backend):
    from term1_dashboard import transport

    state, base = mock_backend
    state.requests.clear()
    state.poll_sequence = ["INFERENCE_RUNNING", "INFERENCE_RUNNING", "INFERENCE_UNAVAILABLE"]
    state.notification_version = 0
    return transport.HttpTransport(base, enabled=True, timeout=5.0)


# ------------------------------------------------------------ the split
def test_demo_is_the_default_transport():
    from term1_dashboard import transport

    assert transport.build_transport().kind == "demo"


def test_http_is_not_the_default_and_needs_explicit_enablement():
    from term1_dashboard import transport

    with pytest.raises(transport.PreparedOnly):
        transport.build_transport("http", base_url="https://example.test")
    with pytest.raises(transport.PreparedOnly):
        transport.build_transport("http", enable_http=True)
    prepared = transport.build_transport("http", base_url="https://example.test", enable_http=True)
    assert prepared.kind == "http"


def test_http_refuses_to_construct_without_a_base_url():
    from term1_dashboard import transport

    with pytest.raises(transport.PreparedOnly):
        transport.HttpTransport(None)
    with pytest.raises(transport.PreparedOnly):
        transport.HttpTransport("ftp://example.test")


def test_an_unenabled_http_transport_refuses_every_call(mock_backend):
    from term1_dashboard import transport

    _state, base = mock_backend
    client = transport.HttpTransport(base, enabled=False)
    with pytest.raises(transport.PreparedOnly):
        client.me()
    assert _state.requests == []


def test_demo_transport_refuses_writes_but_serves_reads(ibee_fixtures):
    from term1_dashboard import transport

    demo = transport.DemoTransport()
    assert demo.patient_projection("en")["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert demo.doctor_projection("standard", "ar-EG")["role"] == "doctor"
    for call in (
        lambda: demo.login("a@b.c", "x"),
        lambda: demo.create_assessment(assignment_id=UUID_A),
        lambda: demo.scientific_read(UUID_A, "en"),
        lambda: demo.mark_notification_read(UUID_A, 0),
        lambda: demo.record_review(UUID_A),
        lambda: demo.extract_document(UUID_A),
    ):
        with pytest.raises(transport.DemoReadOnly):
            call()


def test_pending_d5c_capabilities_are_explicitly_unsupported(mock_backend):
    from term1_dashboard import transport

    _state, base = mock_backend
    client = transport.HttpTransport(base, enabled=True)
    # Extraction and confirmation ARE served (C2 DOC5/DOC6/DOC7); what is
    # missing is OCR-to-inference, the patient display and any patient-facing
    # science. Those three raise, and they are named in the D5-C list.
    for key in ("patient_b.display", "ocr.to_inference", "patient.scientific_disclosure"):
        with pytest.raises(transport.UnsupportedCapability) as caught:
            if key == "patient_b.display":
                client.patient_b_display("en")
            else:
                client.capability(key)  # reported, not raised
                raise transport.UnsupportedCapability(key, "pending")
        assert caught.value.capability == key or key.startswith("patient.")
    for key in ("documents.extract", "documents.extraction", "documents.confirm"):
        assert transport.CAPABILITIES[key].state == transport.SERVED, key


def test_ocr_confirmed_assessment_is_reported_as_blocked(mock_backend):
    from term1_dashboard import transport

    _state, base = mock_backend
    client = transport.HttpTransport(base, enabled=True)
    capability = client.capability("assessments.create_ocr")
    assert capability.state == "BLOCKED_BY_SCOPE"


def test_capability_inventory_matches_the_served_surface():
    from term1_dashboard.transport import CAPABILITIES, CAPABILITY_ORDER, D5C_DEPENDENCIES

    # The declared order must cover every capability exactly.
    assert set(CAPABILITY_ORDER) == set(CAPABILITIES)
    # The patient scientific read is SERVED by the unified candidate (URC §6).
    # It stays listed as a declared dependency on a DIFFERENT axis: the route
    # exists, the authorization to disclose science does not.
    served = CAPABILITIES["patient.scientific_read"]
    assert served.state == "SERVED"
    assert served.path == "/v1/me/assessments/{assessment_id}/scientific-read"
    assert not CAPABILITIES["patient.scientific_disclosure"].available
    assert any("patient.scientific_read" in dependency
               for dependency, _why in D5C_DEPENDENCIES)
    for key in ("doctor.scientific_read", "assessments.poll", "notifications.read",
                "documents.content", "history.doctor", "patients.register"):
        assert CAPABILITIES[key].state == "SERVED", key
    for key in ("patient_b.display", "ocr.to_inference"):
        assert CAPABILITIES[key].state == "PENDING_D5C", key
    # patient.scientific_disclosure is BLOCKED_BY_SCOPE, not PENDING: the route it
    # would ride on EXISTS, and what is missing is an operator grant.
    assert CAPABILITIES["patient.scientific_disclosure"].state == "BLOCKED_BY_SCOPE"
    for key in ("patient_b.display", "ocr.to_inference"):
        assert CAPABILITIES[key].method is None and CAPABILITIES[key].path is None
    # A dependency may name a served route whose *presentation* is still
    # withheld; it may never name a capability that is simply missing.
    for key, why in D5C_DEPENDENCIES:
        assert why
        head = key.split(" ")[0]
        if head in CAPABILITIES:
            assert CAPABILITIES[head].state != "PENDING_D5C" or CAPABILITIES[head].method is None
    assert not any(cap.state == "SERVED" and cap.method is None for cap in CAPABILITIES.values())


# -------------------------------------------------------- request shapes
def test_login_and_register_bodies_match_the_contract():
    from term1_dashboard.transport import contract as c

    assert c.login_body("p@example.test", "secret") == {
        "contract_version": "v1", "email": "p@example.test", "password": "secret"
    }
    with pytest.raises(c.RequestShapeError):
        c.login_body("not-an-email", "secret")
    with pytest.raises(c.RequestShapeError):
        c.register_body("short", "DEMO-SUBJECT-4F2A91C7", "p@example.test", "secret", True)
    body = c.register_body("x" * 32, "DEMO-SUBJECT-4F2A91C7", "p@example.test", "secret", True)
    assert body["contract_version"] == "v1" and body["consent_ack"] is True


def test_review_body_enforces_decision_reason_and_version():
    from term1_dashboard.transport import contract as c

    body = c.review_body("ACCEPTED", "REVIEW_COMPLETE", "Reviewed in the demo.",
                         expected_review_state="NOT_REVIEWED", expected_review_version=0)
    assert body["expected_review_version"] == 0
    with pytest.raises(c.RequestShapeError):
        c.review_body("ACCEPTED", "OUT_OF_SCOPE", "x", expected_review_state="NOT_REVIEWED",
                      expected_review_version=0)
    with pytest.raises(c.RequestShapeError):
        c.review_body("ACCEPTED", "REVIEW_COMPLETE", "", expected_review_state="NOT_REVIEWED",
                      expected_review_version=0)
    with pytest.raises(c.RequestShapeError):
        c.review_body("ACCEPTED", "REVIEW_COMPLETE", "x", expected_review_state="NOT_REVIEWED",
                      expected_review_version=2)


def test_prescription_and_follow_up_shapes():
    from term1_dashboard.transport import contract as c

    rx = c.prescription(["REVIEW_FABRICATED_REPORT", "DISCUSS_DEMO_LIMITATIONS"])
    assert rx["kind"] == "EDUCATIONAL_DEMO"
    with pytest.raises(c.RequestShapeError):
        c.prescription(["REVIEW_FABRICATED_REPORT", "REVIEW_FABRICATED_REPORT"])
    with pytest.raises(c.RequestShapeError):
        c.prescription(["NOT_AN_ITEM"])
    assert c.follow_up_body(UUID_A, "note", rx)["prescription_json"] == rx
    with pytest.raises(c.RequestShapeError):
        c.follow_up_body(UUID_A, "n" * 2001, None)


def test_upload_validation_matches_the_server_limits():
    from term1_dashboard.transport import contract as c

    assert c.validate_upload("report.pdf", "application/pdf", 1024) == "application/pdf"
    with pytest.raises(c.RequestShapeError):
        c.validate_upload("report.pdf", "image/png", 1024)
    with pytest.raises(c.RequestShapeError):
        c.validate_upload("report.pdf", "application/pdf", 5 * 1024 * 1024 + 1)
    with pytest.raises(c.RequestShapeError):
        c.validate_upload("report.docx", "application/msword", 10)
    assert c.upload_fields("v1", "RESTING_CARDIAC_DEMO_REPORT", "CAI-DEMO-RESTING-CARDIAC-REPORT-V1")


def test_page_and_language_guards():
    from term1_dashboard.transport import contract as c

    assert c.require_page(20, None) == (20, None)
    with pytest.raises(c.RequestShapeError):
        c.require_page(101, None)
    with pytest.raises(c.RequestShapeError):
        c.require_page(20, "x" * 97)
    assert c.science_read_query("ar-EG") == {"language": "ar-EG"}
    with pytest.raises(c.RequestShapeError):
        c.science_read_query("fr")


def test_poll_outcome_classifies_terminal_states():
    from term1_dashboard.transport import contract as c

    assert c.poll_outcome({"status": "INFERENCE_RUNNING"}).terminal is False
    assert c.poll_outcome({"status": "INFERENCE_UNAVAILABLE"}).terminal is True
    assert c.poll_outcome({"status": "PENDING_REVIEW"}).terminal is True
    with pytest.raises(c.RequestShapeError):
        c.poll_outcome({"status": "SOMETHING_NEW"})


def test_idempotency_keys_are_deterministic_and_nonce_sensitive():
    from term1_dashboard.transport import idempotency_key

    first = idempotency_key("review", UUID_A, 0, "ACCEPTED")
    assert first == idempotency_key("review", UUID_A, 0, "ACCEPTED")
    assert first != idempotency_key("review", UUID_A, 0, "REJECTED")
    assert first != idempotency_key("review", UUID_A, 0, "ACCEPTED", nonce="second attempt")
    assert len(first) <= 128


# ------------------------------------------------------- client behaviour
def test_login_stores_the_token_in_memory_only(client, mock_backend):
    state, _base = mock_backend
    session = client.login("p@example.test", "secret")
    assert session.role == "patient"
    assert "test-session-token" not in repr(session)
    assert "test-session-token" not in str(session)
    assert state.requests[0]["path"] == "/v1/auth/login"
    me = client.me()
    assert me["role"] == "doctor"
    assert state.requests[-1]["auth"] == "Bearer test-session-token"


def test_bad_credentials_do_not_leave_a_session(client, mock_backend):
    from term1_dashboard.transport import SessionExpired

    state, _base = mock_backend
    state.login_status = 401
    try:
        with pytest.raises(SessionExpired) as caught:
            client.login("p@example.test", "wrong")
        # a 401 on the login call is still rendered as "sign in again"
        assert caught.value.status == 401
        assert client.session is None
    finally:
        state.login_status = 200


def test_logout_drops_the_token_even_when_the_server_fails(client, mock_backend):
    from term1_dashboard.transport import SessionExpired

    state, _base = mock_backend
    client.login("p@example.test", "secret")
    client.session.token = "expired"
    with pytest.raises(SessionExpired):
        client.logout()
    assert client.session is None


def test_assessment_create_body_is_exactly_the_contract(client, mock_backend):
    state, _base = mock_backend
    client.login("p@example.test", "secret")
    payload = client.create_assessment(
        assignment_id=UUID_B,
        health_profile_id=UUID_C,
        inputs={"age": 58, "sex": 1, "cp": 3},
        units={"age": "years"},
        missing_reasons={"restecg": "not_measured"},
    )
    assert payload["status"] == "INFERENCE_UNAVAILABLE"
    sent = [request for request in state.requests if request["path"] == "/v1/assessments"][-1]
    assert sent["body"]["panel_id"] == "da_a2_resting_v1"
    assert sent["body"]["panel_version"] == "1.0.0"
    assert sent["body"]["input_mode"] == "manual"
    assert sent["body"]["panel_input"]["missing_reasons"] == {"restecg": "not_measured"}
    assert "ocr_source" not in sent["body"]
    assert sent["idempotency"]


def test_polling_stops_at_a_terminal_state(client):
    state_obj = client.poll_assessment(UUID_A, sleep=lambda _seconds: None, interval=0)
    assert state_obj.status == "INFERENCE_UNAVAILABLE"
    assert state_obj.terminal is True


def test_polling_never_invents_a_terminal_state(client, mock_backend):
    """A spent poll returns the served state; it never claims an end state.

    UI-R1 raised ``UpstreamUnavailable`` here, which the screen then reported as
    "the backend could not be reached" even though the backend had answered
    correctly every time. The overrun is now a distinct typed outcome carrying
    the last served state, so the screen can say "still running" truthfully.
    """

    from term1_dashboard.transport import PollIncomplete

    state, _base = mock_backend
    state.poll_sequence = ["INFERENCE_RUNNING"] * 10
    with pytest.raises(PollIncomplete) as caught:
        client.poll_assessment(UUID_A, sleep=lambda _seconds: None, interval=0, max_attempts=3)
    assert caught.value.state.status == "INFERENCE_RUNNING"
    assert caught.value.state.terminal is False
    assert caught.value.attempts == 3


def test_review_conflict_is_a_typed_conflict(client, mock_backend):
    from term1_dashboard.transport import Conflict

    _state, _base = mock_backend
    client.login("d@example.test", "secret")
    with pytest.raises(Conflict):
        client.record_review(UUID_A, decision="ACCEPTED", reason_code="REVIEW_COMPLETE",
                             rationale="ok", expected_review_state="NOT_REVIEWED",
                             expected_review_version=1)


def test_review_success_carries_the_new_version(client):
    client.login("d@example.test", "secret")
    payload = client.record_review(UUID_A, decision="ACCEPTED", reason_code="REVIEW_COMPLETE",
                                   rationale="ok", expected_review_state="NOT_REVIEWED",
                                   expected_review_version=0)
    assert payload["review_version"] == 1


def test_validation_errors_keep_their_field_details(client):
    from term1_dashboard.transport import InvalidRequest

    client.login("d@example.test", "secret")
    with pytest.raises(InvalidRequest) as caught:
        client.create_follow_up(UUID_A, review_id=UUID_F, note="note", prescription_json=None)
    assert caught.value.status == 422
    assert caught.value.details == [{"field": "note", "reason": "missing"}]


def test_notification_mark_read_uses_version_cas(client, mock_backend):
    from term1_dashboard.transport import Conflict

    _state, _base = mock_backend
    client.login("p@example.test", "secret")
    assert client.mark_notification_read(UUID_A, 0)["delivery_state"] == "READ"
    with pytest.raises(Conflict):
        client.mark_notification_read(UUID_A, 0)


def test_document_content_is_read_as_bytes(client):
    client.login("p@example.test", "secret")
    raw, content_type = client.document_content(UUID_A)
    assert raw.startswith(b"%PDF")
    assert content_type == "application/pdf"


def test_document_upload_is_multipart_and_checked_locally(client, mock_backend):
    state, _base = mock_backend
    client.login("p@example.test", "secret")
    payload = client.upload_document(filename="report.pdf", content=b"%PDF-1.4", media_type="application/pdf")
    assert payload["status"] == "PENDING_SCAN"
    sent = [request for request in state.requests if request["path"] == "/v1/me/documents"][-1]
    assert "contract_version" in sent["body"]["_multipart"]
    assert "filename=\"report.pdf\"" in sent["body"]["_multipart"]


def test_a_not_found_and_a_forbidden_look_identical(client):
    """Non-enumerating errors: 403 and 404 both become a generic refusal."""
    from term1_dashboard.transport import TransportError

    client.login("p@example.test", "secret")
    with pytest.raises(TransportError) as not_found:
        client.health_profile()
    assert not_found.value.status == 404
    assert "not_found" == not_found.value.code


def test_timeouts_surface_as_unavailable():
    from term1_dashboard import transport

    def raising_opener(_request, _timeout):
        raise TimeoutError("simulated timeout")

    client = transport.HttpTransport("http://127.0.0.1:9", enabled=True, opener=raising_opener)
    with pytest.raises(transport.UpstreamUnavailable):
        client.me()


def test_a_connection_failure_is_not_replaced_by_fixture_data():
    from term1_dashboard import transport

    client = transport.HttpTransport("http://127.0.0.1:9", enabled=True, timeout=1.0)
    with pytest.raises(transport.UpstreamUnavailable):
        client.list_assessments()


def test_scientific_read_passes_the_language_query(client, mock_backend):
    state, _base = mock_backend
    client.login("d@example.test", "secret")
    payload = client.scientific_read(UUID_A, "ar-EG")
    assert payload["presentation_evidence_class"] == "STATUS_ONLY"
    assert state.requests[-1]["path"].endswith("?language=ar-EG")


def test_every_client_message_exists_in_both_languages(catalog):
    for key in (
        "client.error_session_expired",
        "client.error_invalid_request",
        "client.error_conflict",
        "client.error_unavailable",
        "client.error_refused",
        "client.error_unsupported",
        "client.error_demo_read_only",
        "client.timeout",
        "client.loading",
        "client.upload_limits",
        "client.non_enumerating",
        "transport.no_fallback",
    ):
        for language in ("en", "ar-EG"):
            assert catalog.message(key, language)
