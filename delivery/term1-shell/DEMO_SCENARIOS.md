# Demo scenarios

Two walkthroughs that fit in the 2026-12-09 meeting, plus a short boundary demonstration. Every
request below was executed against the running backend; every response is real output.

- **Prerequisite:** `QUICKSTART_LINUX.md` or `QUICKSTART_WINDOWS.md` steps 1–4 completed, backend
  running on `http://127.0.0.1:8000`, `PASS 33 / BLOCKED 0` from the smoke test.
- **Automated equivalent:** `POSTMAN_COLLECTION.json` (25 requests, 35 assertions). It generates its
  own run suffix and subject id, so it can be replayed.
- **Reset between rehearsals:** `python delivery/term1-shell/scripts/setup_demo.py --reset`.

> Rate limit reminder: 5 failed enrollment attempts per 15 minutes per source. Rehearse with valid
> values or reset the database; a mistyped access code costs you one of the five.

---

## Scenario A — Clinician (React team), ~5 minutes

Narrative: *a doctor attests a visit, issues an invitation, then watches the patient's assessment
arrive and explains what the review state means.*

### A1 · The administrator provisions a doctor

```bash
BASE=http://127.0.0.1:8000
ADMIN=$(curl -s -X POST $BASE/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo.admin@cardioassist.local","password":"demo admin password 001"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["session_token"])')

curl -s -X POST $BASE/v1/admin/doctors \
  -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: demo-doctor-1" \
  -d '{"email":"demo.doctor.demo1@cardioassist.local","display_name":"Dr Demo Example","temp_password_policy":"one_time_secret"}'
```

```json
{ "contract_version": "v1",
  "doctor_id": "d6e1c259-73dc-43c3-b069-0d3bd49f1d30",
  "user_id": "cba14a3b-e5c8-4f03-9d02-5e80cf5a48cd",
  "temp_secret": "kG0hqGzOzLFYvDAnCcDbxbc98JUpHRqZ",
  "role": "doctor" }
```

Point to make: there is **no public doctor signup** — the clinician account comes from the
administrator, and `temp_secret` is shown once.

### A2 · The doctor takes over the account

```bash
TMP=$(curl -s -X POST $BASE/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo.doctor.demo1@cardioassist.local","password":"kG0hqGzOzLFYvDAnCcDbxbc98JUpHRqZ"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["session_token"])')

curl -s -X POST $BASE/v1/me/password -H "Authorization: Bearer $TMP" \
  -H 'Content-Type: application/json' \
  -d '{"current_password":"kG0hqGzOzLFYvDAnCcDbxbc98JUpHRqZ","new_password":"demo doctor password demo1"}'
```

```json
{ "contract_version": "v1", "user_id": "cba14a3b-…",
  "changed_at": "2026-12-04T20:41:55.348642Z",
  "password_change_required": false, "revoked_other_sessions": 0 }
```

Then log in again with the new password — that token is the one the React app keeps.

### A3 · Verified visit → invitation

```bash
DOC=$(curl -s -X POST $BASE/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo.doctor.demo1@cardioassist.local","password":"demo doctor password demo1"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["session_token"])')

VISIT=$(curl -s -X POST $BASE/v1/doctor/verified-visits \
  -H "Authorization: Bearer $DOC" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: demo-visit-1" \
  -d '{"visit_ref":"VISIT-DEMO1","subject_identifier":"DEMO-ID-15386",
       "asserted_visit_at":"2026-11-25T10:00:00Z",
       "attestation_code":"PRIOR_IN_PERSON_VISIT_DEMO"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["visit_id"])')

curl -s -X POST $BASE/v1/doctor/verified-visits/$VISIT/invitations \
  -H "Authorization: Bearer $DOC" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: demo-invite-1" -d '{"subject_identifier":"DEMO-ID-15386"}'
```

```json
{ "contract_version": "v1",
  "invitation_id": "cae65695-ac83-45ac-9458-beeb73f95183",
  "visit_id": "6c49bbd1-dd4d-4b52-8d4c-f8bc8b8225db",
  "status": "ACTIVE",
  "issued_at": "2026-12-04T20:41:55.531025Z",
  "expires_at": "2026-12-05T20:41:55.531032Z",
  "consumed_at": null, "revoked_at": null,
  "attempt_count": 0, "max_attempts": 5,
  "access_code": "iPsInJ-X4WgFpifCiLnPqj1EpUcXWfspMZhB24OJchQ" }
```

Talking points: the identifier is **synthetic only** (`DEMO-ID-nnnn`); the doctor screen shows
`subject_label`, not the raw identifier; the access code is displayed **once** — never retrievable
again; one live invitation per visit.

### A4 · See the idempotency guarantee (10 seconds, high value)

Re-send A3's visit with the **same** `Idempotency-Key` and body: `201` again with the **same**
`visit_id`, and no second visit exists. Change the body but keep the key: the request is refused.
This is what makes a dropped connection harmless.

### A5 · The patient arrives

Run Scenario B (below) — or, in the meeting, have the Flutter device do it now. Back on the doctor
side:

```bash
curl -s $BASE/v1/doctor/patients -H "Authorization: Bearer $DOC"
```

```json
{ "contract_version": "v1",
  "items": [ { "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
               "patient_label": "DEMO-SUBJECT-15BE3863", "active": true } ],
  "next_cursor": null }
```

### A6 · The assessment, and the honest boundary

```bash
ASG=2d3566c3-7934-4017-a8d9-b2ff24e96368
curl -s $BASE/v1/doctor/assignments/$ASG/assessments -H "Authorization: Bearer $DOC"
curl -s $BASE/v1/assessments/<assessment_id> -H "Authorization: Bearer $DOC"
```

```json
{ "contract_version": "v1",
  "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "review_state": "NOT_REVIEWED", "review_version": 0,
  "research_output": null }
```

Then attempt the review to show the barrier is real:

```bash
curl -s -X POST $BASE/v1/assessments/<assessment_id>/reviews \
  -H "Authorization: Bearer $DOC" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: demo-review-1" \
  -d '{"contract_version":"v1","expected_review_state":"NOT_REVIEWED",
       "expected_review_version":0,"decision":"ACCEPTED",
       "reason_code":"REVIEW_COMPLETE","rationale":"Demo review attempt."}'
```

```json
{ "contract_version": "v1",
  "error": { "code": "review_transition_conflict",
             "message": "The requested review transition is not permitted." } }
```

Say the sentence out loud: *"The review screen is built, but a review cannot be recorded because no
result exists — the model is not activated, and activating it is a separate authorization track that
this delivery deliberately does not touch."*

### A7 · History

```bash
curl -s $BASE/v1/doctor/assignments/$ASG/history -H "Authorization: Bearer $DOC"
```

```json
{ "contract_version": "v1",
  "items": [ { "kind": "ASSESSMENT",
               "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
               "status": "INFERENCE_UNAVAILABLE",
               "review_state": "NOT_REVIEWED",
               "created_at": "2026-12-04T20:41:55.891402Z" } ],
  "next_cursor": null }
```

---

## Scenario B — Patient (Flutter team), ~4 minutes

Narrative: *a patient receives an access code, registers, records the five resting-panel values,
submits, and reads the status screen.*

### B1 · Register with the access code

```bash
curl -s -X POST $BASE/v1/patients/register -H 'Content-Type: application/json' \
  -H "Idempotency-Key: demo-register-1" \
  -d '{"access_code":"iPsInJ-X4WgFpifCiLnPqj1EpUcXWfspMZhB24OJchQ",
       "identifier":"DEMO-ID-15386",
       "email":"demo.patient.demo1@cardioassist.local",
       "password":"demo patient password demo1",
       "consent_ack":true}'
```

```json
{ "contract_version": "v1",
  "user_id": "3e7b1998-6cc1-4693-9de1-676098459caf",
  "patient_id": "785c688f-2bc7-4f63-9910-a185d696506b",
  "assignment_id": "2d3566c3-7934-4017-a8d9-b2ff24e96368",
  "session_id": "c14e257a-c449-439c-8ef4-f99598d0a7f3",
  "session_token": "FvRnraB8if8wrjtp6YKHMRd-BAiqiz56DRdZ_KA7KJg",
  "expires_at": "2026-12-05T04:41:55.702947Z",
  "subject_label": "DEMO-SUBJECT-15BE3863" }
```

The patient is logged in immediately and already assigned to the doctor. No email is sent.

### B2 · Health profile — first the empty state

```bash
PAT=<session_token from B1>
curl -s $BASE/v1/me/health-profile -H "Authorization: Bearer $PAT"
```

```json
{ "contract_version": "v1",
  "error": { "code": "health_profile_not_found", "message": "The health profile was not found." } }
```

Talking point: this is a documented empty state. The Flutter screen shows "no data yet", not an
error toast.

### B3 · Enter the five resting-panel values

```bash
curl -s -X PATCH $BASE/v1/me/health-profile -H "Authorization: Bearer $PAT" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: demo-profile-1" \
  -d '{"contract_version":"v1","panel_id":"da_a2_resting_v1","panel_version":"1.0.0",
       "inputs":{"age":58,"sex":1,"cp":4,"trestbps":140,"restecg":1},
       "units":{"age":"years","trestbps":"mmHg"},"missing_reasons":{}}'
```

```json
{ "contract_version": "v1",
  "health_profile_id": "55f60e6c-550e-4076-b9c6-774bb9894815",
  "version_number": 1, "status": "COMPLETE",
  "panel_id": "da_a2_resting_v1", "panel_version": "1.0.0",
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "units": { "age": "years", "trestbps": "mmHg" }, "missing_reasons": {},
  "profile_sha256": "f8a81158e75432bc8618264b473bf540936c867a8277d002d782fb87821e1dd1" }
```

Talking points: only these five fields exist; a laboratory field such as `chol` returns
`422 prohibited_clinical_field`; a second `PATCH` creates version 2 and supersedes version 1
(nothing is edited in place).

### B4 · Submit the assessment

```bash
curl -s -X POST $BASE/v1/assessments -H "Authorization: Bearer $PAT" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: demo-assess-1" \
  -d '{"contract_version":"v1","assignment_id":"2d3566c3-7934-4017-a8d9-b2ff24e96368",
       "health_profile_id":"55f60e6c-550e-4076-b9c6-774bb9894815",
       "panel_id":"da_a2_resting_v1","panel_version":"1.0.0","input_mode":"manual",
       "panel_input":{"inputs":{"age":58,"sex":1,"cp":4,"trestbps":140,"restecg":1},
                      "units":{"age":"years","trestbps":"mmHg"},"missing_reasons":{}}}'
```

```json
{ "contract_version": "v1",
  "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
  "snapshot_id": "44b3150b-7429-4122-b6ce-1dacaf639774",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "review_state": "NOT_REVIEWED",
  "created_at": "2026-12-04T20:41:55.891402Z" }
```

### B5 · The status screen

```bash
curl -s $BASE/v1/assessments/<assessment_id> -H "Authorization: Bearer $PAT"
```

```json
{ "contract_version": "v1",
  "assessment_id": "ccb77384-7150-4973-8c30-bfc2fe437fc4",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "created_at": "2026-12-04T20:41:55.891402Z",
  "review_state": "NOT_REVIEWED",
  "research_output": null }
```

Say: *"The patient sees 'recorded', not a score. Showing a fake number here would be the single most
dangerous thing this app could do."*

### B6 · Notifications, messages, history

```bash
curl -s $BASE/v1/me/notifications -H "Authorization: Bearer $PAT"
curl -s $BASE/v1/me/messages      -H "Authorization: Bearer $PAT"
curl -s $BASE/v1/me/history       -H "Authorization: Bearer $PAT"
```

```json
{ "contract_version": "v1", "items": [], "next_cursor": null }
```

All three are `200` with an empty list: no review has happened, so nothing has been generated.

### B7 · Session lifecycle

`POST /v1/auth/logout` → `200`; the same token then returns `401 invalid_session` on
`GET /v1/auth/me`. Point to make: logout revokes rather than deletes, and the client must clear the
stored token on any `401`.

---

## Scenario C — The two refusals worth showing (30 seconds each)

They prove the guards are real, and they are the questions the teams will ask.

### C1 · A patient cannot act as a doctor

```bash
curl -s $BASE/v1/doctor/patients -H "Authorization: Bearer $PAT"
```

```json
{ "contract_version": "v1", "error": { "code": "forbidden", "message": "…" } }   ← HTTP 403
```

### C2 · The single-use invitation cannot be reused

```bash
curl -s -X POST $BASE/v1/patients/link -H "Authorization: Bearer $PAT" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: demo-link-1" \
  -d '{"contract_version":"v1","access_code":"<the code from A3>",
       "identifier":"DEMO-ID-15386","accept_linking":true}'
```

```json
{ "contract_version": "v1",
  "error": { "code": "invalid_invitation", "message": "The invitation is not usable." } }  ← HTTP 401
```

Registration already consumed the invitation. This is the documented behaviour, and it is why the
Flutter app must not offer "link" to a patient who registered with that code.

---

## What to say if someone asks for a score

> "The pipeline is complete to the point of submission: snapshot, attempt, audit — all persisted.
> Producing a score needs the model-activation authorization, which is a separate track with its own
> evidence requirements. It is not a switch we can flip for the demo, and the database refuses a
> result insert unconditionally until that track lands. The result screen is already built against
> the planned response shape with clearly labelled development fixtures."

Then show `LIMITATIONS_AND_PENDING_AI.md` §4 — and make sure the fixture banner is visible.

## Rehearsal checklist

- [ ] `setup_demo.py --reset` before the first run; smoke test `PASS 33 / BLOCKED 0`.
- [ ] Scenario A steps A1–A7 execute without a 429 (valid values only).
- [ ] Scenario B executes against the code produced in A3.
- [ ] Postman collection run: 25 requests, 35 assertions, 0 failures.
- [ ] Both refusals in Scenario C demonstrated.
- [ ] Fixture banner visible on any screenshot of a result screen.
