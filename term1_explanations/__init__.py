"""IBEE: standalone deterministic bilingual Term 1 explanation engine.

The public functions are pure presentation transformations over a bounded,
validated input mapping. They do not authorize inference, read a database,
load an artifact, call a model, or serve an API response.
"""
from .constants import (
    FEATURE_ORDER,
    KNOWLEDGE_BASE_VERSION,
    LANGUAGE_AR_EG,
    LANGUAGE_EN,
    MESSAGE_CATALOG_VERSION,
    PACKAGE_VERSION,
    PRESENTATION_SCHEMA_VERSION,
)
from .engine import (
    build_doctor_presentation,
    build_patient_presentation,
    canonical_json,
    render_explanation,
    validate_presentation_input,
)
from .errors import ExplanationRefusal
from .knowledge_base import get_feature, get_knowledge_base
from .messages import get_message_catalog, message, messages
from .patient_b import (
    PATIENT_B_DISPLAY_STATE,
    PATIENT_B_PRESENTATION_STATUS,
    PATIENT_B_SCHEMA_VERSION,
    PatientBAuthorization,
    build_patient_b_presentation,
    validate_patient_b_presentation,
)
from .provenance import (
    D4_EDUCATIONAL_SCOPE,
    D4_PROVENANCE_BASIS,
    D4_PROVENANCE_SCHEMA_VERSION,
    EvidenceDescriptor,
    FABRICATED_FIXTURE,
    GENUINE_EDUCATIONAL_INFERENCE,
    REAL_CLINICAL_UNSUPPORTED,
    UNVERIFIED_UPSTREAM_PROVENANCE,
    classify_provenance,
    fabricated_fixture_provenance,
    trusted_d4_educational_provenance,
    trusted_educational_provenance,
)

__all__ = [
    "ExplanationRefusal",
    "EvidenceDescriptor",
    "FABRICATED_FIXTURE",
    "GENUINE_EDUCATIONAL_INFERENCE",
    "REAL_CLINICAL_UNSUPPORTED",
    "UNVERIFIED_UPSTREAM_PROVENANCE",
    "FEATURE_ORDER",
    "KNOWLEDGE_BASE_VERSION",
    "LANGUAGE_AR_EG",
    "LANGUAGE_EN",
    "MESSAGE_CATALOG_VERSION",
    "PACKAGE_VERSION",
    "PRESENTATION_SCHEMA_VERSION",
    "D4_EDUCATIONAL_SCOPE",
    "D4_PROVENANCE_BASIS",
    "D4_PROVENANCE_SCHEMA_VERSION",
    "PatientBAuthorization",
    "PATIENT_B_DISPLAY_STATE",
    "PATIENT_B_PRESENTATION_STATUS",
    "PATIENT_B_SCHEMA_VERSION",
    "build_doctor_presentation",
    "build_patient_b_presentation",
    "build_patient_presentation",
    "canonical_json",
    "get_feature",
    "get_knowledge_base",
    "get_message_catalog",
    "message",
    "messages",
    "classify_provenance",
    "fabricated_fixture_provenance",
    "trusted_d4_educational_provenance",
    "trusted_educational_provenance",
    "render_explanation",
    "validate_patient_b_presentation",
    "validate_presentation_input",
]
