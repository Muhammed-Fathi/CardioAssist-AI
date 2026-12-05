"""Closed, safe refusal vocabulary for the standalone explanation engine."""
from __future__ import annotations


class ExplanationRefusal(ValueError):
    """Fail-closed validation refusal with a stable, non-sensitive code."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def refuse(code: str) -> None:
    raise ExplanationRefusal(code)


__all__ = ["ExplanationRefusal", "refuse"]
