# Term 1 shell delivery — software integration package

Integration package for the **React (clinician) and Flutter (patient)** teams ahead of the
**Wednesday 2026-12-09** coordination meeting. Everything here was executed against the real
backend in this repository; nothing is described from memory.

| | |
| --- | --- |
| Branch | `arena/4cda2423-cardioassist-ai` |
| Commit this package was verified at | `1e5ada7e1f120d38012c3315c570d804ec80b683` |
| Migration head | `20261202_10` |
| Served API surface | **45 operations / 43 paths**, exported to `openapi.json` |
| AI activation | **separate, pending track** — see `LIMITATIONS_AND_PENDING_AI.md` |

Start here, in this order:

1. **`QUICKSTART_LINUX.md`** or **`QUICKSTART_WINDOWS.md`** — get the backend running (~5 minutes).
2. **`API_ENDPOINT_MATRIX.md`** — every operation, its role, headers, and whether it works today.
3. **`REACT_INTEGRATION.md`** (clinician app) or **`FLUTTER_INTEGRATION.md`** (patient app).
4. **`DEMO_SCENARIOS.md`** — the two walkthroughs that fit in a meeting.
5. **`LIMITATIONS_AND_PENDING_AI.md`** — read before promising any result-screen behaviour.

Supporting files: `openapi.json` (exported from the running service), `DATABASE_SCHEMA.md`
(generated from the migrated database), `POSTMAN_COLLECTION.json`, `EVIDENCE.md` (what was
actually executed), and `scripts/` (setup, run, smoke test, generators).

## What this backend is

A FastAPI service with one versioned surface under `/v1`:

- **Authentication** — email + password, bearer session tokens, refresh, logout, session listing.
- **Enrollment** — a doctor attests a prior in-person visit, issues a single-use invitation, the
  patient registers with the access code and is assigned to that doctor.
- **Clinical intake** — an immutable, versioned health profile over the closed
  `da_a2_resting_v1` panel (five fields: `age`, `sex`, `cp`, `trestbps`, `restecg`).
- **Assessment** — an immutable snapshot of the profile is submitted, producing an assessment
  record and an inference attempt.
- **Doctor workflow** — assigned patients, eligible assessments, review decisions, educational
  follow-up, per-assignment history.
- **Patient records** — notifications, messages, longitudinal history, documents.
- **Legacy** — `/v1/monitoring/observations` and `/v1/predictions/cad-tabular`.

## The one thing to understand before building UI

An assessment can be **submitted** today, but no score is produced. The submission is persisted
and returns:

```json
{
  "contract_version": "v1",
  "assessment_id": "…",
  "status": "INFERENCE_UNAVAILABLE",
  "reason_code": "real_ai_not_authorized",
  "review_state": "NOT_REVIEWED",
  "created_at": "2026-12-04T20:41:55.891402Z"
}
```

This is the fail-closed AI boundary working as designed, not a bug and not an outage. Real-model
activation is a separate track with its own authorization requirements, and this package must not
and does not weaken it (the unconditional `tr_result_insert_forbidden` trigger on
`inference_result` is untouched). Design the result screen for the **final shape** — the planned
real-inference response is spelled out in `LIMITATIONS_AND_PENDING_AI.md` §3 — and use the
explicitly labelled development fixtures in that document to build it. Never ship a fixture as if
it were a real score.

Consequences you will meet while testing:

- A doctor's **review** of an assessment returns `409 review_transition_conflict`, because a
  durable result row cannot exist yet. Build the review UI, gate it behind assessment status.
- **Follow-up** and **notification-read** are in the same group.
- Document **upload/extract/confirm** need an operator OCR worker that is not part of this
  package; without it those routes fail closed with `worker_unavailable`.

## Rate limits (they affect every test session)

Enrollment and login attempts are limited **per source address** and per account: **5 failures per
15 minutes**, then `429 rate_limited` with `Retry-After: 900`. Everything you run from one laptop
shares that counter, so a handful of mistyped access codes can block registration for 15 minutes.

- Read `error.code` first: `429 rate_limited` is not "the invitation is wrong".
- Honour `Retry-After`; never auto-retry a `429`.
- Clear it instantly with a fresh disposable database:
  `python delivery/term1-shell/scripts/setup_demo.py --reset`.
- `http_smoke_test.py` reports this as `LIMITED` (with the wait) instead of a failure, and exits 0 —
  it is a local iteration limit, not a package defect.

## Ground rules

- **Local only.** Run the backend on `127.0.0.1` (or `0.0.0.0` inside a trusted machine/VM). Do not
  expose it on a public URL: there is no TLS, no hardened proxy, and the demo secrets live in a
  file on that machine.
- **Synthetic data only.** The service accepts only synthetic identifiers (`DEMO-ID-nnnn`) and
  synthetic email addresses (`@cardioassist.local`). Real patient data is refused by design — do
  not try to work around it.
- **No secrets in Git.** `.env.demo` and `var/demo/` are git-ignored and generated locally by
  `scripts/setup_demo.py`. Never commit them, never copy them into a deployment.
- **Fixtures are labelled.** Anything that is not produced by the running service is marked
  `DEVELOPMENT FIXTURE — NOT MODEL OUTPUT` in this package and must carry the same label in your UI
  or test data.

## Layout

```text
delivery/term1-shell/
├── README.md                     ← you are here
├── QUICKSTART_LINUX.md           setup + run + smoke test on Linux/macOS
├── QUICKSTART_WINDOWS.md         the same on Windows (PowerShell)
├── openapi.json                  exported from GET /openapi.json (45 ops / 43 paths)
├── API_ENDPOINT_MATRIX.md        generated: roles, headers, errors, transitions, availability
├── DATABASE_SCHEMA.md            generated from the migrated SQLite database
├── REACT_INTEGRATION.md          clinician app handoff
├── FLUTTER_INTEGRATION.md        patient app handoff
├── DEMO_SCENARIOS.md             two end-to-end walkthroughs
├── POSTMAN_COLLECTION.json       importable collection for both walkthroughs
├── LIMITATIONS_AND_PENDING_AI.md what is live, what is blocked, what is fixture-only
├── EVIDENCE.md                   exactly what was run, with observed output
└── scripts/
    ├── setup_demo.py             secrets + fresh DB + migration + admin bootstrap
    ├── run_demo_backend.py       uvicorn on loopback, single worker
    ├── http_smoke_test.py        real HTTP walkthrough, 33 checks
    ├── generate_endpoint_matrix.py
    └── generate_schema_doc.py
```

## Two-minute verification

```bash
python delivery/term1-shell/scripts/setup_demo.py     # fresh DB + admin
python delivery/term1-shell/scripts/run_demo_backend.py   # terminal 1
python delivery/term1-shell/scripts/http_smoke_test.py    # terminal 2 → 33 PASS / 0 BLOCKED
```

If that prints `PASS 33 / BLOCKED 0`, the package is healthy on your machine. If it does not, the
output names the step and the observed status code; see `EVIDENCE.md` for the reference run and
`LIMITATIONS_AND_PENDING_AI.md` §1 for the predictable environment differences.

## Contact / ownership

Backend and contracts belong to the Term 1 backend work; this package only documents and
reproduces it. It claims no authority over AI activation, evidence issuance, or admission. When a
document here and the running service disagree, **the running service and `openapi.json` win** —
regenerate with `scripts/generate_endpoint_matrix.py` and report the difference.
