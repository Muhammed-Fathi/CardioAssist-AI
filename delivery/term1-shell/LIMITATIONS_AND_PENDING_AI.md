# Limitations, pending AI activation, and development fixtures

This is the document that keeps the frontend teams from promising something the system cannot do.
Read it before designing any screen that shows a score, a recommendation, or a review outcome.

**Summary of the boundary:** the clinical pipeline is live up to and including assessment
submission. No score is produced. Real-model activation is a **separate track** with its own
authorization requirements, and nothing in this delivery may be used to stand in for it.

---

## 1. What is live, what is blocked, what is fixture-only

| Capability | Status | Evidence |
| --- | --- | --- |
| Backend starts on loopback from a clean checkout | **LIVE** | `EVIDENCE.md` §2 |
| Fresh SQLite migration to head `20261202_10` | **LIVE** | `EVIDENCE.md` §1 |
| Admin bootstrap, doctor provisioning, password change | **LIVE** | smoke test, `EVIDENCE.md` §3 |
| Login, logout, refresh, sessions | **LIVE** | smoke test |
| Verified visit + single-use invitation | **LIVE** | smoke test |
| Patient registration + assignment | **LIVE** | smoke test |
| Health profile (create, merge, version, empty state) | **LIVE** | smoke test |
| Assessment submission | **LIVE — no score** (`201`, persists, returns `INFERENCE_UNAVAILABLE`) | smoke test |
| Assessment score / probability / explanation | **BLOCKED — real model** | `tr_result_insert_forbidden` |
| Doctor review decision | **BLOCKED — real model** (needs a durable result row) | `409 review_transition_conflict` |
| Follow-up message | **BLOCKED — real model** (needs a review) | unreachable without a review |
| Notification read | **BLOCKED — real model** (no notification is produced) | empty list |
| Document upload / extraction / confirmation | **BLOCKED — operator OCR worker** | `503 worker_unavailable` |
| Doctor acknowledgement of a bound document | **BLOCKED — operator worker + binding** | unreachable |
| `input_mode: "ocr_confirmed"` assessments | **BLOCKED — AI authorization** | `403 ocr_inference_not_authorized` |
| Legacy `/v1/monitoring/observations`, `/v1/predictions/cad-tabular` | **LIVE, `MOCK_SYNTHETIC`** | pre-existing legacy path |
| Result screen UI work | **FIXTURE-ONLY** | §4 below |

### Why the AI barrier cannot be worked around here

Migration head `20261202_10` installs an unconditional SQLite trigger on `inference_result`:

```sql
CREATE TRIGGER tr_result_insert_forbidden BEFORE INSERT ON inference_result
FOR EACH ROW BEGIN
  SELECT RAISE(ABORT, 'inference_result_publication_not_authorized');
END
```

It has no `WHEN` clause, so no result row can be inserted, by any code path, until the real-model
activation track replaces it under its own authority. Migration `20261202_11` (the A3 activation
candidate) is deliberately **not** part of `versions/` and is **not** promoted by this package. The
A1 activation scaffold table exists but is dormant and activation-incapable.

Practical consequence: **there is no configuration switch, environment variable, or request
parameter in this package that produces a score.** If someone finds one, it is a defect — report it,
do not use it.

### The OCR worker is a separate thing

The document routes need an operator-run OCR worker process plus `CARDIOASSIST_PRIVATE_DOC_DIR`,
`CARDIOASSIST_OCR_WORKER_URL` and `CARDIOASSIST_OCR_IPC_TOKEN`. `setup_demo.py` writes those three
values so the service refuses with a clean `503` instead of a configuration error, but **no worker
is started** — there is nothing listening on the printed port. The runbook, if the team wants it
later, is `backend/app/term1_c2_documents/WINDOWS_OCR_WORKER_RUNBOOK.md`. This is an operator
subsystem outside the frontend handoff.

## 2. Environment facts that look like bugs but are not

| Observation | Explanation |
| --- | --- |
| `SAWarning: Cannot correctly sort tables … "assessment, assessment_review"` at startup | Pre-existing SQLAlchemy `compare_metadata` metadata-ordering warning. Migrations, triggers and schema parity pass. Deliberately left visible, not suppressed. |
| `GET /v1/me/health-profile` → `404 health_profile_not_found` | Documented empty state for a patient with no profile yet. |
| `POST /v1/patients/link` → `401 invalid_invitation` right after registering | The invitation is single-use and registration consumed it. Correct behaviour. |
| `POST /v1/assessments` → `201` with `INFERENCE_UNAVAILABLE` | The AI boundary working as designed. |
| `POST /v1/assessments/{id}/reviews` → `409 review_transition_conflict` | No durable result row can exist. Expected until the real-model track lands. |
| `GET /v1/me/documents` → `200 []` while upload is `503` | Listing works without the worker; operations that need extraction do not. |
| No CORS headers on any response | No `CORSMiddleware` is installed. Use the Vite dev proxy (`REACT_INTEGRATION.md` §2); native Flutter is unaffected. |
| `POST /v1/auth/login/` (trailing slash) → `404` | `redirect_slashes=False`. Use exact paths from `openapi.json`. |
| A doctor's password change `422` | Password must be ≥ 12 bytes. Short demo passwords fail the policy. |
| The admin bootstrap secret is hex-encoded ASCII text, not random bytes | See below. |

### The admin bootstrap secret quirk

`bootstrap_administrator` compares `bootstrap_secret.strip().encode()` (UTF-8 text) against the
configured secret **bytes**. The two only match when those bytes are themselves ASCII text. It is
also impossible to drive
`python -m backend.app.term1.cli bootstrap-admin` non-interactively, because that command always
prompts for the secret (its `--bootstrap-secret` flag is documented as discouraged, and the code
prompts regardless).

`setup_demo.py` therefore:

1. generates `demo-admin-bootstrap-<16 hex chars>` and stores it **hex-encoded** in `.env.demo`, so
   the decoded bytes are exactly that ASCII text; and
2. calls the reviewed `bootstrap_administrator` service function directly with the decoded text —
   the same function the CLI calls, with the same one-time-refusal semantics. No production code is
   modified.

This is a local-demo convenience, documented rather than hidden. Changing the production
comparison is a backend decision outside this package's authority.

## 3. The planned real-inference response — build for this shape

When the real-model track is authorized, a completed assessment is expected to expose a populated
`research_output` instead of `null`, with `status` landing at `INFERENCE_SUCCEEDED` then
`PENDING_REVIEW`. The contract that the backend prepares for is
`backend/app/term1_c2/proposed_response.py` (an isolated, non-wired proposal — *not* an
authorization). Its identity and score fields:

```jsonc
{
  "model_id": "cai_real_da-a2_da_a2_resting_v1",
  "model_version": "0.2.0",
  "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
  "execution_profile": "CLEVELAND_D047_FROZEN_V1",
  "serving_eligibility": "RESEARCH_ONLY",
  "clinical_use_authorized": false,

  "raw_model_score": 0.0,
  "raw_model_log_odds": 0.0,
  "calibrated_research_score": 0.0,
  "calibrated_log_odds": 0.0,

  "shap_json": {},
  "lime_json": {},
  "lime_status": "CERTIFIED | WITHHELD_QUALITY_NOT_MET",
  "limitations_json": ["…verbatim research limitations…"]
}
```

Non-negotiable UI obligations when this becomes real:

- `serving_eligibility: "RESEARCH_ONLY"` and `clinical_use_authorized: false` must be visible
  wherever a score is shown.
- The probability must be labelled a **research/calibrated research score**, never a diagnosis or a
  patient-specific risk of an event.
- SHAP and LIME values are explanations of the model output, never causal or clinical claims; LIME
  must not be shown at all unless `lime_status` is `CERTIFIED`.
- `limitations_json` is displayed verbatim.

Design your Dart/TypeScript models against this shape now (`research_output: ResearchOutput | null`)
so the later switch is a data change, not a rewrite.

## 4. DEVELOPMENT FIXTURES — not model output

> **DEVELOPMENT FIXTURE — NOT MODEL OUTPUT.**
> For local UI construction only. Never committed as an API response, never persisted into a real
> database, never presented to a user as a genuine inference, never used in a demo that is described
> as showing real results.

These exist so the result screen can be built and reviewed while the AI track is pending. They are
**reviewed contract shapes with invented values**, not trained-model inference. Put them in your
app under a path that cannot ship accidentally (e.g. `test/fixtures/`, a Dart `const` behind
`kDebugMode`, or a Storybook-only module) and gate them with an explicit flag that is off by
default.

### 4.1 Completed assessment, patient projection (fixture)

```jsonc
{
  "contract_version": "v1",
  "assessment_id": "11111111-1111-4111-8111-111111111111",
  "status": "PENDING_REVIEW",
  "reason_code": null,
  "created_at": "2026-12-05T09:15:00.000000Z",
  "review_state": "NOT_REVIEWED",
  "research_output": {
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "serving_eligibility": "RESEARCH_ONLY",
    "clinical_use_authorized": false,
    "calibrated_research_score": 0.42,
    "lime_status": "WITHHELD_QUALITY_NOT_MET",
    "limitations_json": [
      "RESEARCH_ONLY output: not approved for clinical diagnosis, triage, treatment, or patient self-assessment."
    ]
  }
}
```

### 4.2 Assessment detail, doctor projection with explanations (fixture)

```jsonc
{
  "contract_version": "v1",
  "assessment_id": "11111111-1111-4111-8111-111111111111",
  "assignment_id": "22222222-2222-4222-8222-222222222222",
  "health_profile_id": "33333333-3333-4333-8333-333333333333",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "source_kind": "synthetic_demo_patient_manual",
  "status": "INFERENCE_SUCCEEDED",
  "reason_code": null,
  "inputs": { "age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1 },
  "units": { "age": "years", "trestbps": "mmHg" },
  "missing_reasons": {},
  "review_state": "NOT_REVIEWED",
  "review_version": 0,
  "created_at": "2026-12-05T09:15:00.000000Z",
  "research_output": {
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "serving_eligibility": "RESEARCH_ONLY",
    "clinical_use_authorized": false,
    "raw_model_score": 0.61,
    "raw_model_log_odds": 0.44,
    "calibrated_research_score": 0.42,
    "calibrated_log_odds": -0.32,
    "shap_json": { "cp": 0.18, "age": 0.11, "trestbps": 0.07, "sex": 0.03, "restecg": 0.02 },
    "lime_json": {},
    "lime_status": "WITHHELD_QUALITY_NOT_MET",
    "limitations_json": [
      "RESEARCH_ONLY output: not approved for clinical diagnosis, triage, treatment, or patient self-assessment.",
      "SHAP attributions are NEVER additive in calibrated probability units."
    ]
  }
}
```

### 4.3 Review success (fixture)

```jsonc
{
  "contract_version": "v1",
  "review_id": "44444444-4444-4444-8444-444444444444",
  "assessment_id": "11111111-1111-4111-8111-111111111111",
  "decision": "ACCEPTED",
  "reason_code": "REVIEW_COMPLETE",
  "effective_state": "ACCEPTED",
  "review_version": 1,
  "status": "PENDING_REVIEW",
  "recorded_at": "2026-12-05T10:02:00.000000Z"
}
```

### 4.4 Document state progression (fixture)

`PENDING_SCAN` → `EXTRACTED` → `CONFIRMED`, driven by upload → extract → confirm. Only build this
UI against fixtures while the operator worker is absent.

### 4.5 Fixture rules

1. Label it in the UI (a visible banner or a debug-only build) — never let a reviewer wonder whether
   a number is real.
2. Never `POST` fixture content back to the API as if it were extracted or inferred data.
3. Never insert fixture rows into a real database, and never bypass `tr_result_insert_forbidden`.
4. Keep fixture JSON **out of** committed API documentation as if it were a served response: it
   lives only in test/Storybook assets.
5. When the real track lands, delete the fixture and diff your models against `openapi.json`.

## 5. Pending work that is explicitly out of scope here

| Item | Owner / track |
| --- | --- |
| Real-model activation, result publication, review eligibility | AI activation track (separate authorization) |
| Migration `20261202_11` promotion | AI activation track |
| `tr_result_insert_forbidden` replacement | AI activation track |
| OCR worker deployment and document lifecycle | Operator subsystem |
| CORS policy for a browser deployment | Backend / security owner |
| TLS, authentication hardening, token storage policy | Security owner |
| Public hosting of the demo backend | Not authorized — do not do it |
| Native Windows verification of this exact commit | Outstanding; Linux results are what `EVIDENCE.md` proves |

## 6. What this package claims — and does not

**Claims:** the setup, migration, bootstrap, startup, OpenAPI export and HTTP smoke walkthrough in
`EVIDENCE.md` were executed at commit `1e5ada7` and pass on a clean disposable environment with the
repository's pinned dependencies.

**Does not claim:** that AI inference works; that review/follow-up/notifications are reachable; that
documents work without an operator worker; that the demo is safe to expose publicly; that historical
security campaigns or the long backend regression suite were re-run for this package (they were
not — see `EVIDENCE.md` §5).
