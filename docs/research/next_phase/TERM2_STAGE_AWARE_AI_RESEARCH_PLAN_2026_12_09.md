# Term 2 — Stage-aware CAD assessment and incremental feature value research

**Document ID:** CAI-T2-AI-FEATURE-VALUE-v1  
**Date:** 2026-12-09  
**Status:** PROPOSED RESEARCH CONTINUATION — documentation only; not a frozen experimental protocol, authorization, clinical claim or acceptance.  
**Reference main:** `c6a6bdee46a552a2b0d705a723c862ff8a95be4d`.

## 1. Purpose and relationship to the master plan

Preserve the Term 1 five-input Cleveland model as a research baseline, not a final optimal model. Investigate whether additional eligible measurements improve discrimination and calibration sufficiently to justify their acquisition burden. The goal is an evidence-based, stage-aware assessment design, not simply obtaining a higher benchmark accuracy. The project discussion on 2026-12-09 requested that this direction be preserved for Term 2.

This is a companion to the [Master AI Completion Plan](../CARDIOASSIST_AI_MASTER_COMPLETION_PLAN.md), [AI progress tracker](../ai_master_progress.json), and [graduation roadmap](../../GRADUATION_DELIVERY_ROADMAP.md). AI-9 already covers clinical + routine laboratory incremental value; AI-10 already covers independent assessment and source expansion. Reuse their existing engineering, review gates and contracts rather than creating a competing trainer or roadmap. The 11-feature exercise extension below is a new candidate proposal, not an existing approved milestone. Reconcile RH-04/05/03/07/08 and the current canonical tracker before executing any new slice.

## 2. Why five features were chosen

The [D-047 registered experiment](../../../research/experiments/cleveland_d047_exploratory_plan.v0.1.json) prespecified age, sex, cp, trestbps and restecg on the basis of plausible early/resting availability and documented joint source-coded availability (303/303), not outcome-driven feature importance or maximization of accuracy. Resting ECG still requires a recorded test; this is not an at-home or wearable-only assessment. The source target is historical cross-sectional angiography-referenced CAD presence (num 0 versus 1–4), not incident disease, future-event risk or a diagnosis delivered to a patient. The choice does NOT establish that five features are optimal, that all five have independently verified timing for every record, or that more advanced tests are intrinsically inappropriate.

| Cleveland field | Role in proposed research |
| --- | --- |
| age, sex, cp | Demographic and recorded chest-pain information; baseline |
| trestbps, restecg | Resting blood pressure and resting ECG; baseline |
| chol, fbs | Serum cholesterol and source-coded fasting blood sugar category; candidate laboratory extension |
| thalach, exang, oldpeak, slope | Exercise-test peak heart rate, exercise-induced angina, ST depression and ST slope; candidate later-stage extension |
| ca | Major vessels visualized by fluoroscopy; excluded from pre-angiography routes because of target proximity and timing/leakage concerns |
| thal | Specialized test-result category; excluded under D-047; requires separate source/timing adjudication, not automatically target leakage |
| num | Outcome only, never predictor |

The 13 conventional predictive columns exclude num. Five versus thirteen means 61.5% fewer input fields by count, not proven savings, clinical benefit, or superiority. Laboratory and exercise investigations can be useful when legitimately available before the specified decision point. Verify original definitions, units, missing sentinels, coding and measurement timing; do not equate thalach with a smartwatch pulse or fbs with an unrestricted raw glucose measurement.

## 3. Existing evidence (not new experiments)

Sources: [D-047 results review](../gate-pt/04_d047_first_internal_results_REVIEW_DRAFT.md), [two-dataset evidence synthesis](../gate-pt/11_two_dataset_scientific_evidence_synthesis_REVIEW_DRAFT.md).

| Historical internal exploratory Cleveland result | Dummy | L2 logistic regression | Constrained random forest | Inner-selected procedure |
| --- | ---: | ---: | ---: | ---: |
| AUROC | 0.4947 | 0.8292 | 0.8211 | 0.8271 |
| Accuracy at exploratory 0.5 | 54.13% | 77.39% | 74.92% | 77.23% |
| Sensitivity | 0.0000 | 0.7536 | 0.7410 | 0.7536 |
| Specificity | 1.0000 | 0.7912 | 0.7561 | 0.7881 |
| Average precision | 0.4559 | 0.7737 | 0.7544 | 0.7712 |
| Brier score | 0.2483 | 0.1658 | 0.1745 | 0.1671 |

303 records: 139 positive, 164 negative. The primary selected-procedure AUROC was 0.8271 ± 0.0097 (population SD across four dependent repeats, not a confidence interval); LR selected in 19/20 outer folds under the simplicity rule. These are maintainer-reported historical aggregates, not independently rerun here. No claim of statistical superiority over RF or published papers. The historical experiment saved no full-cohort serving artifact; the subsequent separately governed Term 1 F6-08 local educational integration is distinct from this evaluation.

UCI-412 M3a: 303 records (216 positive, 87 negative), 16 prespecified inputs; historical internal LR AUROC 0.9107 ± 0.0071 and accuracy 87.71%. Source semantics and timing remain on AI-8R scientific hold. Do not rank the two cohorts by these numbers, pool them, or treat UCI-411 as independent (303/303 shared-column correspondence). See [source evidence resolution](../gate-pt/15_scientific_evidence_resolution_and_development_route_REVIEW_DRAFT.md).

Term 1 baseline: [independent Term 1 repository](https://github.com/Muhammed-Fathi/CardioAssist-AI-Term1/tree/c8bec405b71f1377f7e356def9036d9dcf7e992b), F6-08 educational local workflow. Owner-reported F6-08-T07 demonstrated four local services, confirmed synthetic OCR extraction, real research model output 0.2390413155330882, SHAP present, LIME certified under its software quality contract, persisted result and accepted doctor-role review. This is functional evidence on a synthetic input, not predictive performance or clinical validation. Preserve F6-08; F6-09 unfinished distribution work is not a prerequisite.

## 4. Candidate experiment matrix

| Study arm | Inputs | Intended research question | Current disposition |
| --- | --- | --- | --- |
| A — Resting baseline | 5: age, sex, cp, trestbps, restecg | What performance is attainable with the existing resting panel? | Historical D-047; preserve; paired rerun requires new scope |
| B — Resting + labs | 7: A + chol, fbs | What incremental value do routine laboratory measurements add? | Existing proposed da_a2_resting_labs_v1, AI-9; engineering evidence does not establish real-data improvement |
| C — Resting + labs + exercise | 11: B + thalach, exang, oldpeak, slope | What further incremental value do eligible exercise-test findings add? | New proposal; requires timing, coding, missingness, sample adequacy and scope review |
| D — Conventional 13-column benchmark | A + all eight remaining conventional predictors | How does the conventional research benchmark behave under a clearly different information setting? | Optional research-only comparator, separate approval; ca/thal remain prohibited in current D-047 and early-stage routes; do not proceed if outcome leakage or timing makes comparison invalid |

A/B/C should answer distinct questions at defined information-availability stages. They are candidate panels, not a mandatory clinical pathway. Arm D must never be used to justify deployment or an early-stage performance claim. No scores for B/C/D have been established by this document.

## 5. Proposed paired evaluation protocol (to freeze before any execution)

1. Verify source identity, permitted use, cohort definitions, label mapping, measurement timing and eligibility for each input. Resolve missingness, codebook ambiguities and any outcome-derived predictors before fitting. No protected records or identifiers in Git or remote AI tools.
2. Prespecify the primary estimand, common eligible comparison cohort, missing-input policies, inclusion/exclusion, splits, model families, hyperparameter budgets and analysis plan. Report denominators and exclusions; if an expanded panel has a different eligible cohort, rerun A on that same cohort for the paired contrast and label full-cohort results separately. Never silently delete cases or use test outcomes to choose features.
3. Reuse repeated nested stratified CV (D-047 historical design: 5 outer folds × 4 repeats, 5 inner folds), with identical outer splits and compatible inner splits for paired arms. All learned preprocessing, imputation, encoding, scaling, model/feature selection, tuning and calibration must be confined to appropriate training partitions. Keep every outer assessment partition untouched. Preserve the registered historical baseline rather than overwrite it.
4. Compare a prevalence baseline, regularized logistic regression and constrained random forest; any additional learner (e.g. boosting) requires prespecified, comparable tuning and a justified complexity/sample-size budget. Use negative controls and leakage checks. Prefer simplicity when results are materially similar, under a prospectively fixed rule.
5. Report AUROC, average precision/AUPRC, accuracy, sensitivity, specificity, Brier score, calibration slope/intercept and reliability plots where estimable. Any F1 or threshold-based metrics require a defined positive class and prespecified threshold policy. The historical 0.5 is exploratory, not a clinical cut-off. If fitting a calibrator, use training-only out-of-fold predictions with a documented separation from evaluation.
6. Primary incremental contrasts: B−A, C−B (and C−A as secondary). Report paired changes in discrimination and calibration, descriptive repeat dispersion, feature availability and acquisition burden. Prespecify appropriate patient-level uncertainty/precision methods and review sample adequacy; repeated predictions on the same 303 people are not independent observations. No naive pooled-repeat CIs or claims of superiority based on small differences.
7. Freeze and record exact source/protocol/artifact identities, dependency versions, seeds, feature orders, aggregate outputs, refusal controls, and evidence level. Reuse existing research tooling and local-only gates. A synthetic test establishes engineering behavior, never real cohort performance.
8. Assess incremental value against prospectively justified criteria with scientific reviewers; no guaranteed accuracy target, no post hoc acceptance thresholds, and no automatic promotion. A negative or inconclusive result is valid.

## 6. External validation and research contribution

AI-10: preserve Hungary as a conditional candidate for one independent site-shift evaluation of a named, locked Cleveland model. Follow [M2f Hungary conditional protocol](../gate-pt/07_m2f_hungary_scientific_decision_and_conditional_protocol.md). Before access or analysis, verify site/target compatibility, five-field availability and timing, independence/overlap, missingness, precision, approvals and the exact locked artifact. Do not select the winning panel, tune, calibrate or adjust thresholds using the reserved site. Do not assume that Hungary supports the seven- or eleven-field panel; eligibility is panel-specific. Switzerland and VA Long Beach remain separately reviewed feasibility candidates, not completed external tests. The UCI-45 vs UCI-412 target boundary wording (>50% vs >=50%) remains unresolved.

Compare selected supervisor-approved papers via [literature register](../../../research/source_materials/literature_review_status.csv): dataset, predictors, target, cohort, evaluation protocol, accuracy/AUROC, calibration, XAI, limitations and deployment evidence. Distinguish reported metrics from reproducible matched-protocol comparisons; do not assert leakage in a paper without evidence, or claim novelty solely because fewer fields are used. The contribution to investigate is incremental feature value and stage-aware explainable integration. The implemented OCR-to-review prototype is an engineering contribution, not proof of superior clinical accuracy.

## 7. Conditional integration with the complete Term 2 system

After separate scientific and engineering acceptance, design a versioned panel registry and eligible model selection based on verified available inputs, provenance, source semantics, measurement timing and model admission. Preserve immutable input snapshots, model/version/calibration identity and result evidence. Confirm OCR-extracted values and units before use; unsupported or missing required inputs must yield an explicit unavailable/refused state or an independently approved eligible panel, never silent defaulting or automatic routing to a higher score. Keep model-specific SHAP and LIME with quality checks, and doctor review. Scores from different panels must not be assumed interchangeable, averaged or interpreted as longitudinal disease progression. No patient-facing clinical risk display or treatment recommendations are authorized.

Reuse FastAPI, existing database and review workflow. React doctor/admin and Flutter patient interfaces, broader OCR, appointments, medication and follow-up are planned extensions. Keep Track B wearable observations separate from Track A CAD predictors; wearable measurements are not substitutes for resting ECG or exercise-test features.

## 8. Term 2 resumption checklist

- [ ] Read AGENTS.md, DECISIONS.md, master plan, tracker and graduation roadmap; fetch current main and reconcile existing accepted evidence before choosing a branch.
- [ ] Review AI-9 existing synthetic panel/comparison implementation and exact blockers; draft a bounded real-data protocol for A/B.
- [ ] Review C feature semantics and timing; approve or reject the proposed exercise panel before implementation. D is optional and separately gated.
- [ ] Obtain named human/scientific scope, data custody, protocol and local authorization requirements; no implicit reuse of historical D-047/D-048.
- [ ] Execute the approved paired comparison locally only, preserve aggregate evidence, independently review results and document limitations.
- [ ] If eligible, separately freeze model and plan AI-10 independent validation, without reserved-site tuning.
- [ ] Review integration contracts and synthetic end-to-end checks; separately authorize any actual model admission, release or new runtime.
- [ ] Update Chapters 2/4 with verified results only. Keep proposed, implemented, tested, research-evaluated and clinically validated statuses distinct.

**Preservation:** No existing protocol, feature dictionary, authorization manifest, model, dataset, runtime, API, tracker status or clinical gate is changed by this note. No new training, data access, distribution, patient use, external-validation claim or supervisor approval. Gate PT P-3 is not opened. The owner must review this proposal and independently authorize later execution. Documentation-only; executable regression not applicable to this addition, and no test-run claim is made.


## 9. Integrated continuation and existing scientific decisions

Use the [integrated Term 2 AI research continuation index](TERM2_AI_RESEARCH_CONTINUATION_INDEX_2026_12_09.md) as the resumption entry point. RD-06 and RD-07 retain NO-GO for AI-9.2 and AI-10.2 in the existing release; future real studies need new reviewed decisions, and are not prerequisites for that release. RD-05 records AngioCAD P25 RED; the source remains metadata-only and not admitted. Do not reinterpret earlier source roles as permission. Preserve RH-04 through RH-08 acceptance order and reconcile actual live evidence before starting any new scope.
