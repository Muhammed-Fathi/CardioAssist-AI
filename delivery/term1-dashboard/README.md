# CardioAssist AI — Term 1 bilingual dashboard (UI01–UI04 + UI-R1 + UI-R2)

A standalone Streamlit demonstration of the Term 1 patient and doctor
experience, prepared for the React and Flutter teams, plus the **UI-R1 client
preparation** (the IBEE-R1 presentation contract, the proposed Patient B design
study, and one thin HTTP client layer over the D5-B API) and the **UI-R2
connected wiring**: the same screens driven against a served D5-C deployment
over HTTP, with no fabricated fallback.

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
│  ├─ i18n/catalog.py         UI message catalog (en + ar-EG), 657 keys
│  ├─ ibee/                   pinned fixtures, hashes, contract gates, patient_b design contract
│  ├─ client.py               connection / mode / session layer, one function per page action
│  ├─ transport/              demo (pinned) vs http (served) split + request shapes
│  ├─ ui/                     theme (direction-aware CSS) + components
│  ├─ views/                  patient, doctor, patient_b_study, evidence, connected, patient_science, patient_response
│  └─ data/                   ibee/ (pinned, incl. proposed_patient_b/) · ibee/patient_b_v2/ (IBEE-R2 vendored schema) · derived/ · demo_*
├─ scripts/                   derive_fixtures.py · capture_screenshots.py
├─ screenshots/               31 captures + CAPTURE_REPORT.json
└─ requirements.txt           streamlit, pandas, altair, jsonschema — nothing else
```

## Run

```bash
cd delivery/term1-dashboard
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Open `http://localhost:8501`. The sidebar switches **language**
(`English` / `العربية (مصري)`) and the **mode**:

- **A · standalone fabricated demonstration** — the pinned-fixture build. The
  role selector (patient, doctor, design reference, reviewer evidence) exists
  **only** here.
- **B · connected educational application** — the served build. Set
  `CARDIOASSIST_API_BASE_URL` (e.g. `http://127.0.0.1:8000`) and the dashboard
  signs in against that deployment; the backend's session decides the role, and
  there is no role selector in connected mode.

```bash
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 \
  streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Without a reachable backend the connected mode shows the failure and nothing
else: it never falls back to the pinned fixtures.

### The patient scientific read

The patient workspace has one scientific screen, **My research explanation**. It
calls `GET /v1/me/assessments/{assessment_id}/scientific-read?language=…` and
renders **only** two answers: the ordinary status-only projection, or a
validated IBEE-R2 `cardioassist.term1.explanation_patient_b/v2` document. Every
other answer is refused with no content and no substitute.

That route is **not served** by the pinned deployment, so the capability is
`PENDING_D5_D` and the shipped build sends nothing. To exercise the science path
against the isolated mock, start it with `--patient-science r2` and set
`CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1` — a route-presence probe, not a
permission: every answer still goes through the validator.

```bash
# terminal 1 — isolated mock, R2 patient science
cd /home/user/CardioAssist-AI
python -m tests.term1_dashboard.mock_d5c --port 8000 --patient-science r2

# terminal 2 — the dashboard, pointed at it
cd delivery/term1-dashboard
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 \
CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1 \
  streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Everything captured that way is **mock/test verification**. The fixture labels
itself `MOCK/TEST ARTIFACT` and the screen repeats the provenance.

Full contract, refusals, authorization boundary, OCR-confirmed flow and the
React/Flutter handoff: `docs/term1/dashboard/PATIENT_B_SCIENTIFIC_CONSUMER.md`.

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
python -m pytest tests/term1_dashboard/ -q          # 332 passed
```

The connected tests start an isolated mock D5-C deployment
(`tests/term1_dashboard/mock_d5c.py`) on `127.0.0.1:0`, drive the real Streamlit
pages with `streamlit.testing.v1.AppTest`, and assert on what that server
actually received. To click through by hand:

```bash
python -m tests.term1_dashboard.mock_d5c --port 8000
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
- `docs/term1/dashboard/DASHBOARD_HANDOFF_UI_R2.md` — UI-R2: the connected
  application in detail — mode split, session and role rules, every page action
  and its served method/path, the failure and withholding matrix, the mock
  deployment, and the exact remaining dependencies for React and Flutter.
- `screenshots/SCREENSHOT_INDEX.md` — what each capture shows.
