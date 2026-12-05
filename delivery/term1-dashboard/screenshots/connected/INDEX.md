# UI-R2 connected-mode captures

Taken with headless Chromium (1500×1150) against a **running** Streamlit server
and the isolated mock D5-C deployment — not from AppTest and not from a static
build:

```bash
python -m tests.term1_dashboard.mock_d5c --port 8000            # served build
python -m tests.term1_dashboard.mock_d5c --port 8001 --withheld # withholding state
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 streamlit run app.py --server.port 8501 ...
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8001 streamlit run app.py --server.port 8502 ...
```

No page errors were reported by the browser during any run. English unless the
filename says otherwise.

| file | what it shows |
| --- | --- |
| `01-connected-signin.png` | mode B from `/?mode=connected`, backend configured, no session yet — no role selector |
| `02-patient-overview.png` | patient session; the identity card reports the role the backend issued |
| `03-patient-profile.png` | health profile over the served five-field panel, with per-field missing reasons |
| `04-patient-new-assessment.png` | manual submission form |
| `05-patient-assessments.png` | assessment list and the status-only patient projection |
| `05b-patient-assessment-detail.png` | scrolled detail: status, review state/version, "pending is not accepted" |
| `06-patient-documents.png` | Reports & OCR: upload/extract/confirm, and the "never feeds inference" refusal |
| `07-patient-notifications.png` | notifications, version-checked read |
| `08-patient-account.png` | account & sessions |
| `09-patient-arabic.png` | same session in `العربية (مصري)`, `dir="rtl"`, no new requests |
| `10-signed-out.png` | after sign-out: token gone, sign-in form back |
| `11-doctor-patients.png` | doctor session; assigned patients |
| `12-doctor-queue.png` | review queue with the served reason vocabulary and the state+version being acted on |
| `12b-doctor-review-recorded.png` | after recording the decision: review state ACCEPTED, version 1, follow-up form |
| `13-doctor-scientific.png` | the authorized scientific read: `FABRICATED_FIXTURE`, `PRESENTED_FABRICATED`, served limitation text |
| `13b-doctor-scientific-values.png` | scrolled: served score `0.6547534606063192`, model/protocol identity, and the flat `shap.attributions` — no derived share |
| `14-doctor-enrolment.png` | visits & invitations |
| `15-admin-provisioning.png` | admin provisioning (the one-time secret appears only after a successful create) |
| `16-scientific-withheld.png` | `--withheld` backend: `STATUS_ONLY`, `no_scientific_payload`, `WITHHELD_NO_RESULT`, `values_are_fabricated: null`, nothing rendered in its place |
| `17-patient-documents-after-flow.png` | patient OCR screen against the ordinary backend, reached independently |

The demo-mode captures remain in `screenshots/` (UI01–UI04 / UI-R1) and are
untouched by UI-R2.
