"""Isolated C3 doctor/patient workflow domain package.

This package is deliberately not registered by ``backend.app.main``. It contains
workflow logic and ports for Central Engineering to bind to the accepted C1/C2
transaction, persistence, audit, routing, and OpenAPI seams after the required
contract/schema decisions and linear migration parent are approved.

No inference-result producer, C3 migration, route registrar, or operational
fixture generator lives here. In particular, importing this package does not
change the C2 SAFE_SCOPE database behavior.
"""

from .service import C3WorkflowService

__all__ = ["C3WorkflowService"]
