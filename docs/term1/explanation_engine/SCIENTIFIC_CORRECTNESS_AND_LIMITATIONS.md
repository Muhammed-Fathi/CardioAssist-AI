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
The knowledge base uses only the registered source lineage/codebook meanings;
where timing or clinical context is unresolved it says so instead of guessing.
General cardiovascular education is stored separately from model-conditioned
attribution and is marked `PENDING_CLINICAL_CONTENT_REVIEW`.

### Authoritative five-field glossary boundary

| Field | Source-established meaning used by IBEE | Deliberately unresolved or prohibited |
| --- | --- | --- |
| `age` | Source `age` field, positive finite years; conventionally integer-like, with no rounding or conversion. | Exact recording moment (admission versus catheterization) is unresolved; no age band or clinical interpretation. |
| `sex` | Source-specific nominal code: `0 = female`, `1 = male`. | This is the source's recorded sex variable, not gender identity and not a cross-dataset mapping. |
| `cp` | Source nominal codebook: `1 = typical angina`, `2 = atypical angina`, `3 = non-anginal pain`, `4 = asymptomatic`. | Not ordinal, not a symptom assessment or diagnosis; UCI-412 binary chest-pain flags are not converted. |
| `trestbps` | Source resting blood-pressure value on admission in `mmHg`. | The source does not authorize a systolic/diastolic reconstruction, threshold, treatment target, or future-workflow timing claim. |
| `restecg` | Source nominal codebook: `0 = normal`, `1 = ST-T wave abnormality (T-wave inversion and/or ST elevation or depression > 0.05 mV)`, `2 = probable or definite left ventricular hypertrophy by Estes' criteria`. | No ECG image is read; the code is not a diagnosis. Separate UCI-412 ECG binary fields are not converted. |

The source mapping itself remains a proposed synthetic-only research mapping;
these labels describe its registered lineage and do not select a final dataset
or authorize model use.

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

## Evidence classification and provenance

IBEE keeps three materially different cases apart:

1. **`FABRICATED_FIXTURE`** — the committed presentation fixture. Its scientific
   values are test material, and its result uses the separate fixed identity
   `cardioassist_ibee_fabricated_presentation_fixture` / `test-v1`; it cannot
   pass the production D-047 identity validator.
2. **`GENUINE_EDUCATIONAL_INFERENCE`** — a future result from the owner's exact
   D-047 original-model identity with synthetic inputs, classified only after
   the existing trusted D3 execution-receipt verifier and persisted-result
   boundary issue a typed descriptor. The renderer does not create or verify
   that process receipt itself.
3. **`UNVERIFIED_UPSTREAM_PROVENANCE`** — the default when no typed descriptor
   exists. A production-looking scientific result is withheld rather than
   called genuine or fabricated. `REAL_CLINICAL_UNSUPPORTED` is not an
   accepted rendering class: real clinical use remains unsupported and
   unauthorized.

Plain booleans, strings, arbitrary labels, or caller authorization flags cannot
create any of these classes. The production renderer rejects the fabricated
identity and withholds an unverified scientific block; the isolated testing
renderer accepts only the fixed fabricated singleton and test identity. No
runtime identity-bypass flag exists.

## Missingness and input provenance

A missing optional field remains missing with its recorded reason. If no
scientific result exists, doctor output is status-only for that assessment and
contains no score or attribution. Manual input and OCR-confirmed input remain
distinct. OCR confirmation is never described as clinician verification.

## Review state

`NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, and `REASSESSMENT_REQUESTED` are rendered
as explicit review messages. `PENDING_REVIEW` is never treated as accepted.
The message for an accepted result still says that acceptance in this workflow
does not make it a clinical diagnosis or authorization.

## Proposed Patient B — prepared, not activated

`schema/patient_b_proposed.schema.json` is a separate design contract. It is
not an extension of the current patient renderer and no route, authorization
grant, or UI path consumes it. The two examples under
`fixtures/proposed_patient_b/` are marked
`SYNTHETIC_DESIGN_TEST_ARTIFACT` and use `FABRICATED_FIXTURE` provenance.

The proposed contract contains, in both `en` and `ar-EG`:

- the existing calibrated research score as a bounded zero-to-one value with
  accessible text that says it is not a personal probability, diagnosis,
  threshold, or future-event prediction;
- an overall explanation and exactly five ordered feature cards;
- submitted values and units, or the verified source category description;
- general cardiovascular relevance in a separate object explicitly marked as
  not model attribution;
- the actual signed model-relative contribution direction, calibrated-log-odds
  scale, attribution-mass relative magnitude, and non-zero rank;
- limitations, status-only LIME availability, safe provenance, and the
  doctor-review state; and
- a semantic-parity block that keeps feature order, numbers, signs, and
  direction vocabulary invariant between English and Egyptian Arabic.

The proposed patient contract intentionally has no raw model score, raw or
calibrated log-odds, private artifact metadata, model/bundle identity, result
or snapshot identifiers, diagnostic threshold, personal risk band, or personal
risk percentage. SHAP is never rendered as a percentage: its signed quantity
is explicitly calibrated log-odds and its relative magnitude is a share of
absolute attribution mass. LIME weights are not exposed to the proposed
patient surface; only the certified/withheld status is prepared.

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

For the patient role, the package intentionally does not validate or inspect
the doctor scientific payload at all. It returns lifecycle/review status with
an empty compatibility binding and no identifiers. The shared envelope shape
therefore remains consumable by Arena 3 while the patient scientific boundary
stays closed.
