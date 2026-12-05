# UI-R2 connected-mode captures

Taken with headless Chromium against a **running** Streamlit server
(`CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000`) and the isolated mock D5-C
deployment (`python -m tests.term1_dashboard.mock_d5c --port 8000`). Viewport
1500×1150, full page, English unless the filename says otherwise. No page errors
were reported during the run.

| file | what it shows |
| --- | --- |
| `01-connected-signin.png` | mode B landed from `/?mode=connected`, with the backend URL configured and no session yet |
| `02-patient-overview.png` | patient session established; the sidebar identity card reports the role the backend issued |
| `03-patient-profile.png` | health profile editor over the served five-field panel |
| `04-patient-new-assessment.png` | manual submission form |
| `05-patient-assessments.png` | assessment list, detail and the status-only patient projection |
| `06-patient-documents.png` | reports & OCR: upload, extract, confirm — with the "never feeds inference" refusal stated |
| `07-patient-notifications.png` | notifications with version-checked read |
| `08-patient-account.png` | account & sessions |
| `09-patient-arabic.png` | the same session after switching to `العربية (مصري)`; `dir="rtl"`, no new requests |
| `10-signed-out.png` | after sign-out: the token is gone and the sign-in form is back |
| `11-doctor-patients.png` | doctor session; assigned patients |
| `12-doctor-queue.png` | review queue with the served reason-code vocabulary and the state+version the decision is based on |
| `13-doctor-scientific.png` | the authorized scientific read: `FABRICATED_FIXTURE`, `values_are_fabricated: true`, `PRESENTED_FABRICATED`, and the served score |
| `14-doctor-enrolment.png` | visits & invitations |
| `15-admin-provisioning.png` | admin provisioning with the one-time temporary secret shown once |

The demo-mode captures remain in `screenshots/` (UI01–UI04 / UI-R1) and are
untouched by UI-R2.
