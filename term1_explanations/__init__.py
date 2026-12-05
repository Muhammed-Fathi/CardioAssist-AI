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
from .messages import get_message_catalog, message

__all__ = [
    "ExplanationRefusal",
    "FEATURE_ORDER",
    "KNOWLEDGE_BASE_VERSION",
    "LANGUAGE_AR_EG",
    "LANGUAGE_EN",
    "MESSAGE_CATALOG_VERSION",
    "PACKAGE_VERSION",
    "PRESENTATION_SCHEMA_VERSION",
    "build_doctor_presentation",
    "build_patient_presentation",
    "canonical_json",
    "get_feature",
    "get_knowledge_base",
    "get_message_catalog",
    "message",
    "render_explanation",
    "validate_presentation_input",
]
