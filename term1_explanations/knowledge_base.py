"""Load and expose the versioned bilingual feature knowledge base."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Mapping

from .constants import FEATURE_ORDER, KNOWLEDGE_BASE_VERSION, LANGUAGES
from .errors import ExplanationRefusal

_PATH = Path(__file__).with_name("knowledge_base.json")


def _load() -> dict[str, Any]:
    try:
        with _PATH.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:  # pragma: no cover - package corruption
        raise RuntimeError("knowledge_base_unavailable") from exc
    if document.get("schema_version") != KNOWLEDGE_BASE_VERSION:
        raise RuntimeError("knowledge_base_version_mismatch")
    features = document.get("features")
    if not isinstance(features, list) or [item.get("id") for item in features] != list(FEATURE_ORDER):
        raise RuntimeError("knowledge_base_feature_order_mismatch")
    for item in features:
        if not isinstance(item, dict) or set(item.get("label", {})) != set(LANGUAGES):
            raise RuntimeError("knowledge_base_locale_mismatch")
    return document


_DOCUMENT = _load()
_FEATURES: Mapping[str, dict[str, Any]] = {item["id"]: item for item in _DOCUMENT["features"]}


def get_knowledge_base() -> dict[str, Any]:
    """Return a deep copy so callers cannot mutate the catalog in process."""
    return copy.deepcopy(_DOCUMENT)


def get_feature(feature_id: str) -> dict[str, Any]:
    try:
        return copy.deepcopy(_FEATURES[feature_id])
    except KeyError as exc:
        raise ExplanationRefusal("unknown_feature") from exc


__all__ = ["get_feature", "get_knowledge_base"]
