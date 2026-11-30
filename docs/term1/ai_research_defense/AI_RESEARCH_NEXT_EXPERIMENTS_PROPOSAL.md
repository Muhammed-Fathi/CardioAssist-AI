# Proposed next research experiments — R2 through R4

**Status: PROPOSAL ONLY.** This document authorizes no dataset access, fitting, inference, synthetic generator fitting, model activation, or external evaluation. R0/R1 are the only work in this checkpoint. Separate owner and scientific approval is required before any execution.

## Priority 1 — R2: source-only external-evaluation feasibility, then conditional locked test

### Why first

External validity is the largest unanswered scientific question. Existing UCI-45 Hungary is only a conditional candidate: the reported processed cohort has 294 individuals (188/106) and the five-field panel in 292, but record identity/overlap, source correspondence, endpoint equivalence, measurement timing/units and target precision are unresolved. It must not be accessed/scored until an independent human GO.

### Phase A: source-only gate (no outcome/model score peeking)

1. Establish rights and exact permitted source/revision, eligible analysis denominator, exclusions, missingness and custody.
2. Resolve participant overlap/independence against development cohort with a privacy-safe, qualified process.
3. Adjudicate source-specific label threshold/reference, predictor definition, units, measurement timing relative to reference, and intended population/moment.
4. Specify a precision target and sample-size/uncertainty plan for discrimination, calibration and overall error before model evaluation.
5. Name independent reviewers (clinical, statistical, governance/data custodian); document GO / REVISE / NO-GO.
6. If any material compatibility or precision blocker remains, stop; do not substitute tuning, recalibration or a different cohort to force a result.

### Phase B: only if separately authorized

Use one exact frozen eligible model and its locked source contract. Freeze analysis plan, estimands, eligibility, missing-data handling, thresholds and uncertainty before access. Evaluate once on untouched external records, with no threshold tuning, model selection, recalibration or feature redesign on external outcomes. Report failures, exclusions, missingness, calibration, discrimination and uncertainty transparently. Keep local protected rows private. No automatic model promotion.

**Current status:** source-only gate not completed for this package; real Hungary evaluation `NOT_RUN` and `BLOCKED` pending gates.

## Priority 2 — R3: real-versus-synthetic augmentation (proposal only)

### Question

Under a fixed source-specific task, does synthetic augmentation improve utility on real held-out participants compared with training only on available real data, without unacceptable fidelity, privacy or calibration degradation?

### Proposed arms

- A: real-only training baseline.
- B: real plus synthetic augmentation, generated/resampled only from each training partition.
- C: synthetic-only training with evaluation on untouched real holdout.

Candidate generation approaches (for example, mixed-type resampling and a conditional tabular generator) are proposals, not selected or executed methods. Any generator must preserve the source schema and cannot invent additional clinical information.

### Required design safeguards

- Split real participants before preprocessing, resampling, generator fitting or model selection. All such operations are fold-local, including nested inner folds.
- Keep source-specific labels, feature definitions, coding/units and timing. Do not combine Cleveland and UCI-412.
- Evaluate AUROC/AUPRC, Brier and calibration, uncertainty, and descriptive operating characteristics at prespecified thresholds; avoid cherry-picked thresholds.
- Assess marginal and dependency/distribution fidelity, invalid combinations, label fidelity, duplicate and near-copy risks, subgroup behavior where sample supports it, privacy risk and data rights.
- Compare paired real held-out predictions under prespecified analysis; synthetic subjects never count as independent real participants.
- Protect real-derived generator/model artifacts; no release of private-derived outputs without a separate review.
- Treat null/negative results as valid. No serving promotion from experiment.

**Current status:** proposal only; generator fitting and all arms `NOT_RUN`.

## Priority 3 — R4: controlled model-family comparison (optional)

Only consider after data/endpoint/timing and review gates, with comparable source-specific folds and an explicit scientific question. A small number of candidates (e.g., constrained boosted trees) must be compared under the same leakage-controlled nesting, complexity controls, calibration, uncertainty, negative controls and explanation-quality rules. No deep network/ensemble is added for presentation novelty. Do not overwrite historical D-047/M3a evidence or change serving-model selection from an exploratory comparison.

**Current status:** proposal only; new model-family evaluation `NOT_RUN`.

## Shared requirements for future approval

- Exact base/commit, protocol, data provenance/rights and named authorized local operator.
- Pre-registration or equivalent timestamped analysis plan; source-specific target/predictor eligibility.
- Independent clinical/statistical review and explicit human GO; no agent self-approval.
- Sample-size/precision justification aligned to intended claim (development vs external validation are distinct).
- Privacy/security controls, protected data handling, reproducible environment, fail-closed stopping rules and negative-result reporting.
- Source-level audit and evidence matrix update; no claim of clinical validity absent relevant clinical evaluation.

## Explicitly out of scope here

No R2 data access/evaluation, R3 fitting, R4 training, retraining, real inference, private artifact inspection, external-site activation, model selection change, runtime integration, or clinical deployment was performed or authorized by this document.
