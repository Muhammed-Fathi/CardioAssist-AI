# Flutter patient app — integration handoff

Target: the **patient** experience. Registration, login, assignment selection, health profile,
manual entry, report upload, OCR confirmation, assessment submission, result/status, notifications,
history.

Everything below was executed against the running backend at
`1e5ada7` / migration head `20261202_10`. JSON blocks are **actual observed responses**.

Related: `API_ENDPOINT_MATRIX.md`, `LIMITATIONS_AND_PENDING_AI.md` (AI boundary, fixtures),
`DEMO_SCENARIOS.md` (walkthrough).

---

## 1. Base URL and configuration

```dart
// lib/config.dart
const String apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);
```

```bash
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

## 2. Emulator and device connectivity — the usual blocker

`127.0.0.1` inside an emulator is the **emulator's own** loopback, not your computer. Start the
backend so it listens on all interfaces and use the address that reaches the host:

```bash
python delivery/term1-shell/scripts/run_demo_backend.py --host 0.0.0.0 --port 8000
```

| Target | Base URL | Notes |
| --- | --- | --- |
| Android emulator (AVD) | `http://10.0.2.2:8000` | standard host alias |
| iOS simulator (macOS) | `http://127.0.0.1:8000` | shares the host loopback |
| Physical device, same Wi-Fi | `http://<host-LAN-IP>:8000` | host firewall must allow the port on the private network |
| Flutter web (debug) | `http://127.0.0.1:8000` | needs backend CORS — see §3 |
| Desktop (Linux/macOS/Windows) | `http://127.0.0.1:8000` | direct |

Android blocks cleartext HTTP by default. For local development only:

```xml
<!-- android/app/src/main/AndroidManifest.xml -->
<application
    android:usesCleartextTraffic="true"   ... >
```

Better, scope it to the debug flavour (`android/app/src/debug/AndroidManifest.xml`) and never ship
it in a release build. iOS needs an ATS exception for cleartext in `Info.plist` for the same
reason, also debug-only.

There is no TLS in this environment. Do not point a device at a public address.

## 3. CORS (only matters for Flutter web)

The backend sends **no CORS headers**. Native Flutter (Android/iOS/desktop) is unaffected — it is
not a browser and ignores CORS. If you run `flutter run -d chrome`, you will be blocked; use a
platform target, or serve the app from the same origin as the API through a reverse proxy. Do not
ask the frontend to change backend CORS policy (see `REACT_INTEGRATION.md` §2).

## 4. Registration (invitation-driven)

Patients cannot self-register. A doctor issues a single-use **access code**, the patient enters it
with their synthetic identifier and chooses a password.

### 4.1 Register

```http
POST /v1/patients/register
Content-Type: application/json
Idempotency-Key: register-9f2a11   (required)
```

```json
{
  "access_code": "iPsInJ-X4WgFpifCiLnPqj1EpUcXWfspMZhB24OJchQ",
  "identifier": "DEMO-ID-15386",
  "email": "demo.patient.9f2a11@cardioassist.local",
  "password": "demo patient password 9f2a11",
  "consent_ack": true
}
```

`201` — the patient is logged in immediately:

```json
{
  "contract_version": "v1",
  "user_id": "3e7b1998-6cc1-4693-9de1-676098459caf",
  "patient_id": "785c688f-2bc7-4f63-9910-a185d696506b",
  "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
  "session_id": "c14e257a-c449-439c-8ef4-f99598d0a7f3",
  "session_token": "FvRnraB8if8wrjtp6YKHMRd-BAiqiz56DRdZ_KA7KJg",
  "expires_at": "2026-12-05T04:41:55.702947Z",
  "subject_label": "DEMO-SUBJECT-15BE3863"
}
```

Rules that will otherwise surface as confusing errors:

- `identifier` must match `DEMO-ID-\d{3,6}` → otherwise `422 invalid_demo_identifier`.
- `email` must be a synthetic `@cardioassist.local` address → otherwise `422`.
- `password` ≥ 12 bytes; no composition rules.
- `consent_ack` must be `true`.
- The access code is **single use**: a second registration with the same code returns
  `401 invalid_invitation`. Do not retry a registration with a new `Idempotency-Key` — retry with
  the **same** key instead (that replays the original `201`).
- No email is sent. Nothing is verified by mail.

### 4.2 Existing patient joining a second doctor

```http
POST /v1/patients/link
Authorization: Bearer <patient token>
Idempotency-Key: link-…   (required)
```

```json
{ "contract_version": "v1", "access_code": "…", "identifier": "DEMO-ID-15386", "accept_linking": true }
```

`200` on success. If the invitation was already consumed by registration, the observed answer is
`401 invalid_invitation` — correct behaviour, not a bug: registration already created the
assignment. A patient with one doctor never needs this call.

## 5. Login and sessions

```http
POST /v1/auth/login
{ "email": "demo.patient.9f2a11@cardioassist.local", "password": "demo patient password 9f2a11" }
```

`200`:

```json
{ "contract_version": "v1", "user_id": "3e7b1998-…", "role": "patient",
  "profile_id": "785c688f-2bc7-4f63-9910-a185d696506b",
  "session_token": "…", "expires_at": "2026-12-05T04:41:55.702947Z",
  "password_change_required": false }
```

- Send `Authorization: Bearer <session_token>` on every authenticated call.
- `401` → clear the token and show login. The code distinguishes the two cases:
  `authentication_required` (no `Authorization` header was sent) and `invalid_session` (unknown,
  expired or revoked token). `POST /v1/auth/refresh` rotates the session; the old token
  stops working immediately, so persist the new one before doing anything else.
- `POST /v1/auth/logout` revokes the current session; a subsequent call with that token is `401`.
- Token storage on device: `flutter_secure_storage` for a demo is fine, but treat it as demo-only
  until the security owner decides the real strategy.

## 6. Assignments

```http
GET /v1/me/assignments
Authorization: Bearer <patient token>
```

`200`:

```json
{
  "contract_version": "v1",
  "assignments": [
    { "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
      "doctor_label": "Dr Demo Example",
      "active": true,
      "assigned_at": "2026-12-04T20:41:55.701481Z",
      "revoked_at": null }
  ]
}
```

- Show `doctor_label` only — there is no doctor contact detail in this contract.
- A patient with several doctors picks the assignment before submitting an assessment; the
  `assignment_id` is required in the submission body.
- Withdraw one: `POST /v1/me/assignments/{assignment_id}/revoke` (Idempotency-Key required).
- Withdraw synthetic-demo consent: `POST /v1/me/consent/synthetic-demo/revoke` (Idempotency-Key
  required). Clinical writes are then refused until consent is re-established by the doctor flow —
  surface this as a deliberate, reversible-in-practice state, not an error.

## 7. Health profile — the exact panel

The clinical intake is a **closed** five-field panel, not a general form. Guessing field names is
the most common way to get a `422`.

| Field | Type | Allowed values | Unit token |
| --- | --- | --- | --- |
| `age` | number > 0 | any finite positive | `years` |
| `sex` | integer | `0` or `1` | — |
| `cp` (chest-pain type) | integer | `1`, `2`, `3`, `4` | — |
| `trestbps` (resting BP) | number > 0 | any finite positive | `mmHg` |
| `restecg` | integer | `0`, `1`, `2` | — |

Mandatory: `age`, `sex`, `cp`. Optional: `trestbps`, `restecg` — if omitted, supply a missing reason
for each omitted optional field, or the request is refused.

**Prohibited fields** (refused with `422 prohibited_clinical_field`, matched case-insensitively):
laboratory and outcome names such as `chol`, `fbs`, `thalach`, `exang`, `oldpeak`, `slope`,
`target`, `num`, `ca`, `thal`, identifiers (`id`, `name`, `mrn`, `patient_id`), wearable and
monitoring fields (`heart_rate_bpm`, `steps`, `spo2`, …), and echo columns. These are outside the
resting panel by design. Do not add them to the form.

Missing-reason vocabulary is closed: `not_provided`, `not_measured`, `not_available_at_time`,
`unknown`.

### 7.1 Read the profile (documented empty state first)

```http
GET /v1/me/health-profile
Authorization: Bearer <patient token>
```

Before the patient has entered anything, `404`:

```json
{ "contract_version": "v1",
  "error": { "code": "health_profile_not_found", "message": "The health profile was not found." } }
```

Treat that as "no data yet", not as a failure. Once a version exists, `200` returns the active
version (same shape as the `PATCH` response below).

### 7.2 Create or update

```http
PATCH /v1/me/health-profile
Authorization: Bearer <patient token>
Idempotency-Key: profile-…   (required)
```

```json
{
  "contract_version": "v1",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "units": { "age": "years", "trestbps": "mmHg" },
  "missing_reasons": {}
}
```

`200`:

```json
{
  "contract_version": "v1",
  "health_profile_id": "55f60e6c-550e-4076-b9c6-774bb9894815",
  "version_number": 1,
  "status": "COMPLETE",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "schema_version": "term1.c2.profile/v1",
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "units": { "age": "years", "trestbps": "mmHg" },
  "missing_reasons": {},
  "provenance": { "source_contract_version": "term1.c2.intake/v1",
                  "source_kind": "synthetic_demo_patient_manual" },
  "profile_sha256": "f8a81158e75432bc8618264b473bf540936c867a8277d002d782fb87821e1dd1",
  "created_at": "2026-12-04T20:41:55.885056Z"
}
```

Behaviour to build around:

- The profile is **immutable per version**: each accepted `PATCH` creates `version_number + 1` and
  supersedes the previous one. `inputs` are **merged** into the active version, so a partial update
  is legitimate.
- `status` is `COMPLETE` only when all five fields are present and valid; otherwise `DRAFT`.
  Submission to assessment requires a `COMPLETE`-capable profile.
- Optional compare-and-swap: send `expected_version_number` to fail with `409` if another device
  changed the profile since you read it. Recommended when you show an edit form.
- A reason supplied for a field you also send a value for → `422 missing_reason_mismatch`.

## 8. Assessment submission

```http
POST /v1/assessments
Authorization: Bearer <patient token>
Idempotency-Key: assess-…   (required)
```

```json
{
  "contract_version": "v1",
  "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
  "health_profile_id": "55f60e6c-550e-4076-b9c6-774bb9894815",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "input_mode": "manual",
  "panel_input": {
    "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
    "units": { "age": "years", "trestbps": "mmHg" },
    "missing_reasons": {}
  }
}
```

`201` — **this is what you will see in this environment**:

```json
{
  "contract_version": "v1",
  "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
  "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
  "health_profile_id": "55f60e6c-550e-4076-b9c6-774bb9894815",
  "snapshot_id": "44b3150b-7429-4122-b6ce-1dacaf639774",
  "snapshot_sha256": "7ab952a97bb6582a07ee7db02cdbb28de8d5702b644ddcc5682d6b7479eea4e3",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "source_contract_version": "term1.c2.intake/v1",
  "source_kind": "synthetic_demo_patient_manual",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "attempt_id": "1298ea3e-255e-4ba5-83e1-0ff924215dfe",
  "review_state": "NOT_REVIEWED",
  "created_at": "2026-12-04T20:41:55.891402Z"
}
```

- `input_mode` is a strict XOR: `manual` or `ocr_confirmed`. In this environment `ocr_confirmed`
  fails closed with `403 ocr_inference_not_authorized`.
- `ocr_source` must be `null`/absent — any value fails closed the same way.
- The snapshot is immutable. Re-submitting with a changed profile creates a **new** assessment; it
  never edits the old one.
- Retries must reuse the same `Idempotency-Key` so a dropped connection cannot create two
  assessments.

### 8.1 The result screen

`INFERENCE_UNAVAILABLE` with `reason_code: "real_ai_not_authorized"` means: **recorded, no score,
nothing broken.** Show a confirmation ("Your assessment was submitted") plus the inputs and the
review state. Do not show a score, a risk percentage, a colour-coded gauge, or a "—" placeholder
where a number belongs — a patient will read all of those as a result.

For the fully-realised screen (planned response with scores and explanations), use the labelled
**development fixtures** in `LIMITATIONS_AND_PENDING_AI.md` §4 and keep the real response shape
(`research_output` populated) in your models so the switch needs no UI work later.

### 8.2 Status polling

```http
GET /v1/me/assessments                     (cursor-paginated list, status only)
GET /v1/assessments/{assessment_id}        (patient projection, status only)
```

Patient projection (`200`) — deliberately narrower than the doctor's:

```json
{
  "contract_version": "v1",
  "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "created_at": "2026-12-04T20:41:55.891402Z",
  "review_state": "NOT_REVIEWED",
  "research_output": null
}
```

Status vocabulary and UI mapping (identical to `REACT_INTEGRATION.md` §6.1, shown from the patient's
point of view):

| `status` | Patient-facing text |
| --- | --- |
| `INPUT_VALIDATED` | "Submitted" |
| `INFERENCE_RUNNING` | "Being assessed" |
| `INFERENCE_UNAVAILABLE` | "Recorded. No result is produced in this environment." |
| `INFERENCE_ABSTAINED` | "Incomplete data — update your health profile" |
| `INFERENCE_ERROR` | "Temporarily unavailable — try again later" |
| `INFERENCE_SUCCEEDED` / `PENDING_REVIEW` | show result only if `research_output` is present, with its limitations verbatim |

`research_output` will be `null` until the real-model track lands. When it is a non-null object,
render it **with its limitation text**, never as a diagnosis.

## 9. Notifications, messages, history

```http
GET /v1/me/notifications
GET /v1/me/messages
GET /v1/me/history
```

All three are cursor-paginated `{"items": [...], "next_cursor": null}`. On a fresh account all are
`200` with `items: []` — the empty state is normal, not an error.

```json
{ "contract_version": "v1", "items": [], "next_cursor": null }
```

Mark one read (Idempotency-Key required, optimistic CAS):

```http
POST /v1/me/notifications/{notification_id}/read
{ "contract_version": "v1", "expected_version": 0 }
```

Notifications are produced by doctor review and follow-up, so none exist until the real-model track
allows a review. Build the screens; expect emptiness.

History items are the same shape as the clinician side:

```json
{ "contract_version": "v1",
  "items": [ { "kind": "ASSESSMENT",
               "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
               "status": "INFERENCE_UNAVAILABLE",
               "review_state": "NOT_REVIEWED",
               "created_at": "2026-12-04T20:41:55.891402Z" } ],
  "next_cursor": null }
```

## 10. Report upload and OCR confirmation — blocked, build the flow anyway

The document endpoints exist but need the operator OCR worker (a separate process with its own IPC
token). Without it they fail closed with `503 worker_unavailable`.

When a worker is running, the intended flow is:

1. `POST /v1/me/documents` — **multipart/form-data**, not JSON:

   | Part | Value |
   | --- | --- |
   | `contract_version` | `v1` |
   | `document_kind` | `RESTING_CARDIAC_DEMO_REPORT` or `UNRELATED_LAB_DEMO_REPORT` |
   | `fixture_template_id` | `CAI-DEMO-RESTING-CARDIAC-REPORT-V1` or `CAI-DEMO-UNRELATED-LABS-V1` |
   | `file` | the file bytes |

   Caps: 5 MiB per file, 6 MiB raw multipart body, 64 KiB of non-file fields. `201` puts the
   document in `PENDING_SCAN`. Only fabricated demo documents are accepted by design — real
   reports are refused.

2. `POST /v1/me/documents/{document_id}/extract` (Idempotency-Key required) → creates an
   extraction version (`PENDING_SCAN` → `EXTRACTED`).
3. `GET /v1/me/documents/{document_id}/extraction` → read extracted fields.
4. `POST /v1/me/documents/{document_id}/confirm` with
   `{contract_version, extraction_id, extraction_version, confirmed_inputs, units,
   missing_reasons, confirm_fabricated_demo_inputs}` (Idempotency-Key required) → `EXTRACTED` →
   `CONFIRMED`. The patient sees and edits every value before confirming; nothing is applied
   silently.
5. Only after a confirmation may an assessment use `input_mode: "ocr_confirmed"` — and that path is
   itself behind the AI authorization barrier today (`403 ocr_inference_not_authorized`).

Flutter guidance: use `package:http`'s `MultipartRequest` (or `dio`'s `FormData`), set the
`Idempotency-Key` header on the request (not as a form field), and handle `413`/`415` explicitly.
Treat the whole flow as feature-flagged off in this environment; label it in the UI as unavailable
rather than failing at the last tap.

## 11. Rate limits — this will hit you while testing

The service rate-limits **by source address**, so everything you run from the emulator (or the same
machine) shares one counter. Observed behaviour:

| Call | Limit | Response |
| --- | --- | --- |
| `POST /v1/patients/register`, `POST /v1/patients/link` | 5 **failed** attempts / 15 min | `429 rate_limited`, `Retry-After: 900` |
| `POST /v1/auth/login` (per account) | 5 failures / 15 min | `429 rate_limited`, `Retry-After: 900` |
| `POST /v1/me/password`, `POST /v1/me/assignments/{id}/revoke` | same bucket pattern | `429` |

```http
HTTP/1.1 429 Too Many Requests
retry-after: 900

{ "contract_version": "v1",
  "error": { "code": "rate_limited", "message": "Too many attempts. Retry later." } }
```

Practical consequences while building the app:

- A wrong test access code counts as a failure. Five of those lock registration for 15 minutes for
  **everything** on that machine — including a colleague's run from the same laptop.
- `flaky` registration during development is usually this, not the invitation. Read `error.code`
  before assuming the code is bad.
- Honour `Retry-After`; do not retry in a loop (that extends the impression of a broken backend and
  cannot succeed).
- To clear it immediately, restart on a fresh disposable database:
  `python delivery/term1-shell/scripts/setup_demo.py --reset`.

## 12. Errors, retries, connectivity

Error shape and the status→meaning table are the same as `REACT_INTEGRATION.md` §9. Flutter
specifics:

```dart
class ApiException implements Exception {
  ApiException(this.statusCode, this.code, this.message);
  final int statusCode; final String code; final String message;
}
```

- Wrap `http` calls in a client that adds `Authorization`, `Content-Type` and, for state-changing
  calls, `Idempotency-Key`.
- `SocketException` / timeouts mean the backend is unreachable — check §2 (emulator alias, `--host
  0.0.0.0`, firewall) before blaming the API.
- Retry only idempotent reads automatically. For writes, retry **only** with the same
  `Idempotency-Key`; never mint a new one for a retry.
- On `401`, clear the stored token and route to login. Never retry a `401` in a loop.
- `429` carries `Retry-After`; honour it and disable the button meanwhile.

## 13. Suggested screen map

| Screen | Calls |
| --- | --- |
| Register (access code) | `POST /v1/patients/register` |
| Login | `POST /v1/auth/login` → `GET /v1/auth/me` |
| Choose doctor | `GET /v1/me/assignments` |
| Health profile (view/edit) | `GET`/`PATCH /v1/me/health-profile` |
| Manual entry | `PATCH /v1/me/health-profile` (partial merge) |
| Report upload (flagged off) | `POST /v1/me/documents` (multipart) |
| OCR confirmation (flagged off) | `…/extract`, `…/extraction`, `…/confirm` |
| Submit assessment | `POST /v1/assessments` |
| Result / status | `GET /v1/assessments/{id}` |
| Notifications | `GET /v1/me/notifications`, `POST …/{id}/read` |
| Messages | `GET /v1/me/messages` |
| History | `GET /v1/me/history` |

## 14. Checklist before the meeting

- [ ] Runs on an Android emulator against `http://10.0.2.2:8000` (cleartext allowed in debug only).
- [ ] Registration with a real access code succeeds and lands logged-in.
- [ ] `GET /v1/me/health-profile` on a new account shows the empty state, not an error.
- [ ] The panel form cannot submit a prohibited field, and shows a clear message for `cp`/`sex`/
      `restecg` ranges.
- [ ] Assessment submission shows the honest "recorded, no score" state.
- [ ] Results screen is driven by the fixture shape from `LIMITATIONS_AND_PENDING_AI.md` §4 behind
      a flag that is off in this environment.
- [ ] Notifications/messages/history render their empty states.
- [ ] Upload flow is present but clearly unavailable without the operator worker.
- [ ] Retry logic reuses `Idempotency-Key`.
- [ ] A `429 rate_limited` shows a "try again in N minutes" state, not a generic error.
