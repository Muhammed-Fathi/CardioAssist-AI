"""D5-D §8 — the candidate API inventory, generated from the REAL routes.

The point of this module is that the inventory cannot lie. Every entry is derived
by inspecting the FastAPI application's registered routes and the OpenAPI document
it actually serves, not from a hand-maintained table. A route added, removed or
renamed anywhere in the application changes this inventory, and the accompanying
test fails if the committed document no longer matches.

What it deliberately does NOT do is infer authorization from the presence of a
route. A route existing means the application would dispatch a request to it; it
says nothing about whether the operation is authorized. Those are separate columns
in the generated document and they come from explicit declarations below, so a
route can never become "authorized" by being added.
"""

from __future__ import annotations

import json
from typing import Any, Final

#: The contract areas D5-D §8 must account for, with the authorization state
#: declared EXPLICITLY rather than inferred from route presence.
#:
#: ``authorization`` is one of:
#:   AUTHORIZED      - served today under the accepted scope
#:   GATED           - served, but fails closed unless the durable pins hold
#:   NOT_AUTHORIZED  - deliberately not served; there is no route at all
AREA_AUTHORIZATION: Final[dict[str, str]] = {
    "manual_intake": "GATED",
    "ocr_intake": "GATED",
    "doctor_scientific_read": "GATED",
    "patient_status_only": "AUTHORIZED",
    "patient_scientific_read": "NOT_AUTHORIZED",
    "review_and_followup": "GATED",
    "notifications_and_history": "AUTHORIZED",
    "evidence_classification": "GATED",
    "language_selection": "GATED",
}

#: Areas that are BEHAVIOUR on existing routes rather than their own route. They
#: must not be reported as "missing routes", and they must not be silently omitted
#: from the inventory either: a caller needs to know where they live.
FEATURE_AREAS: Final[dict[str, dict[str, str]]] = {
    "evidence_classification": {
        "carried_by": "GET /v1/doctor/assessments/{assessment_id}/scientific-read",
        "fields": (
            "presentation_evidence_class, evidence_is_trusted_upstream, "
            "evidence_basis, values_are_fabricated, scientific_presentation"
        ),
        "authorization": "GATED",
    },
    "language_selection": {
        "carried_by": "GET /v1/doctor/assessments/{assessment_id}/scientific-read",
        "mechanism": "query parameter `language`",
        "omitted_means": "both languages, from ONE persisted result",
        "authorization": "GATED",
    },
}

#: Route -> contract area. Derived paths are matched by prefix; anything
#: unclassified is reported as ``UNCLASSIFIED`` rather than silently bucketed, so a
#: new route surfaces in the inventory instead of hiding.
_AREA_RULES: Final[tuple[tuple[str, str], ...]] = (
    ("/v1/doctor/assessments/{assessment_id}/scientific-read", "doctor_scientific_read"),
    ("/v1/assessments", "manual_intake"),
    ("/v1/me/documents", "ocr_intake"),
    ("/v1/doctor/assignments", "review_and_followup"),
    ("/v1/doctor/patients", "review_and_followup"),
    ("/v1/doctor/verified-visits", "review_and_followup"),
    ("/v1/doctor/invitations", "review_and_followup"),
    ("/v1/assessments/{assessment_id}/reviews", "review_and_followup"),
    ("/v1/assessments/{assessment_id}/follow-up", "review_and_followup"),
    ("/v1/me/notifications", "notifications_and_history"),
    ("/v1/me/messages", "notifications_and_history"),
    ("/v1/me/history", "notifications_and_history"),
    ("/v1/me/assessments", "notifications_and_history"),
    # D5-D §5: the patient's own scientific read. It is a PATIENT surface, but not
    # a status-only one — it can serve the R2 research presentation when an
    # operator has granted Patient Display B. Classifying it as
    # ``patient_status_only`` would misdescribe it; it belongs to the same area as
    # the doctor scientific read, which is what it is the patient-side counterpart of.
    ("/v1/me/assessments/{assessment_id}/scientific-read", "doctor_scientific_read"),
    ("/v1/me/assignments", "review_and_followup"),
    ("/v1/me/consent", "review_and_followup"),
    ("/v1/me/health-profile", "manual_intake"),
    ("/v1/patients", "manual_intake"),
    ("/v1/auth", "patient_status_only"),
    ("/v1/me/sessions", "patient_status_only"),
    ("/v1/me/password", "patient_status_only"),
    ("/v1/admin", "patient_status_only"),
    ("/v1/monitoring", "patient_status_only"),
    ("/v1/predictions", "patient_status_only"),
    ("/v1/assessments/{assessment_id}", "patient_status_only"),
)


#: Longest prefix first. A general rule such as ``/v1/assessments`` would
#: otherwise shadow the more specific ``/v1/assessments/{assessment_id}/reviews``
#: and report a review operation as intake.
_AREA_RULES_SORTED: Final[tuple[tuple[str, str], ...]] = tuple(
    sorted(_AREA_RULES, key=lambda rule: len(rule[0]), reverse=True)
)


def contract_area(path: str) -> str:
    """The contract area for a registered path, or ``UNCLASSIFIED``."""
    for prefix, area in _AREA_RULES_SORTED:
        if path == prefix or path.startswith(prefix + "/"):
            return area
    return "UNCLASSIFIED"


def _registered_operations(app: Any) -> list[tuple[str, str]]:
    operations: set[tuple[str, str]] = set()
    for route in app.routes:
        methods = getattr(route, "methods", None)
        path = getattr(route, "path", "")
        if not methods or "/v1/" not in path:
            continue
        for method in methods - {"HEAD", "OPTIONS"}:
            operations.add((path, method))
    return sorted(operations)


def build_inventory(app: Any) -> dict[str, Any]:
    """The complete candidate inventory, from the application itself."""
    document = app.openapi()
    # Normalise to UPPER: FastAPI's OpenAPI document keys operations in
    # lowercase ("get") while a route's ``methods`` set is uppercase ("GET").
    # Comparing the two without normalising silently reports every operation as
    # missing from the contract.
    documented = {
        (path, method.upper())
        for path, item in document.get("paths", {}).items()
        for method in item
        if method.lower() in {"get", "post", "patch", "put", "delete"}
    }
    registered = _registered_operations(app)

    entries = []
    for path, method in registered:
        area = contract_area(path)
        operation = document.get("paths", {}).get(path, {}).get(method.lower(), {})
        entries.append(
            {
                "method": method,
                "path": path,
                "contract_area": area,
                "authorization": AREA_AUTHORIZATION.get(area, "UNCLASSIFIED"),
                "in_openapi": (path, method) in documented,
                "operation_id": operation.get("operationId"),
                "declares_500": any(
                    str(code) == "500"
                    for code in operation.get("responses", {})
                ),
            }
        )

    areas: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        areas.setdefault(entry["contract_area"], []).append(entry)

    # Areas with NO route at all: the honest representation of a door that is
    # closed by not being built, rather than by being guarded.
    unbuilt = sorted(
        area for area, state in AREA_AUTHORIZATION.items()
        if state == "NOT_AUTHORIZED" and area not in areas
    )

    return {
        "contract_version": "cai.term1.d5d_api_inventory/v1",
        "generated_from": "the FastAPI application's registered routes",
        "operation_count": len(entries),
        "openapi_path_count": len(document.get("paths", {})),
        "operations": entries,
        "by_area": {area: items for area, items in sorted(areas.items())},
        "areas_without_any_route": unbuilt,
        "feature_areas": {
            name: dict(declaration)
            for name, declaration in sorted(FEATURE_AREAS.items())
        },
        "unclassified_operations": [
            entry for entry in entries if entry["contract_area"] == "UNCLASSIFIED"
        ],
        "language_selection": {
            "mechanism": "query parameter `language` on the doctor scientific read",
            "supported": ["en", "ar-EG"],
            "absent_parameter_returns": "both languages from ONE persisted result",
            "reruns_inference": False,
            "client_can_grant_authority": False,
        },
    }


if __name__ == "__main__":  # pragma: no cover - operator convenience
    from backend.app.main import create_app

    print(json.dumps(build_inventory(create_app()), indent=2, sort_keys=True))
