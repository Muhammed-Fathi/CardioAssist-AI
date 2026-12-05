"""Explicitly isolated, non-operational fabricated presentation boundary.

This module is for repository tests and design fixtures only. It is not imported
by the production package's normal renderer, does not authorize inference, and
cannot accept the real D-047 identity for a different artifact. Synthetic
scientific values use a separate fixed identity so a fabricated presentation
fixture cannot masquerade as an original-model execution.
"""
from __future__ import annotations

from types import MappingProxyType
from typing import Any

from .engine import (
    _render_doctor_source,
    _validate_presentation_input_with_identity,
)
from .errors import ExplanationRefusal
from .provenance import EvidenceDescriptor, classify_provenance, fabricated_fixture_provenance

FABRICATED_TEST_IDENTITY = MappingProxyType(
    {
        "model_id": "cardioassist_ibee_fabricated_presentation_fixture",
        "model_version": "test-v1",
        "protocol_id": "CAI-IBEE-FABRICATED-PRESENTATION-TEST-V1",
        "execution_profile": "IBEE_FABRICATED_PRESENTATION_TEST_ONLY",
        "bundle_dir_name": "term1_explanations_fabricated_fixture",
    }
)


def validate_fabricated_presentation_input(value: Any) -> dict[str, Any]:
    """Validate a fixture against the separate synthetic artifact identity."""
    return _validate_presentation_input_with_identity(
        value, expected_identity=FABRICATED_TEST_IDENTITY
    )


def build_fabricated_doctor_presentation(
    value: Any,
    *,
    language: str = "en",
    provenance: EvidenceDescriptor | None = None,
) -> dict[str, Any]:
    """Render a fabricated doctor fixture without weakening production checks."""
    candidate = fabricated_fixture_provenance() if provenance is None else provenance
    evidence = classify_provenance(candidate)
    source = validate_fabricated_presentation_input(value)
    if evidence.classification != "FABRICATED_FIXTURE":
        raise ExplanationRefusal("fabricated_test_requires_fabricated_fixture_provenance")
    return _render_doctor_source(source, language=language, evidence=evidence)


__all__ = [
    "FABRICATED_TEST_IDENTITY",
    "build_fabricated_doctor_presentation",
    "validate_fabricated_presentation_input",
]
