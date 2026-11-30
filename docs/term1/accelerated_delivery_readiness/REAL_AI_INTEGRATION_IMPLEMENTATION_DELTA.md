# P1 — Real AI Integration Reuse and Implementation Delta

**Readiness only.** This document proposes no serving permission, model admission, clinical use, score display, or runtime edit.

## What exists and must be reused

| Concern | Source-verified existing component | Readiness implication |
|---|---|---|
| Research inference | `ai/inference.py` (`ResearchCadPredictor`, `predict_research_only`) | Research-only offline path; outputs and caveats must not be represented as serving authorization. Reuse only through a separately authorized, reviewed adapter after gates. |
| Panel/input contract | `ai/panels.py`, `ai/preprocessing.py`, `backend/app/artifact_admission/catalog.py`, `shared/contracts/term1/schemas/` | Pin the existing panel and schema; do not invent, coerce, or pool feature sets. For the Term 1 Cleveland demo, plan sources specify `DA_A2_RESTING_PANEL` and fields `age, sex, cp, trestbps, restecg`; verify exact current contract at rebinding. |
| Artifact/integrity checks | `ai/packaging.py`, `backend/app/artifact_admission/{admission.py,sources.py}` | Reuse checks for integrity and scope; a research admission decision is explicitly not serving approval. Never inspect/load a protected artifact as part of this checkpoint. |
| Existing HTTP provider | `backend/app/inference/registry.py`, `mock_synthetic.py`, `types.py` | `ACTIVE_PROVIDER_IDS` contains only `MOCK_SYNTHETIC`; preserve that allowlist and the existing endpoint behavior. |
| Real-provider refusal | `backend/app/inference/real_model.py` | `FailClosedRealModelProvider` raises unconditionally; changing that is a separately reviewed and authorized runtime task, not an additive readiness doc. |
| C2 assessment/lifecycle | `backend/app/term1/c2_api.py`, `assessments.py`, `inference_lifecycle.py`, `models.py`, `constants.py` | Existing SAFE_SCOPE creates durable attempts and fails closed as unavailable; lifecycle intentionally has no result-publication path. Preserve lease/fence/idempotency/consent/assignment semantics. |
| Authorization boundaries | `docs/term1/TERM1_C2_FINAL_INTEGRATION_DESIGN_AND_READINESS_20261127.md`, `TERM1_C2_AUTHORIZATION_TOKENS_AND_LOCAL_EVIDENCE_20261127.md`, `docs/DECISIONS.md` | `A1`, `A2`, `A3`, patient-display `B`, RD-09 and OCR exception gates are distinct. They must not be collapsed into one environment flag or inferred from a prior research/training decision. |

## Delta before a separately authorized implementation

1. **Baseline and reuse audit:** bind to a newly verified accepted delivery SHA; read all applicable `AGENTS.md` instructions, active decisions, C2/C3 documents, current contract composition, tests, and protected C1/legacy boundaries. Compare exact code on that baseline rather than copying from a divergent candidate.
2. **Serving authorization and artifact eligibility:** independently resolve the exact required owner/reviewer decisions and evidence described by the current authorization-token document. A1 design permission, A2 local evidence, A3 runtime activation, and B patient-visible output remain distinct. This package supplies none of them. Do not read private bundle contents in Arena or CI.
3. **Isolated adapter only after approval:** plan a narrowly scoped worker/IPC boundary that reuses the established contract and research inference logic without importing/loading protected artifacts in the web backend. Keep the AI process isolated, loopback-only as specified in controlling C2 docs, with strict request/response digests, timeouts, refusal behavior, and no OCR-worker access to model material. Do not invent IPC paths or payloads; reconcile the exact contract first.
4. **No fallback and no stale output:** a missing, unauthorized, invalid, mismatched, or failed worker must remain `INFERENCE_UNAVAILABLE`/`INFERENCE_ERROR` with no result row and no stale score. Never route to `MOCK_SYNTHETIC` as a substitute for a real inference result.
5. **Source-specific validation and provenance:** bind the immutable snapshot to the existing panel/schema, units, source/provenance, missingness, attachments and confirmation digests as specified. Require exact compatible schema and artifact identity; reject unsupported fields and source transfers.
6. **Projection remains gated:** patient requests stay status-only unless separate B approval and its exact projection conditions are met; preserve doctor-only projections and mandatory `RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK` wording if/when authorized. Do not expose thresholds, artifact internals, diagnostics, or private training material.
7. **Verification after authorization:** run the exact prescribed synthetic tests, refusal/tamper/mismatch/timeout/revocation/fencing probes, and owner-local Windows verification on the exact accepted SHA. No test run is represented as passed by this readiness package.

## Explicitly not proposed

- No changes to `build_active_provider`, no second provider registration, no modifying the failing-closed real-model constructor, and no new endpoint.
- No Candidate B retraining, no new real-data experiment, no private model or dataset access, and no score-generation in the checkpoint.
- No direct backend artifact loading/import; no score fabrication, mock fallback, broad exception-to-success conversion, or weakened gate.
- No changes to legacy `POST /v1/predictions/cad-tabular`, monitoring, canonical OpenAPI, C1 authorization, inference persistence/state ordering, or model governance.

## Stop conditions

Stop and seek owner/reviewer clarification if exact base identity, artifact eligibility, required gate status, panel digest, worker contract, patient projection, or local Windows evidence is unavailable or contradictory. In particular, `edc410cd…` is an inspected candidate only, not a verified/accepted source for implementation.
