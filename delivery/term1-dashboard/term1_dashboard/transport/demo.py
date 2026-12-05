"""Demo transport: the pinned fixtures, behind the same interface as HTTP.

Transport A (standalone fabricated demonstration). It answers the *read*
operations from the pinned fixtures in :mod:`term1_dashboard.ibee.fixtures` --
in the exact response shapes the served API returns, so the connected screens can
render either mode through one code path -- and refuses every mutation with
``DemoReadOnly`` so no screen can silently claim a write happened.

Read accessors that return fixture payloads carry the fixture's own labels
(``FABRICATED_FIXTURE`` evidence, ``PATIENT_DISPLAY_UNAUTHORIZED`` for the
patient projection); nothing here augments them, and nothing here is derived
from a scientific value.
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

    # -- the served response shapes, answered from the pinned demo state ------
    # These exist so the connected screens have ONE read path. Each returns the
    # shape the D5-C route returns, with the demonstration's fabricated values and
    # their fixture labels intact. None of them invents a value: identifiers and
    # labels come from ``data/demo_dashboard/demo_state.json``.
    def _demo(self) -> dict[str, Any]:
        from .. import state

        return state.demo_state()

    def me(self) -> dict[str, Any]:  # noqa: D401 - see Transport.me
        demo = self._demo()
        return {
            "contract_version": "v1",
            "user_id": demo["patient"]["user_id"],
            "role": "patient",
            "status": "ACTIVE",
            "profile_id": demo["patient"]["patient_id"],
            "email": demo["patient"]["email"],
            "display_name": demo["patient"]["display_label"],
            "password_change_required": False,
            "demo_mode": True,
            "notice": demo["notice"],
        }

    def my_assignments(self) -> dict[str, Any]:
        demo = self._demo()
        return {"contract_version": "v1", "assignments": [demo["assignment"]], "next_cursor": None}

    def assigned_patients(self) -> dict[str, Any]:
        demo = self._demo()
        return {
            "contract_version": "v1",
            "items": [
                {
                    "assignment_id": demo["assignment"]["assignment_id"],
                    "patient_label": demo["assignment"]["patient_label"],
                    "active": bool(demo["assignment"]["active"]),
                }
            ],
            "next_cursor": None,
        }

    def health_profile(self) -> dict[str, Any]:
        """The served health-profile shape, from the pinned snapshot + demo state.

        The five values are the pinned presentation snapshot's own inputs; the
        digest, panel identity and version are the pinned/demonstration values.
        Nothing is recomputed: the demo has no canonical hasher and must not grow
        one, so the served ``profile_sha256`` is the snapshot digest it came from.
        """
        from ..ibee import fixtures

        snapshot = fixtures.presentation_input()["snapshot"]
        demo = self._demo()
        stored = demo["health_profile"]
        return {
            "contract_version": "v1",
            "health_profile_id": stored["health_profile_id"],
            "version_number": stored["version_number"],
            "status": "COMPLETE",
            "panel_id": snapshot["panel"]["panel_id"],
            "panel_version": snapshot["panel"]["panel_version"],
            "schema_version": "term1.c2.profile/v1",
            "inputs": dict(snapshot["inputs"]),
            "units": dict(snapshot["units"]),
            "missing_reasons": dict(snapshot["missing_reasons"]),
            "provenance": {
                "source_contract_version": snapshot["source_contract_version"],
                "source_kind": snapshot["source_kind"],
            },
            "profile_sha256": snapshot["snapshot_sha256"],
            "created_at": stored["updated_at"],
            "demo_mode": True,
            "notice": "Demonstration profile: the pinned snapshot's own values, not a stored record.",
        }

    def review_queue(self, assignment_id: str) -> dict[str, Any]:
        demo = self._demo()
        items = [
            {
                "assessment_id": row["assessment_id"],
                "assignment_id": row["assignment_id"],
                "status": row["status"],
                "review_state": row["review_state"],
                "review_version": row["review_version"],
                "created_at": row["created_at"],
            }
            for row in demo["assessments"]
        ]
        return {"contract_version": "v1", "items": items, "next_cursor": None}

    def read_assessment_shape(self, assessment_id: str) -> dict[str, Any]:
        for row in self._demo()["assessments"]:
            if row["assessment_id"] == assessment_id:
                return dict(row)
        from .base import Refused

        raise Refused("the demonstration has no such assessment", code="assessment_not_found", status=404)

    def read_assessment(self, assessment_id: str):  # noqa: D401 - Transport.read_assessment
        from .base import AssessmentState

        payload = self.read_assessment_shape(assessment_id)
        return AssessmentState(
            assessment_id=payload["assessment_id"],
            status=payload["status"],
            review_state=payload.get("review_state"),
            review_version=payload.get("review_version"),
            reason_code=payload.get("reason_code"),
            payload=payload,
        )

    def poll_assessment(self, assessment_id: str, **kwargs: Any):  # noqa: D401
        """The demo lifecycle is already terminal; polling returns its one state."""
        return self.read_assessment(assessment_id)

    def scientific_read_shape(self, assessment_id: str, language: str | None = None) -> dict[str, Any]:
        """The doctor scientific-read envelope, from the pinned doctor fixture.

        The fixture is the IBEE doctor presentation; the envelope fields the
        served route adds (``values_are_fabricated``, ``scientific_presentation``,
        ``explanations``) are taken from the fixture's own declared evidence
        class, never asserted here. A fixture that is not ``FABRICATED_FIXTURE``
        would be withheld rather than presented.
        """
        from ..ibee import contract, fixtures

        payload = fixtures.doctor_payload("standard", language or "en")
        classification = contract.evidence_classification(payload)
        fabricated = classification.get("class") == "FABRICATED_FIXTURE"
        return {
            "contract_version": "v1",
            "assessment_id": payload["binding"]["assessment_id"],
            "assignment_id": self._demo()["assignment"]["assignment_id"],
            "snapshot_id": payload["binding"]["snapshot_id"],
            "snapshot_sha256": payload["binding"]["snapshot_sha256"],
            "status": payload["assessment"]["status"],
            "review_state": payload["assessment"]["review"]["state"],
            "review_version": payload["assessment"]["review"]["version"],
            "source_kind": "synthetic_demo_patient_manual",
            "presentation_evidence_class": classification.get("class"),
            "evidence_is_trusted_upstream": bool(classification.get("trusted_upstream")),
            "evidence_basis": classification.get("basis"),
            "values_are_fabricated": True if fabricated else None,
            "scientific_presentation": "PRESENTED_FABRICATED" if fabricated else "WITHHELD_UNVERIFIED",
            "research_output": payload["scientific"],
            "explanations": {language or "en": payload},
            "demo_mode": True,
            "presentation": payload,
        }

    # -- writes: refused, never simulated silently -------------------------
    def login(self, email: str, password: str) -> AuthSession:
        self._refuse("auth.login")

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

    def read_extraction(self, document_id: str) -> dict[str, Any]:
        self._refuse("documents.extraction")

    def confirm_document(self, document_id: str, **kwargs: Any) -> dict[str, Any]:
        self._refuse("documents.confirm")

    def acknowledge_document(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("documents.acknowledge")

    def create_assessment(self, **kwargs: Any) -> dict[str, Any]:
        self._refuse("assessments.create_manual")

    def list_assessments(self, limit: int = 20, cursor: str | None = None) -> dict[str, Any]:
        from .. import state

        return {"items": state.demo_state()["assessments"], "next_cursor": None}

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
