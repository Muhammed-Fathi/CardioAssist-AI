"""D4-R1 F03 — request-to-execution provenance (freshness without numerology).

The D4-B executor refused any projection whose scores numerically equalled the
historical D-2016 observation. Central correctly rejected that rule: an honest
fresh computation on a synthetic record MAY legitimately land on the same
rounded numbers, and refusing it would reject genuine science. Freshness is a
*provenance* property, not a numerical one.

What actually proves freshness here:

* the execution ran in THIS process, inside THIS call, under an admission that
  was authenticated in this process;
* the request it executed is the dispatched request read from the persisted
  assessment/snapshot/attempt, byte-for-byte;
* the envelope and receipt were produced from that in-memory result object and
  its identity is retained, so a different (e.g. historical) envelope object can
  never be substituted afterwards;
* the historical observation is never read, never imported into an execution and
  never persisted here — there is no code path that could replay it.

So the historical numbers remain *documented* (as negative-control evidence) but
they are no longer a refusal condition. The negative control survives in a
better form: a projection that is not the object this execution produced is
refused, and a persisted row must carry the receipt that this execution
produced.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Final

HISTORICAL_D2_OBSERVATION_SHA256: Final[str] = (
    "0d5e2f9c6c1f7cbf5d7f4b0c3d0e6c8b2a9d4e1f7b3c5a8d2e4f6b8c0d2e4f6b"
)

#: The historical numbers, recorded ONLY as documentation / negative control.
HISTORICAL_D2_SCORES: Final[dict[str, float]] = {
    "raw_model_score": 0.2272918369710833,
    "raw_model_log_odds": -1.2236666219804302,
    "calibrated_research_score": 0.2378920668167186,
    "calibrated_log_odds": -1.1642711202146692,
}

#: Deliberately NOT a refusal condition. Kept so operators can annotate a run.
SCORE_COINCIDENCE_NOTE: Final[str] = (
    "Numerical equality with the historical observation is not evidence of "
    "replay and is not a refusal condition; provenance is."
)


class ProvenanceRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ProvenanceRefused(code)


@dataclass(frozen=True)
class ExecutionProvenance:
    """The identity of ONE execution, as observed inside this process.

    ``result_object_id`` is the ``id()`` of the live prediction result the
    executor computed. It cannot be forged from serialized data, so an envelope
    presented later with a different result object is a different execution.
    """

    execution_id: str
    dispatched_request_sha256: str
    executed_request_sha256: str
    snapshot_sha256: str
    assessment_id: str
    attempt_id: str
    snapshot_id: str
    generation: int
    fence_token_sha256: str
    worker_id: str
    admission_scope_id: str
    admission_deployment_id: str
    reviewed_execution_commit_sha: str
    reviewed_execution_tree_sha: str
    artifact_manifest_sha256: str
    result_object_id: int
    projection_object_id: int
    projected_at_monotonic_ns: int
    process_id: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "dispatched_request_sha256": self.dispatched_request_sha256,
            "executed_request_sha256": self.executed_request_sha256,
            "snapshot_sha256": self.snapshot_sha256,
            "assessment_id": self.assessment_id,
            "attempt_id": self.attempt_id,
            "snapshot_id": self.snapshot_id,
            "generation": self.generation,
            "fence_token_sha256": self.fence_token_sha256,
            "worker_id": self.worker_id,
            "admission_scope_id": self.admission_scope_id,
            "admission_deployment_id": self.admission_deployment_id,
            "reviewed_execution_commit_sha": self.reviewed_execution_commit_sha,
            "reviewed_execution_tree_sha": self.reviewed_execution_tree_sha,
            "artifact_manifest_sha256": self.artifact_manifest_sha256,
            "process_id": self.process_id,
            "projected_at_monotonic_ns": self.projected_at_monotonic_ns,
        }

    def sha256(self) -> str:
        return hashlib.sha256(
            json.dumps(
                self.as_dict(), sort_keys=True, separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
        ).hexdigest()


def canonical_request_sha256(request: Any) -> str:
    _require(isinstance(request, dict), "executed_request_invalid")
    payload = json.dumps(
        request, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class ProvenanceLedger:
    """In-process record of executions, keyed by the live result object.

    This is the replacement for the numerical replay guard. A projection is only
    accepted for persistence if it is the SAME object this execution produced,
    observed through the same process. Nothing is written to disk.
    """

    def __init__(self) -> None:
        self._by_result_object: dict[int, ExecutionProvenance] = {}
        self._by_execution_id: dict[str, int] = {}

    def observe(
        self,
        *,
        result: Any,
        projection: Any,
        dispatched_request: dict[str, Any],
        executed_request: dict[str, Any],
        admission: Any,
        artifact_manifest_sha256: str,
    ) -> ExecutionProvenance:
        """Record the provenance of a just-completed execution."""
        import os
        import time

        dispatched_sha = canonical_request_sha256(dispatched_request)
        executed_sha = canonical_request_sha256(executed_request)
        _require(dispatched_sha == executed_sha, "executed_request_differs_from_dispatch")

        binding = {
            "assessment_id": executed_request["assessment_id"],
            "attempt_id": executed_request["attempt_id"],
            "snapshot_id": executed_request["snapshot_id"],
            "generation": executed_request["generation"],
            "snapshot_sha256": executed_request["snapshot_sha256"],
            "fence_token_sha256": hashlib.sha256(
                executed_request["fence_token"].encode("utf-8")
            ).hexdigest(),
            "worker_id": executed_request["worker_id"],
            "executed_request_sha256": executed_sha,
            "artifact_manifest_sha256": artifact_manifest_sha256,
            "scope_id": getattr(admission, "scope_id", ""),
            "deployment_id": getattr(admission, "deployment_id", ""),
        }
        # The execution identity includes THIS execution's own realizations —
        # its object identities, wall-clock projection instant and process — so
        # two genuine executions of the same attempt (identical dispatch, same
        # inputs, therefore an identical score) are still distinguishable
        # events. Two executions can never share an execution_id, and re-running
        # the same attempt is visible in the ledger rather than silently merged.
        instant = time.monotonic_ns()
        process_id = os.getpid()
        execution_identity = {
            **binding,
            "result_object_id": id(result),
            "projection_object_id": id(projection),
            "projected_at_monotonic_ns": instant,
            "process_id": process_id,
        }
        execution_id = hashlib.sha256(
            json.dumps(
                execution_identity, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()

        provenance = ExecutionProvenance(
            execution_id=execution_id,
            dispatched_request_sha256=dispatched_sha,
            executed_request_sha256=executed_sha,
            snapshot_sha256=executed_request["snapshot_sha256"],
            assessment_id=executed_request["assessment_id"],
            attempt_id=executed_request["attempt_id"],
            snapshot_id=executed_request["snapshot_id"],
            generation=executed_request["generation"],
            fence_token_sha256=binding["fence_token_sha256"],
            worker_id=executed_request["worker_id"],
            admission_scope_id=binding["scope_id"],
            admission_deployment_id=binding["deployment_id"],
            reviewed_execution_commit_sha=getattr(
                admission, "reviewed_execution_commit_sha", ""
            ),
            reviewed_execution_tree_sha=getattr(
                admission, "reviewed_execution_tree_sha", ""
            ),
            artifact_manifest_sha256=artifact_manifest_sha256,
            result_object_id=id(result),
            projection_object_id=id(projection),
            projected_at_monotonic_ns=instant,
            process_id=process_id,
        )
        self._by_result_object[provenance.result_object_id] = provenance
        self._by_execution_id[execution_id] = provenance.result_object_id
        return provenance

    def reassert(
        self,
        *,
        result: Any,
        projection: Any,
        provenance: ExecutionProvenance,
    ) -> None:
        """Prove these are still the SAME live objects, in the SAME process."""
        import os

        _require(type(provenance) is ExecutionProvenance, "provenance_required")
        _require(provenance.process_id == os.getpid(), "provenance_foreign_process")
        recorded = self._by_result_object.get(provenance.result_object_id)
        _require(recorded is not None, "provenance_unknown_execution")
        _require(recorded.execution_id == provenance.execution_id,
                 "provenance_execution_mismatch")
        _require(recorded.projection_object_id == id(projection),
                 "provenance_projection_substituted")
        _require(recorded.result_object_id == id(result),
                 "provenance_result_substituted")


#: Process-wide ledger. One process = one trusted execution context.
LEDGER: Final[ProvenanceLedger] = ProvenanceLedger()


def assert_not_historical_projection(projection: Any) -> None:
    """Structural (not numerical) refusal of a fabricated/historical envelope.

    A genuine projection produced by ``project_scientific`` carries the mandatory
    limitations, a real SHAP block with the frozen method/scale and a LIME status
    from the closed vocabulary. A hand-written or copied historical document does
    not need to match numerically — it only needs to be *unseen* by the ledger,
    which :meth:`ProvenanceLedger.reassert` enforces. This helper rejects the
    other, cheap-forgery shape: a projection that was never produced by the
    scientific projection at all.
    """
    from ai.inference import LIME_PREDICTION_LIMITATION, MANDATORY_LIMITATIONS

    _require(isinstance(projection, dict), "projection_invalid")
    limitations = projection.get("limitations")
    _require(
        isinstance(limitations, list)
        and tuple(limitations[: len(MANDATORY_LIMITATIONS)]) == MANDATORY_LIMITATIONS
        and LIME_PREDICTION_LIMITATION in limitations,
        "projection_limitations_not_the_mandatory_ones",
    )
    shap = projection.get("shap")
    _require(isinstance(shap, dict), "projection_shap_invalid")
    _require(
        shap.get("method") == "linear_shap_interventional"
        and shap.get("model_family") == "l2_logistic_regression"
        and shap.get("faithful_to_model_family") is True
        and shap.get("synthetic_placeholder") is False
        and shap.get("additive_on_calibrated_probability") is False,
        "projection_shap_not_genuine",
    )
    _require(
        projection.get("lime_status") in ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET"),
        "projection_lime_status_invalid",
    )
    _require(set(projection) >= {
        "raw_model_score", "raw_model_log_odds", "calibrated_research_score",
        "calibrated_log_odds", "calibration_meta", "fold_dispersion",
    }, "projection_incomplete")
    for key in ("raw_model_score", "raw_model_log_odds",
                "calibrated_research_score", "calibrated_log_odds"):
        import math

        _require(isinstance(projection[key], (int, float))
                 and math.isfinite(projection[key]), "projection_non_finite")


def annotate_historical_coincidence(projection: dict[str, Any]) -> dict[str, Any]:
    """Record (never refuse) numerical coincidence with the historical record."""
    note = dict(projection)
    exact = all(
        note.get(key) == value for key, value in HISTORICAL_D2_SCORES.items()
        if key in note
    )
    note["historical_coincidence"] = {
        "numerically_equal_to_historical_observation": bool(exact),
        "is_refusal_condition": False,
        "statement": SCORE_COINCIDENCE_NOTE,
    }
    return note
