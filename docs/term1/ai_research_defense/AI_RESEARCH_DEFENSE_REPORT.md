# AI research defense report — evidence-bounded Term 1 package

**Purpose.** Present the existing AI research contribution clearly for graduation discussion without restarting research or overstating evidence. This is an offline evidence synthesis of repository implementation and prior committed reports. No model training, real-data evaluation, protected artifact access, or clinical inference occurred for this report.

## 1. Thesis in one minute

CardioAssist-AI's academic contribution is not “a high heart-disease accuracy.” It is a source-specific, versioned and guarded research pipeline that (a) keeps two unlike historical angiography-referred cohorts separate, (b) performs repeated nested model selection with fold-contained preprocessing and calibration, (c) provides genuine SHAP/LIME implementations with checks and abstention, and (d) tests workflows on explicit synthetic fixtures without calling those tests medical evidence. The historical results are feasibility signals only. They do not establish clinical validity, future event risk, external transportability, or safe patient use.

## 2. Evidence classes and status

The machine-readable claim matrix is the authoritative claim-to-source index for this package. Briefly:

- **Historical real/internal exploratory:** D-047 Cleveland and M3a UCI-412 historical aggregate results documented in existing reports.
- **Source-verified implementation:** methods, contracts, preprocessing, calibrators, explainability, security and routes found in the committed code and tests. Code inspection is not an independent rerun of protected experiment outputs.
- **Verified synthetic engineering:** AI-9.1 paired and AI-10.1 transport rehearsals and tests, using fabricated records only.
- **Maintainer-reported:** historical numeric aggregates transcribed from the repository's report labels; not rechecked against private reports here.
- **Proposed / blocked / not run:** future experiments and missing external evaluation are explicitly labeled.

## 3. Datasets, panels and outcomes

### Cleveland / UCI-45

D-047 reports a cohort of 303 historical records (139 positive, 164 negative). The five-field panel is `age`, `sex`, `cp`, `trestbps`, `restecg`; these are source-specific historical variables, not an automatically validated present-day intake form. Reference-coded LR expands these five named fields into eight slope coefficients (age 1, sex 1, chest-pain category 3, resting BP 1, resting ECG 2). The source outcome is current angiography-referenced CAD status: `num=0` versus `num=1..4`; it is not incident disease or a future event. Source wording is `<50%` versus `>50%`; exact 50% case handling is unresolved.

The D-047 review reports six `?` cells in the processed file and does not establish why they are missing. Its five registered features are documented as jointly available in the source, but that does not prove each was acquired before angiography. The historical recruitment/referral setting and source era limit representativeness.

### UCI-412 / Z-Alizadeh Sani

Separate report: 303 historical participants (216 CAD, 87 Normal) with a source-specific 16-field basic clinical panel. The source-defined label says ≥50% stenosis. UCI metadata says “No” missing values; it does not substitute for inspection of a local workbook or explain missingness in the other cohort. The source table and delivered workbook feature counts have a recorded mismatch. Field units/semantics and acquisition chronology remain unresolved; repository source review states 0/16 fields are owner-verified as pre-angiography. This benchmark must not be presented as if all features were known at a clinical pretest moment.

**Acquisition semantics:** the Cleveland contract defines `age` in years; `sex` 0=female / 1=male; `cp` as four nominal categories (typical, atypical, non-anginal, asymptomatic); `trestbps` as resting admission BP in mmHg; and `restecg` as nominal 0–2 ECG categories. These source definitions do not prove individual measurement chronology. The UCI-412 16 fields span demographics, risk/history, symptom flags and vital signs; its `BP` systolic/diastolic meaning, `PR` unit/notation, six numeric-binary code directions, symptom-flag relationships and per-record acquisition times remain unresolved or secondary-source only. No one-to-one translation exists between UCI-412's chest-pain flags and Cleveland's four-level `cp`.

### Separate sources are not interchangeable

The two cohorts differ in participants/referral process, target wording, panels, measurement definitions and evidence limitations. No direct cross-dataset AUROC ranking, pooling, meta-analysis, subtraction or `n=606` is justified. UCI-411 is an extension with the same 303 UCI-412 participants and angiography-related added artery fields, not an independent validation sample.

## 4. Within-source comparison (reported aggregates, not rerun)

All `±` figures below are the primary reports' **population SD across four dependent repeated-CV runs** on the same 303 people, not confidence intervals, standard errors, or between-site uncertainty. Threshold metrics use a fixed exploratory 0.50 operating point, not a clinical threshold. AUPRC must be read against each cohort's own prevalence. These tables are kept separate on purpose.

### D-047 Cleveland — historical internal exploratory

| Metric (mean ± repeat SD) | Prevalence baseline | L2 Logistic Regression | Constrained Random Forest | Inner-selected procedure |
|---|---:|---:|---:|---:|
| AUROC | 0.4947 ± 0.0000 | 0.8292 ± 0.0062 | 0.8211 ± 0.0085 | **0.8271 ± 0.0097** |
| Average precision / AUPRC | 0.4559 ± 0.0000 | 0.7737 ± 0.0151 | 0.7544 ± 0.0151 | 0.7712 ± 0.0193 |
| Accuracy @ 0.50 | 0.5413 ± 0.0000 | 0.7739 ± 0.0050 | 0.7492 ± 0.0096 | 0.7723 ± 0.0077 |
| Sensitivity @ 0.50 | 0.0000 ± 0.0000 | 0.7536 ± 0.0060 | 0.7410 ± 0.0088 | 0.7536 ± 0.0060 |
| Specificity @ 0.50 | 1.0000 ± 0.0000 | 0.7912 ± 0.0066 | 0.7561 ± 0.0149 | 0.7881 ± 0.0117 |
| Brier score | 0.2483 ± 0.0000 | 0.1658 ± 0.0026 | 0.1745 ± 0.0038 | 0.1671 ± 0.0049 |

### M3a UCI-412 — separate historical internal exploratory study

**Governance hold to disclose:** current `AGENTS.md` and `docs/DECISIONS.md` describe D-048/M3a as proposed/not authorized, while the later synthesis records maintainer-supplied aggregates from a reported historical run. This report preserves those values as historical evidence but does not resolve the discrepancy or imply that this documentation establishes authorization. Owner review is required before characterizing the execution's governance status.

| Metric (mean ± repeat SD) | Prevalence baseline | L2 Logistic Regression | Constrained Random Forest | Inner-selected procedure |
|---|---:|---:|---:|---:|
| AUROC | 0.4913 ± 0.0000 | **0.9107 ± 0.0071** | 0.8978 ± 0.0026 | **0.9107 ± 0.0071** |
| Average precision / AUPRC | 0.7089 ± 0.0000 | 0.9504 ± 0.0077 | 0.9471 ± 0.0032 | 0.9504 ± 0.0077 |
| Accuracy @ 0.50 | 0.7129 ± 0.0000 | 0.8771 ± 0.0027 | 0.8350 ± 0.0062 | 0.8771 ± 0.0027 |
| Sensitivity @ 0.50 | 1.0000 ± 0.0000 | 0.9225 ± 0.0038 | 0.9155 ± 0.0060 | 0.9225 ± 0.0038 |
| Specificity @ 0.50 | 0.0000 ± 0.0000 | 0.7644 ± 0.0129 | 0.6351 ± 0.0339 | 0.7644 ± 0.0129 |
| Brier score | 0.2047 ± 0.0000 | 0.0995 ± 0.0043 | 0.1156 ± 0.0023 | 0.0995 ± 0.0043 |

**Do not compare the two sections head-to-head.** The high-level observation that LR was frequently selected is about the preregistered within-source rule: LR was selected 19/20 Cleveland and 20/20 UCI-412 outer folds because the rule prefers it when within 0.01 of the best inner AUROC. This supports a simple, evidence-backed baseline choice for those procedures; it does not prove universal superiority or justify an across-source winner.

No ROC, PR, or calibration curve is shown: underlying admissible per-record prediction points are unavailable. A curve cannot be reconstructed from AUC or aggregate metrics without fabricating intermediate values.

## 5. Evaluation architecture (conceptual, not a result plot)

### Fold-contained preprocessing

```text
Outer training records ──> inner folds ──> fit imputation / encoding / scaling
                                   └──────> fit candidate models and select parameters
Outer held-out fold  <────────────────────── transform only with training-fitted state
                     └────────────────────── score once; never tune on these outcomes
```

All learned transformations are fitted only on the relevant training partition. Source-specific feature allowlists exclude the label and angiography-derived predictors. The outer fold estimates performance of the complete selection procedure rather than the best result selected on those same held-out rows.

### Repeated nested CV + model selection

```text
Source-specific cohort (n=303; same people in every repeat)
  └─ Repeat 1..4: stratified outer 5-fold partition
       └─ each outer-training set: stratified inner 5-fold CV
            ├─ fit preprocessing inside each inner training fold
            ├─ tune bounded L2 LR and constrained RF; include prior dummy reference
            ├─ select on inner AUROC; LR wins if within 0.01 of best
            └─ refit selected procedure on outer training → score outer test once
  └─ aggregate: four dependent repeat-level descriptive means / SDs
```

Four repeats do **not** create 1,212 independent observations. Reported dispersion describes repeat/partition sensitivity only.

### Cross-fitted calibration (separate from primary uncalibrated estimate)

```text
Outer-training fold
  ├─ inner out-of-fold predictions ──> fit logistic calibration map
  └─ selected model fitted on outer training
Outer test fold ──> raw score ──> frozen fold calibrator ──> calibrated score/diagnostics
```

Outer test labels do not fit the calibrator. Calibration is evaluated descriptively; instability/finite-sample limitations remain. Primary nested-CV uncalibrated estimates, calibrated scores, full-development refit and explanation workflows are distinct outputs.

### Negative controls and source-specific external protocol

```text
Registered label-shuffle controls ──> smoke check for suspicious signal (not a p-value)
Cleveland only ──> candidate frozen artifact ──> eligibility/independence/source review
                                      └─ if separately approved: one untouched external test
                                         no tuning, threshold choice or recalibration on test data
```

Hungary is not evaluated here. AI-10.1 uses fabricated “development” and “site” records solely to rehearse the engineering guard and one-shot ledger. An actual external evaluation requires a separate GO and source/identity/timing/target/precision review.

## 6. Calibration, explanation and scientific interpretation

**Calibration.** Brier and calibration-in-the-large/slope/ECE are implemented in `ai/calibration.py`; calibration fits from inner OOF predictions are confined to outer training. The reported aggregate Brier values above are historical aggregates; slope/cross-fit status details and instability caveats reside in the primary reports. No calibration curve can be recreated without valid evaluation points. A good discrimination score is not the same as accurate absolute probability.

**SHAP.** `ai/explainability.py` computes grouped SHAP for linear and tree models. It maps encoded columns back to raw panel fields, declares the explanation target and score scale, and checks additive reconstruction: base value plus grouped contributions should equal that target model output to specified numerical tolerance. This is an explanation of the fitted model, not a causal account of disease. No attribution values are invented or copied from private backgrounds here.

**LIME.** `ai/lime_explainability.py` queries the actual model for perturbed neighborhood samples and fits a local tabular surrogate. `ai/lime_quality.py` separates local fidelity (surrogate vs model outputs) from coefficient stability across registered seeds. A stable explanation can still be unfaithful; both must be reported separately. Invalid output-scale alignment, nonfinite values, inadequate neighborhood/fidelity or failed stability cause failure/abstention rather than a reassuring narrative.

**Existing sanitized synthetic explanation example (not real patient data).** The committed [`docs/research/ai12_1/linux-example.v1.json`](../../research/ai12_1/linux-example.v1.json), reference `demo00`, reports a deliberately fabricated DA-A2-style fixture. Its LIME target is calibrated log-odds and local coefficients are age +0.281397, sex −0.113142, cp +0.000007, trestbps +0.130910, restecg −0.041155. These are weighted local-surrogate coefficients conditional on that synthetic perturbation/reference setup; they are not additive probability changes, SHAP values, population effects or clinical advice. The existing report gives LIME `ACCEPTABLE_LOCAL_APPROXIMATION`, holdout weighted R² 0.9958 and a three-seed stability check. Its SHAP summary records a synthetic-only, non-patient background of 24 rows, calibrated-log-odds target, additivity pass and maximum absolute discrepancy 2.22×10⁻¹⁶; no contribution-level SHAP values are exposed in that sanitized response. This package reuses only the committed, explicitly synthetic example and does not read private background values or execute the demo again.

**Neither is causal or clinical.** Correlated features, fitted-model limitations, background/neighborhood choice, sampling and coding affect attributions. Explanations describe model behavior under a chosen mathematical setup, not a patient's cause, treatment need, or verified medical finding.

## 7. Existing synthetic engineering evidence

| Study | Existing reported output | What it tests | What it does not show |
|---|---|---|---|
| AI-9.1 paired Clinical vs Clinical+Labs | Fabricated `n=120`; 5- vs 7-field arms; AUROC 0.6321 vs 0.5977, paired delta −0.0344; Brier 0.1823 vs 0.1876. | Fold-local pipeline, paired comparison and report machinery. Invented lab values/missingness; fixed-prediction bootstrap. | Real lab incremental benefit, harm, clinical performance, sample adequacy or uncertainty over training/selection. Negative synthetic delta is not a finding about medicine. |
| AI-10.1 synthetic transport rehearsal | Fabricated synthetic site-shift case; AUROC 0.7692 before/after transport calibration; Brier 0.1827 / 0.1775. | Frozen contract, one-shot ledger, status handling and transport-evaluator wiring. | Real Hungary performance, site independence, target compatibility, clinical calibration or transportability. Digest is not an authenticated model-weight signature. |

### Proposed real-vs-synthetic augmentation experiment — not executed or authorized

If separately approved, compare: (1) real-only training baseline; (2) real plus synthetic augmentation; and (3) synthetic-only training evaluated on a held-out real set. First split real people. Inside each training partition (including nested inner folds), fit preprocessing and synthetic generator / resampling; never let held-out real outcomes or features inform generated data. Preserve source-specific schema, outcome and measurement time. Assess distribution and dependency fidelity, invalid feature combinations, duplicate/near-copy privacy risk, subgroup behavior, AUROC/AUPRC, Brier/calibration, uncertainty and clinically meaningful descriptive operating points. Do not count generated records as independent patients. Synthetic-only utility on real holdout cannot confer data privacy or clinical validity. This is a proposal only; training/generation remains NOT RUN.

## 8. Sample size and model complexity: defense answers

**Why only 303 Cleveland records?** That is the historic Cleveland source cohort count available in the already-authorized internal experiment, not a target sample size chosen for clinical adequacy. There is no claim that 303 is sufficient. Repeat CV cannot manufacture new independent participants.

**Why five input variables?** A source-specific, constrained resting panel reduces complexity and excludes likely post-reference or angiography-derived leakage fields. It is a research design choice based on source/workflow plausibility and data availability, not proof those fields were all recorded before angiography or selected because they maximize a score. Five names expand to eight reference-coded LR slopes.

**Why logistic regression, not deep learning?** On small tabular cohorts, a bounded, regularized LR is transparent and lower complexity; a constrained RF supplied a comparator. The registered rule favors LR when within 0.01 AUROC of the best inner candidate. It was chosen in 19/20 and 20/20 outer folds, respectively. No neural-network comparison is reported, and a deep model is not automatically better with n=303.

**What does 16-feature UCI-412 add?** A second *separate* source-specific benchmark demonstrates that the same disciplined pipeline can support a wider registered panel and a different source. It is not an independent replication or validation of Cleveland; it has different cohort, endpoint, sample balance and serious unresolved pretest timing/semantics.

**Can synthetic data increase effective independent n?** No. Synthetic rows do not add independent people or information about unobserved population variation. They may support software tests or potentially improve a model under a carefully designed experiment, but they can also duplicate, leak, distort dependencies or reproduce generator bias.

**Why not merge every heart dataset?** Cohort overlap (UCI-411), target boundaries, field definitions, units, acquisition chronology, missingness and referral populations differ; overlap and source independence are not established across many candidates. Blind pooling can cause leakage and misleading performance. A source must pass eligibility/harmonization and governance review first.

**What does the Riley review say?** For Cleveland's observed proportion 139/303 and a chosen 95% half-width of 0.05, the binomial outcome-proportion criterion gives n=382. An additional approximate MAPE criterion gives n=459 at p=8; it is not one of the standard three `pmsampsize` criteria and has its own limitations. These are conditional on chosen targets, the observed cohort proportion and a model parameterization; neither is a universal adequate sample size. Other criteria depend on an externally anticipated R². The Cleveland review retains `NOT ASSESSED`; UCI-412 has n=315 for its own observed proportion/tolerance and falls short at 303, while R²-dependent criteria were not assessed. Model-development sample size and external-validation precision are different questions.

**How should a larger study be designed?** Define intended population, clinical moment and endpoint with clinicians; confirm field meanings/units/timing and data rights; prespecify candidate predictors/parameters, anticipated outcome frequency and plausible performance from independent sources; calculate sample size against calibration/shrinkage/precision criteria with sensitivity analyses; enroll diverse representative participants across sites/time; reserve truly independent external evaluation; pre-register model, analysis and uncertainty; report missingness, fairness and calibration. No one universal n is adequate for every model/claim.

## 9. System integration: research is not serving authorization

The broader prototype architecture is conceptually:

```text
React web client ─┐
                  ├── versioned HTTP contracts ──> FastAPI backend
Flutter client ───┘                              ├─ authorization/provenance gate
                                                 ├─ isolated OCR worker
                                                 └─ isolated AI worker (one eligible real-trained
                                                    model intended only if admitted under separate gates)
                                                      └─ versioned source/panel/model contract
```

Clients do not directly access model artifacts; the backend is responsible for authorization, provenance and contract boundaries. OCR and AI are isolated workers. Broader research routes and synthetic experiments do not automatically become serving models. A single eligible real-trained model is the prototype intent, not a present claim that admission has happened. A doctor review is a separate recorded action and must not rewrite or overwrite the historical model result. No backend/frontend/API/database work was done in this branch.

## 10. Limitations and decisions still open

- No external evaluation, independent cohort validation, patient-facing intended use, clinical utility, prospective workflow study, fairness evaluation, treatment/diagnosis claim or clinical calibration.
- Historical `±` repeat SD is not an inferential CI. No held-out point-level vectors for curves are available.
- Cleveland measurement chronology and reasons for six missing markers are unknown. UCI-412 0/16 owner-verified timing and measurement semantics remain a hold.
- Sample-size adequacy is unestablished; M2e's 382 is conditional, not universal.
- Full-source/run provenance is not independently recreated here; historical values remain reported values.
- Existing TRIPOD+AI crosswalk is partial, and PROBAST+AI has no completed item-level risk judgment. Neither framework validates a model.
- Real Hungary, real/synthetic augmentation, and new model families were not run.

## 11. Scientific reference index

This index deliberately keeps evidence-access status distinct from reference existence. The primary source-admissibility review is `docs/research/next_phase/RH02_PRIMARY_SOURCE_ADMISSIBILITY_2026_11_19.md`; external online full-text retrieval was not performed during this checkpoint. “Repository full text” means cited report states its author reviewed full text; this package did not independently fetch or re-review that article.

| Reference | Use here | Verification class in existing project evidence |
|---|---|---|
| UCI Machine Learning Repository. Heart Disease, dataset 45. DOI 10.24432/C52P4X. https://archive.ics.uci.edu/dataset/45/heart+disease | Cleveland provenance, site/file descriptions, feature and label wording. | **Primary owner page metadata reviewed** and source-text claims transcribed in RH02; not raw rows. |
| Alizadehsani et al. Z-Alizadeh Sani, UCI dataset 412. DOI 10.24432/C5Q31T. https://archive.ics.uci.edu/dataset/412/z+alizadeh+sani | UCI-412 source count, target wording and owner metadata. | **Primary owner page metadata reviewed**; not field-timing codebook or local raw workbook. |
| UCI dataset 411, extension of Z-Alizadeh Sani. DOI 10.24432/C5461K. https://archive.ics.uci.edu/dataset/411/extention+of+z+alizadeh+sani+dataset | Demonstrates extension and added angiography-related fields; supports non-independence caution alongside local same-participant audit. | **Primary owner page metadata reviewed**; same-participant evidence also repository-reported local audit. |
| Christodoulou E, et al. A systematic review shows no performance benefit of machine learning over logistic regression for clinical prediction models. *J Clin Epidemiol.* 2019;110:12–22. DOI 10.1016/j.jclinepi.2019.02.004; PMID 30763612. | Context against assuming ML wins by default; does not prove LR always wins or establish these study metrics. | Cited in proposal/manuscript; **abstract-level/project-cited**, not independently full-text verified in this checkpoint. |
| Riley RD, et al. Calculating the sample size required for developing a clinical prediction model. *BMJ.* 2020;368:m441. DOI 10.1136/bmj.m441. | Conditional sample-size criteria, with anticipated performance inputs and outcome-proportion precision. | **Full text reviewed in the existing M2e.1 report** (§0.6); worked examples and caveats documented. Not a universal cutoff. |
| Riley RD, et al. Minimum sample size for external validation of a clinical prediction model with a binary outcome. *Stat Med.* 2021;40:4230–4251. DOI 10.1002/sim.9025; related BMJ evaluation/validation parts 2/3, 2024. | Future external-validation precision is a separate sample-size question. | **Abstract/landing-page only** for Stat Med 2021 per M2e.1; repository review cites BMJ parts 2/3. No specific external study is sized here. |
| ESC. 2024 ESC Guidelines for the management of chronic coronary syndromes. *Eur Heart J.* 2024;45:3415–3537. DOI 10.1093/eurheartj/ehae177. | Contemporary clinical context only; not validation of this model or permission to use guideline algorithms. | **Repository-reported citation/official-page synopsis**; this checkpoint did not review full guideline text. Not an empirical model evidence source. |
| Collins GS, et al. TRIPOD+AI statement. *BMJ.* 2024;385:e078378. DOI 10.1136/bmj-2023-078378. | Reporting transparency checklist. | **Primary publication metadata and repository crosswalk verified**; full-text verification not claimed here; local crosswalk is partial, not compliance certification. |
| Moons KGM, et al. PROBAST+AI. *BMJ.* 2025;388:e082505. DOI 10.1136/bmj-2024-082505. | Risk of bias/applicability appraisal framework. | **Primary publication metadata and repository crosswalk verified**; full-text verification not claimed here; full question-level project judgment not completed. |
| Synthetic-data evidence and limits: AI-9.1 / AI-10.1 accepted synthetic reports; `docs/research/next_phase/AI9_AI12_EXECUTION_SLICES.md`; `docs/research/next_phase/RH01_CLAIM_EVIDENCE_INDEX_2026_11_19.json`. | These primary project records establish only that fabricated data tested paired-pipeline and locked-site software behavior, and explicitly do not establish clinical utility, external performance, independent sample size, or privacy. | **Repository-reported engineering evidence**, not an external synthetic-data methods paper. The original Arena checkpoint had no independently checked external synthetic-data methods reference. See the later reviewer supplement below for a separately verified methodological source. No privacy guarantee is established. |

**Independent reviewer supplement (2026-11-30; after Arena R0/R1):** the publisher and PubMed records confirm the exact title of the BMJ sample-size article above (https://www.bmj.com/content/368/bmj.m441; PMID 32188600). The distinct methods paper is Riley et al., *Minimum sample size for developing a multivariable prediction model: PART II — binary and time-to-event outcomes*, *Statistics in Medicine*, DOI 10.1002/sim.7992 (PMID 30357870). The reviewer also checked the title, abstract and publisher evaluation-framework description of Hernandez M et al., *Comprehensive evaluation framework for synthetic tabular data in health: fidelity, utility and privacy analysis of generative models with and without privacy guarantees*, *Frontiers in Digital Health* (2025), DOI 10.3389/fdgth.2025.1576290 (https://pubmed.ncbi.nlm.nih.gov/40343213/). It supports separately measuring fidelity, downstream utility and privacy risk; it does not establish that our proposed augmentation will improve CAD prediction or preserve privacy. This is a limited reference verification, not a full-text systematic review, new experiment, or a change to the original Arena verification record.

References support methodological context, not an upgrade of the project's evidence status. Additional exact source URLs and source-verification distinctions remain in the existing RH02/RH03 source records. For the 25-paper supervisor literature classification, source authority and status remain in `research/source_materials/literature_review_status.csv`; this package does not reclassify the corpus.

## 12. Reproduction and navigation

- Existing methods and source links: [R0 evidence inventory](AI_RESEARCH_EVIDENCE_INVENTORY.md).
- Oral-defense short answers: [Q&A](AI_GRADUATION_DISCUSSION_QA.md).
- New experiment proposals: [next experiments](AI_RESEARCH_NEXT_EXPERIMENTS_PROPOSAL.md).
- Exact static verification and limits: [verification report](AI_RESEARCH_VERIFICATION_REPORT.md).
- Primary existing evidence: D-047 doc 04, M2e.1 doc 05, UCI-412 synthesis doc 11, AI-9.1/10.1 merge/acceptance notes, manuscript AI-12.2, RH02/RH03 source reviews and RH07 model-card inventory.
