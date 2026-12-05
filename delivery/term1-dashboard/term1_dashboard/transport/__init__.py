"""The single transport boundary between the dashboard and CardioAssist.

Two transports, one interface, no silent fallback:

``DemoTransport``
    The default. Reads the pinned IBEE fixtures through
    :mod:`term1_dashboard.ibee.fixtures`. It answers the *read* operations the
    dashboard renders today and answers every write operation with an explicit
    :class:`DemoReadOnly` refusal, so the screens keep their existing
    "simulated, writes nothing" behaviour.

``HttpTransport``
    Prepared for the real D5-B substrate and **inert until configured**. It
    implements the request shapes of the served operations exactly (see
    :mod:`term1_dashboard.transport.contract`), but it refuses to run unless a
    base URL is configured *and* the operation has been marked as served. There
    is no path from a failed HTTP request to fabricated data: every failure is
    raised as a typed :class:`TransportError` the UI renders as an explicit
    error state.

Deliberately *not* here: any computation of a scientific value, any token or
credential persisted to disk or to a log, and any retry that could duplicate a
write. Idempotency keys are generated per logical action by the caller.
"""
from __future__ import annotations

from .base import (
    AssessmentState,
    AuthSession,
    CapabilityState,
    Conflict,
    PollIncomplete,
    ReturnedBodyError,
    DemoReadOnly,
    HttpTransport,
    InvalidRequest,
    PreparedOnly,
    Refused,
    SessionExpired,
    Transport,
    TransportError,
    UnsupportedCapability,
    UpstreamUnavailable,
    build_transport,
    idempotency_key,
)
from .capabilities import (
    BLOCKED_BY_SCOPE,
    CAPABILITIES,
    CAPABILITY_ORDER,
    D5C_DEPENDENCIES,
    PENDING_D5C,
    REFUSED_BY_DEPLOYMENT,
    SERVED,
    describe_capabilities,
)
from .contract import RequestShapeError
from .demo import DemoTransport

__all__ = [
    "AssessmentState",
    "AuthSession",
    "CAPABILITIES",
    "CAPABILITY_ORDER",
    "CapabilityState",
    "BLOCKED_BY_SCOPE",
    "PENDING_D5C",
    "REFUSED_BY_DEPLOYMENT",
    "SERVED",
    "D5C_DEPENDENCIES",
    "DemoReadOnly",
    "DemoTransport",
    "HttpTransport",
    "PreparedOnly",
    "Refused",
    "Transport",
    "RequestShapeError",
    "SessionExpired",
    "TransportError",
    "UnsupportedCapability",
    "UpstreamUnavailable",
    "Conflict",
    "PollIncomplete",
    "ReturnedBodyError",
    "InvalidRequest",
    "idempotency_key",
    "build_transport",
    "describe_capabilities",
]
