"""Demo transport: the pinned fixtures, behind the same interface as HTTP.

The default transport. It answers the *read* operations the dashboard renders
today from :mod:`term1_dashboard.ibee.fixtures` and refuses every mutation with
``DemoReadOnly`` so no screen can silently claim a write happened.

Read accessors that return fixture payloads carry the fixture's own labels
(``FABRICATED_FIXTURE`` evidence, ``PATIENT_DISPLAY_UNAUTHORIZED`` for the
patient projection); nothing here augments them.
"""
from __future__ import annotations

from typing import Any

from ..ibee import fixtures
from . import capabilities as caps
from .base import AuthSession, CapabilityState, DemoReadOnly, Transport


class DemoTransport(Transport):
    """Pinned-fixture transport. Reads only; every write is refused explicitly."""

    kind = "demo"

    def capability(self, key: str) -> CapabilityState:
        cap = caps.CAPABILITIES[key]
        if cap.state != caps.SERVED:
            return CapabilityState(key, "DEMO_UNAVAILABLE", cap.note, cap.method, cap.path)
        return CapabilityState(
            key, caps.SERVED, "answered from the pinned fixtures; no request leaves the process",
            cap.method, cap.path,
        )

    def _refuse(self, operation: str) -> None:
        raise DemoReadOnly(operation)

    # -- reads the dashboard renders today --------------------------------
    def patient_projection(self, language: str) -> dict[str, Any]:
        return fixtures.patient_payload(language)

    def doctor_projection(self, scenario: str, language: str) -> dict[str, Any]:
        return fixtures.doctor_payload(scenario, language)

    def list_documents(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        return fixtures.demo_documents()

    def list_notifications(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state  # local import: the demo state is Streamlit-cached

        return {"items": state.demo_state()["notifications"], "next_cursor": None}

    def list_messages(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state

        return {"items": state.demo_state()["messages"], "next_cursor": None}

    def patient_history(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state

        return {"items": state.demo_state()["history"], "next_cursor": None}

    # -- writes: refused, never simulated silently -------------------------
    def login(self, email: str, password: str) -> AuthSession:
        self._refuse("auth.login")

    def me(self) -> dict[str, Any]:
        self._refuse("auth.me")

    def logout(self) -> None:
        self._refuse("auth.logout")

    def refresh(self) -> AuthSession:
        self._refuse("auth.refresh")

    def register_patient(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("patients.register")

    def link_patient(self, access_code: str, identifier: str) -> dict[str, Any]:
        self._refuse("patients.link")

    def provision_doctor(self, email: str, display_name: str) -> dict[str, Any]:
        self._refuse("doctor.provisioning")

    def create_visit(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("visits.create")

    def create_invitation(self, visit_id: str) -> dict[str, Any]:
        self._refuse("visits.invitations")

    def my_assignments(self) -> dict[str, Any]:
        self._refuse("assignments.mine")

    def assigned_patients(self) -> dict[str, Any]:
        self._refuse("assignments.doctor_patients")

    def health_profile(self) -> dict[str, Any]:
        self._refuse("health_profile.read")

    def patch_health_profile(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("health_profile.patch")

    def upload_document(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("documents.upload")

    def read_document(self, document_id: str) -> dict[str, Any]:
        self._refuse("documents.read")

    def document_content(self, document_id: str) -> tuple[bytes, str]:
        self._refuse("documents.content")

    def extract_document(self, document_id: str) -> dict[str, Any]:
        self._refuse("documents.extract")

    def confirm_document(self, document_id: str, **kwargs: Any) -> dict[str, Any]:
        self._refuse("documents.confirm")

    def acknowledge_document(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("documents.acknowledge")

    def create_assessment(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("assessments.create_manual")

    def list_assessments(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state

        return {"items": state.demo_state()["assessments"], "next_cursor": None}

    def read_assessment(self, assessment_id: str) -> Any:
        self._refuse("assessments.read")

    def poll_assessment(self, assessment_id: str, **kwargs: Any) -> Any:
        self._refuse("assessments.poll")

    def scientific_read(self, assessment_id: str, language: str) -> dict[str, Any]:
        self._refuse("doctor.scientific_read")

    def record_review(self, assessment_id: str, **kwargs: Any) -> dict[str, Any]:
        self._refuse("doctor.review")

    def create_follow_up(self, assessment_id: str, **kwargs: Any) -> dict[str, Any]:
        self._refuse("doctor.follow_up")

    def mark_notification_read(self, notification_id: str, expected_version: int) -> dict[str, Any]:
        self._refuse("notifications.read")

    def doctor_history(self, assignment_id: str, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state

        return {"items": state.demo_state()["doctor_history"], "next_cursor": None}


__all__ = ["DemoTransport"]
