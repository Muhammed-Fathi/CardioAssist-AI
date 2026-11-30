# P5 — Term 1 Scientific Scope and Priorities

**Purpose:** reconcile accelerated product readiness with the full research roadmap without expanding evidence claims or changing governance. This is not a research result, protocol amendment, or model authorization.

## Product delivery priorities (readiness order)

1. **P1 Real AI integration reuse:** inventory the real/approved gap and protect the fail-closed serving boundary. “Integration readiness” does not mean inference is authorized or active.
2. **P2 C3 readiness:** prepare review/follow-up/notification reuse and test/decision checklist after accepted C2 prerequisites. Do not start implementation from an unaccepted candidate.
3. **P3 C4 readiness:** define synthetic-only demo and evidence collection, with explicit blocked/unavailable outcomes.
4. **P4 client handoff:** freeze the contract and security boundary before any React/Flutter work.
5. **P5 scientific scope:** keep the roadmap truthful and isolated from delivery pressure; no new experiment is needed for this checkpoint.

These P1–P5 labels are checkpoint priorities, not replacements for existing project priorities P-1…P-6 or gate names A1/A2/A3/B.

## Scientific constraints that remain in force

- The full [Master AI Research & Engineering Completion Plan](../../research/CARDIOASSIST_AI_MASTER_COMPLETION_PLAN.md) is the long-horizon research roadmap. Its multi-source strategy, staged panels, evaluation matrix, independent validation, calibration, explainability and governance gates do not become Term 1 acceptance criteria merely because delivery is accelerated.
- Preserve RD-06/RD-07/RD-09 and their linked evidence/gates. No new real-data experiment, source acquisition, training, tuning, recalibration, external validation, clinical claim, or research-scope activation is authorized by this package.
- Preserve the distinction between Track A diagnostic research and Track B monitoring; do not merge wearable/monitoring features into a CAD model or turn product diagrams into evidence.
- Keep each source-specific feature panel, target, timepoint, provenance, missingness and validation protocol bound to its own evidence. Do not pool or silently transfer schemas.
- `MOCK_SYNTHETIC` is not trained real AI; a real-data research model is not a patient-serving model; genuine model computation alone does not establish validity or authorization.
- Do not reopen Issue #107 absent a specific new evidence question, named decision owner, and reason the question is needed for the scoped Term 1 handoff.

## Reduced Term 1 boundary

For this accelerated checkpoint, engineering work is limited to documentary preparation around existing C0/C1/C2 code and the future C3/C4/client handoff. The master plan's ambitious journey is not silently promoted to “done.” In particular, a demonstrated mock or synthetic workflow does not satisfy the master plan's separately gated real-trained-model inference requirement.

Defer scientific expansion that is not necessary to preserve safe delivery boundaries. At most **one** optional scientific extension may be proposed in a later, separately reviewed plan; it must have a specific decision question, named owner, evidence gap, cost, and stop criteria, and it must not be on the delivery critical path. This checkpoint selects **none**.

## Claims permitted in these readiness docs

Permitted: source-verified statements about code, contracts, planned gates, repository status, and limits. Not permitted: performance/clinical conclusions, individual risk interpretation, clinical validation, deployability, or assertion that a candidate passed acceptance without its exact-head evidence and owner review.

## Decision rule for future scope changes

A proposed scientific addition must identify: (1) the exact unresolved evidence question; (2) why existing evidence cannot answer it; (3) permitted source/data and governance authority; (4) protocol, analysis and validation plan; (5) independent reviewer; (6) required human approvals; and (7) a non-critical-path schedule. If any is missing, defer; do not create work to fit the delivery date.
