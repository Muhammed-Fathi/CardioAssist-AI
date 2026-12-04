# Quickstart — Linux / macOS

Verified on Debian 13 (Python 3.11.2) from a clean checkout of
`arena/4cda2423-cardioassist-ai` @ `1e5ada7`. Total time ~5 minutes, most of it
`pip install`.

You need: Python **3.11+**, `git`, `curl`. Nothing else — no model bundle, no
producer keys, no database server, no OCR worker.

---

## 1. Get the code and a virtual environment

```bash
git clone https://github.com/Muhammed-Fathi/CardioAssist-AI.git
cd CardioAssist-AI
git switch arena/4cda2423-cardioassist-ai

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements.txt \
                              -r backend/requirements-dev.txt \
                              -r research/experiments/requirements.txt
```

These are the repository's own pinned requirement files — this package adds no
dependency of its own. Expected versions include FastAPI 0.135.4, uvicorn 0.54.0,
SQLAlchemy 2.0.55, Alembic 1.20.0, pytest 9.0.3.

Confirm the environment is coherent:

```bash
.venv/bin/python -m pip check          # → No broken requirements found.
.venv/bin/python -V                    # → Python 3.11.x
```

> From here on, activate the environment (`. .venv/bin/activate`) so the commands
> are the same ones in the task document, or keep prefixing with `.venv/bin/`.

## 2. Prepare the disposable demo environment

```bash
python delivery/term1-shell/scripts/setup_demo.py
```

What it does, all locally:

1. generates five operator secrets into **`.env.demo`** (git-ignored, mode `0600`) —
   32 random bytes each, base64; the admin bootstrap secret is hex-encoded ASCII
   text (see `LIMITATIONS_AND_PENDING_AI.md` §2 for why);
2. creates `var/demo/cardioassist_demo.sqlite3` (git-ignored);
3. runs the real Alembic graph to head — the log ends at
   `Running upgrade 20261201_09 -> 20261202_10`;
4. creates the one-time local administrator;
5. writes `var/demo/demo_state.json` (credentials + paths, **no secrets**).

Expected tail:

```text
wrote .env.demo (32 random bytes per secret)
running alembic upgrade head ...
bootstrapping the one-time local administrator ...
  user_id=…
  email_norm=demo.admin@cardioassist.local
wrote var/demo/demo_state.json (no secrets in it)
```

A `note: no OCR worker is listening on 127.0.0.1:8077` line is normal and expected —
see `LIMITATIONS_AND_PENDING_AI.md` §1.

To start over at any time:

```bash
python delivery/term1-shell/scripts/setup_demo.py --reset
```

That deletes `var/demo/`, the temporary document store, and `.env.demo`, then
rebuilds all of them. **The demo administrator password resets to
`demo admin password 001`.**

## 3. Start the backend (terminal 1)

```bash
python delivery/term1-shell/scripts/run_demo_backend.py
```

```text
Term 1 demo backend: http://127.0.0.1:8000
  OpenAPI: http://127.0.0.1:8000/openapi.json
  database: sqlite:////…/var/demo/cardioassist_demo.sqlite3
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Two `SAWarning: Cannot correctly sort tables …` lines appear at startup. They are a
pre-existing SQLAlchemy metadata-ordering warning from `compare_metadata`; migrations,
triggers and schema parity all pass. Logged deliberately, not suppressed.

Port already in use? `--port 8010`, and pass the same `--base-url` to step 4.

`0.0.0.0` instead of loopback (`--host 0.0.0.0`) is only reasonable when the caller is
another device in the same trusted network and the port is firewalled from everything
else. Do not map it to a public URL.

## 4. Run the smoke test (terminal 2)

```bash
python delivery/term1-shell/scripts/http_smoke_test.py
```

```text
  PASS     GET /openapi.json  ::  45 operations / 43 paths
  PASS     served inventory matches the published contract (45/43)
  PASS     POST /v1/auth/login (admin)
  PASS     GET /v1/auth/me (admin)  ::  role=admin
  PASS     POST /v1/admin/doctors  ::  doctor=demo.doctor.…@cardioassist.local
  …
  PASS     POST /v1/assessments  ::  status=INFERENCE_UNAVAILABLE reason=real_ai_not_authorized
  PASS     AI boundary: submission persisted, no score produced  ::  reason_code=real_ai_not_authorized (expected in this package)
  PASS     POST /v1/assessments/{id}/reviews (no result row)  ::  HTTP 409 review_transition_conflict
  …
=== smoke test summary ===
  PASS     33
  BLOCKED  0
```

Every line is a real HTTP request against the running server. A `BLOCKED` line means
the observed behaviour differs from the documented one — the script prints the status
code and error code, and exits non-zero.

### Raw `curl` equivalent, if you prefer

```bash
curl -s http://127.0.0.1:8000/openapi.json | python3 -c \
  "import json,sys; d=json.load(sys.stdin); print(sum(1 for i in d['paths'].values() for m in i if m!='parameters'), 'operations')"

TOKEN=$(curl -s -X POST http://127.0.0.1:8000/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo.admin@cardioassist.local","password":"demo admin password 001"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['session_token'])")

curl -s http://127.0.0.1:8000/v1/auth/me -H "Authorization: Bearer $TOKEN"
```

## 5. Point a client at it

- Emulator/simulator/base URL, CORS behaviour and the exact headers: `REACT_INTEGRATION.md`
  (clinician) and `FLUTTER_INTEGRATION.md` (patient).
- Postman users: import `POSTMAN_COLLECTION.json`. It runs the same two walkthroughs as
  `DEMO_SCENARIOS.md`. Set the collection variables `baseUrl`, `adminEmail`, `adminPassword`
  (defaults match this quickstart) and run the folders in order — later requests consume
  variables created by earlier ones.
- Exported contract for code generation: `openapi.json` in this folder. It is the served
  document, byte-for-byte, and it is the only source of truth for request/response shapes.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `CARDIOASSIST_ADMIN_BOOTSTRAP_SECRET … not configured` / `admin secret … ` error | `.env.demo` missing or half-written | `python delivery/term1-shell/scripts/setup_demo.py --reset` |
| Every `/v1` route returns `503 identity_key_configuration_error` | backend started without `.env.demo` (e.g. plain `uvicorn` by hand) | start it with `scripts/run_demo_backend.py`, which loads `.env.demo` |
| `administrator bootstrap refused: …` | an administrator already exists in that database | keep using it, or `--reset` for a clean one |
| `error: address already in use` | port 8000 taken | `--port 8010` and `--base-url http://127.0.0.1:8010` |
| Smoke test: `BLOCKED  GET /v1/me/documents  ::  HTTP 503` | no OCR worker running on the printed port | expected without the worker; see `LIMITATIONS_AND_PENDING_AI.md` §1 |
| `422 invalid_demo_identifier` on a visit | identifiers must match `DEMO-ID-\d{3,6}` | use `DEMO-ID-1234` style values |
| `401 invalid_invitation` on `/v1/patients/link` | the invitation was already consumed by registration | expected — see `DEMO_SCENARIOS.md` |
| Nothing starts, `verify_schema` complains | the database was migrated by a different head | delete `var/demo/` and re-run setup |

## Cleanup

```bash
# stop the backend with Ctrl+C, then:
rm -rf var/demo .env.demo
rm -rf "${TMPDIR:-/tmp}/cardioassist-demo-docs"    # the disposable document store
```

Nothing outside the repository is touched except that one temporary directory, which
the document service requires because it refuses a private store inside the working
tree.
