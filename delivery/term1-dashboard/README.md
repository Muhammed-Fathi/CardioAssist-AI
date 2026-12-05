# CardioAssist AI — Term 1 bilingual dashboard (UI01–UI04)

A standalone Streamlit demonstration of the Term 1 patient and doctor
experience, prepared for the React and Flutter teams. It renders **pinned IBEE
fixtures**; it contacts no backend, runs no model, performs no OCR and calls no
external service.

```
delivery/term1-dashboard/
├─ app.py                     entry point (thin: calls term1_dashboard.app.main)
├─ term1_dashboard/
│  ├─ app.py                  shell: language, role, navigation, masthead
│  ├─ state.py                session state, role router, allow-listed deep links
│  ├─ i18n/catalog.py         UI message catalog (en + ar-EG), 347 keys
│  ├─ ibee/                   pinned-fixture loading, hashes, contract gates
│  ├─ ui/                     theme (direction-aware CSS) + components
│  ├─ views/                  patient, doctor, design_preview, evidence
│  └─ data/                   ibee/ (pinned) · derived/ · design_preview/ · demo_*
├─ scripts/                   derive_fixtures.py · capture_screenshots.py
├─ screenshots/               30 captures + CAPTURE_REPORT.json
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
/?lang=en&role=design
/?lang=en&role=evidence
```

## What not to expect

- **No live backend.** Every screen is fed by files in `term1_dashboard/data/`.
- **No model execution.** The scientific numbers are engine output captured once
  by `scripts/derive_fixtures.py` and pinned by SHA-256.
- **No real OCR.** The document intake is a labelled synthetic upload; the draft
  comes from a fabricated fixture and the patient confirmation is not clinician
  verification.
- **No patient scientific display.** The patient role is `STATUS_ONLY` /
  `PATIENT_DISPLAY_UNAUTHORIZED`. The richer patient explanation is a separate
  design study reachable only from the `design` reviewer role, behind an
  acknowledgement, with fabricated content.
- **Nothing is clinical.** No diagnosis, no risk band, no treatment suggestion.

## Verify

```bash
cd /home/user/CardioAssist-AI
python -m pytest tests/term1_dashboard/ -q          # 225 passed
```

Re-capture the screenshots against a running server:

```bash
cd delivery/term1-dashboard
python scripts/capture_screenshots.py --url http://127.0.0.1:8501 --chromium /path/to/chrome
```

Regenerate the derived payloads (needs the pinned IBEE tree at `/tmp/ibee`):

```bash
python scripts/derive_fixtures.py --ibee /tmp/ibee
```

## Fixtures

`term1_dashboard/data/ibee/` is byte-identical to
`arena/7f525839-cardioassist-ai` @ `694f42b1ab7ea02b44ecae9a29e90fba7b641c85`
(tree `9055e9f824ce7badfc9e58ea88a15cc15f40edeb`); every file's SHA-256 is
recorded in `data/ibee/SOURCES.json` and re-checked on load. Nothing from the
IBEE package is vendored — only the schema, catalog, knowledge base and the
rendered projections.

## Docs

- `docs/term1/dashboard/DASHBOARD_HANDOFF_UI01_UI04.md` — screen inventory,
  navigation/role boundaries, component hierarchy, schema, chart semantics,
  catalog structure, states, API mapping, RTL/LTR rules.
- `screenshots/SCREENSHOT_INDEX.md` — what each capture shows.
