# IBEE — Intelligent Bilingual Explanation Engine

IBEE is a standalone, deterministic, rule-based Natural Language Generation
candidate for the Term 1 educational prototype. It transforms a bounded
validated presentation input into either:

- a proposed **doctor** presentation with the existing scientific scale,
  feature-conditioned SHAP explanations, permitted LIME handling, provenance,
  review state, and limitations; or
- an explicit **patient status-only** presentation. Patient-display B is not
authorized in this checkpoint, so the patient projection never contains a
score, raw model value, SHAP value, LIME weight, model identity, receipt,
bundle, or result provenance. It may carry only the safe evidence class used
for status wording.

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
from term1_explanations import build_patient_presentation
from term1_explanations.provenance import fabricated_fixture_provenance
from term1_explanations.testing import build_fabricated_doctor_presentation

source = json.loads(Path("term1_explanations/fixtures/presentation_input.json").read_text())
doc = build_fabricated_doctor_presentation(
    source,
    language="en",
    provenance=fabricated_fixture_provenance(),
)
patient = build_patient_presentation(source, language="en")
print(doc["presentation_status"])
print(patient["presentation_status"], patient["binding"])
PY
```

The fixture outputs in `fixtures/doctor_*.json` and `fixtures/patient_*.json`
are reference documents, not application responses. Every one is marked
`SYNTHETIC_DEMONSTRATION_ONLY`.

## Public interface

```python
from term1_explanations import build_patient_presentation
from term1_explanations.provenance import fabricated_fixture_provenance
from term1_explanations.testing import build_fabricated_doctor_presentation

# The committed input is a fabricated fixture, so it stays inside the isolated
# non-operational test boundary.
doctor_en = build_fabricated_doctor_presentation(
    presentation_input,
    language="en",
    provenance=fabricated_fixture_provenance(),
)
doctor_ar = build_fabricated_doctor_presentation(
    presentation_input,
    language="ar-EG",
    provenance=fabricated_fixture_provenance(),
)
patient_en = build_patient_presentation(presentation_input, language="en")

# A future production adapter must first validate the exact D-047 result and
# issue trusted provenance after the D3 receipt boundary before calling
# build_doctor_presentation(..., provenance=trusted_provenance).
```

`language` changes only the deterministic presentation text and direction
metadata. It never reruns inference. `ExplanationRefusal.code` is a stable
closed refusal code for malformed, non-finite, mismatched, or scientifically
invalid input.

Evidence classification is deliberately separate from the scientific payload:
plain booleans, strings, or arbitrary labels are rejected. The committed
fixture uses the fixed `fabricated_fixture_provenance()` token and the isolated
`term1_explanations.testing` boundary with a separate synthetic artifact
identity. A production `build_doctor_presentation()` call without a typed
upstream descriptor withholds the scientific payload as unverified; a fabricated
descriptor cannot pass the production D-047 identity gate. A future genuine educational result for the accepted R1 doctor contract may
use the D3 compatibility descriptor. The R2 Patient B contract does not assume
that receipt: it requires the separate typed D4 completion-provenance descriptor
bound to the exact persisted result and snapshot. Real clinical use is
unsupported and cannot be classified as authorized by this package.

`build_patient_presentation()` validates only the snapshot and assessment. It
accepts a missing or opaque doctor-only `result` member for envelope
compatibility, never reads it, and returns an empty binding object so patient
status output contains no identifiers, score, attribution, or doctor payload.

The separate `schema/patient_b_proposed.schema.json` and
`fixtures/proposed_patient_b/` files remain fabricated design/test artifacts
only and are isolated from runtime. R2 additionally defines the versioned
future contract in `schema/patient_b.schema.json` and the pure
`build_patient_b_presentation()` seam. That seam still has no route or grant
path: the ordinary patient renderer remains
`PATIENT_DISPLAY_UNAUTHORIZED` / `STATUS_ONLY`, and
`PATIENT_DISPLAY_B=NOT_AUTHORIZED` remains the deployment disposition.

## Contract files

- `knowledge_base.json` — versioned five-feature bilingual medical knowledge;
  every reference carries access date and `PENDING_CLINICAL_CONTENT_REVIEW`.
- `message_catalog.json` — centralized `en` / `ar-EG` catalog; no caller free
  text is automatically translated.
- `schema/presentation.schema.json` — standalone JSON Schema for the R1 envelope.
- `schema/patient_b.schema.json` — versioned future-B patient research contract; it grants no authorization.
- `fixtures/presentation_input.json` — fabricated bounded scientific input.
- `fixtures/doctor_en.json`, `doctor_ar_eg.json`, `patient_en.json`,
  `patient_ar_eg.json` — representative role/language outputs.

The complete scientific boundary and the exact future integration dependency
list are in `docs/term1/explanation_engine/SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS.md`
and `docs/term1/explanation_engine/INTEGRATION_HANDOFF.md`.
