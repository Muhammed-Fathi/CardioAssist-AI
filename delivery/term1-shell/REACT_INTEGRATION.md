# React clinician app — integration handoff

Target: the **doctor** experience. Login, doctor profile, verified visit + invitation, assigned
patients, assessment states, review, follow-up, history.

Everything below was executed against the running backend at
`1e5ada7` / migration head `20261202_10`. JSON blocks are **actual observed responses**
(identifiers shortened where irrelevant); nothing is invented.

Related: `API_ENDPOINT_MATRIX.md` (all 45 operations), `LIMITATIONS_AND_PENDING_AI.md` (the AI
boundary and fixtures), `DEMO_SCENARIOS.md` (walkthrough).

---

## 1. Base URL and configuration

```ts
// src/config.ts
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
```

- Local backend from `scripts/run_demo_backend.py`: `http://127.0.0.1:8000`.
- Every path in this document is relative to that base and starts with `/v1/`.
- There is no API version prefix beyond `/v1` and no trailing-slash variant: the service runs
  with `redirect_slashes=False`, so `/v1/auth/login/` is a **404**, not a redirect. Always use the
  exact path from `openapi.json`.
- `GET {base}/openapi.json` needs no auth; use it to generate types (`openapi-typescript`,
  `orval`) rather than hand-writing them.

## 2. CORS — read this before you start the dev server

**The backend sends no CORS headers.** There is no `CORSMiddleware` in `backend/app/main.py`, and
the served API is intended to be called by same-origin or non-browser clients.

Observed:

```text
$ curl -s -D - -o /dev/null http://127.0.0.1:8000/openapi.json -H "Origin: http://localhost:5173"
HTTP/1.1 200 OK
content-type: application/json          ← no access-control-allow-origin
```

Consequences, in order of preference:

1. **Use the Vite dev proxy (recommended).** Requests become same-origin, no CORS at all:

   ```ts
   // vite.config.ts
   export default defineConfig({
     server: {
       proxy: { "/v1": { target: "http://127.0.0.1:8000", changeOrigin: false },
                "/openapi.json": { target: "http://127.0.0.1:8000" } },
     },
   });
   ```

   Then `VITE_API_BASE_URL=""` and call `/v1/...`. For production builds, serve the SPA from the
   same origin as the API (or a reverse proxy that does).

2. **Non-browser clients are unaffected** — Flutter, Postman, `curl`, and Node-based tests all work
   directly against the base URL.

Do **not** work around this by disabling web security in the browser, and do not add permissive
CORS to the backend as part of frontend work: that changes the served security posture and is a
backend decision (`backend/app/main.py` is owned elsewhere).

## 3. Authentication

### 3.1 Doctor login

```http
POST /v1/auth/login
Content-Type: application/json
```

```json
{ "email": "demo.doctor.a1b2c3@cardioassist.local", "password": "demo doctor password a1b2c3" }
```

`200`:

```json
{
  "contract_version": "v1",
  "user_id": "cba14a3b-e5c8-4f03-9d02-5e80cf5a48cd",
  "role": "doctor",
  "profile_id": "d6e1c259-73dc-43c3-b069-0d3bd49f1d30",
  "session_token": "Do3kf5chK0OdNMCwKRaq4IwFPI_myHUd6tsG8h8mKn0",
  "expires_at": "2026-12-05T04:41:54.654161Z",
  "password_change_required": false
}
```

- `session_token` is opaque; send it as `Authorization: Bearer <token>` on every subsequent call.
  It is not a JWT — do not parse it, do not assume claims.
- `expires_at` is UTC ISO-8601 with a `Z`. Sessions last six hours in the observed default.
- **`password_change_required: true`** means the doctor still has the admin-issued one-time
  password. Route them to the change-password screen first; every other clinical call will be
  refused until the password is changed.

Wrong password — deliberately generic, so it cannot be used to enumerate accounts:

```json
{ "contract_version": "v1",
  "error": { "code": "invalid_credentials", "message": "Authentication failed." } }
```

`429` on repeated failures carries `Retry-After`; honour it.

### 3.2 First-login password change

```http
POST /v1/me/password
Authorization: Bearer <temp token>
```

```json
{ "current_password": "<temp_secret from the admin>", "new_password": "a new long password" }
```

`200`:

```json
{
  "contract_version": "v1",
  "user_id": "cba14a3b-e5c8-4f03-9d02-5e80cf5a48cd",
  "changed_at": "2026-12-04T20:41:55.348642Z",
  "password_change_required": false,
  "revoked_other_sessions": 0
}
```

Minimum length is a bytes check (≥ 12 bytes in the observed policy); there is no
composition rule. After changing, **log in again** to get a token with full rights.

### 3.3 Session lifecycle

| Call | Purpose | Notes |
| --- | --- | --- |
| `GET /v1/auth/me` | who am I | returns `role`, `status`, `profile_id`, `password_change_required` |
| `POST /v1/auth/refresh` | rotate token | old token is revoked; store the new one |
| `POST /v1/auth/logout` | revoke current session | empty or absent body is accepted |
| `GET /v1/me/sessions` | list own sessions | each row has `current`, `active`, `revoked_at` |
| `DELETE /v1/me/sessions/{session_id}` | revoke one | someone else's id → `404` |

`GET /v1/auth/me` (`200`):

```json
{ "contract_version": "v1", "user_id": "51630fb4-…", "role": "admin",
  "status": "ACTIVE", "profile_id": null, "password_change_required": false }
```

If `status` is not `ACTIVE`, stop and show a "contact administrator" state — disabled accounts are
refused on every authenticated call.

### 3.4 Token storage in the SPA

The demo has no HTTPS. If you add token persistence, use `sessionStorage` (not `localStorage`) and
treat it as a demo-only choice; a real deployment needs a cookie or in-memory strategy decided by
the security owner, not by this package.

## 4. Verified visit and invitation

A doctor can only invite a patient they have attested a prior in-person visit for. The identifier
is **synthetic**: `DEMO-ID-` followed by 3–6 digits. Anything else is refused with
`422 invalid_demo_identifier`.

### 4.1 Attest a visit

```http
POST /v1/doctor/verified-visits
Authorization: Bearer <doctor token>
Idempotency-Key: visit-7f3c1a   (required)
```

```json
{
  "visit_ref": "VISIT-8A5E76",
  "subject_identifier": "DEMO-ID-15386",
  "asserted_visit_at": "2026-11-25T10:00:00Z",
  "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO"
}
```

`201`:

```json
{
  "contract_version": "v1",
  "visit_id": "6c49bbd1-dd4d-4b52-8d4c-f8bc8b8225db",
  "visit_ref": "VISIT-8A5E76",
  "subject_label": "DEMO-SUBJECT-15BE3863",
  "asserted_visit_at": "2026-11-25T10:00:00.000000Z",
  "attested_at": "2026-12-04T20:41:55.524549Z",
  "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO"
}
```

`subject_label` is a stable, non-reversible display label — show **that**, never the raw
identifier, anywhere in the UI.

A replay with the same `Idempotency-Key` and the same body returns the same `visit_id` with `201`
and creates nothing new.

### 4.2 Issue the invitation

```http
POST /v1/doctor/verified-visits/{visit_id}/invitations
Authorization: Bearer <doctor token>
Idempotency-Key: invite-7f3c1a   (required)
```

```json
{ "subject_identifier": "DEMO-ID-15386" }
```

Optional: `"ttl_seconds"` (3600–259200; default 86400).

`201`:

```json
{
  "contract_version": "v1",
  "invitation_id": "cae65695-ac83-45ac-9458-beeb73f95183",
  "visit_id": "6c49bbd1-dd4d-4b52-8d4c-f8bc8b8225db",
  "status": "ACTIVE",
  "issued_at": "2026-12-04T20:41:55.531025Z",
  "expires_at": "2026-12-05T20:41:55.531032Z",
  "consumed_at": null,
  "revoked_at": null,
  "attempt_count": 0,
  "max_attempts": 5,
  "access_code": "iPsInJ-X4WgFpifCiLnPqj1EpUcXWfspMZhB24OJchQ"
}
```

**`access_code` is returned exactly once.** Store it in component state, show it to the doctor to
hand to the patient, and make that screen explicit that it cannot be retrieved later
(`GET /v1/doctor/invitations/{id}` never returns it). One live invitation per visit.

| Invitation state | Meaning | UI |
| --- | --- | --- |
| `ACTIVE` | usable until `expires_at` | show code + expiry countdown |
| `CONSUMED` | patient registered | show assigned patient instead |
| `REVOKED` | withdrawn by the doctor | offer a new invitation |
| expired (`expires_at` passed, still `ACTIVE`) | refused on use | offer a new invitation |

`POST /v1/doctor/invitations/{invitation_id}/revoke` (Idempotency-Key required) → `200`.

## 5. Assigned patients

```http
GET /v1/doctor/patients
Authorization: Bearer <doctor token>
```

`200`:

```json
{
  "contract_version": "v1",
  "items": [
    { "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
      "patient_label": "DEMO-SUBJECT-15BE3863", "active": true }
  ],
  "next_cursor": null
}
```

Paginated with `?cursor=` and `?limit=`. Pass `next_cursor` back verbatim; `null` means the end.

Doctor-initiated revocation of an assignment:

```http
POST /v1/doctor/assignments/{assignment_id}/revoke
Authorization · Idempotency-Key required
{ "reason_code": "TREATMENT_COMPLETE" }
```

`200`; the assignment then reports `active: false, revoked_at: …` and disappears from this list.

## 6. Assessment states — what the clinician screen must handle

```http
GET /v1/doctor/assignments/{assignment_id}/assessments
Authorization: Bearer <doctor token>
```

```http
GET /v1/assessments/{assessment_id}
Authorization: Bearer <doctor token>     (patient sees a narrower projection of the same route)
```

The **doctor** projection (`200`) is the full record:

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
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "units": { "age": "years", "trestbps": "mmHg" },
  "missing_reasons": {},
  "attached_documents": [],
  "review_state": "NOT_REVIEWED",
  "review_version": 0,
  "research_output": null,
  "created_at": "2026-12-04T20:41:55.891402Z"
}
```

### 6.1 `status` values and what each means for the UI

| `status` | Meaning today | Review allowed? | UI |
| --- | --- | --- | --- |
| `INPUT_VALIDATED` | snapshot accepted, about to run | no | "preparing…" |
| `INFERENCE_RUNNING` | inference in flight | no | spinner with a stop/back affordance |
| `INFERENCE_UNAVAILABLE` | **the state you will actually see** — no score, reason in `reason_code` | **no** | see 6.2 |
| `INFERENCE_ABSTAINED` | panel too incomplete for the model | no | "complete the missing fields" |
| `INFERENCE_ERROR` | worker/artifact problem | no | "temporarily unavailable, retry" |
| `INFERENCE_SUCCEEDED` | result stored (real-model track only) | **yes** | result screen |
| `PENDING_REVIEW` | result stored and queued for review | **yes** | review CTA |

`reason_code` is nullable and closed: `real_ai_not_authorized`, `optional_panel_field_missing`,
`worker_error`, `malformed_worker_response`, `artifact_integrity_failed`, `lease_expired`,
`authorization_withdrawn`.

### 6.2 How to render `INFERENCE_UNAVAILABLE` honestly

Show the inputs the patient submitted, the review state, and a neutral explanation — for example
"Assessment recorded. The research model is not enabled in this environment, so no score is
available." Do **not** render an empty result card, a placeholder probability, or a disabled score
that implies a number exists. Do not style this as a system error: nothing failed.

### 6.3 Review — build it, gate it

```http
POST /v1/assessments/{assessment_id}/reviews
Authorization: Bearer <doctor token>
Idempotency-Key: review-1   (required)
```

```json
{
  "contract_version": "v1",
  "expected_review_state": "NOT_REVIEWED",
  "expected_review_version": 0,
  "decision": "ACCEPTED",
  "reason_code": "REVIEW_COMPLETE",
  "rationale": "Reviewed the recorded panel values with the patient."
}
```

- `decision`: `ACCEPTED` | `REJECTED` | `REASSESSMENT_REQUESTED`.
- `reason_code` is a **closed** per-decision vocabulary, not free text:
  - `ACCEPTED` → `REVIEW_COMPLETE`
  - `REJECTED` → `OUT_OF_SCOPE`, `UNSUPPORTED_INPUT`, `DUPLICATE_OR_SUPERSEDED`
  - `REASSESSMENT_REQUESTED` → `INPUT_CLARIFICATION_REQUESTED`,
    `DOCUMENT_CLARIFICATION_REQUESTED` (+ the remaining closed set in
    `backend/app/term1_c3_doctor_workflow/constants.py`)
- `expected_review_state`/`expected_review_version` are a compare-and-swap. Send what you read;
  a mismatch returns `409` and you must re-read.
- `rationale`: 1–500 characters. `additionalProperties` is `false` — an extra field is a `422`.

In this environment a correct request still returns `409 review_transition_conflict`, observed:

```json
{ "contract_version": "v1",
  "error": { "code": "review_transition_conflict",
             "message": "The requested review transition is not permitted." } }
```

That is the AI barrier: a review needs a durable result row, and no result row can be created while
real-model activation is unauthorized. Enable the review form only when `status` is
`INFERENCE_SUCCEEDED` or `PENDING_REVIEW`; show "waiting for a completed result" otherwise.

On success (`201`) the response carries `review_id`, `decision`, `effective_state`,
`review_version: 1`, `status: "PENDING_REVIEW"`, `recorded_at`.

### 6.4 Follow-up (after a review)

```http
POST /v1/assessments/{assessment_id}/follow-up
Authorization · Idempotency-Key required
```

```json
{
  "contract_version": "v1",
  "review_id": "<review_id from the 201 above>",
  "note": "Educational summary of the recorded values; discuss at the next visit.",
  "prescription_json": null
}
```

`prescription_json` accepts `null`, or an **educational demo** object only
(`{"kind": "EDUCATIONAL_DEMO", "items": [...]}`, 1–3 unique items). It is not a prescription.
Because it needs a `review_id`, it is unreachable in this environment — same barrier.

## 7. History

```http
GET /v1/doctor/assignments/{assignment_id}/history
Authorization: Bearer <doctor token>
```

`200`:

```json
{
  "contract_version": "v1",
  "items": [
    { "kind": "ASSESSMENT",
      "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
      "status": "INFERENCE_UNAVAILABLE",
      "review_state": "NOT_REVIEWED",
      "created_at": "2026-12-04T20:41:55.891402Z" }
  ],
  "next_cursor": null
}
```

Newest first, paginated. Entries appear for assessments, reviews and follow-ups as those become
possible; today only the assessment rows exist.

## 8. Documents (doctor side) — currently blocked

`GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` and
`POST …/documents/{document_id}/acknowledge` need the operator OCR subsystem and a bound document.
Without it they fail closed (`503 worker_unavailable`, or `404` for a document that never existed).
Build the routes and navigation, label them "documents (operator subsystem required)", and do not
promise them for the meeting.

## 9. Errors: a single handler

Every error body is the same shape:

```json
{ "contract_version": "v1",
  "error": { "code": "validation_failed", "message": "The request failed semantic validation." } }
```

`message` is for logs, not for users. Branch on `code`.

| Status | Typical `code` | Meaning for the UI |
| --- | --- | --- |
| `400` | `malformed_request`, `idempotency_key_required` | client bug (wrong content type, missing/duplicate key) — fix, don't retry |
| `401` | `authentication_required` (no header), `invalid_session` (unknown/expired/revoked token), `invalid_credentials`, `invalid_invitation` | log in again / invitation unusable |
| `403` | `forbidden` | wrong role; re-check routing |
| `404` | `not_found`, `health_profile_not_found` | wrong id, or a documented empty state |
| `409` | `review_transition_conflict`, `review_conflict` | state moved; re-read then decide |
| `413` | `payload_too_large` | document upload over the cap (6 MiB raw / 5 MiB file) |
| `415` | `unsupported_media_type` | wrong upload content type |
| `422` | `validation_failed`, `invalid_panel_input`, `prohibited_clinical_field`, `missing_reason_mismatch`, `invalid_demo_identifier` | body is shaped right but the values are not admissible |
| `429` | rate limited | back off; honour `Retry-After` |
| `500` | internal | generic "something went wrong", log the request id |
| `503` | `identity_key_configuration_error`, `worker_unavailable` | environment not configured — not a user error |

```ts
export type ApiError = { code: string; message: string };

export async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers ?? {}),
    },
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err: ApiError = body?.error ?? { code: `http_${res.status}`, message: res.statusText };
    if (res.status === 401) signOut();
    throw Object.assign(new Error(err.code), { api: err, status: res.status });
  }
  return body as T;
}
```

## 10. Rate limits

Limits are enforced per source address and per account; a browser and a terminal on the same laptop
share the source counter.

| Call | Threshold | Response |
| --- | --- | --- |
| `POST /v1/auth/login` | 5 failures / 15 min per account | `429` + `Retry-After: 900` |
| `POST /v1/me/password` | same lockout pattern | `429` |
| Enrollment (`/v1/patients/*`) | 5 failures / 15 min per source | `429` |

```json
{ "contract_version": "v1",
  "error": { "code": "rate_limited", "message": "Too many attempts. Retry later." } }
```

Render a countdown from `Retry-After` and disable the submit button; never auto-retry a `429`.
While testing, mistyped demo passwords are the usual cause — restart on a fresh database with
`python delivery/term1-shell/scripts/setup_demo.py --reset` if you have locked yourself out.

## 11. Idempotency

`Idempotency-Key` is required on every state-changing clinical call (the exact list is the
**Headers** column in `API_ENDPOINT_MATRIX.md`; the served document is authoritative).

One caveat about that column, worth knowing before you debug a `401`: the served document does not
declare `Authorization` on a few operations mounted by a later route wrapper (for example
`GET /v1/doctor/patients` and `GET /v1/me/notifications`). Those calls **do** require a bearer
token and return `401 authentication_required` without one. The rule is: send
`Authorization: Bearer <token>` on every `/v1` call except `POST /v1/auth/login` and
`POST /v1/patients/register`.

```ts
const idempotencyKey = (scope: string) => `${scope}-${crypto.randomUUID()}`;
```

- Generate **one key per user intent**, before the request, and reuse that key verbatim on retry.
  Generating a fresh key per attempt defeats the mechanism and can create duplicates on the
  server's side of a dropped connection.
- Replay with the same key and same body returns the stored response (observed: `201` with the
  original `visit_id`). Same key with a *different* body is refused.
- Keys are retained 24 hours (`IDEMPOTENCY_TTL_SECONDS`).
- Read-only `GET`s and `DELETE`-style calls do not take a key; sending a duplicate key header is a
  `400 malformed_request`.

## 12. Suggested screen map

| Screen | Calls |
| --- | --- |
| Login | `POST /v1/auth/login` → `GET /v1/auth/me` |
| Force password change | `POST /v1/me/password` → `POST /v1/auth/login` |
| Patients list | `GET /v1/doctor/patients` (paginated) |
| New verified visit | `POST /v1/doctor/verified-visits` |
| Invitation (show code once) | `POST /v1/doctor/verified-visits/{id}/invitations` |
| Patient detail | `GET /v1/doctor/assignments/{id}/history` + `…/assessments` |
| Assessment detail | `GET /v1/assessments/{id}` |
| Review (gated) | `POST /v1/assessments/{id}/reviews` |
| Follow-up (gated) | `POST /v1/assessments/{id}/follow-up` |
| Sessions | `GET /v1/me/sessions`, `DELETE /v1/me/sessions/{id}` |
| Sign out | `POST /v1/auth/logout` |

## 13. Checklist before the meeting

- [ ] `GET /openapi.json` succeeds and reports 45 operations / 43 paths.
- [ ] Login → `/v1/auth/me` shows `role: "doctor"`.
- [ ] A temporary-password doctor is forced through `/v1/me/password`.
- [ ] Visit + invitation work; the access code is shown once with a clear warning.
- [ ] Patients list and history render on an empty and a non-empty assignment.
- [ ] Assessment detail handles `INFERENCE_UNAVAILABLE` with an honest, non-alarming message.
- [ ] Review/follow-up are visible but disabled with a reason when status is not reviewable.
- [ ] Every 401 routes back to login; every 409 refreshes state instead of retrying blindly.
- [ ] A `429 rate_limited` shows a retry countdown from `Retry-After`.
- [ ] No `DEVELOPMENT FIXTURE` data appears outside your local test environment.
