# CardioAssist-AI — Term 1 AI research & defense evidence

**Checkpoint:** R0 evidence audit + R1 offline defense package
**Evidence snapshot:** repository commit `0e8109f3dcffee6b4c6bfc6b6c276e7163ffea41` (the proposal/pinned base for this Arena worktree)
**Status:** additive documentation; historical real-data aggregates are not independently rerun here. Nothing in this package grants data access, model activation, clinical use, or approval.

## Open offline

Open [`AI_RESEARCH_DASHBOARD.html`](AI_RESEARCH_DASHBOARD.html) directly in a current browser. It has inline CSS/SVG, no scripts, external fonts, network requests, server, or dependencies. Read the linked Markdown for full traceability and caveats.

## Package map

- [Evidence inventory](AI_RESEARCH_EVIDENCE_INVENTORY.md) — source roles, methods, implementation and limits.
- [Defense report](AI_RESEARCH_DEFENSE_REPORT.md) — study rationale, methods, synthesis and integration story.
- [Discussion Q&A](AI_GRADUATION_DISCUSSION_QA.md) — 34 concise examiner questions and defensible answers.
- [Next-experiments proposal](AI_RESEARCH_NEXT_EXPERIMENTS_PROPOSAL.md) — R2–R4 proposals only; no execution authorized.
- [Claim/evidence matrix](AI_RESEARCH_CLAIM_EVIDENCE_MATRIX.json) — machine-readable claim classifications and source paths.
- [Verification report](AI_RESEARCH_VERIFICATION_REPORT.md) — exact review boundary and static checks.

## Essential interpretation

Cleveland and UCI-412 are two **separate historical referred cohorts**, each with 303 records, different panel definitions, endpoint wording and source uncertainties. Their metrics are within-source historical exploratory reports and must not be ranked against one another. Four repeated CV runs reuse the same participants; reported `±` values are descriptive repeat-to-repeat population SDs, not confidence intervals. There is no eligible real external validation, no clinical validity claim, and no independent reproduction of the original local aggregate reports in this documentation checkpoint. A governance discrepancy is explicitly flagged for M3a: the current `AGENTS.md` / `docs/DECISIONS.md` keep D-048 proposed/not authorized, while a later synthesis records maintainer-reported aggregates from a historical run; this package does not resolve that discrepancy.

**Synthetic outputs are engineering/method demonstrations, not medical evidence.** No local dataset, protected report, fitted artifact, or patient-level record was accessed or reproduced while preparing these files.

## Evidence vocabulary

The matrix uses exactly the proposal's seven classifications: `HISTORICAL_REAL_INTERNAL_EXPLORATORY`, `SOURCE_VERIFIED_IMPLEMENTATION`, `VERIFIED_SYNTHETIC_ENGINEERING`, `MAINTAINER_REPORTED`, `PROPOSED`, `BLOCKED`, and `NOT_RUN`. These seven labels describe the strength/status of each claim, not a unified quality score. "Source-verified implementation" means code/protocol inspected, not that a protected historical execution was independently rerun.

## Reproducible viewing

There is nothing to install or run. Open the HTML from disk; all figures are hand-authored explanatory SVGs or literal representations of documented aggregates. No ROC, precision-recall, or calibration curve is supplied because admissible underlying prediction points are not in the public evidence set. The local HTML/Markdown references are relative and portable within this folder.
