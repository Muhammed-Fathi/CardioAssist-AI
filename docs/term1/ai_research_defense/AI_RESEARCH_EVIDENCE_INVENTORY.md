# R0 — Existing AI research evidence inventory

**Scope and evidence boundary.** This is a source-indexed audit of already committed research design, implementation and sanitized aggregate documentation. No model was trained/retrained; no dataset, private bundle, local run report, patient row, external cohort or raw output was opened. Historical metrics below remain attributed to their existing reports and are not newly reproduced. The inventory is a descriptive review, not a scientific or clinical endorsement.

## 1. Evidence classification key

| Classification | Use in this inventory |
|---|---|
| `HISTORICAL_REAL_INTERNAL_EXPLORATORY` | Existing internal exploratory report for historical real-data cohort; report provenance remains whatever that report says. Not external validation or clinical evidence. |
| `SOURCE_VERIFIED_IMPLEMENTATION` | Current committed code, schema, protocol, tests or documentation inspected. Establishes what code/design specifies; does not prove a historical real execution. |
| `VERIFIED_SYNTHETIC_ENGINEERING` | Existing synthetic-only tests or accepted synthetic rehearsal, scoped to software/method behavior. No medical meaning. |
| `MAINTAINER_REPORTED` | Numeric/value claims attributed by their primary repository report to maintainer-supplied sanitized aggregates. Not independently rerun in this checkpoint. |
| `PROPOSED` | Future design idea only; no authorization or execution. |
| `BLOCKED` | Explicit governance, source semantics, precision or readiness hold. |
| `NOT_RUN` | No execution established by the cited evidence; not to be inferred from a proposal or implementation. |

Multiple classifications can apply to separate parts of one source: for example, code implementation can be source-verified while the result produced by a protected local historical run is maintainer-reported.

## 2. Sources, dataset roles and endpoint distinctions

| Source | Evidence / role | Counts and known source evidence | Limits / status |
|---|---|---|---|
| UCI Heart Disease, Cleveland processed cohort (`DA-A2`, UCI-45; DOI 10.24432/C52P4X) | Historical single-source development/internal exploratory benchmark (D-047); not independent external validation. | 303 historical records, reported 139 positive (`num=1..4`) / 164 negative (`num=0`), 45.87% positive. Five source-defined resting fields: `age`, `sex`, `cp`, `trestbps`, `restecg`. | UCI source describes historical angiography-referred data; processed labels are 0 vs 1–4. Owner wording distinguishes `<50%` / `>50%`; exact-50 handling is unresolved. No verified prospective pre-angiography chronology. Six `?` missing cells reported in processed file; reason not recorded. Protected source not read in this checkpoint. `HISTORICAL_REAL_INTERNAL_EXPLORATORY`, metrics `MAINTAINER_REPORTED`. |
| Z-Alizadeh Sani (`DA-A1`, UCI-412; DOI 10.24432/C5Q31T) | Distinct historical single-source M3a internal exploratory benchmark; not a Cleveland extension or pooled replication. | 303 historical records, 216 `Cad` / 87 `Normal` (71.29% CAD). Basic executable panel 16 ordered fields (4 numeric + 12 binary/categorical): Age, Sex, BMI, DM, HTN, Current Smoker, EX-Smoker, FH, DLP, BP, PR, Typical Chest Pain, Atypical, Nonanginal, Exertional CP, Dyspnea. | UCI owner page states ≥50% and “No” missing values, but field-timing and several definitions/units are unresolved; **0/16 fields owner-verified pre-angiography** per source review. Workbook shape discrepancy (54 features vs 55 predictors + Cath) remains recorded. `HISTORICAL_REAL_INTERNAL_EXPLORATORY`; metrics `MAINTAINER_REPORTED`; readiness `BLOCKED`. |
| UCI-411, extension of Z-Alizadeh Sani (DOI 10.24432/C5461K) | Overlap/target-leakage audit only, not an independent validation cohort. | UCI calls it an extension and says LAD/LCX/RCA added; local source audit records same 303 participants as UCI-412. | Explicitly not independent; added artery fields are angiography-related. Do not count its records again or use those fields to predict the same angiographic target. `BLOCKED` for independent-cohort role. |
| UCI-45 Hungary processed site | Candidate for a future locked external assessment only, conditional on source/identity/target/timing/precision and human approvals. Historical summary reports 294 records (188/106), five fields available in 292. | Source is one of UCI-45's named sites. AI-10.1 only rehearses evaluator mechanics on invented records. | Real site rows were not accessed; no real external evaluation; no established eligible denominator, overlap, feature equivalence, target comparability or precision. `BLOCKED`, `NOT_RUN`. |
| UCI-45 Switzerland, VA Long Beach, Statlog, other collections | Source audit / suitability context, not automatically eligible cohorts. | Metadata documents differing sizes/forms; Statlog says similar to an existing heart database in a different form. | Independence, target, timing and comparability unestablished. No pooling or independent-validation claim. `BLOCKED` for these roles until separately audited. |
| Synthetic fixtures in `ai/`, `research/` | Exercise code paths, schemas, error handling, explanations, paired study mechanics and frozen-site evaluator guard. | Fabricated inputs and labels, deterministically seeded. | Not patients, not representative data, not clinical model evidence, no private real-row attribution. `VERIFIED_SYNTHETIC_ENGINEERING`. |

### Feature meaning and acquisition semantics

| Panel | Recorded meaning/coding in source contract | Timing/semantic qualification |
|---|---|---|
| Cleveland `age` | Age in years; admission vs catheterization convention unspecified. | Source-defined, but exact per-record time relative to angiography unknown. |
| Cleveland `sex` | UCI-45 nominal codes 0=female, 1=male (source sex variable, not gender identity). | Source coding is not portable to another dataset. |
| Cleveland `cp` | Nominal codes 1 typical angina, 2 atypical angina, 3 non-anginal pain, 4 asymptomatic; not ordinal. | Source category, not equivalent to UCI-412's separate symptom flags. |
| Cleveland `trestbps` | Resting blood pressure on hospital admission, mm Hg. | Not necessarily office BP or recorded before angiography; no systolic/diastolic conversion is licensed. |
| Cleveland `restecg` | Nominal codes 0 normal, 1 ST-T abnormality, 2 probable/definite LVH by Estes criteria. | Source code; exact measurement chronology remains uncertified. |
| UCI-412 16-field basic panel | 4 numeric + 12 categorical/binary fields. Includes demographics (Age, Sex, BMI), history/risk factors (DM, HTN, Current Smoker, EX-Smoker, FH, DLP), symptoms (Typical Chest Pain, Atypical, Nonanginal, Exertional CP, Dyspnea) and vital signs (BP, PR). | Registered intake semantics are hypothesis/specification, not owner-confirmed acquisition records. BP (systolic vs diastolic), PR notation/unit, numeric 0/1 direction for six columns and mutual exclusivity/meaning of symptom flags remain unresolved or secondary-source only. `BMI` derivation is not documented. No conversion to Cleveland fields. |

The Cleveland code interpretations above are the source-specific documented codes reflected in the frozen plan and intake schema; those intake mappings themselves are proposal/synthetic-fixture artifacts, not a new patient data contract. UCI-412's admitted 16-column dictionary describes the research panel but explicitly flags semantic/timing uncertainty; do not turn dictionary entries into owner-verified ground truth.

### Why these sources must not be pooled

Different cohorts and sampling, source-specific outcome definitions (`>50%` wording vs `≥50%`), differing fields/units/encoding/measurement timing and unresolved patient independence prevent treating them as exchangeable rows. UCI-411 duplicates the UCI-412 participants rather than supplying a fresh cohort. Naively combining would invite duplicate-person leakage, target misclassification and source/site shortcuts. No harmonized pooled target, prospective eligibility contract, or pooling protocol exists. The two 303s are **not** a defensible `n=606`.

## 3. Historical real-data model studies (reported, not rerun)

### D-047 Cleveland

- Primary record: [`docs/research/gate-pt/04_d047_first_internal_results_REVIEW_DRAFT.md`](../../research/gate-pt/04_d047_first_internal_results_REVIEW_DRAFT.md), especially §§1–6.
- Protocol/plan: [`02_d047_internal_exploratory_cleveland_PROTOCOL_PROPOSED.md`](../../research/gate-pt/02_d047_internal_exploratory_cleveland_PROTOCOL_PROPOSED.md), `research/experiments/cleveland_d047_exploratory_plan.v0.1.json`, `research/experiments/config.py`.
- Report identifies D-047 code commit `146122b7e20447c4a635215a34f6db47a5efefbb`. It labels numerical results maintainer-reported sanitized local aggregates. Original protected rows, reports/predictions and fitted artifact were not exposed; no full-cohort model artifact was saved.
- Stratified outer 5-fold × 4 repeats (seeds 20261023–20261026), inner stratified 5-fold; same 303 people reused in each repeat. Three label-shuffle negative controls; not a p-value.

| Metric, mean ± population SD over four dependent repeats | Prevalence dummy | L2 LR | Constrained RF | Inner-selected procedure |
|---|---:|---:|---:|---:|
| AUROC | 0.4947 ± 0.0000 | 0.8292 ± 0.0062 | 0.8211 ± 0.0085 | **0.8271 ± 0.0097** |
| Average precision / AUPRC | 0.4559 ± 0.0000 | 0.7737 ± 0.0151 | 0.7544 ± 0.0151 | 0.7712 ± 0.0193 |
| Accuracy @ fixed exploratory 0.50 | 0.5413 ± 0.0000 | 0.7739 ± 0.0050 | 0.7492 ± 0.0096 | 0.7723 ± 0.0077 |
| Sensitivity @ 0.50 | 0.0000 ± 0.0000 | 0.7536 ± 0.0060 | 0.7410 ± 0.0088 | 0.7536 ± 0.0060 |
| Specificity @ 0.50 | 1.0000 ± 0.0000 | 0.7912 ± 0.0066 | 0.7561 ± 0.0149 | 0.7881 ± 0.0117 |
| Brier | 0.2483 ± 0.0000 | 0.1658 ± 0.0026 | 0.1745 ± 0.0038 | 0.1671 ± 0.0049 |

The selected procedure chose LR in 19/20 outer folds under the pre-registered rule: LR preferred when its inner AUROC was within 0.01 of the best family. This is partly a designed parsimony preference, not proof of universal LR superiority. Repeat SD is not a CI; no independent population variability or inferential test is represented. Prevalence is 0.4587, so AUPRC is interpreted relative to that baseline, not 0.5.

Reported calibration summaries include estimable slopes in 3/4 repeats for LR, 3/4 for RF, and 4/4 for the inner-selected procedure (with instability statuses described in source). Estimable slopes do not establish good calibration; unestimated slopes must not be assigned causes without evidence. See primary report §5 for exact caveats.

### M3a UCI-412

- Primary synthesis: [`docs/research/gate-pt/11_two_dataset_scientific_evidence_synthesis_REVIEW_DRAFT.md`](../../research/gate-pt/11_two_dataset_scientific_evidence_synthesis_REVIEW_DRAFT.md) §§4–5. It explicitly attributes metrics to supplied sanitized maintainer aggregates, not agent rerun.
- Specification and ratification: [`08_m3a_uci412_source_specific_benchmark_SPECIFICATION.md`](../../research/gate-pt/08_m3a_uci412_source_specific_benchmark_SPECIFICATION.md), [`09_m3a_uci412_internal_research_RATIFICATION_PACKET.md`](../../research/gate-pt/09_m3a_uci412_internal_research_RATIFICATION_PACKET.md), [`10_m3a_uci412_source_encoding_AMENDMENT_A1.md`](../../research/gate-pt/10_m3a_uci412_source_encoding_AMENDMENT_A1.md); implementation in `research/uci412/`.
- Run identity recorded in synthesis: code commit `f859cf63efd31b7f88eaeeed69b5cc3606288727`; protected report digest is quoted there as maintainer-attested, not recomputed in this audit. No fitted full-cohort artifact saved.
- Outer stratified 5-fold × 4 repeats (20261024–20261027), inner stratified 5-fold; 303 persons reused. LR chosen in 20/20 outer folds under same within-0.01 parsimony rule.
- **Governance limitation:** at this evidence snapshot, `AGENTS.md` and `docs/DECISIONS.md` continue to label D-048/M3a `PROPOSED; NOT AUTHORIZED`; the synthesis nevertheless records maintainer-supplied M3a aggregates and a historical run identity. This package records the results as historical reported evidence and does not resolve or retroactively legitimize that governance discrepancy. Human owner review is required before any claim that the M3a execution was authorized.

| Metric, mean ± population SD over four dependent repeats | Prevalence dummy | L2 LR | Constrained RF | Inner-selected procedure |
|---|---:|---:|---:|---:|
| AUROC | 0.4913 ± 0.0000 | **0.9107 ± 0.0071** | 0.8978 ± 0.0026 | **0.9107 ± 0.0071** |
| Average precision / AUPRC | 0.7089 ± 0.0000 | 0.9504 ± 0.0077 | 0.9471 ± 0.0032 | 0.9504 ± 0.0077 |
| Accuracy @ fixed exploratory 0.50 | 0.7129 ± 0.0000 | 0.8771 ± 0.0027 | 0.8350 ± 0.0062 | 0.8771 ± 0.0027 |
| Sensitivity @ 0.50 | 1.0000 ± 0.0000 | 0.9225 ± 0.0038 | 0.9155 ± 0.0060 | 0.9225 ± 0.0038 |
| Specificity @ 0.50 | 0.0000 ± 0.0000 | 0.7644 ± 0.0129 | 0.6351 ± 0.0339 | 0.7644 ± 0.0129 |
| Brier | 0.2047 ± 0.0000 | 0.0995 ± 0.0043 | 0.1156 ± 0.0023 | 0.0995 ± 0.0043 |

Source prevalence is 0.7129; AUPRC baseline is not 0.5. UCI-412 repeat SDs share the same non-independence caveat. The calibration and negative-control summaries/gaps are detailed in synthesis §§4.6–4.8; bootstrap interval statuses are present but endpoints were not supplied to the repository report author, so no endpoints are reproduced here.

### Comparison rule

The tables compare methods **only within each historical source-specific experiment**. Do not make a Cleveland-versus-UCI-412 performance ranking. The targets, case mix, features, provenance and unresolved semantics differ, and neither is an external test of the other. The fact that both reports selected LR within their own preregistered procedure supports the bounded parsimony choice only for these historical internal exercises.

## 4. Actual model families and preprocessing / leakage controls

**Source verified:** D-047 plan/code and M3a design/implementation specify:

1. `DummyClassifier(strategy="prior")` prevalence-only reference.
2. L2 logistic regression, D-047 solver `liblinear`, `C∈{0.1,1,10}`; generic and UCI-412 procedure also has registered bounded logistic configurations.
3. Constrained random forest: 200 trees, max depth `{3,5}`, minimum leaf `{5,10}`, `max_features="sqrt"`.
4. Inner-selected full procedure, inner AUROC; select LR if no more than 0.01 below best family's AUROC, else best.
5. Fixed threshold 0.50 is descriptive, not tuned on outer test results. UCI-412 gradient boosting is only an extension point, not executed family.

Fold-contained preprocessing: numeric median imputation; categorical most-frequent imputation; fixed registered category vocabulary/reference one-hot encoding; LR standardization; all fitted in training partitions within nested CV. `ai/preprocessing.py`, `ai/training.py`, `research/experiments/models.py`, `research/uci412/` and plans implement pipeline behavior. Source-specific feature allowlists/prohibited predictors exclude outcomes, angiography-derived fields and identifiers. Outer assessment data do not participate in preprocessing or model/hyperparameter selection. Fixed seeds and single-threaded options are recorded in plans.

Negative controls shuffle labels under registered seeds to detect gross pipeline leakage/suspicious discrimination; these are smoke checks, not a statistical significance test. No evidence excludes every potential historical source artifact, recruitment/selection bias, or undocumented site proxy.

## 5. Calibration, discrimination and missing outputs

The committed `ai/calibration.py` provides Brier, calibration-in-the-large/intercept, slope, ECE and comprehensive metric helpers; `ai/training.py` holds out outer test rows from fitting. OOF logistic calibration fits on inner out-of-fold predictions from outer training folds (cross-fitting), then is applied only to outer held-out predictions. Primary nested-CV discrimination remains separate from calibrated output, full-development refits and explanations. Calibration details are descriptive and constrained by n and repeat dependence.

Both historical source reports provide aggregated AUROC, average precision, accuracy, sensitivity, specificity and Brier as above. Detailed curve points are not available in the admissible public evidence package. Therefore this package **does not reconstruct ROC/PR/calibration curves from area or summary values**. Calibration diagnostics remain report-specific; a slope or Brier does not alone establish clinical calibration.

## 6. Explainability implementation and limits

| Component | Source path / implementation | What can be claimed |
|---|---|---|
| Grouped LinearSHAP | `ai/explainability.py`, `GroupedShapExplainer` and explicit target/scale alignment | Genuine SHAP calculation for fitted linear model, group raw fields after encoded contribution mapping; additivity/residual checks and fail-closed target/scale verification. Not causation or medical rationale. |
| Grouped TreeSHAP | Same module, tree-family SHAP path | Genuine tree SHAP, grouped back to raw fields with additivity checks; not an inference of causal effect. |
| Local tabular LIME | `ai/lime_explainability.py`, `ai/lime_quality.py` | Genuine model-queried local surrogate. Reports target specification/output scale, local fidelity errors, perturbation/config provenance and seed stability separately. Stability is not fidelity. |
| Safe explanation output | `ai/research_facade.py`, `ai/research_registry.py`, tests | Synthetic-only research facade can abstain/refuse when binding, provenance, target, fidelity, stability or numerical checks fail. Does not access private training-row backgrounds for the demo. |

For SHAP, the output is an additive decomposition on the explicitly selected model output scale (raw log-odds/logit or probability as the target contract declares), anchored by expected/base value; computed contributions should sum to the target score within implementation tolerance. The package contains no newly computed or invented attribution values. Existing approved demo outputs may be invoked only in their synthetic fixture context; this audit did not execute them or reveal any training-derived private rows.

For LIME, local fidelity compares the surrogate with actual model calls in a sampled neighborhood. Seed-to-seed coefficient agreement is an additional stability measure, not a substitute for fidelity. Poor fidelity, invalid scale, non-finite values, inconsistent target, or unstable/insufficient evidence returns a failure/abstention status instead of an apparently authoritative narrative. Neither technique says what caused disease or supplies a causal medical finding; correlated inputs, choice of background/neighborhood, model behavior and sampling choices affect explanations.

## 7. Synthetic research experiments

### AI-9.1 paired clinical versus clinical+labs

Source: `ai/ai9_paired_synthetic.py`, `docs/research/ai9_1/README.md`, `docs/research/next_phase/AI9_1_MERGE_AND_WINDOWS_ACCEPTANCE_2026_11_18.md`. Fabricated `n=120` paired cohort, 5-field vs 7-field arms (`chol`, `fbs` added), fold-contained parallel preprocessing and same model family, repeated outer folds and paired bootstrap on already fixed synthetic OOF predictions. Reported synthetic AUROC: 0.632113 vs 0.597680; difference −0.034433; Brier 0.182315 vs 0.187615; difference +0.005300. Labs and missingness were invented; intervals condition on fitted fold predictions and omit full fitting/selection uncertainty. This neither shows labs harm nor benefit real patients.

### AI-10.1 locked-site transport rehearsal

Source: `ai/ai10_synthetic_transport.py`, `docs/research/ai10_1/README.md`, `docs/research/next_phase/AI10_1_MERGE_AND_WINDOWS_ACCEPTANCE_2026_11_18.md`. Synthetic development and fake external-site records exercise frozen artifact metadata, one-shot ledger and insufficient-evidence behavior. Reported synthetic AUROC 0.76923 (uncalibrated and transport-calibrated); Brier 0.18267 and 0.17752, respectively. Inputs, outcomes, shifts and identities are fabricated. It tests evaluator mechanics, not Hungary, real transportability, calibration or identity independence. Digest does not authenticate estimator weights.

Both evidence sets are `VERIFIED_SYNTHETIC_ENGINEERING`, not clinical evidence. The package does not re-run either script.

## 8. External evaluation readiness, security and reproducibility

- External: Hungary remains conditional/locked and blocked by identity independence, target equivalence, field semantics/units/timing, missingness, eligible denominator/precision and independent human permission. AI-10.1 cannot close these gates. Real external assessment `NOT_RUN`.
- Security/integrity: inspected research code uses strict source/route/panel/version binding, fail-closed request validation and refusal pathways; research registry separates synthetic demonstration context. Offline artifact/inference integrity checks include canonical digests/hash binding and signature/authorization requirements where applicable. A hash detects byte mismatch, not trustworthy origin; no protected artifact was read, audited or admitted by this checkpoint. No model-serving approval follows from code review.
- Tests: existing test suites cover training/preprocessing/calibration, routes/facade, synthetic experiments, explanation additivity/fidelity/stability, integrity, source guards and schemas. Source inspection only here—not a test run. Prior RH-05 reports Windows `2909 passed, 3 skipped` at exact SHA `64f34e4cb8580ced461237ffa46ba0a91e8fc1c5`, NTFS 8/8; this historical engineering evidence is not attributed to this worktree or re-executed here.
- Reproduction: accepted reports describe deterministic synthetic runners/seeds and Windows commands in AI-9.1/10.1 acceptance docs. Real historical aggregate reproduction requires protected local reports/authorizations and is outside this checkpoint. No new packages or runtime code.

### Model-card and registry audit

The existing RH-07 inventory (`docs/research/next_phase/RH07_MODEL_CARD_INVENTORY_2026_11_21.md`) identifies five research-registry slots: two active **offline synthetic** routes (Cleveland resting and UCI-412 basic clinical) and three non-executable/blocked entries (Cleveland labs authorization; UCI-412 core labs timing; locked Hungary target). The synthetic registry is not a real clinical model inventory and permits no serving. A fixture-specific synthetic Cleveland card is embedded in `docs/research/ai12_1/linux-uci45-envelope.v1.json#model_card`; an equivalent UCI-412 standalone card was not identified in the RH-07 inventory (a source-bound draft exists, not a reviewer-accepted card). Historical D-047 and M3a are separate internally reported studies, not those synthetic model artifacts. RH07 source-bound cards remain `DRAFT_SOURCE_BOUND_NOT_REVIEWER_ACCEPTED`; key outstanding sections include source rights, chronology, uncertainty/precision, source bias, true external validation, artifact-specific provenance and human review. No protected model bundle or patient-derived artifact is exposed by this package.

## 9. Scientific limitations and blockers (do not promote)

1. Small, historical referred samples (303 each); repeated-CV resampling reuses participants. Population/site uncertainty is not captured by four repeat SDs.
2. Retrospective angiography-referenced current CAD presence is not future-event risk, screening, severity prediction, or patient-specific validated risk.
3. Predictor timing relative to reference angiography is not proven for Cleveland; UCI-412 has 0/16 fields owner-verified pre-reference timing and additional unit/encoding/endpoint concerns.
4. Exact threshold boundary (>50% vs ≥50%) is not harmonized; local UCI-412 missingness claim and official owner page differ in what is independently visible; Cleveland six `?` cells have no documented reason.
5. Sample-size adequacy is not established. Cleveland M2e.1 reports n=382 for the specified outcome-proportion half-width and an additional approximate n=459 MAPE criterion at p=8; the Cleveland status remains `NOT ASSESSED`, not a universal cutoff. UCI-412's corresponding outcome-proportion target is n=315 and is unmet at 303; its R²-dependent criteria were not assessed. Historical metrics are not independent validation, inferential CIs, or clinical performance.
6. No real Hungary external evaluation; no accepted model for patient-facing use; no clinical utility, fairness/subgroup adequacy or prospective workflow study.
7. No general claim of privacy-preserving synthetic data: generated records can leak/duplicate; synthetic validity must be tested against real distribution under separate review.
8. TRIPOD+AI / PROBAST+AI are reporting/appraisal frameworks. Existing crosswalk is partial and does not certify compliance or low risk of bias.

## 10. Source paths and anchor references

- Governing scope: `AGENTS.md`; `docs/DECISIONS.md` (especially D-047, D-048, D-049); `docs/research/next_phase/AI_RESEARCH_PROTOTYPE_COMPLETION_CHARTER_2026_11_19.md`; proposal `docs/term1/TERM1_PARALLEL_AI_RESEARCH_STRENGTHENING_PROPOSAL_20261130.md`.
- Implementation: `ai/README.md`, `ai/training.py`, `ai/preprocessing.py`, `ai/calibration.py`, `ai/panels.py`, `ai/explainability.py`, `ai/lime_explainability.py`, `ai/lime_quality.py`, `ai/inference.py`, `ai/research_registry.py`, `ai/research_routes.py`, `ai/research_facade.py`, `ai/ai9_paired_synthetic.py`, `ai/ai10_synthetic_transport.py`.
- Primary source and limitations: `docs/research/next_phase/RH02_PRIMARY_SOURCE_ADMISSIBILITY_2026_11_19.md`; `RH03_EXTERNAL_SOURCE_TRIANGULATION_2026_11_21.md`; `RH03_REPORTING_CROSSWALK_2026_11_21.md`; `RH07_MODEL_CARD_INVENTORY_2026_11_21.md`; `RH07_SOURCE_BOUND_MODEL_CARDS_DRAFT_2026_11_21.md`.
- Sample-size: `docs/research/gate-pt/05_m2e1_sample_size_research_ADEQUACY_REVIEW_DRAFT.md`; limitations reviewed in `11_two_dataset_scientific_evidence_synthesis_REVIEW_DRAFT.md`.
- Synthetic acceptance: `docs/research/next_phase/AI9_1_MERGE_AND_WINDOWS_ACCEPTANCE_2026_11_18.md`; `AI10_1_MERGE_AND_WINDOWS_ACCEPTANCE_2026_11_18.md`; engineering acceptance: `RH05_INDEPENDENT_ACCEPTANCE_REVIEW_2026_11_20.md`.
- Exact source verification level for citations/references appears in [`AI_RESEARCH_DEFENSE_REPORT.md`](AI_RESEARCH_DEFENSE_REPORT.md#scientific-reference-index); do not upgrade abstract/repository-only evidence to full text.
