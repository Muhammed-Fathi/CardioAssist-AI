# IBEE scientific correctness and limitations

## Frozen scientific boundary

IBEE recognizes only the accepted Cleveland D-047 educational panel:

```text
panel_id       = da_a2_resting_v1
panel_version  = 1.0.0
ordered inputs = age, sex, cp, trestbps, restecg
panel sha      = c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
model          = cai_real_da-a2_da_a2_resting_v1, version 0.2.0
family         = l2_logistic_regression
protocol       = CAI-D047-CLEVELAND-EXPLORATORY-V1
profile        = CLEVELAND_D047_FROZEN_V1
serving        = RESEARCH_ONLY
clinical use   = false
```

The executable codebook is not inferred from prose in the explanation engine:
`age` is finite and positive in years; `sex` accepts only `0, 1`; `cp` accepts
only nominal codes `1, 2, 3, 4`; `trestbps` is positive in `mmHg`; and `restecg`
accepts only nominal codes `0, 1, 2`. Optional `trestbps` and `restecg` missing
values carry an explicit reason. There is no imputation or category remapping.
The knowledge base deliberately uses source-code labels for `cp` and `restecg`
rather than inventing an interpretation or reading an ECG image.

## Score semantics

The doctor projection contains the existing `calibrated_research_score` on a
zero-to-one scale and describes it as an educational research-model output. It
never creates red/amber/green bands, low/medium/high clinical classes, a
threshold, or a personal risk percentage. It explicitly says that the score
is not:

- a personal probability of having coronary artery disease;
- a future heart-attack or cardiovascular-event prediction;
- a diagnosis, treatment recommendation, or clinical decision.

The raw model score is retained only in the proposed doctor scientific section,
not in the patient projection. The score is not recalculated by IBEE.

## SHAP semantics

The engine accepts the existing grouped SHAP contract only when it is:

- `linear_shap_interventional` for `l2_logistic_regression`;
- faithful and non-placeholder;
- additive on `calibrated_log_odds`, never calibrated probability;
- linked to the calibrated score with the existing sigmoid identity;
- exactly keyed by the five panel fields and passing the existing additivity
  tolerance.

For each feature the engine uses the actual signed SHAP value. A positive sign
means movement toward higher calibrated log-odds relative to the model's
reference background; a negative sign means movement toward lower calibrated
log-odds. This is a model-relative direction, not medical direction, causation,
or a personal risk statement.

The visualization-ready relative magnitude is explicitly:

```text
abs(shap_value) / sum(abs(shap_value) for all five panel features)
```

Zero total produces all-zero shares and no contributor rank. Non-zero ties are
ordered stably by the authoritative panel order and share a `tie_group`; tiny
non-zero values retain their true sign and are called out as very small rather
than rounded to zero. Feature rank is among non-zero contributions only.

## LIME

IBEE does not generate LIME. It consumes the already-admitted scientific state:

- `CERTIFIED`: the actual admitted local weights are displayed on the declared
  `calibrated_log_odds` scale with quality evidence and local-surrogate
  semantics. They are not called diagnostic accuracy, SHAP, causal effects, or
  clinical evidence.
- `WITHHELD_QUALITY_NOT_MET`: weights are absent from the output. IBEE emits a
  bilingual explanation of the withholding and never substitutes SHAP values
  under a LIME label.

## Missingness and provenance

A missing optional field remains missing with its recorded reason. If no
scientific result exists, doctor output is status-only for that assessment and
contains no score or attribution. Manual input and OCR-confirmed input remain
distinct. OCR confirmation is never described as clinician verification.

## Review state

`NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, and `REASSESSMENT_REQUESTED` are rendered
as explicit review messages. `PENDING_REVIEW` is never treated as accepted.
The message for an accepted result still says that acceptance in this workflow
does not make it a clinical diagnosis or authorization.

## Medical content boundary

General medical descriptions are stored in the versioned knowledge base and
are not generated from a patient's values or SHAP signs. They include source
URLs, access date `2026-12-02`, and `PENDING_CLINICAL_CONTENT_REVIEW`. No single
feature is interpreted as a diagnosis; no symptoms are inferred; and no ECG
image is interpreted. Appropriate clinical-content review remains pending
before any real-world clinical use.

## What IBEE does not prove

IBEE does not prove that a caller has authorization, that a result was served
from an active database grant, that the snapshot digest was recomputed by the
upstream persistence layer, or that the model is clinically validated. The
input adapter must obtain the normalized fields only after those checks. IBEE
checks the available IDs, contract literals, result shapes, scientific
identities, and score/SHAP relationships; it does not replace the D3 execution
receipt, backend activation gate, doctor assignment check, or review CAS.
