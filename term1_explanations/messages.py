"""Versioned message catalog and deterministic localized template renderer."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from .constants import LANGUAGES, MESSAGE_CATALOG_VERSION
from .errors import ExplanationRefusal

_PATH = Path(__file__).with_name("message_catalog.json")


def _load() -> dict[str, Any]:
    try:
        with _PATH.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:  # pragma: no cover - package corruption
        raise RuntimeError("message_catalog_unavailable") from exc
    if document.get("schema_version") != MESSAGE_CATALOG_VERSION:
        raise RuntimeError("message_catalog_version_mismatch")
    messages = document.get("messages")
    if not isinstance(messages, dict) or not messages:
        raise RuntimeError("message_catalog_empty")
    for key, translations in messages.items():
        if not isinstance(key, str) or set(translations) != set(LANGUAGES):
            raise RuntimeError("message_catalog_locale_mismatch")
    return document


_DOCUMENT = _load()


def get_message_catalog() -> dict[str, Any]:
    return copy.deepcopy(_DOCUMENT)


def message(key: str, language: str, **values: Any) -> str:
    if language not in LANGUAGES:
        raise ExplanationRefusal("unsupported_language")
    try:
        template = _DOCUMENT["messages"][key][language]
    except KeyError as exc:
        raise ExplanationRefusal("unknown_message") from exc
    if not isinstance(template, str):
        raise ExplanationRefusal("message_not_scalar")
    try:
        return template.format(**values)
    except (KeyError, ValueError) as exc:
        raise ExplanationRefusal("message_rendering_failed") from exc


def messages(key: str, language: str, **values: Any) -> list[str]:
    """Return a localized immutable-contract list of messages."""
    if language not in LANGUAGES:
        raise ExplanationRefusal("unsupported_language")
    try:
        template = _DOCUMENT["messages"][key][language]
    except KeyError as exc:
        raise ExplanationRefusal("unknown_message") from exc
    if not isinstance(template, list) or any(not isinstance(item, str) for item in template):
        raise ExplanationRefusal("message_not_list")
    try:
        return [item.format(**values) for item in template]
    except (KeyError, ValueError) as exc:
        raise ExplanationRefusal("message_rendering_failed") from exc


__all__ = ["get_message_catalog", "message", "messages"]
