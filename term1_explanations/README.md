# IBEE — Intelligent Bilingual Explanation Engine

IBEE is a standalone, deterministic, rule-based Natural Language Generation
candidate for the Term 1 educational prototype. It transforms a bounded
validated presentation input into either:

- a proposed **doctor** presentation with the existing scientific scale,
  feature-conditioned SHAP explanations, permitted LIME handling, provenance,
  review state, and limitations; or
- an explicit **patient status-only** presentation. Patient-display B is not
authorized in this checkpoint, so the patient projection never contains a
score, raw model value, SHAP value, LIME weight, model identity, or internal
artifact provenance.

It does not train or call an NLP model, call the Cleveland model, read a
backend database, authorize inference, grant patient access, or serve an API.
All examples are fabricated synthetic demonstrations.

## Local execution

From the repository root, using only the Python standard library for IBEE:

```bash
python -m pytest tests/term1_explanations -q
python - <<'PY'
import json
from pathlib import Path
from term1_explanations import render_explanation

source = json.loads(Path("term1_explanations/fixtures/presentation_input.json").read_text())
doc = render_explanation(source, role="doctor", language="en")
print(doc["presentation_status"])
print(doc["overall_explanation"]["text"])
PY
```

The fixture outputs in `fixtures/doctor_*.json` and `fixtures/patient_*.json`
are reference documents, not application responses. Every one is marked
`SYNTHETIC_DEMONSTRATION_ONLY`.

## Public interface

```python
from term1_explanations import (
    build_doctor_presentation,
    build_patient_presentation,
    render_explanation,
    validate_presentation_input,
)

validated = validate_presentation_input(presentation_input)
doctor_en = build_doctor_presentation(validated, language="en")
doctor_ar = build_doctor_presentation(validated, language="ar-EG")
patient_en = build_patient_presentation(validated, language="en")
```

`language` changes only the deterministic presentation text and direction
metadata. It never reruns inference. `ExplanationRefusal.code` is a stable
closed refusal code for malformed, non-finite, mismatched, or scientifically
invalid input.

## Contract files

- `knowledge_base.json` — versioned five-feature bilingual medical knowledge;
  every reference carries access date and `PENDING_CLINICAL_CONTENT_REVIEW`.
- `message_catalog.json` — centralized `en` / `ar-EG` catalog; no caller free
  text is automatically translated.
- `schema/presentation.schema.json` — standalone JSON Schema for the output.
- `fixtures/presentation_input.json` — fabricated bounded scientific input.
- `fixtures/doctor_en.json`, `doctor_ar_eg.json`, `patient_en.json`,
  `patient_ar_eg.json` — representative role/language outputs.

The complete scientific boundary and the exact future integration dependency
list are in `docs/term1/explanation_engine/SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS.md`
and `docs/term1/explanation_engine/INTEGRATION_HANDOFF.md`.
