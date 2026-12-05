# UI-R2 — the connected educational application

Status: **PROPOSED — NOT APPROVED, NOT DEPLOYED. MERGE = HOLD.**
Branch `arena/b7a7d9ec-cardioassist-ai`, base `021ae91393e02b02b76ab12229a0672ed773b3eb`.
Served surface pinned at D5-C `da7c5ea4a889f51d42a34ad773de01944edadb34`.

This document owns the forward pointer for the React and Flutter clients. It
does not restate the UI01–UI04 or UI-R1 evidence; those documents keep their
scores and their screenshots unchanged.

---

## 1. What UI-R2 is

UI-R1 built a **prepared** HTTP client layer, and one thin adapter over it, but
the application itself still ran entirely on pinned fixtures. UI-R2 turns that
preparation into a **working connected application**:

* the application has **two modes**, chosen in the sidebar;
* every page action in connected mode goes through the transport, using the
  served method, path, content type and body shape;
* the **backend's session owns the role** — there is no role selector in
  connected mode, so a patient cannot become a doctor by clicking;
* a failed request is **rendered as a failure**; nothing falls back to a
  fixture — there is **no silent fallback** in either direction;
* the scientific presentation is rendered **only** when the backend authorizes
  and labels it, including the three-way `values_are_fabricated`
  (`true` / `false` / `null`) and `WITHHELD_NO_RESULT` / `WITHHELD_UNVERIFIED`;
* changing the UI language re-renders the payload that already arrived; it
  issues **zero** new requests and re-runs **no** inference.

Mode A is the UI01–UI04 + UI-R1 demonstration, byte-for-byte unchanged,
including its role selector and its pinned fixtures. Mode B is new.

## 2. Run it

```bash
cd delivery/term1-dashboard
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

# 1. an isolated mock of the served deployment (patients/doctors/admins, real shapes)
cd /home/user/CardioAssist-AI
python -m tests.term1_dashboard.mock_d5c --port 8000

# 2. the dashboard, pointed at it
cd delivery/term1-dashboard
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 \
  streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Windows (PowerShell):

```powershell
cd delivery\term1-dashboard
py -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
$env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:8000"
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Demo accounts served by the mock (all `@cardioassist.local`, demo-only):

| account | password | role |
| --- | --- | --- |
| `patient@cardioassist.local` | `demo-patient-passphrase` | patient |
| `doctor@cardioassist.local` | `demo-doctor-passphrase` | doctor |
| `admin@cardioassist.local` | `demo-admin-passphrase` | admin |
| `newdoc@cardioassist.local` | `demo-temp-passphrase` | doctor, temporary password |

The mock is a test double, **not** the real deployment: it speaks the pinned
contract's request/response shapes, enforces roles, and injects faults, but it
computes nothing. It exists so the wiring can be exercised end to end without
claiming a live model integration — there is none.

## 2b. The final patient scientific read and the OCR-confirmed flow

`PATIENT_B_SCIENTIFIC_CONSUMER.md` (same directory) owns the detail. The short
version, for a reviewer picking this up cold:

* **Patient nav gains one screen**, `My research explanation`. It calls
  `GET /v1/me/assessments/{assessment_id}/scientific-read?language=…`, which the
  pinned D5-D inventory does **not** serve, so the capability is `PENDING_D5_D`
  and the shipped build sends nothing and says so.
* The screen is a **strict consumer of two shapes**: the existing status-only
  patient projection, or a validated
  `cardioassist.term1.explanation_patient_b/v2`. Every other body — malformed,
  non-object, unknown version, schema-invalid, 401/403/404/5xx — renders a
  refusal with **no** scientific content and no substitute.
* Nothing is computed client-side: score, directions, shares, ranks, text and
  LIME status are printed as served.
* The route-presence probe (`CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1`, or the
  session key of the same name) lets the screen reach the wire on a backend that
  has the route. It is **not** a permission: every answer still goes through the
  validator, and a 404 still renders `not_served`.
* **OCR-confirmed submission** is wired: a confirmed extraction shows its
  identities and submits `input_mode=ocr_confirmed` with
  `ocr_source{document_id, extraction_id, extraction_version}` and **no**
  `panel_input`. The deployment has not granted OCR scope, so the backend answers
  `403 ocr_inference_not_authorized` and the screen shows that refusal. Manual
  intake is unchanged and independent.

To exercise the science path against the mock:

```bash
cd /home/user/CardioAssist-AI
python -m tests.term1_dashboard.mock_d5c --port 8000 --patient-science r2
cd delivery/term1-dashboard
CARDIOASSIST_API_BASE_URL=http://127.0.0.1:8000 CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1 \
  streamlit run app.py --server.port 8501 --server.headless true
```

Windows (PowerShell):

```powershell
cd C:\path\to\CardioAssist-AI
py -m tests.term1_dashboard.mock_d5c --port 8000 --patient-science r2
cd delivery\term1-dashboard
$env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:8000"
$env:CARDIOASSIST_PATIENT_SCIENCE_ROUTE = "1"
streamlit run app.py --server.port 8501 --server.headless true
```

`--patient-science` accepts `pending` (default), `status_only`, `r2`,
`malformed`, `not_object`, `unknown_schema_version`, `schema_invalid`,
`forbidden`, `error`. **Everything captured from these modes is mock/test
verification**, never a live model or OCR result — the fixture and the screen
both say so.

## 3. Mode split

`app.py` renders a mode radio (`A · standalone fabricated demonstration` /
`B · Connected educational application`) above everything else.

* **Entering or leaving a mode drops the credential.** `client._drop_transport()`
  revokes nothing locally and carries nothing across: re-entering connected mode
  always requires a fresh sign-in, so a token can never be reused by the demo
  path and a demo role can never survive into connected mode.
* **The demo role selector is rendered only in mode A.** In mode B the sidebar
  shows identity, the role-scoped navigation, and sign-out — and says why.
* Mode B with no configured/unreachable backend renders the sign-in form plus
  the connection failure. It does not show fixtures.

Deep link: `/?mode=connected` opens mode B directly.

## 4. Session, role and navigation

* `POST /v1/auth/login` issues the one-time `session_token`; it is held in
  session state, never in a widget, a URL, a cookie, a log line or a file.
* `GET /v1/auth/me` is the authority for the role. `client.login()` adopts the
  role **from the server only** and fails closed on a role outside
  `patient|doctor|admin`.
* Navigation is derived from the role, and `connected.set_screen()` raises
  `WrongRole` for any screen outside it, so a crafted session-state write is
  refused rather than rendered.
* `401` mid-session → the session is dropped, the widget state is cleared, and
  the sign-in form returns.
* Sign-out calls `POST /v1/auth/logout`, clears the token, the cache and every
  `connected_*` key.

Patient screens: Overview · Health profile · New assessment · My assessments ·
Reports & OCR · Messages · Notifications · History · Account & sessions.
Doctor: Assigned patients · Review queue · Scientific read · Visits &
invitations · Notifications · History · Account & sessions.
Admin: Doctor provisioning · Accounts · Notifications · Account & sessions.

The design study and reviewer evidence pages are **not reachable in connected
mode at all** — they are mode-A evidence screens.

## 5. Page actions → served operations

Each row is implemented by exactly one function in `term1_dashboard/client.py`.

| Screen / action | Method + path | Notes |
| --- | --- | --- |
| sign in | `POST /v1/auth/login` | body `{contract_version, email, password}` + `Idempotency-Key` |
| session identity | `GET /v1/auth/me` | never returns a token |
| sign out | `POST /v1/auth/logout` | empty body accepted |
| change password | `POST /v1/me/password` | revokes the other sessions |
| sessions | `GET /v1/me/sessions` | caller's own only |
| assignments | `GET /v1/me/assignments` | `{assignment_id, patient_label, active}` |
| health profile | `GET` / `PATCH /v1/me/health-profile` | PATCH carries `expected_version_number` |
| submit assessment | `POST /v1/assessments` | `input_mode=manual` only in the UI |
| my assessments | `GET /v1/me/assessments` | paged |
| assessment detail | `GET /v1/assessments/{assessment_id}` | polled, bounded |
| documents | `GET`/`POST /v1/me/documents` | multipart upload |
| document bytes | `GET /v1/me/documents/{document_id}/content` | bounded download |
| extract | `POST /v1/me/documents/{document_id}/extract` | refusal is shown, not worked around |
| extraction | `GET /v1/me/documents/{document_id}/extraction` | draft; `confirmed_value_json` is null |
| confirm | `POST /v1/me/documents/{document_id}/confirm` | exact DOC7 body |
| notifications | `GET /v1/me/notifications`, `POST …/{notification_id}/read` | version-checked |
| messages | `GET /v1/me/messages` | |
| history | `GET /v1/me/history` | |
| doctor patients | `GET /v1/doctor/patients` | |
| review queue | `GET /v1/doctor/assignments/{assignment_id}/assessments` | D2 |
| record review | `POST /v1/assessments/{assessment_id}/reviews` | state+version CAS |
| follow-up | `POST /v1/assessments/{assessment_id}/follow-up` | prescription `EDUCATIONAL_DEMO` |
| **scientific read** | `GET /v1/doctor/assessments/{assessment_id}/scientific-read` | `?language=` optional |
| verified visit | `POST /v1/doctor/verified-visits` | doctor-initiated enrolment |
| invitation | `POST /v1/doctor/visits/{visit_id}/patient-invitations` | 24 h TTL |
| register | `POST /v1/patients/register` | needs a live invitation code |
| link | `POST /v1/patients/link` | |
| provisioning | `POST /v1/admin/doctors` | admin-only, one-time `temp_secret` |
| account status | `POST /v1/admin/accounts/{user_id}/status` | |

`tests/term1_dashboard/test_connected_ui.py::test_the_client_routes_match_the_served_operation_inventory`
reads the pin's OpenAPI inventory and asserts every `SERVED` capability is a
real served method+path. Adding a route to the dashboard without a served
operation fails that test.

Review vocabulary is the backend's, not invented: decisions
`ACCEPTED | REJECTED | REASSESSMENT_REQUESTED` with
`REVIEW_COMPLETE | OUT_OF_SCOPE | UNSUPPORTED_INPUT | DUPLICATE_OR_SUPERSEDED |
INPUT_CLARIFICATION_REQUESTED | DOCUMENT_CLARIFICATION_REQUESTED |
UPDATED_INFORMATION_REQUESTED`. Rationale is 1–500 characters, the follow-up
note 1–2000, and the prescription must be `{kind: "EDUCATIONAL_DEMO", items: 1–3 unique}`.

## 6. Scientific rendering rules

The doctor screen renders only what the envelope carries, and it never computes
a score, a share or an explanation. `values_are_fabricated` is handled in three
ways, and the third one matters:

| `values_are_fabricated` | `scientific_presentation` | what the screen does |
| --- | --- | --- |
| `true` | `PRESENTED_FABRICATED` | shows the values, labelled as fabricated test science, and says they are not a patient result |
| `false` | `PRESENTED_GENUINE` | shows the values under the genuine-provenance label |
| `null` | `WITHHELD_UNVERIFIED` | prints `null (unknown)`, withholds the presentation, and explains that provenance is unverified |
| — | `WITHHELD_NO_RESULT` | withholds, and says withholding does not mean "no result exists" |

`research_output: null` **always** wins over the provenance label: if there is
no authorized payload, nothing scientific is rendered even when the backend
claims a trusted upstream. The rendered score is the served value verbatim
(the pinned fixture score is `0.6547534606063192`); the SHAP shares are the
served `relative_magnitude`, whose definition string the screen prints next to
them.

The patient projection is **status-only** by contract: `research_output` is
`null` for every patient response, so the patient screens render status,
review state and the redaction notice — never a score.

Changing the language does not refetch: one envelope carries both renderings,
and the screen selects the current language from it. The test that proves this
asserts the mock's request count is unchanged across a language switch.

## 7. Failure and withholding matrix

| condition | what the user sees | what is *not* done |
| --- | --- | --- |
| 5xx / timeout / connection refused | "The backend could not be reached", with the code | no fixture, no retry loop, no cached substitute |
| 401 mid-session | the sign-in form, with the session cleared | no silent re-auth |
| 403 with a served code | the code and its capability, verbatim | no rewrite into a success |
| `ocr_inference_not_authorized` | the refusal, on the OCR screen and in the capability table | no OCR-driven inference path exists in the client |
| 409 on a review | the conflict, with the version that moved | no automatic re-submit |
| 409 on a notification read | "the server changed it first" | no blind overwrite |
| poll overrun | "the backend still reports a non-terminal state" | the poll does **not** report an outage, and does not invent an end state |
| `UNSUPPORTED_TEMPLATE` | "the template is not supported for intake" | no guessed values |
| temporary password | only the password form, no navigation | no other screen is reachable |

## 8. What is still missing (exact dependencies)

UI-R2 is wired against the pin; these are the parts the pin does **not** serve,
and they are named here rather than hidden:

1. **D5-D / D4 execution that persists the D3 receipt.** The scientific envelope's
   `current_result_id` is the join point; until D4 lands, `evidence_basis` on the
   served deployment is `no_scientific_payload` and the screen withholds.
2. **IBEE-R2 trusted-upstream provenance.** Until R2 supplies the proof,
   `values_are_fabricated` stays `null` and every presentation is
   `WITHHELD_UNVERIFIED`. The client renders that state; it cannot create it.
3. **Patient Display B** (`PATIENT_DISPLAY_B_NOT_AUTHORIZED`). The patient
   scientific projection is status-only, and no frontend flag changes it.
4. **OCR → inference.** `input_mode=ocr_confirmed` is refused by scope
   (`ocr_inference_not_authorized`). The dashboard never offers it.
5. **Delivery of doctor→patient notifications** beyond the local notification
   service; the message surface is read-only on the patient side.

React and Flutter should treat (1) and (2) as **blocking** inputs to any
scientific screen: build against `scientific_presentation` and
`values_are_fabricated` as the only switches, and treat `null` as "withhold".

## 9. Verification

```bash
cd /home/user/CardioAssist-AI
python -m pytest tests/term1_dashboard/ -q      # 332 passed
```

`tests/term1_dashboard/test_connected_ui.py` (39 tests) drives the **real
Streamlit pages** with `AppTest` against `tests/term1_dashboard/mock_d5c.py`
and asserts on the requests the mock actually received. One of them compares the
mock's scientific payload key-for-key with the pinned
`data/ibee/presentation_input.json`, so a lookalike shape cannot pass:

* login decides the role; no role selector exists in connected mode, and a
  patient session cannot read a doctor route (403);
* the manual form, the profile PATCH, the review, the follow-up, the
  notification read and the OCR confirm are the exact served bodies;
* polling walks a live status without inventing a terminal one;
* OCR refusal/unsupported states, all three provenance states, and
  `WITHHELD_NO_RESULT` render truthfully;
* a language switch issues zero new requests;
* 5xx, 401, 409 and a dead server never yield fixture content;
* sign-out clears the session; a temporary password reaches only the password
  form;
* both languages and directions (ltr/rtl) render, with `lang`/`dir` set;
* no password literal, log call or file write exists in the connected sources,
  and no score arithmetic exists anywhere in the connected path — the screen
  prints the served `calibrated_research_score` and the served
  `shap.attributions`, and computes no relative share of its own.

Browser evidence: `screenshots/connected/` holds 20 captures taken with a real
headless Chromium against a running Streamlit server and the mock deployment —
sign-in, all nine patient screens, the Arabic pass, sign-out, the three doctor
screens, a recorded review, the scientific values, the withholding state from a
`--withheld` backend, and admin provisioning. `INDEX.md` there names the
deployment behind each one.

## 10. What changed in the transport while wiring this

Wiring against the pin found real defects in the prepared layer, all fixed here:

* the D2 review-queue route did not exist (`client.review_queue` called a method
  that was never defined) — added as a served capability;
* doctor provisioning omitted the required `temp_password_policy`, so every
  create would have been a 400;
* a spent poll raised `UpstreamUnavailable`, which the screen then rendered as
  "the backend could not be reached" while the backend had answered correctly
  every time — it is now `PollIncomplete`, carrying the last served state, and
  the screen says "still running";
* `Connection` had no `status`, so the identity card printed a hard-coded
  `ACTIVE` before any session existed — it now prints the status `/v1/auth/me`
  reported, or an em dash;
* the OCR confirm step sent whatever `confirmed_value_json` the extraction
  carried, but that member is **null** in the served draft until the patient
  confirms — the screen now asks for the five values (pre-filled from the typed
  draft value) and a reason for each missing one, and refuses an incomplete or
  non-numeric entry instead of sending it.

## 11. Final assembly (this pass): what it added

| Area | Change | Where |
| --- | --- | --- |
| Patient route | `patient.scientific_read` declared `PENDING_D5_D` (GET, `/v1/me/assessments/{assessment_id}/scientific-read`), added to `CAPABILITY_ORDER` and `D5C_DEPENDENCIES` | `transport/capabilities.py` |
| Transport | `patient_scientific_read(..., route_available=)` with a body-tolerant read; `ReturnedBodyError` distinguishes "not a document" from "backend down"; `create_assessment_with_body` for the OCR XOR | `transport/base.py` |
| Contract | `assessment_body(..., ocr_source=)` — `manual` ⇒ `panel_input` and no `ocr_source`; `ocr_confirmed` ⇒ identity-only `ocr_source` and **no** `panel_input`; feature values beside the identities are refused | `transport/contract.py` |
| Consumer | `views/patient_science.py`: classification of the two permitted shapes, R2 renderer (score, overall, five cards, LIME, provenance, review, parity), refusal renderer, status-only renderer | new module |
| Vendored contract | byte-identical IBEE-R2 `patient_b.schema.json` **and** `presentation.schema.json` + `SOURCES.json` provenance | `term1_dashboard/data/ibee/patient_b_v2/` |
| UI | patient nav `My research explanation` + `patient_science_screen`; confirmed-extraction panel submitting an OCR-confirmed assessment | `views/connected.py` |
| i18n | 55 new keys, EN + Egyptian Arabic (657 total) | `i18n/catalog.py` |
| Dependencies | `jsonschema>=4.20,<5` (absent ⇒ the consumer refuses every scientific document rather than rendering an unvalidated one) | `requirements.txt` |
| Mock | `/v1/me/assessments/{id}/scientific-read` in nine modes + `--patient-science` flag; bilingual R2 fixture labelled `MOCK/TEST ARTIFACT` | `tests/…/mock_d5c.py` |
| Tests | 35 consumer + 16 screen + 14 OCR-flow = 65 new; **397 passed** in `tests/term1_dashboard` | `tests/term1_dashboard/` |
| Evidence | 7 captures, EN + ar-EG five-card science, status-only, refusal, doctor read | `evidence/patient_b_v2/` |

Two defects found and fixed while wiring this, both worth naming because they
would have shipped silently:

* the status-only shape initially fell through a loose check — any document with a
  `patient_display_state` was trusted. It now validates against IBEE-R2's own
  `presentation.schema.json`, so a smuggled score, feature card or binding id is
  refused, and a *doctor* projection of the same schema is refused outright;
* the patient navigation label initially reused the doctor's **"Scientific
  read"**, so `_goto(app, "Scientific read")` in the doctor tests landed on the
  patient screen; the patient entry is now **"My research explanation"**
  (`شرحي البحثي`);
* the patient-B mock score was defined as `FIXTURE_SCORE`, shadowing the doctor
  fixture's constant and silently changing the doctor payload — renamed
  `PATIENT_B_FIXTURE_SCORE`.

Also fixed: the refusal explanation was being emitted inside an unclosed
`ui.kv` HTML wrapper, so the sentence the patient needs was nested out of the
visible page. It is now a plain Markdown block before the key/value list.
