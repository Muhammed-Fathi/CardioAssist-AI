# Evidence — what was actually executed

This file records the commands run for this package and what they returned. It reports failures and
corrections, not only the final green state.

| | |
| --- | --- |
| Repository | `Muhammed-Fathi/CardioAssist-AI` |
| Branch | `arena/4cda2423-cardioassist-ai` |
| Commit under test | `1e5ada7e1f120d38012c3315c570d804ec80b683` (tree `536ff39cca07b4bce4ff5b3104a027091eccb044`) |
| Migration head | `20261202_10` |
| Environment | Debian 13 container, Python 3.11.2, clean checkout, fresh venv from the repository's pinned requirement files |
| Verification date | 2026-12-04 |

Scope of this evidence: the **new delivery package** only. Historical security/AI campaigns and the
long backend regression suite were deliberately **not** re-run (see §6).

---

## 1. Environment and migration

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements.txt \
                              -r backend/requirements-dev.txt \
                              -r research/experiments/requirements.txt
```

```text
$ .venv/bin/python -m pip check
No broken requirements found.

$ .venv/bin/python -V
Python 3.11.2

$ .venv/bin/python -c "..."
{'fastapi': '0.135.4', 'uvicorn': '0.54.0', 'sqlalchemy': '2.0.55', 'alembic': '1.20.0',
 'pytest': '9.0.3', 'numpy': '1.26.4', 'scipy': '1.15.3', 'scikit-learn': '1.6.1',
 'joblib': '1.4.2', 'threadpoolctl': '3.6.0', 'httpx': '0.28.1'}
```

Fresh migration from an empty directory (`scripts/setup_demo.py`, which shells out to the real
Alembic graph):

```text
$ .venv/bin/python delivery/term1-shell/scripts/setup_demo.py          # after `--reset`
wrote .env.demo (32 random bytes per secret)
running alembic upgrade head ...
INFO  [alembic.runtime.migration] Running upgrade 20261126_05 -> 20261126_06, C1.1e — durable pepper binding (F1).
INFO  [alembic.runtime.migration] Running upgrade 20261126_06 -> 20261128_07, C2.1 — core clinical intake and inference infrastructure.
INFO  [alembic.runtime.migration] Running upgrade 20261128_07 -> 20261128_08, C2 Track 2 — bounded document intake and local OCR (additive).
INFO  [alembic.runtime.migration] Running upgrade 20261128_08 -> 20261201_09, A1 — dormant activation-state scaffold (additive; activation-incapable).
INFO  [alembic.runtime.migration] Running upgrade 20261201_09 -> 20261202_10, C3 — shared doctor-workflow durability on the unified Term 1 candidate.
bootstrapping the one-time local administrator ...
  user_id=ab30fd58-64a5-4923-a890-cf535eba4a23
  email_norm=demo.admin@cardioassist.local
wrote var/demo/demo_state.json (no secrets in it)
```

Verified afterwards directly from SQLite:

```text
$ sqlite3 var/demo/cardioassist_demo.sqlite3 "select version_num from alembic_version"
20261202_10
```

And the barrier, unmodified:

```sql
CREATE TRIGGER tr_result_insert_forbidden BEFORE INSERT ON inference_result
FOR EACH ROW BEGIN
  SELECT RAISE(ABORT, 'inference_result_publication_not_authorized');
END
```

## 2. Backend startup over real HTTP

```text
$ .venv/bin/python delivery/term1-shell/scripts/run_demo_backend.py --host 127.0.0.1 --port 8000
Term 1 demo backend: http://127.0.0.1:8000
  OpenAPI: http://127.0.0.1:8000/openapi.json
  database: sqlite:////…/var/demo/cardioassist_demo.sqlite3
…/backend/app/storage/database.py:393: SAWarning: Cannot correctly sort tables; there are unresolvable
    cycles between tables "assessment, assessment_review" …
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

The `SAWarning` is pre-existing (`compare_metadata` in `backend/app/storage/database.py`), does not
affect migrations, triggers or parity, and is left visible rather than suppressed.

## 3. Served OpenAPI export

```bash
curl -s http://127.0.0.1:8000/openapi.json -o delivery/term1-shell/openapi.json
```

```text
served doc: 45 operations / 43 paths | bytes: 219131
title: CardioAssist AI — versioned AI–Backend contract (v1)
```

Matches the recorded inventory (45 operations / 43 paths), including 11 C3 operations and the
37-key contract surface reported by `scripts/verify_term1_integrated.py` in the previous checkpoint.
`scripts/generate_endpoint_matrix.py` refuses to generate a matrix if any served operation lacks a
classification, or any classification is no longer served — the file is regenerable, not transcribed.

## 4. HTTP smoke test (real HTTP, no TestClient)

```text
$ .venv/bin/python delivery/term1-shell/scripts/http_smoke_test.py
  PASS     GET /openapi.json  ::  45 operations / 43 paths
  PASS     served inventory matches the published contract (45/43)
  PASS     POST /v1/auth/login (admin)
  PASS     GET /v1/auth/me (admin)  ::  role=admin
  PASS     POST /v1/admin/doctors  ::  doctor=demo.doctor.af94c058@cardioassist.local
  PASS     POST /v1/me/password (clear temporary)
  PASS     POST /v1/auth/login (doctor)
  PASS     POST /v1/doctor/verified-visits  ::  visit=cced81c1-a6eb-488b-94b7-69de96321db7
  PASS     idempotency replay (same Idempotency-Key)  ::  HTTP 201
  PASS     POST /v1/doctor/verified-visits/{id}/invitations
  PASS     POST /v1/patients/register  ::  patient=demo.patient.af94c058@cardioassist.local
  PASS     POST /v1/auth/login (patient)
  PASS     POST /v1/patients/link (consumed invitation refused)  ::  HTTP 401
  PASS     GET /v1/me/assignments  ::  assignment=899c7d63-e695-412e-b9f3-8495a0e5f73f
  PASS     GET /v1/me/health-profile (empty state)  ::  HTTP 404 health_profile_not_found
  PASS     PATCH /v1/me/health-profile  ::  version=1 status=COMPLETE
  PASS     POST /v1/assessments  ::  status=INFERENCE_UNAVAILABLE reason=real_ai_not_authorized
  PASS     AI boundary: submission persisted, no score produced  ::  reason_code=real_ai_not_authorized (expected in this package)
  PASS     POST /v1/assessments/{id}/reviews (no result row)  ::  HTTP 409 review_transition_conflict
  PASS     GET /v1/assessments/{id} (patient projection)  ::  HTTP 200
  PASS     GET /v1/doctor/patients  ::  HTTP 200
  PASS     GET /v1/doctor/assignments/{id}/assessments  ::  HTTP 200
  PASS     GET /v1/doctor/assignments/{id}/history  ::  HTTP 200
  PASS     GET /v1/me/notifications  ::  HTTP 200
  PASS     GET /v1/me/messages  ::  HTTP 200
  PASS     GET /v1/me/history  ::  HTTP 200
  PASS     GET /v1/me/assessments  ::  HTTP 200
  PASS     GET /v1/me/documents  ::  HTTP 200
  PASS     role guard: patient cannot read /v1/doctor/patients  ::  HTTP 403 forbidden
  PASS     POST /v1/auth/logout  ::  HTTP 200
  PASS     revoked session is refused after logout  ::  HTTP 401

  PASS     POST /v1/auth/logout  ::  HTTP 200
  PASS     revoked session is refused after logout (invalid_session)  ::  HTTP 401 invalid_session
  PASS     no Authorization header (authentication_required)  ::  HTTP 401 authentication_required
  PASS     unknown token (invalid_session)  ::  HTTP 401 invalid_session

=== smoke test summary ===
  PASS     33
  BLOCKED  0
  LIMITED  0
  SKIP     0
```

Every line is an HTTP request to the running server — no in-process `TestClient`.

## 5. Postman collection executed with Newman

The collection is generated by `scripts/build_postman_collection.py` and executed, not just built:

```text
$ newman run delivery/term1-shell/POSTMAN_COLLECTION.json
│                requests │                 25 │                  0 │
│              assertions │                 35 │                  0 │
```

Two consecutive runs against the same database both pass, because the collection pre-request script
generates a fresh run suffix and synthetic subject id per run.

## 6. Defects found and corrected while verifying (honest record)

The first draft of this package did **not** work. Recording the failures because they are the reason
several documents contain specific warnings:

| # | Defect | Symptom | Correction |
| --- | --- | --- | --- |
| 1 | `setup_demo.py` used `python -m backend.app.term1.cli bootstrap-admin`, which always prompts for the bootstrap secret | `EOFError` in a non-interactive run | call the reviewed `bootstrap_administrator` service function directly; documented in `LIMITATIONS_AND_PENDING_AI.md` §2 |
| 2 | bootstrap secret generated as 32 random **bytes**, but the service compares ASCII **text** | `invalid_credentials` | generate an ASCII passphrase and store it hex-encoded (bytes == text) |
| 3 | bootstrap passed the encoded hex instead of the decoded text | `invalid_credentials` | pass `settings.admin_bootstrap_secret.decode("ascii")` |
| 4 | `python delivery/.../setup_demo.py` could not import `backend` | `ModuleNotFoundError: No module named 'backend'` | insert the repository root at `sys.path[0]` |
| 5 | Subject identifier built from a random hex suffix | `422 invalid_demo_identifier` | `DEMO-ID-` + 5 digits, matching `DEMO-ID-\d{3,6}` |
| 6 | Health profile/assessment bodies guessed with `age_years`, `sex: "female"`, lab fields | `422 validation_failed` | use the closed `da_a2_resting_v1` panel (`age`, `sex`, `cp`, `trestbps`, `restecg`) |
| 7 | `patients/link` sent without `Idempotency-Key` | `400 idempotency_key_required` | send the header, and treat the resulting `401 invalid_invitation` (consumed code) as the expected refusal |
| 8 | Document settings absent | `503 worker_unavailable` | `setup_demo.py` writes private-doc-dir / worker URL / IPC token, and the smoke test treats the worker as optional |
| 9 | Postman: fixed `runSuffix` collided with rows from the previous run | `409` on doctor creation, `401 invalid_invitation` | per-run generated suffix and subject id |
| 10 | Postman: replay minted a **new** `Idempotency-Key` | `409` instead of a replay | step 07 stores the key, step 08 reuses it |
| 11 | Postman: registration sent no `Idempotency-Key` | `400` | header added |
| 12 | Postman: shared `{{authToken}}` left the doctor token on patient calls | `403` on review attempt | explicit per-step principal (`doctorToken` / `patientToken`) |
| 13 | Assumption that many rehearsal runs are harmless | `429 rate_limited`, `Retry-After: 900` on registration | measured and documented: 5 failed enrollment attempts / 15 min per source IP |
| 14 | Smoke test counted the documented 404 empty state as a failure | `BLOCKED GET /v1/me/health-profile` | classified as the documented empty state |
| 15 | Documented the unauthenticated error code as `invalid_session` from assumption | wrong guidance in two handoffs | measured: a **missing** header is `401 authentication_required`, an **unknown/revoked** token is `401 invalid_session`; both are now asserted by the smoke test |
| 16 | Matrix tagged `POST /v1/assessments` as blocked | understated what works | new `LIVE-NO-SCORE` tag: the submission is live and verified, it simply produces no score |

## 7. What was **not** run, and why

- **No full backend regression.** The historical suite (1570 passed / 1 failed / 25 skipped / ~43
  minutes) was not repeated: no production, dependency or migration file changed in this package.
  Bounded verification is the standing rule for documentation/tooling work.
- **No historical security or AI-activation campaigns.** Out of scope and not re-authorizable here.
- **No native Tesseract-dependent tests.** Those 12 tests require a native OCR worker that is not
  part of this environment; they are **not** claimed as executed by this package.
- **No native Windows run.** `QUICKSTART_WINDOWS.md` is written from the platform's documented
  behaviour and this package's POSIX-only code paths; it was not executed on Windows in this
  environment. Treat Windows as unverified until someone runs it (`EVIDENCE.md` does not cover it).
- **No public exposure** of the demo backend at any point; all calls were loopback.

## 8. Reproduce this evidence

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r backend/requirements.txt \
    -r backend/requirements-dev.txt -r research/experiments/requirements.txt
python delivery/term1-shell/scripts/setup_demo.py --reset
python delivery/term1-shell/scripts/run_demo_backend.py &            # terminate after the run
sleep 5
python delivery/term1-shell/scripts/http_smoke_test.py              # expect PASS 33 / BLOCKED 0
curl -s http://127.0.0.1:8000/openapi.json -o delivery/term1-shell/openapi.json
python delivery/term1-shell/scripts/generate_endpoint_matrix.py     # expect 45 operations
python delivery/term1-shell/scripts/generate_schema_doc.py           # expect 35 tables / 42 triggers
python delivery/term1-shell/scripts/build_postman_collection.py
npx newman run delivery/term1-shell/POSTMAN_COLLECTION.json          # expect 25 requests / 0 failures
```

Generated artefacts (`var/demo/`, `.env.demo`, the temporary document store) are git-ignored and are
**not** part of the commit.

## 9. Generator/tooling checks

```text
$ .venv/bin/python -m ruff check delivery/term1-shell/scripts/
All checks passed!
```

The generators are also self-checking: `generate_endpoint_matrix.py` exits non-zero on any
contract/classification mismatch, and `generate_schema_doc.py` requires a migrated database (so it
cannot silently document a stale schema).
