# CardioAssist AI — Term 1 bilingual dashboard (UI01–UI04 + UI-R1)

A standalone Streamlit demonstration of the Term 1 patient and doctor
experience, prepared for the React and Flutter teams, plus the **UI-R1 client
preparation**: the IBEE-R1 presentation contract, the proposed Patient B design
study, and one thin HTTP client layer over the D5-B API.

It renders **pinned IBEE fixtures**; it runs no model, performs no OCR and calls
no external service by default. The prepared HTTP transport is inert until it is
explicitly enabled, and there is no fallback in either direction between it and
the demo transport.

```
delivery/term1-dashboard/
├─ app.py                     entry point (thin: calls term1_dashboard.app.main)
├─ term1_dashboard/
│  ├─ app.py                  shell: language, role, navigation, masthead
│  ├─ state.py                session state, role router, allow-listed deep links
│  ├─ i18n/catalog.py         UI message catalog (en + ar-EG), 407 keys
│  ├─ ibee/                   pinned fixtures, hashes, contract gates, patient_b design contract
│  ├─ transport/              demo (pinned) vs http (prepared) split + D5-B request shapes
│  ├─ ui/                     theme (direction-aware CSS) + components
│  ├─ views/                  patient, doctor, patient_b_study, evidence
│  └─ data/                   ibee/ (pinned, incl. proposed_patient_b/) · derived/ · demo_*
├─ scripts/                   derive_fixtures.py · capture_screenshots.py
├─ screenshots/               31 captures + CAPTURE_REPORT.json
└─ requirements.txt           streamlit, pandas, altair — nothing else
```

## Run

```bash
cd delivery/term1-dashboard
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Open `http://localhost:8501`. The sidebar switches **language**
(`English` / `العربية (مصري)`) and **role** (patient, doctor, design reference,
reviewer evidence).

Review deep links (allow-listed, demo only):

```
/?lang=ar-EG&role=doctor&screen=scientific&scenario=withheld
/?lang=en&role=patient&screen=documents
/?lang=en&role=design                 # proposed Patient B design study (gated)
/?lang=en&role=evidence                # pin audit, evidence classes, capability matrix
```

## What not to expect

- **No live backend.** Every screen is fed by files in `term1_dashboard/data/`.
- **No model execution.** The scientific numbers are engine output captured once
  by `scripts/derive_fixtures.py` and pinned by SHA-256.
- **No real OCR.** The document intake is a labelled synthetic upload; the draft
  comes from a fabricated fixture and the patient confirmation is not clinician
  verification.
- **No patient scientific display.** The patient role is `STATUS_ONLY` /
  `PATIENT_DISPLAY_UNAUTHORIZED`, and IBEE-R1 redacts the patient binding to
  `{}` — the status screen states the redaction instead of reading identifiers
  from anywhere else. The richer patient explanation is the **proposed Patient B
  design study** (`views/patient_b_study.py`): the pinned IBEE-R1 proposed schema
  plus its two fabricated bilingual examples, reachable only from the `design`
  reviewer role behind an acknowledgement. `activation_status` stays
  `PATIENT_DISPLAY_B_NOT_AUTHORIZED` and no frontend switch can change that.
- **No live backend by default.** `transport.build_transport()` returns the
  demo transport. `HttpTransport` refuses to construct without a base URL,
  refuses every call until explicitly enabled, and raises typed errors instead of
  returning fixtures. Capabilities with no served route (OCR extraction,
  OCR-to-inference, Patient Display B, patient scientific disclosure) render as
  explicit `PENDING_D5C` states.
- **Nothing is clinical.** No diagnosis, no risk band, no treatment suggestion.

## Verify

```bash
cd /home/user/CardioAssist-AI
python -m pytest tests/term1_dashboard/ -q          # 293 passed
```

Re-capture the screenshots against a running server:

```bash
cd delivery/term1-dashboard
python scripts/capture_screenshots.py --url http://127.0.0.1:8501 --chromium /path/to/chrome
```

Regenerate the derived payloads (needs the pinned IBEE-R1 tree):

```bash
git archive 6ca8f60e15049e4ee7b8e7069814940ec0eac166 term1_explanations | tar -x -C /tmp/ibee_r1
python scripts/derive_fixtures.py --ibee /tmp/ibee_r1 --out term1_dashboard/data
```

Doctor derivations go through `term1_explanations.testing.build_fabricated_doctor_presentation`
(the R1 isolation hook) with `fabricated_fixture_provenance()`; the real-identity
`render_explanation` path refuses the fabricated fixture, and hand-writing the
numbers instead would be a second explanation engine.

## Fixtures

`term1_dashboard/data/ibee/` is byte-identical to the IBEE-R1 commit
`6ca8f60e15049e4ee7b8e7069814940ec0eac166` (tree
`ca6f33bf52a1b504e1ad1bd93ac48ca58b4ae62c`); every file's SHA-256 is recorded in
`data/ibee/SOURCES.json` and re-checked on load. 12 files: the eight UI01–UI04
files plus `schema/patient_b_proposed.schema.json` and the three
`proposed_patient_b/` design artifacts. The superseded UI01–UI04 pin
(`694f42b1` / `9055e9f8`) is recorded there for design evidence only. Nothing
from the IBEE package is vendored — only the schema, catalog, knowledge base and
the rendered projections.

R1 changes the dashboard had to absorb: `status.evidence_classification` is now
required (and drawn on both roles), the patient `binding` is redacted to `{}`,
`fixture_notice` is evidence-class aware, the knowledge base names each recorded
category and declares `meaning_status` / `meaning_source` per feature, and the
message catalog adds eight evidence/lifecycle keys.

## Docs

- `docs/term1/dashboard/DASHBOARD_HANDOFF_UI01_UI04.md` — UI01–UI04 handoff:
  screen inventory, role boundaries, component hierarchy, chart semantics.
- `docs/term1/dashboard/DASHBOARD_HANDOFF_UI_R1.md` — UI-R1: API mapping over
  D5-B, the R1 schema changes, the proposed Patient B contract, shared
  vocabulary, live vs demo transport, and the exact D5-C dependencies.
- `screenshots/SCREENSHOT_INDEX.md` — what each capture shows.
