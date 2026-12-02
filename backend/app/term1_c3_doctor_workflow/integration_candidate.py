"""Isolated application/OpenAPI composition candidate for C3.

The active ``main.py`` remains unchanged while C1/C2 shared ownership and the
C3 contract freeze are pending. Call this only from a disposable app factory or
from the exact integration patch prepared alongside this module.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from ..term1.api import Term1Handler
from .api import register_c3_routes
from .openapi_candidate import C3_OPERATIONS, merge_c3_openapi


def integrate_c3_candidate(
    app: FastAPI, *, handler: Term1Handler | None = None
) -> tuple[tuple[str, str], ...]:
    """Mount C3 handlers and layer candidate paths onto the current renderer.

    The return value is a deterministic ``(method, path)`` inventory for
    isolated composition tests. The C3 ORM is imported lazily by the route
    request factory, after the candidate schema is installed.
    """
    selected = handler or getattr(app.state, "term1", None)
    if selected is None:
        raise RuntimeError("The existing C1 Term1Handler must be registered first.")
    register_c3_routes(app, handler=selected)
    base_renderer: Callable[[], dict[str, Any]] = app.openapi

    def render() -> dict[str, Any]:
        return merge_c3_openapi(base_renderer())

    app.openapi = render
    return C3_OPERATIONS


__all__ = ["integrate_c3_candidate"]
