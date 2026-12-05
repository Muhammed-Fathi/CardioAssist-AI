# Dashboard package manifest — Term 1 (final assembly)

What a reviewer must have, in what order, to reproduce this package on Windows or
Linux. Nothing here downloads a model, an OCR engine or a patient record.

**Status: PROPOSED — NOT APPROVED, NOT DEPLOYED. `MERGE = HOLD`.**
Branch `arena/b7a7d9ec-cardioassist-ai`. Start HEAD
`3e69283a00a94bedfc0d8231a6dc50bb3b09e4b0`.

---

## 1. Package inventory

| Path | Role | Required to run? |
| --- | --- | --- |
| `delivery/term1-dashboard/app.py` | **the entry point** (`streamlit run app.py`) | yes |
| `delivery/term1-dashboard/requirements.txt` | dependency file (streamlit, pandas, altair, jsonschema) | yes |
| `delivery/term1-dashboard/term1_dashboard/` | the application package | yes |
| …`term1_dashboard/data/ibee/patient_b_v2/` | both vendored IBEE-R2 schemas (`patient_b.schema.json`, `presentation.schema.json`) + `SOURCES.json` | yes — the consumer validates every answer against one of them |
| …`term1_dashboard/data/ibee/` (rest) | pinned fixtures, hashes, contract gates | yes (mode A and the doctor read) |
| …`term1_dashboard/i18n/catalog.py` | 657 EN + Egyptian Arabic keys | yes |
| `delivery/term1-dashboard/README.md` | operator quick start | — |
| `delivery/term1-dashboard/screenshots/` | 31 UI01–UI04/R1/R2 captures (mode A + earlier passes) | — |
| `docs/term1/dashboard/PATIENT_B_SCIENTIFIC_CONSUMER.md` | **the forward pointer** for React and Flutter: both schema shapes, refusals, OCR contract | — |
| `docs/term1/dashboard/DASHBOARD_HANDOFF_UI_R2.md` | the connected application's handoff + §11 for this pass | — |
| `docs/term1/dashboard/DASHBOARD_HANDOFF_UI_R1.md`, `…_UI01_UI04.md` | earlier accepted handoffs (unchanged) | — |
| `docs/term1/dashboard/evidence/patient_b_v2/` | 7 captures from this pass | — |
| `tests/term1_dashboard/mock_d5c.py` | isolated mock of the served deployment | only for verification |
| `tests/term1_dashboard/` | 389 tests | only for verification |

Not in this package, deliberately: any backend, worker, migration, activation
switch, model artefact, IBEE engine, OCR engine, or Patient B authorization.

## 2. Windows — the exact commands

PowerShell, from the repository root.

```powershell
# 0. Python 3.11+ and a virtual environment
cd delivery\term1-dashboard
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

# 1. mode A — the standalone fabricated demonstration (no backend needed)
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
#    open http://localhost:8501
```

Connected mode against the isolated mock:

```powershell
# terminal 1 — the mock, from the repository root
cd C:\path\to\CardioAssist-AI
py -m tests.term1_dashboard.mock_d5c --port 8000

# terminal 2 — the dashboard
cd delivery\term1-dashboard
$env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:8000"
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Patient scientific read against the mock (route-presence probe on):

```powershell
py -m tests.term1_dashboard.mock_d5c --port 8000 --patient-science r2
$env:CARDIOASSIST_PATIENT_SCIENCE_ROUTE = "1"
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Sign in with the mock's demo accounts (all `@cardioassist.local`, demo-only):

| account | password | role |
| --- | --- | --- |
| `patient@cardioassist.local` | `demo-patient-passphrase` | patient |
| `doctor@cardioassist.local` | `demo-doctor-passphrase` | doctor |
| `admin@cardioassist.local` | `demo-admin-passphrase` | admin |

Clear the probe when finished: `Remove-Item Env:\CARDIOASSIST_PATIENT_SCIENCE_ROUTE`.

## 3. Linux / macOS — the same commands

```bash
cd delivery/term1-dashboard
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

```bash
# connected / science verification
cd /home/user/CardioAssist-AI
python -m tests.term1_dashboard.mock_d5c --port 8000 --patient-science r2 &
cd delivery/term1-dashboard
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1 \
  streamlit run app.py --server.port 8501 --server.headless true
```

## 4. Environment variables

| Variable | Required | Meaning |
| --- | --- | --- |
| `CARDIOASSIST_API_BASE_URL` | connected mode only | the deployment to talk to; without it connected mode shows a failure and no fixtures |
| `CARDIOASSIST_PATIENT_SCIENCE_ROUTE` | optional (`1`) | declares that the backend serves the pending patient route. A **route-presence probe, not a permission**: every answer still passes the strict validator |
| `CARDIOASSIST_OCR_SCOPE` | — | not read by the client; OCR scope is granted server-side only |

No client setting, query parameter or role switch can enable patient science or
OCR inference.

## 5. Verification commands

```bash
# the full dashboard suite
python -m pytest tests/term1_dashboard -q                    # 397 passed

# this pass only
python -m pytest tests/term1_dashboard/test_patient_b_consumer.py \
                 tests/term1_dashboard/test_ocr_confirmed_flow.py \
                 tests/term1_dashboard/test_patient_science_ui.py -q

# prove collection rather than trusting a count
python -m pytest tests/term1_dashboard --collect-only -q | tail -1
```

Windows equivalents use `python -m pytest …` unchanged.

## 6. What a reviewer should see

| Screen | Expectation |
| --- | --- |
| Sidebar, connected, patient | nav includes **My research explanation**; no role selector |
| My research explanation, default build | "not served yet" + the capability row (`PENDING_D5_D`, GET, the path) and a status-only pane; no score |
| … with `--patient-science r2` + probe | score `0.7314`, `zero_to_one_research_score` 0–1, five cards, LIME, provenance, review state, `MOCK/TEST ARTIFACT` |
| … in `العربية (مصري)` | the same five cards and the same numbers, RTL |
| … with `--patient-science status_only` | status and review state only |
| … with any refusal mode | one refusal sentence, "nothing is substituted", zero cards |
| Doctor → Scientific read | unchanged: `FABRICATED_FIXTURE` label and served values verbatim |
| Reports & OCR → confirmed extraction | identities + "Submit as OCR-confirmed"; the backend's `403 ocr_inference_not_authorized` is rendered as-is |

All of it is mock/test verification. No live model, live OCR acceptance, or
operational Patient B authorization is claimed.

## 7. Evidence index — `docs/term1/dashboard/evidence/patient_b_v2/`

| File | Shows |
| --- | --- |
| `01-patient-science-en.png` | EN scientific read: authorized banner, score card, overall explanation |
| `02-patient-science-en-five-cards.png` | all five cards expanded (EN) |
| `03-patient-science-ar-eg.png` | the same document in Egyptian Arabic, RTL |
| `04-patient-science-ar-eg-five-cards.png` | all five cards expanded (ar-EG) |
| `05-status-only.png` | a status-only answer: no score, no cards |
| `06-refused-schema-invalid.png` | a schema-invalid document refused with no content |
| `07-doctor-scientific-read.png` | the doctor read unchanged by this pass |

Captured with a real headless Chromium against `streamlit run app.py` and
`mock_d5c.py`. Every one is a **mock/test** capture.
